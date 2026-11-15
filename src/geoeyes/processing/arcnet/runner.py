"""Arc network engine on a StackStore: points (PS by amplitude dispersion, DS by linked coherence, the best per
cell) → Delaunay edges → edge periodogram → bridges across gaps → integration → ramp ("auto") → points and time
series in the ``ps_run`` layout (``points.parquet``, ``timeseries.parquet``, ``params.json``, ``network.json``,
manifest), read by ``products.builder`` as the other engines.

On HCMC and QL6 NISAR stacks of 7–10 dates (docs/en/research/nisar-ql6.md N3) it removed the cycle errors of the
spatial unwrapping (no triangle closing above π) and lowered the velocity spread against the ps engine on all five
tracks.
"""
from __future__ import annotations

import logging
import math
import time
from datetime import date
from pathlib import Path

import numpy as np

from geoeyes.processing.arcnet import solve

log = logging.getLogger(__name__)

ENGINE = "geoeyes-arcnet/0.4"                  # 0.2 outlier floor; 0.3 cycle correction, series γ; 0.4 deramp plane
DAYS_PER_YEAR = 365.25
ROWS = 256                                    # rows of the stack read at a time


def _local_xy(lon, lat, lon0, lat0):
    kx = 111_320.0 * math.cos(math.radians(lat0))
    return (lon - lon0) * kx, (lat - lat0) * 110_540.0


def run(store, out_dir: str | Path, arc, *, da_max: float, ds_min: float | None, slc_var: str = "slc",
        reference: tuple[float, float] | None = None, ref_radius_m: float = 300.0, run_id: str = "",
        track_id: str = "", psrun_id: str = "", progress=None) -> dict:
    """The arc network engine (``arc``: ``[arcnet]``). ``ds_min``: linked coherence of the DS (None: PS only, the
    SLC phase); ``reference``: lon, lat of the stable area (None: the mean of the network)."""
    import geopandas as gpd

    from geoeyes.core.geodesy import geohash
    from geoeyes.core.hashing import sha256_params
    from geoeyes.io.manifest import InputRef, Manifest, atomic_write_json
    from geoeyes.io.points import write_points, write_timeseries
    from geoeyes.processing.phase_linking.runner import provenance as pl_provenance
    say = progress or (lambda m: log.info("%s", m))
    t0 = time.time()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ds = store.open()
    dates = [date.fromisoformat(str(np.datetime64(d, "D"))) for d in ds["date"].values]
    nd = len(dates)
    if nd < 4:
        from geoeyes.core.errors import DataError
        raise DataError(f"arcnet: {nd} dates, at least 4 needed")
    wl = float(store.attrs["wavelength_m"])
    t = np.array([(d - dates[0]).days for d in dates], float) / DAYS_PER_YEAR
    lon = ds["geometry_lon"].values
    lat = ds["geometry_lat"].values
    H, W = lon.shape
    lon0, lat0 = float(np.nanmean(lon)), float(np.nanmean(lat))
    linked = ds_min is not None and "pl_temporal_coherence" in ds
    coh = ds["pl_temporal_coherence"].values if linked else None

    # ---------------------------------------------------------------- candidates, the best per cell
    flat, qual, is_ds = [], [], []
    for r0 in range(0, H, ROWS):
        blk = np.abs(ds["slc"][:, r0:r0 + ROWS, :].values)
        with np.errstate(invalid="ignore", divide="ignore"):
            da = blk.std(0) / blk.mean(0)
        ok = (blk > 0).all(0) & np.isfinite(lon[r0:r0 + ROWS]) & np.isfinite(lat[r0:r0 + ROWS])
        d_ = ok & (coh[r0:r0 + ROWS] >= ds_min) if linked else np.zeros_like(ok)
        p_ = ok & ~d_ & (da <= da_max)
        k = np.flatnonzero((d_ | p_).ravel())
        flat.append(k + r0 * W)
        qual.append(np.where(d_.ravel()[k], 1.0 + (coh[r0:r0 + ROWS].ravel()[k] if linked else 0), 1.0 - da.ravel()[k]))
        is_ds.append(d_.ravel()[k])
    flat, qual, is_ds = np.concatenate(flat), np.concatenate(qual), np.concatenate(is_ds)
    n_ps_all, n_ds_all = int((~is_ds).sum()), int(is_ds.sum())
    x, y = _local_xy(lon.ravel()[flat], lat.ravel()[flat], lon0, lat0)
    cell = np.floor(x / arc.cell_m).astype(np.int64) * 2_000_003 + np.floor(y / arc.cell_m).astype(np.int64)
    order = np.argsort(-qual, kind="stable")
    _, first = np.unique(cell[order], return_index=True)
    pick = np.sort(order[first])
    flat, is_ds, x, y = flat[pick], is_ds[pick], x[pick], y[pick]
    n = flat.size
    say(f"arcnet: {nd} dates; candidates PS {n_ps_all} DS {n_ds_all}; {n} points after the {arc.cell_m:g} m cells "
        f"(DS {int(is_ds.sum())}), phase {'linked' if linked else 'SLC'}")
    if n < 10:
        from geoeyes.core.errors import DataError
        raise DataError("arcnet: fewer than 10 points pass the selection (da_threshold / ds_coherence_min)")

    # phases of the points (unit modulus), read by row blocks
    z = np.empty((n, nd), np.complex64)
    rows = flat // W
    for r0 in range(0, H, ROWS):
        m = (rows >= r0) & (rows < r0 + ROWS)
        if not m.any():
            continue
        rr, cc = rows[m] - r0, flat[m] % W
        zp = ds["slc"][:, r0:r0 + ROWS, :].values[:, rr, cc].T
        if linked and (m & is_ds).any():
            zl = ds[slc_var][:, r0:r0 + ROWS, :].values[:, rr, cc].T
            zp = np.where(is_ds[m][:, None], zl, zp)
        z[m] = zp
    z /= np.maximum(np.abs(z), 1e-12)

    # ---------------------------------------------------------------- grid of the periodogram
    kh = np.zeros(nd)
    if "kh" in ds:
        kh = np.nanmedian(ds["kh"][:, ::max(H // 50, 1), ::max(W // 50, 1)].values.reshape(nd, -1), axis=1)
        kh = np.nan_to_num(kh - kh[0])
    dh_max = arc.dh_max_m
    if dh_max == "auto":
        dh_max = 60.0 if np.max(np.abs(kh)) * 30.0 > 0.5 else 0.0      # 30 m of height worth > 0.5 rad
    dh = np.arange(-float(dh_max), float(dh_max) + 1e-9, float(arc.dh_step_m)) if dh_max else np.zeros(1)
    grid = solve.Grid(t=t, wavelength=wl, v=np.arange(-arc.v_max_mm_yr, arc.v_max_mm_yr + 1e-9, arc.v_step_mm_yr),
                      kh=kh, dh=dh)
    g_min = solve.noise_threshold(grid, arc.false_alarm)

    # ---------------------------------------------------------------- edges
    edges, tri = solve.delaunay_edges(x, y, arc.edge_max_m)

    def estimate(e):
        a = np.angle(z[e[:, 1]] * np.conj(z[e[:, 0]]))
        return solve.periodogram(a, grid)

    dv, dhe, gam, unw = estimate(edges)
    good = gam >= g_min
    say(f"arcnet: {len(edges)} edges <= {arc.edge_max_m:g} m; noise γ ({arc.false_alarm:.0%} false alarms) "
        f"{g_min:.2f}; kept {good.mean():.1%}; height term {'±%g m' % dh_max if dh_max else 'off'}")
    ref = np.zeros(0, int)
    if reference is not None:
        rx, ry = _local_xy(np.array([reference[0]]), np.array([reference[1]]), lon0, lat0)
        ref = np.flatnonzero(np.hypot(x - rx[0], y - ry[0]) <= ref_radius_m)
        if not ref.size:
            say(f"arcnet: no point within {ref_radius_m:g} m of the reference {reference}: mean of the network")
    e_k, dv_k, dh_k, g_k, u_k = edges[good], dv[good], dhe[good], gam[good], unw[good]

    # bridges: parts cut off by gaps (valleys, water) tied to the main part by longer arcs
    n_bridges = 0
    if arc.bridge_max_m > arc.edge_max_m:
        for _ in range(3):
            on, _ = solve.main_part(n, e_k, ref)
            lab = solve.components(n, e_k)
            main = lab[np.flatnonzero(on)[0]]
            cand = solve.bridge_candidates(x, y, lab, main, arc.bridge_max_m, arc.bridge_links,
                                           arc.bridge_min_points)
            if not len(cand):
                break
            bdv, bdh, bg, bu = estimate(cand)
            ok = bg >= g_min
            part = lab[np.where(lab[cand[:, 0]] == main, cand[:, 1], cand[:, 0])]
            enough = np.isin(part, [p for p in np.unique(part[ok]) if (part[ok] == p).sum() >= 2])
            ok &= enough
            if not ok.any():
                break
            e_k = np.vstack([e_k, cand[ok]])
            dv_k, dh_k, g_k = np.r_[dv_k, bdv[ok]], np.r_[dh_k, bdh[ok]], np.r_[g_k, bg[ok]]
            u_k = np.vstack([u_k, bu[ok]])
            n_bridges += int(ok.sum())
        if n_bridges:
            say(f"arcnet: {n_bridges} bridge arc(s) <= {arc.bridge_max_m:g} m added")

    # ---------------------------------------------------------------- integration
    floor = solve.outlier_floor(t, wl)
    integ, keep, rounds = solve.integrate(n, e_k, dv_k, g_k, ref, outlier_sigma=arc.outlier_sigma, floor=floor)
    say(f"arcnet: outlier edges: residual > max({arc.outlier_sigma:g} σ, {floor:.1f} mm/yr)")
    for k, r in enumerate(rounds):
        say(f"  round {k}: edges {r['edges']}, points connected {r['points']}, residual σ {r['sigma']:.2f} mm/yr, "
            f"removed {r['removed']}")
    on = integ.on
    if ref.size and not integ.ref.size:
        say(f"arcnet: the reference area {reference} is not on the main part of the network (cut off by a gap): "
            "the mean of the network is the reference")
    phi, fixed = solve.integrate_dates(integ, u_k[keep])                    # (n, nd) rad
    phi -= phi[:, :1]
    say(f"arcnet: arc-date values moved by whole cycles per round: {fixed}")
    n_tri, clo = solve.closure_share(tri, edges, np.isin(np.arange(len(edges)), np.flatnonzero(good)), unw)
    say(f"arcnet: {int(on.sum())} of {n} points connected; closure > π on {clo:.2%} of {n_tri} triangles x dates")
    disp = (phi[on] * wl / (4 * np.pi) * 1000.0)                           # mm, + toward the satellite
    xs, ys = x[on], y[on]
    ramp_info = {"mode": arc.deramp}
    if arc.deramp in ("auto", "plane") and nd >= 4:
        from geoeyes.processing.ps.steps.ramp import RampAutoParams, auto_ramp
        r = auto_ramp(xs / 1000.0, ys / 1000.0, disp[:, 1:], t[1:], mm_per_unit=1.0,
                      params=RampAutoParams(allow_planar=bool(arc.deramp_allow_planar)))
        disp[:, 1:] -= np.nan_to_num(r.ph_ramp)
        ramp_info.update(r.summary())
        say(f"arcnet: ramp auto: rest removed, trend {'removed' if r.trend_removed else 'kept'} ({r.reason})")
        if arc.deramp == "plane" and not r.trend_removed:
            # the velocity plane (robust, on 500 m cell medians) removed whatever the frame test says: small frames
            # whose deformation is local (HCMC Binh Chanh, 16 km: the GUNW screens of the dawn passes left a W-E
            # ramp of 60-70 mm/yr per 10 km that the frame test could not call planar)
            from geoeyes.processing.ps.steps.ramp import cell_medians, robust_plane
            tc_ = t - t.mean()
            v_ = disp @ tc_ / (tc_ @ tc_)
            cx, cy, cv, _ = cell_medians(xs / 1000.0, ys / 1000.0, v_, 0.5, 5)
            cpl = robust_plane(cx, cy, cv)
            pl = cpl[1] * (xs / 1000.0) + cpl[2] * (ys / 1000.0)
            disp -= np.outer(pl, t - t[0])
            ramp_info["plane_removed_mm_yr_per_10km"] = [round(10 * float(cpl[1]), 2), round(10 * float(cpl[2]), 2)]
            say(f"arcnet: velocity plane removed ({10 * cpl[1]:+.1f} E, {10 * cpl[2]:+.1f} N mm/yr per 10 km)")
    base = np.flatnonzero(np.isin(np.flatnonzero(on), integ.ref)) if integ.ref.size else np.arange(len(xs))
    disp -= disp[base].mean(0)
    disp -= disp[:, :1]

    # ---------------------------------------------------------------- per-point values
    tc = t - t.mean()
    vel = disp @ tc / (tc @ tc)
    res = disp - disp.mean(1, keepdims=True) - np.outer(vel, tc)
    # temporal coherence of each series against its line: a point whose phase noise reaches ±π on a date wraps to
    # the other side on all its arcs alike (the triangles still close), a one-date step of ~0.9 cycle that a short
    # series turns into hundreds of mm/yr (QL6 NISAR: 0.5 % of the points, forest DS); points below the γ that
    # random phases reach on these dates are left out
    gpt = np.abs(np.exp(1j * res * 4 * np.pi / (wl * 1000.0)).mean(1))
    g_pt_min = g_min if arc.min_point_coherence == "auto" else float(arc.min_point_coherence)
    good_pt = gpt >= g_pt_min
    say(f"arcnet: series coherence >= {g_pt_min:.2f}: {int(good_pt.sum())} of {good_pt.size} points kept")
    if not good_pt.all():
        on_idx = np.flatnonzero(on)
        on = np.zeros_like(on)
        on[on_idx[good_pt]] = True
        disp, res, vel, gpt = disp[good_pt], res[good_pt], vel[good_pt], gpt[good_pt]
    rmse = np.sqrt((res ** 2).sum(1) / max(nd - 2, 1))
    vstd = rmse / math.sqrt(tc @ tc)
    ek = e_k[keep]
    deg = np.bincount(ek.ravel(), minlength=n).astype(float)
    dem_err = integ.solve(dh_k[keep]) if dh_max else np.full(n, np.nan)
    px = flat[on]
    line, sample = np.divmod(px, W)
    plat, plon = lat.ravel()[px], lon.ravel()[px]
    hgt = ds["geometry_hgt"].values.ravel()[px] if "geometry_hgt" in ds else np.zeros(px.size)
    inc = ds["geometry_incidence"].values.ravel()[px] if "geometry_incidence" in ds else np.full(px.size, np.nan)
    uid = np.char.add(np.char.add(f"{track_id or 'track'}:", geohash(plat, plon)),
                      np.char.add(":", np.round(np.nan_to_num(hgt)).astype(int).astype(str)))
    _, first = np.unique(uid, return_index=True)
    sel = np.sort(first)
    v = vel[sel]
    gdf = gpd.GeoDataFrame({
        "point_uid": uid[sel], "lon": plon[sel], "lat": plat[sel], "line": line[sel], "sample": sample[sel],
        "height_m": hgt[sel], "dem_err_m": dem_err[on][sel].astype(np.float32),
        "type": np.where(is_ds[on][sel], "DS", "PS"), "vel_los_mm_yr": v.astype(np.float32),
        "vel_linear_mm_yr": v.astype(np.float32), "vel_std_mm_yr": vstd[sel].astype(np.float32),
        "temporal_coherence": gpt[sel].astype(np.float32), "amp_dispersion": np.full(len(sel), np.nan, np.float32),
        "fit_rmse_mm": rmse[sel].astype(np.float32), "incidence_deg": inc[sel].astype(np.float32),
        "n_edges": deg[on][sel].astype(np.int16)},
        geometry=gpd.points_from_xy(plon[sel], plat[sel]), crs="EPSG:4326")
    write_points(out / "points.parquet", gdf, metadata={"engine": ENGINE, "reference_date": dates[0].isoformat(),
                                                         "sign_convention": "arg(z·conj z0)·λ/4π, + toward the "
                                                                            "satellite"})
    write_timeseries(out / "timeseries.parquet", uid[sel], np.array(dates, "datetime64[D]"), disp[sel])
    netinfo = {"edges": int(len(edges)), "edges_kept_gamma": int(good.sum()), "bridges": n_bridges,
               "edges_used": int(keep.sum()), "cycles_fixed_per_round": fixed, "noise_gamma": g_min, "false_alarm": arc.false_alarm,
               "rounds": rounds, "triangles_closed": n_tri, "closure_share_above_pi": clo,
               "height_term_m": float(dh_max or 0.0), "ramp": ramp_info}
    atomic_write_json(out / "network.json", netinfo)
    summary = {"engine": ENGINE, "reference_date": dates[0].isoformat(), "epochs": nd,
               "arcnet": {"candidates_ps": n_ps_all, "candidates_ds": n_ds_all, "points_selected": int(n),
                          "points": int(sel.size), "edges_used": int(keep.sum()), "bridges": n_bridges,
                          "closure_share_above_pi": clo},
               "reference": ({"lon": float(reference[0]), "lat": float(reference[1]), "radius_m": ref_radius_m,
                              "points": int(integ.ref.size)} if integ.ref.size else "mean of the network"),
               "ramp": ramp_info.get("reason", arc.deramp),
               "velocity_mm_yr": {"min": float(np.nanmin(v)), "max": float(np.nanmax(v)),
                                  "p02": float(np.nanpercentile(v, 2)), "median": float(np.nanmedian(v)),
                                  "p98": float(np.nanpercentile(v, 98))},
               "runtime_s": round(time.time() - t0, 1)}
    snapshot = {"arcnet": arc.model_dump(mode="json") if hasattr(arc, "model_dump") else dict(arc),
                "da_max": da_max, "ds_min": ds_min, "slc_var": slc_var,
                "reference": list(reference) if reference is not None else None, "ref_radius_m": ref_radius_m}
    atomic_write_json(out / "params.json", snapshot)
    man = Manifest(kind="ps_run", id=psrun_id or out.name, run_id=run_id, engine=ENGINE,
                   inputs=[InputRef("stack", str(store.path), "")],
                   params={"sha256": sha256_params(snapshot), "snapshot": "params.json"}, metrics=summary,
                   extra=pl_provenance(store, slc_var))
    man.add_outputs(out, ["points.parquet", "timeseries.parquet", "params.json", "network.json"])
    man.write(out)
    say(f"arcnet done in {time.time() - t0:.0f} s: {sel.size} points -> {out}")
    return summary
