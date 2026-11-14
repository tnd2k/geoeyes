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


def _write(path, day: date, phase: np.ndarray, up_m: float = 0.0, x_shift: int = 0):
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
