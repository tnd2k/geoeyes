"""Stack of geocoded SLCs on a common map grid (NISAR GSLC).

The GSLCs of a frame share one map grid and are flattened against the ellipsoid and the DEM, so there is nothing to
coregister: each date is the AOI window of its product. The geometry the point engines need is computed from the
orbits on a coarse grid (~``geo_spacing_m``) and interpolated: ``geometry_lat/lon`` (pixel centres), ``hgt``
(ellipsoidal, the DEM of the project), ``incidence``, ``slant_range``, the height sensitivity ``kh`` of every date
and ``bperp`` at the stack centre, with the functions of the stripmap builder (``common``) so that the conventions
are the same (kh = d/dh of 4π/λ (R_sec − R_ref), B⊥ + = secondary above the reference line of sight).

Phase convention: GeoEyes stores ``slc`` with the phase exp(−j 4π R / λ) (a range increase d between the reference
and a date adds +4π d / λ to slc[ref]·conj(slc[k])). ``phase_sign`` = −1 conjugates the products if a sensor uses
the other sign; NISAR (ISCE3) is taken as +1, checked against the NISAR GUNW (docs/en/research/nisar-ql6.md N1).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np

from geoeyes.core.errors import DataError
from geoeyes.core.logging import event
from geoeyes.core.types import BBox
from geoeyes.geometry.dem import Dem
from geoeyes.io.stack import StackStore
from geoeyes.sensors.nisar.gslc import GslcMeta, read_metadata, read_window, window_of

log = logging.getLogger(__name__)
ENGINE = "geoeyes-native-gslc/0.1"


@dataclass
class _Geo:
    """The coarse geometry grid in the form ``stack.native.common`` expects."""
    lat: np.ndarray
    lon: np.ndarray
    h: np.ndarray
    xyz: np.ndarray
    t_ref: np.ndarray
    r_ref: np.ndarray
    lines: np.ndarray
    samples: np.ndarray


class _Acq:
    """An acquisition as ``common`` sees it: orbit, wavelength, and a first guess of the zero-Doppler time."""

    def __init__(self, m: GslcMeta):
        self.orbit, self.wavelength = m.orbit, m.wavelength
        self._t = m.orbit.seconds(m.sensing_mid)

    def orbit_seconds(self, line=0.0) -> np.ndarray:
        return np.full(np.shape(line), self._t, np.float64)


def _aligned(meta: GslcMeta, ref: GslcMeta, x0: float, y0: float, nx: int, ny: int) -> tuple[int, int]:
    """Row and column of (x0, y0) in ``meta``'s grid; the grids must be the same lattice."""
    if meta.epsg != ref.epsg or abs(meta.dx - ref.dx) > 1e-6 or abs(meta.dy - ref.dy) > 1e-6:
        raise DataError(f"{meta.granule}: grid {meta.epsg} {meta.dx} x {meta.dy} m differs from the reference "
                        f"{ref.epsg} {ref.dx} x {ref.dy} m")
    c = int(round((x0 - meta.x[0]) / meta.dx))
    r = int(round((y0 - meta.y[0]) / meta.dy))
    if c < 0 or r < 0 or c + nx > meta.x.size or r + ny > meta.y.size:
        raise DataError(f"{meta.granule}: does not cover the stack window")
    if abs(meta.x[c] - x0) > 1e-3 * abs(meta.dx) or abs(meta.y[r] - y0) > 1e-3 * abs(meta.dy):
        raise DataError(f"{meta.granule}: its grid is shifted from the reference grid by a fraction of a pixel")
    return r, c


BAD_DATE_MARGIN = 0.1        # coherence by which the pair over a date must beat both pairs with it


def _coherence(a: np.ndarray, b: np.ndarray, win=(9, 5)) -> float:
    from scipy.ndimage import uniform_filter
    n = a * np.conj(b)
    c = np.abs(uniform_filter(n.real, win) + 1j * uniform_filter(n.imag, win)) / np.sqrt(
        uniform_filter(np.abs(a) ** 2, win) * uniform_filter(np.abs(b) ** 2, win) + 1e-30)
    return float(np.nanmedian(c))


def corrupt_dates(read, dates: list[date], margin: float = BAD_DATE_MARGIN) -> dict[date, str]:
    """Dates whose data are damaged (unmitigated RFI in the provisional NISAR GSLC, 2026: every pair with the date
    loses coherence). Coherence only falls with time, so a date is corrupt when the pair that skips it is more
    coherent than both pairs with it: coh(prev, next) > max(coh(prev, d), coh(d, next)) + ``margin``. ``read(d)``
    gives a (decimated) window of the date. The first and last dates cannot be tested."""
    imgs = {d: read(d) for d in dates}
    out = {}
    for prev, d, nxt in zip(dates[:-2], dates[1:-1], dates[2:], strict=True):
        if prev in out:                                    # test against a sound neighbour
            continue
        a, b, skip = _coherence(imgs[prev], imgs[d]), _coherence(imgs[d], imgs[nxt]), _coherence(imgs[prev], imgs[nxt])
        if skip > max(a, b) + margin:
            out[d] = (f"pairs with it {a:.2f} / {b:.2f}, the pair over it ({prev} - {nxt}) {skip:.2f}: damaged data "
                      "(RFI?)")
    return out


def _split_spectrum(st, scenes, dates, reference, offsets, shape, xs, ys, ref, pol, model, smooth_m, cell_m,
                    min_cross) -> None:
    """Main band / side band split-spectrum on every date (see ``build_gslc_stack``)."""
    from geoeyes.processing.stack.native import iono
    from geoeyes.sensors.nisar.gslc import band_frequency, read_on_grid
    ny, nx = shape
    fa, fb = band_frequency(scenes[reference], "A"), band_frequency(scenes[reference], "B")
    if fb is None:
        raise DataError(f"ionosphere: {scenes[reference].name} has no frequency B (side band): subset it with B")
    looks = (max(1, round(cell_m / abs(ref.dy))), max(1, round(cell_m / ref.dx)))
    log.info("ionosphere: split-spectrum main band %.1f MHz / side band %.1f MHz, cells %d x %d px (%.0f m), model %s",
             fa / 1e6, fb / 1e6, *looks, cell_m, model)
    st.allocate("iono", ("date", "y", "x"), np.float32, chunks={"y": 512, "x": 512},
                attrs={"units": "rad", "note": "ionospheric phase at frequency A removed from slc (main / side band "
                                               "split-spectrum)"})
    # the dispersive phase of each pair of consecutive dates (12-24 days: coherent), chained to the reference: a date
    # far from the reference (72 days on QL6 2026-06-19) has too few coherent cells against it directly
    raw_a = {d: np.asarray(st.read("slc", date=k)) for k, d in enumerate(dates)}
    raw_b = {d: read_on_grid(scenes[d], xs, ys, pol=pol, freq="B") for d in dates}

    def pair(d0, d1):
        area = iono.WideArea((0, ny), (0, nx), looks)
        area.add((raw_a[d0] * np.conj(raw_a[d1])).astype(np.complex64),
                 (raw_b[d0] * np.conj(raw_b[d1])).astype(np.complex64), 0, 0, (0, ny), (0, nx))
        return iono.estimate_wide(area, fa, 0.0, spacing_m=(abs(ref.dy), ref.dx), rows=(0, ny), cols=(0, nx),
                                  model=model, smooth_km=smooth_m / 1000.0, min_cross_coherence=min_cross,
                                  freqs=(fa, fb))

    steps: dict[int, np.ndarray] = {}                      # k -> phase of ifg(dates[k-1], dates[k])
    info: dict[str, dict] = {}
    for k in range(1, len(dates)):
        d0, d1 = dates[k - 1], dates[k]
        try:
            steps[k], inf = pair(d0, d1)
        except ValueError as exc:
            try:                                           # bridge over the gap: ifg(d0, d1) from the reference
                p0 = pair(reference, d0)[0] if d0 != reference else 0.0
                p1 = pair(reference, d1)[0] if d1 != reference else 0.0
                steps[k], inf = p1 - p0, {"bridged_by_reference": True, "error_pair": str(exc)}
            except ValueError as exc2:
                log.warning("%s - %s: ionosphere not estimated (%s; %s): taken as 0", d0, d1, exc, exc2)
                steps[k], inf = np.zeros((ny, nx), np.float32), {"error": f"{exc}; {exc2}"}
        info[f"{d0}/{d1}"] = inf
        if "rad_per_km_az_rg" in inf:
            log.info("%s - %s: ionosphere gradient (N-S, E-W) %s ± %s rad/km, noise %.2f rad, %d cells", d0, d1,
                     inf["rad_per_km_az_rg"], inf["se_rad_per_km_az_rg"], inf["noise_rad"], inf["kept"])
    ri = dates.index(reference)
    cum = np.zeros((len(dates), ny, nx), np.float32)       # phase of ifg(dates[0], dates[k])
    for k in range(1, len(dates)):
        cum[k] = cum[k - 1] + steps[k]
    for k, d in enumerate(dates):
        phi = cum[k] - cum[ri]                             # ifg(ref, d) = ifg(d0, d) − ifg(d0, ref)
        phi -= float(np.mean(phi))                         # a constant is nothing (the points are referenced)
        sel = {"date": slice(k, k + 1)}
        st.write_region("slc", (raw_a[d] * np.exp(1j * phi)).astype(np.complex64)[None], sel)
        st.write_region("iono", phi[None].astype(np.float32), sel)
        log.info("%s: ionosphere against %s: %.2f..%.2f rad over the window", d, reference, float(phi.min()),
                 float(phi.max()))
    st.update_attrs(ionosphere="split_spectrum", ionosphere_per_pair=info, ionosphere_chain="consecutive pairs",
                    ionosphere_freqs_hz=[fa, fb], ionosphere_model=model, ionosphere_cell_m=cell_m)


def _gunw_iono(st, scenes, dates, reference, shape, xs, ys, ref, lon, lat, pol) -> None:
    """The ionosphere from NISAR's own GUNW screens of the consecutive pairs (``sensors.nisar.gunw``), chained to the
    reference and removed from ``slc``; dates the chain does not reach keep no correction (logged)."""
    from geoeyes.sensors.nisar import gunw
    from geoeyes.sensors.nisar.remote import session
    ny, nx = shape
    bbox = (float(np.nanmin(lon)), float(np.nanmin(lat)), float(np.nanmax(lon)), float(np.nanmax(lat)))
    pairs = gunw.search(bbox, track=ref.track, frame=ref.frame)
    cache = Path(scenes[reference]).parent.parent / "gunw_iono"
    sess = session()
    log.info("ionosphere: GUNW screens, %d pairs of track %d frame %d on ASF", len(pairs), ref.track, ref.frame)
    # a pair NISAR has not processed yet (the latest date of a track, 2026-10) gets the main / side band estimate of
    # the GSLC window: noisier than the GUNW screen on dawn passes, but on dusk passes (up to 13 rad) leaving the date
    # out of the correction made a W-E ramp of 40-60 mm (HCMC desc 47 2026-10-27)
    from geoeyes.processing.stack.native import iono
    from geoeyes.sensors.nisar.gslc import band_frequency, read_on_grid
    fa, fb = band_frequency(scenes[reference], "A"), band_frequency(scenes[reference], "B")
    looks = (max(1, round(400.0 / abs(ref.dy))), max(1, round(400.0 / ref.dx)))

    def fallback(d0, d1):
        if fb is None or d0 not in scenes or d1 not in scenes or d0 not in dates or d1 not in dates:
            return None
        a0, a1 = (np.asarray(st.read("slc", date=dates.index(d))) for d in (d0, d1))
        b0, b1 = (read_on_grid(scenes[d], xs, ys, pol=pol, freq="B") for d in (d0, d1))
        area = iono.WideArea((0, ny), (0, nx), looks)
        area.add((a0 * np.conj(a1)).astype(np.complex64), (b0 * np.conj(b1)).astype(np.complex64), 0, 0, (0, ny),
                 (0, nx))
        try:
            phi, inf = iono.estimate_wide(area, fa, 0.0, spacing_m=(abs(ref.dy), ref.dx), rows=(0, ny),
                                          cols=(0, nx), model="plane", min_cross_coherence=0.5, freqs=(fa, fb))
        except ValueError as exc:
            log.warning("%s - %s: no GUNW pair and no split-spectrum estimate (%s)", d0, d1, exc)
            return None
        log.info("%s - %s: no GUNW pair: main / side band estimate (gradient %s rad/km)", d0, d1,
                 inf["rad_per_km_az_rg"])
        return phi

    phis, info = gunw.chain(dates, reference, pairs, lambda g: gunw.iono_screen(g, xs, ys, cache, pol=pol, sess=sess),
                            fallback=fallback)
    st.allocate("iono", ("date", "y", "x"), np.float32, chunks={"y": 512, "x": 512},
                attrs={"units": "rad", "note": "ionospheric phase at frequency A removed from slc (NISAR GUNW "
                                               "ionospherePhaseScreen of the consecutive pairs, chained)"})
    missing = []
    for k, d in enumerate(dates):
        phi = phis.get(d)
        if phi is None:
            missing.append(str(d))
            phi = np.zeros((ny, nx), np.float32)
        phi = np.broadcast_to(phi, (ny, nx)).astype(np.float32)
        phi = phi - float(np.mean(phi))                   # a constant is nothing (the points are referenced)
        sel = {"date": slice(k, k + 1)}
        a = np.asarray(st.read("slc", date=k))
        st.write_region("slc", (a * np.exp(1j * phi)).astype(np.complex64)[None], sel)
        st.write_region("iono", phi[None], sel)
        log.info("%s: ionosphere (GUNW chain) against %s: %.2f..%.2f rad", d, reference, float(phi.min()),
                 float(phi.max()))
    if missing:
        log.warning("ionosphere: no GUNW chain to the reference for %s: not corrected", ", ".join(missing))
    st.update_attrs(ionosphere="gunw", ionosphere_pairs=info, ionosphere_not_corrected=missing)


def build_gslc_stack(scenes: dict[date, Path], reference: date, dem: Dem, out: Path, *, aoi: BBox, track_id: str = "",
                     stack_id: str = "", overwrite: bool = False, pol: str = "HH", geo_spacing_m: float = 150.0,
                     phase_sign: int = 1, sensor: str = "nisar", drop_corrupt: bool = True,
                     ionosphere: str = "none", ionosphere_model: str = "plane", ionosphere_smooth_m: float = 10000.0,
                     iono_cell_m: float = 400.0, iono_min_cross_coherence: float = 0.5) -> StackStore:
    """``ionosphere = "split_spectrum"``: the dispersive phase of every date (against the reference) from the main
    band (frequency A) and the side band (frequency B) of the same acquisition, ``iono.estimate_wide`` on cells of
    ``iono_cell_m`` with ``freqs`` = (f_A, f_B), removed from ``slc`` and kept in ``iono`` (rad at f_A). The noise of
    the estimate is ~f_B² / (f_B² − f_A²) ≈ 10 times that of the cell phases (A 1229 MHz, B 1293.5 MHz), hence the
    coarse cells and a low-order surface."""
    from pyproj import Transformer
    from scipy.interpolate import RegularGridInterpolator

    from geoeyes.core.geodesy import llh_to_ecef
    from geoeyes.geometry.rdr2geo import geo2rdr
    from geoeyes.processing.stack.native import common
    from geoeyes.sensors.base import heading_from_orbit

    if reference not in scenes:
        raise DataError(f"reference date {reference} not in the scenes")
    metas = {d: read_metadata(p) for d, p in scenes.items()}
    for m in metas.values():
        if not m.flattened:
            raise DataError(f"{m.granule}: GSLC without topographic flattening is not supported")
        if pol not in m.polarizations:
            raise DataError(f"{m.granule}: no {pol} (has {', '.join(m.polarizations)})")
    dates = sorted(metas)
    ref = metas[reference]
    r0, r1, c0, c1 = window_of(ref, aoi.as_tuple())
    ny, nx = r1 - r0, c1 - c0
    x0, y0 = float(ref.x[c0]), float(ref.y[r0])
    log.info("%s reference %s (%s): window rows %d..%d, columns %d..%d (%d x %d, %.0f x %.0f m)", sensor, reference,
             ref.granule, r0, r1, c0, c1, ny, nx, ny * abs(ref.dy), nx * ref.dx)
    offsets = {d: _aligned(m, ref, x0, y0, nx, ny) for d, m in metas.items()}
    left_out: dict[date, str] = {}
    if drop_corrupt and len(dates) >= 3:
        def thin(d):                                       # every 2nd row: enough for a coherence median
            r, c = offsets[d]
            return read_window(scenes[d], (r, r + ny, c, c + nx), pol=pol)[::2]
        left_out = {d: why for d, why in corrupt_dates(thin, dates).items() if d != reference}
        for d, why in left_out.items():
            log.warning("%s left out: %s", d, why)
        dates = [d for d in dates if d not in left_out]
        if len(dates) < 3:
            raise DataError(f"{len(dates)} sound date(s) left, at least 3 needed")

    # full-resolution coordinates and heights
    xs, ys = x0 + ref.dx * np.arange(nx), y0 + ref.dy * np.arange(ny)
    to_ll = Transformer.from_crs(ref.epsg, 4326, always_xy=True)
    X, Y = np.meshgrid(xs, ys)
    lon, lat = (a.astype(np.float64) for a in to_ll.transform(X, Y))
    h_ell = dem.ellipsoidal(lat, lon).astype(np.float64)
    if not np.isfinite(h_ell).all():
        bad = ~np.isfinite(h_ell)
        log.warning("DEM: %d pixels without a height (voids) set to the nearest height", int(bad.sum()))
        from scipy.ndimage import distance_transform_edt
        idx = distance_transform_edt(bad, return_distances=False, return_indices=True)
        h_ell = h_ell[tuple(idx)]

    # coarse geometry from the orbits
    sy = max(int(round(geo_spacing_m / abs(ref.dy))), 1)
    sx = max(int(round(geo_spacing_m / ref.dx)), 1)
    gr, gc = np.r_[np.arange(0, ny, sy), ny - 1], np.r_[np.arange(0, nx, sx), nx - 1]
    gr, gc = np.unique(gr), np.unique(gc)
    glat, glon, gh = lat[np.ix_(gr, gc)], lon[np.ix_(gr, gc)], h_ell[np.ix_(gr, gc)]
    xyz = llh_to_ecef(glat, glon, gh)
    acq = {d: _Acq(m) for d, m in metas.items()}
    t_ref, r_ref = geo2rdr(ref.orbit, xyz, acq[reference].orbit_seconds(glat))
    geo = _Geo(glat, glon, gh, xyz, t_ref, r_ref, gr.astype(float), gc.astype(float))

    def full(coarse: np.ndarray) -> np.ndarray:
        f = RegularGridInterpolator((gr, gc), coarse, method="linear")
        rr, cc = np.meshgrid(np.arange(ny), np.arange(nx), indexing="ij")
        return f(np.stack([rr, cc], -1)).astype(np.float32)

    inc = common.incidence(acq[reference], geo)
    mid = ref.orbit.seconds(ref.sensing_mid)
    heading = heading_from_orbit(ref.orbit, mid)
    attrs = {"stack_id": stack_id, "track": track_id, "sensor": sensor, "mode": "gslc", "polarization": pol,
             "reference_date": str(reference), "wavelength_m": ref.wavelength, "heading_deg": heading,
             "pass_direction": ref.pass_direction, "look_side": ref.look_side, "engine": ENGINE,
             "epsg": ref.epsg, "x0": x0, "y0": y0, "dx": ref.dx, "dy": ref.dy,
             "azimuth_pixel_spacing_m": abs(ref.dy), "range_pixel_spacing_m": ref.dx,
             "crop_rows": [r0, r1], "crop_samples": [c0, c1], "dem": dem.source,
             "range_bandwidth_hz": ref.range_bandwidth_hz, "nisar_track": ref.track, "nisar_frame": ref.frame,
             "scenes": {str(d): metas[d].granule for d in dates},
             "dates_left_out": {str(d): f"{metas[d].granule}: {why}" for d, why in left_out.items()},
             "sensing_mid_utc": {str(d): metas[d].sensing_mid.isoformat() for d in dates},
             "slc_convention": "flattened: interferogram = slc[ref] * conj(slc[k])",
             "bperp_convention": "+ = secondary above the reference line of sight",
             "phase_convention": "SLC phase exp(-j 4 pi R / lambda); range increase d between ref and k "
                                 "adds +4 pi d / lambda to slc[ref]*conj(slc[k])", "phase_sign": int(phase_sign)}
    st = StackStore.create(out, coords={"date": np.array(dates, dtype="datetime64[D]"), "y": np.arange(r0, r1),
                                        "x": np.arange(c0, c1)}, attrs=attrs, overwrite=overwrite)
    st.allocate("slc", ("date", "y", "x"), np.complex64, chunks={"y": 512, "x": 512})
    st.allocate("kh", ("date", "y", "x"), np.float32, chunks={"y": 512, "x": 512})
    for key, val, unit in (("lat", lat.astype(np.float32), "deg"), ("lon", lon.astype(np.float32), "deg"),
                           ("hgt", h_ell.astype(np.float32), "m"), ("incidence", full(inc), "deg"),
                           ("slant_range", full(r_ref), "m")):
        st.write(f"geometry_{key}", val, ("y", "x"), attrs={"units": unit}, chunks={"y": 512, "x": 512})
    bperp = np.zeros(len(dates), np.float32)
    for di, d in enumerate(dates):
        r, c = offsets[d]
        block = read_window(scenes[d], (r, r + ny, c, c + nx), pol=pol)
        if phase_sign < 0:
            block = np.conj(block)
        if d == reference:
            kh = np.zeros((ny, nx), np.float32)
        else:
            kh = full(common.height_sensitivity(acq[reference], acq[d], geo))
            bp = common.perpendicular_baseline(acq[reference], acq[d], geo)
            bperp[di] = bp[bp.shape[0] // 2, bp.shape[1] // 2]
        st.write_region("slc", block[None], {"date": slice(di, di + 1)})
        st.write_region("kh", kh[None], {"date": slice(di, di + 1)})
        log.info("%s: %s, Bperp %+.0f m, %.0f %% of the window with data", d, metas[d].granule, bperp[di],
                 100 * float((block != 0).mean()))
        event(log, "progress", f"stack date {d} done", stage="build_stack", done=di + 1, total=len(dates))
    st.write("bperp", bperp, ("date",), attrs={"units": "m", "where": "stack centre"})
    if ionosphere == "split_spectrum":
        _split_spectrum(st, scenes, dates, reference, offsets, (ny, nx), xs, ys, ref, pol, ionosphere_model,
                        ionosphere_smooth_m, iono_cell_m, iono_min_cross_coherence)
    elif ionosphere == "gunw":
        _gunw_iono(st, scenes, dates, reference, (ny, nx), xs, ys, ref, lon, lat, pol)
    elif ionosphere != "none":
        raise DataError(f"ionosphere {ionosphere!r}: none | split_spectrum | gunw")
    st.write("coreg_residual", np.zeros((len(dates), 2), np.float32), ("date", "axis"),
             attrs={"units": "pixels", "axis": "lines, samples", "note": "geocoded products: no coregistration"})
    return st
