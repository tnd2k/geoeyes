"""NISAR GSLC: reader, AOI subset, and the geocoded stack builder on synthetic products (a left-looking descending
orbit over 20.7 N 105.1 E, a UTM 48N grid of 10 m x 5 m)."""
from datetime import date, datetime, timedelta

import h5py
import numpy as np
import pytest

from geoeyes.core.geodesy import llh_to_ecef
from geoeyes.core.types import BBox
from geoeyes.geometry.dem import Dem
from geoeyes.sensors.nisar import gslc as G

LAM = 299_792_458.0 / 1.229e9
X0, Y0, NX, NY = 510_000.0, 2_290_000.0, 300, 400          # UTM 48N, 10 m east x 5 m south


def _orbit(t0: datetime, up_m: float = 0.0, east_m: float = 0.0):
    """Descending pass west of the AOI (the AOI on its left): lat decreasing, lon 99.5 E, 747 km."""
    times = [t0 + timedelta(seconds=10.0 * k) for k in range(-6, 7)]
    lat = 20.7 - 0.0625 * np.arange(-6, 7)                  # ~7 km/s on the ground
    pos = llh_to_ecef(lat, np.full(lat.size, 99.5), np.full(lat.size, 747e3))
    if up_m or east_m:
        up = pos / np.linalg.norm(pos, axis=1, keepdims=True)
        east = np.cross([0.0, 0.0, 1.0], up)
        east /= np.linalg.norm(east, axis=1, keepdims=True)
        pos = pos + up_m * up + east_m * east
    vel = np.gradient(pos, 10.0, axis=0)
    secs = np.array([(t - t0.replace(hour=0, minute=0, second=0, microsecond=0)).total_seconds() for t in times])
    return secs, pos, vel


def _write(path, day: date, phase: np.ndarray, up_m: float = 0.0, x_shift: int = 0, phase_b: np.ndarray | None = None):
    t0 = datetime(day.year, day.month, day.day, 11, 37, 30)
    secs, pos, vel = _orbit(t0, up_m)
    with h5py.File(path, "w") as h:
        i = G.IDENT
        for k, v in {"productType": b"GSLC", "granuleId": f"NISAR_L2_PR_GSLC_TEST_{day:%Y%m%d}".encode(),
                     "zeroDopplerStartTime": f"{day}T11:37:14.000000000".encode(),
                     "zeroDopplerEndTime": f"{day}T11:37:47.500000000".encode(), "lookDirection": b"Left",
                     "orbitPassDirection": b"Descending", "trackNumber": np.uint32(76),
                     "frameNumber": np.uint16(78)}.items():
            h[i + k] = v
        h[i + "listOfFrequencies"] = np.array([b"A"])
        h[G.ORBIT + "time"] = secs
        h[G.ORBIT + "time"].attrs["units"] = f"seconds since {day}T00:00:00".encode()
        h[G.ORBIT + "position"], h[G.ORBIT + "velocity"] = pos, vel
        h[G.PARAMS + "topographicFlatteningApplied"] = b"True"
        g = G.grid_path("A")
        h[g + "xCoordinates"] = X0 + 10.0 * (np.arange(NX) + x_shift)
        h[g + "yCoordinates"] = Y0 - 5.0 * np.arange(NY)
        h[g + "centerFrequency"] = 1.229e9
        h[g + "projection"] = np.uint32(32648)
        h[g + "rangeBandwidth"] = 20e6
        h[g + "listOfPolarizations"] = np.array([b"HH"])
        img = np.exp(1j * phase).astype(np.complex64)
        if x_shift:
            img = np.roll(img, -x_shift, axis=1)
        h.create_dataset(g + "HH", data=img, chunks=(64, 64), compression="gzip")
        if phase_b is not None:                         # the 5 MHz side band: 40 m east, same rows
            gb = G.grid_path("B")
            h[gb + "xCoordinates"] = X0 - 15.0 + 40.0 * np.arange(phase_b.shape[1])
            h[gb + "yCoordinates"] = Y0 - 5.0 * np.arange(NY)
            h[gb + "centerFrequency"] = 1.2935e9
            h[gb + "projection"] = np.uint32(32648)
            h[gb + "listOfPolarizations"] = np.array([b"HH"])
            h.create_dataset(gb + "HH", data=np.exp(1j * phase_b).astype(np.complex64), chunks=(64, 16))


def test_split_spectrum_main_and_side_band(tmp_path):
    """A dispersive plane (∝ 1/f) and a non-dispersive bowl (∝ f) in both bands: the stack's ``iono`` is the plane at
    f_A and the corrected interferogram keeps the bowl."""
    from geoeyes.processing.stack.native.gslc_stack import build_gslc_stack
    rng = np.random.default_rng(2)
    fa, fb = 1.229e9, 1.2935e9
    ya, xa = np.mgrid[0:NY, 0:NX] * np.array([5.0, 10.0])[:, None, None]
    nb = NX // 4 + 2
    xb = -15.0 + 40.0 * np.arange(nb)
    yb_, xb_ = np.meshgrid(5.0 * np.arange(NY), xb, indexing="ij")
    s_a, s_b = rng.uniform(-np.pi, np.pi, (NY, NX)), rng.uniform(-np.pi, np.pi, (NY, nb))
    days = [date(2026, 7, 1), date(2026, 7, 13), date(2026, 7, 25)]

    def fields(k, y, x):
        iono = k * (1.5 * x / 3000.0 - 0.8 * y / 2000.0)                  # rad at f_A
        bowl = k * 2.0 * np.exp(-((x - 1500) ** 2 + (y - 1000) ** 2) / (2 * 400.0 ** 2))
        return iono, bowl

    files = {}
    for k, d in enumerate(days):
        ia, nda = fields(k, ya, xa)
        ib, ndb = fields(k, yb_, xb_)
        psi_a = nda + ia
        psi_b = ndb * fb / fa + ib * fa / fb
        noise = lambda s: 0.3 * rng.normal(size=s)                          # noqa: E731
        files[d] = tmp_path / f"{d}.h5"
        _write(files[d], d, s_a - psi_a + noise(s_a.shape), phase_b=s_b - psi_b + noise(s_b.shape))
    dem = Dem(np.full((200, 200), 300.0, np.float32), 20.80, 105.0, 0.002, 0.002, "ellipsoid", "flat 300 m")
    st = build_gslc_stack(files, days[0], dem, tmp_path / "stack.zarr", aoi=_aoi(), ionosphere="split_spectrum",
                          ionosphere_model="plane", iono_cell_m=200.0, drop_corrupt=False)
    ds = st.open()
    r0, c0 = int(ds["y"].values[0]), int(ds["x"].values[0])
    ny, nx = ds["slc"].shape[1:]
    yy, xx = np.mgrid[r0:r0 + ny, c0:c0 + nx] * np.array([5.0, 10.0])[:, None, None]
    io2, bowl2 = fields(2, yy, xx)
    est = ds["iono"][2].values
    assert np.abs((est - est.mean()) - (io2 - io2.mean())).max() < 0.3       # the plane, up to a constant
    ifg = ds["slc"][0].values * np.conj(ds["slc"][2].values)
    res = np.angle(ifg * np.exp(-1j * bowl2))
    assert np.std(np.angle(np.exp(1j * (res - np.angle(np.mean(np.exp(1j * res))))))) < 0.6


def _aoi():
    from pyproj import Transformer
    tr = Transformer.from_crs(32648, 4326, always_xy=True)
    (w, e), (s, n) = tr.transform([X0 + 500, X0 + 2500], [Y0 - 1800, Y0 - 300])
    return BBox(min(w, e), min(s, n), max(w, e), max(s, n))


def test_metadata_window_and_subset(tmp_path):
    _write(tmp_path / "a.h5", date(2026, 7, 1), np.zeros((NY, NX)))
    m = G.read_metadata(tmp_path / "a.h5")
    assert m.look_side == "left" and m.pass_direction == "descending" and m.track == 76 and m.flattened
    assert abs(m.wavelength - LAM) < 1e-9 and m.dx == 10.0 and m.dy == -5.0
    r0, r1, c0, c1 = G.window_of(m, _aoi().as_tuple())
    assert 40 <= c0 <= 51 and 249 <= c1 <= 262 and 50 <= r0 <= 61 and 349 <= r1 <= 362
    res = G.subset(tmp_path / "a.h5", tmp_path / "s.h5", _aoi().as_tuple(), margin_m=100.0, freqs=("A",))
    s = G.read_metadata(tmp_path / "s.h5")
    assert s.granule == m.granule and s.x[0] == m.x[res["window"][2]] and s.y[0] == m.y[res["window"][0]]
    assert G.read_window(tmp_path / "s.h5").shape == (s.y.size, s.x.size)


def test_gslc_stack_geometry_baselines_and_phase(tmp_path):
    from geoeyes.processing.stack.native.gslc_stack import build_gslc_stack
    rng = np.random.default_rng(0)
    ph0 = rng.uniform(-np.pi, np.pi, (NY, NX))
    days = [date(2026, 7, 1), date(2026, 7, 13), date(2026, 7, 25)]
    files = {}
    for k, (d, up) in enumerate(zip(days, (0.0, 200.0, -150.0), strict=True)):
        files[d] = tmp_path / f"{d}.h5"
        _write(files[d], d, ph0 - 0.5 * k, up_m=up, x_shift=3 * k)     # a frame grid offset by whole pixels
    dem = Dem(np.full((200, 200), 300.0, np.float32), 20.80, 105.0, 0.002, 0.002, "ellipsoid", "flat 300 m")
    st = build_gslc_stack(files, days[0], dem, tmp_path / "stack.zarr", aoi=_aoi(), track_id="nisar-desc-076")
    ds = st.open()
    assert ds["slc"].shape[0] == 3 and ds.attrs["look_side"] == "left" and ds.attrs["mode"] == "gslc"
    inc = ds["geometry_incidence"].values
    assert 20 < np.nanmedian(inc) < 60
    assert abs(float(np.nanmedian(ds["geometry_hgt"].values)) - 300.0) < 1e-3
    # the whole-pixel grid offsets are undone: the interferogram is the constant 0.5Â·k
    ifg = ds["slc"][0].values * np.conj(ds["slc"][2].values)
    assert np.allclose(np.angle(ifg), 1.0, atol=1e-5)
    # BâŠ¥: + for the secondary raised above the reference line of sight; kh â‰ˆ Â±4Ï€ BâŠ¥ / (Î» R sin Î¸)
    bp = ds["bperp"].values
    assert bp[0] == 0 and bp[1] > 50 and bp[2] < -40
    R = float(np.nanmedian(ds["geometry_slant_range"].values))
    kh = float(np.nanmedian(ds["kh"][1].values))
    expect = 4 * np.pi * bp[1] / (LAM * R * np.sin(np.radians(np.nanmedian(inc))))
    assert abs(abs(kh) / abs(expect) - 1) < 0.1
    assert np.sign(kh) == np.sign(float(np.nanmedian(ds["kh"][2].values))) * -1


def test_gunw_chain_through_a_left_out_date_and_a_break():
    from geoeyes.sensors.nisar.gunw import GunwRef, chain
    d = [date(2026, 9, 1) + timedelta(days=12 * k) for k in range(6)]
    # pairs d0-d1, d1-d2, d2-d3 (d2 is not in the stack), no pair d3-d4, d4-d5
    pairs = [GunwRef(d[i], d[i + 1], f"g{i}", "") for i in (0, 1, 2, 4)]
    val = {f"g{i}": np.full((2, 2), float(i + 1), np.float32) for i in range(5)}
    stack_dates = [d[0], d[1], d[3], d[4], d[5]]
    out, info = chain(stack_dates, d[1], pairs, lambda g: val[g.granule])
    assert np.allclose(out[d[1]], 0) and np.allclose(out[d[0]], -1.0)      # ifg(ref, d0) = −ifg(d0, ref)
    assert np.allclose(out[d[3]], 2.0 + 3.0)                               # through the left-out d2
    assert out[d[4]] is None and out[d[5]] is None                         # beyond the break
    assert "chain broken" in info[f"{d[3]}/{d[4]}"]
    # with a fallback for the missing pair the chain goes on
    out2, info2 = chain(stack_dates, d[1], pairs, lambda g: val[g.granule],
                        fallback=lambda a, b: np.full((2, 2), 10.0, np.float32))
    assert np.allclose(out2[d[4]], 2.0 + 3.0 + 10.0) and np.allclose(out2[d[5]], 2.0 + 3.0 + 10.0 + 5.0)
    assert "fallback" in info2[f"{d[3]}/{d[4]}"]
    from geoeyes.sensors.nisar.gunw import reachable
    assert reachable(stack_dates, d[1], pairs) == {d[0], d[1], d[3]}


def test_corrupt_date_found_by_the_pair_over_it():
    from geoeyes.processing.stack.native.gslc_stack import corrupt_dates
    rng = np.random.default_rng(1)
    base = rng.normal(size=(120, 80)) + 1j * rng.normal(size=(120, 80))
    days = [date(2026, 9, 1) + timedelta(days=12 * k) for k in range(6)]
    imgs = {d: base + 0.6 * (rng.normal(size=base.shape) + 1j * rng.normal(size=base.shape)) for d in days}
    imgs[days[3]] = rng.normal(size=base.shape) + 1j * rng.normal(size=base.shape)       # RFI-like: unrelated
    bad = corrupt_dates(imgs.__getitem__, days)
    assert list(bad) == [days[3]]


def test_misaligned_grid_is_refused(tmp_path):
    from geoeyes.core.errors import DataError
    from geoeyes.processing.stack.native.gslc_stack import build_gslc_stack
    days = [date(2026, 7, 1), date(2026, 7, 13), date(2026, 7, 25)]
    files = {d: tmp_path / f"{d}.h5" for d in days}
    for d in days:
        _write(files[d], d, np.zeros((NY, NX)))
    with h5py.File(files[days[2]], "r+") as h:                   # half a pixel off
        h[G.grid_path("A") + "xCoordinates"][...] = h[G.grid_path("A") + "xCoordinates"][:] + 5.0
    dem = Dem(np.full((200, 200), 0.0, np.float32), 20.80, 105.0, 0.002, 0.002, "ellipsoid", "flat")
    with pytest.raises(DataError, match="fraction of a pixel"):
        build_gslc_stack(files, days[0], dem, tmp_path / "s.zarr", aoi=_aoi())
