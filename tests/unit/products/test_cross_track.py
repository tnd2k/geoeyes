"""Cross-track check (products.cross_track, NISAR N4 C1)."""
import numpy as np


def _track(rng, n=6000, slide=0.0, artefact=0.0, extent=2000.0):
    x, y = rng.uniform(0, extent, n), rng.uniform(0, extent, n)
    v = rng.normal(0, 25, n)
    s = np.hypot(x - 500, y - 500) < 60                       # a slide all tracks see (projected differently)
    a = np.hypot(x - 1500, y - 1500) < 40                     # a phase-linking-window artefact
    v[s] += slide
    v[a] += artefact
    lon, lat = 105 + x / 104_000.0, 20 + y / 110_540.0
    return {"lon": lon, "lat": lat, "v": v, "v_std": np.full(n, 20.0)}, s, a


def test_artefact_of_one_track_flagged_slide_confirmed():
    from geoeyes.products.cross_track import flag
    rng = np.random.default_rng(0)
    t1, s1, a1 = _track(rng, slide=-250, artefact=-250)
    t2, s2, _ = _track(rng, slide=-90)                        # the slide projects weakly here, still seen
    t3, s3, _ = _track(rng, slide=+120)                       # opposite sign (east-west motion, other pass)
    res = flag({"t1": t1, "t2": t2, "t3": t3})
    f1 = res["t1"]["flag"]
    assert np.mean(f1[a1] == 1) > 0.8                         # artefact: no other track sees it
    assert np.mean(f1[s1] == 0) > 0.9                         # slide: confirmed
    assert res["t1"]["summary"]["flagged_share"] < 0.02
    assert res["t2"]["summary"]["flagged"] <= 0.005 * len(f1)    # noise alone is hardly a candidate


def test_no_other_track_there_is_nan():
    from geoeyes.products.cross_track import flag
    rng = np.random.default_rng(1)
    t1, _, a1 = _track(rng, artefact=-300)
    t2, _, _ = _track(rng, extent=900)                        # covers only the south-west corner
    res = flag({"t1": t1, "t2": t2})
    assert np.isnan(res["t1"]["flag"][a1]).mean() > 0.8


def test_apply_writes_the_column_and_keeps_the_metadata(tmp_path):
    import geopandas as gpd
    import pyarrow.parquet as pq

    from geoeyes.io.points import read_points, write_points
    from geoeyes.products.cross_track import COLUMN, apply
    rng = np.random.default_rng(2)
    prods = {}
    for k, (tr, _, _) in enumerate([_track(rng, artefact=-300), _track(rng)]):
        d = tmp_path / f"p_track{k}_20260101_20260401_v1"
        d.mkdir()
        g = gpd.GeoDataFrame({"point_uid": np.arange(len(tr["v"])).astype(str), "lon": tr["lon"], "lat": tr["lat"],
                              "vel_los_mm_yr": tr["v"], "vel_std_mm_yr": tr["v_std"]},
                             geometry=gpd.points_from_xy(tr["lon"], tr["lat"]), crs="EPSG:4326")
        write_points(d / "points.parquet", g, metadata={"schema": "test", "product_id": d.name})
        prods[f"track{k}"] = d
    apply(prods)
    g = read_points(prods["track0"] / "points.parquet")
    assert COLUMN in g and (g[COLUMN] == 1).sum() > 0
    assert b"geoeyes" in pq.read_schema(prods["track0"] / "points.parquet").metadata
    assert (prods["track0"] / "cross_track.json").exists()


def test_same_line_of_sight_needs_the_same_sign_and_rate():
    from geoeyes.products.cross_track import flag
    rng = np.random.default_rng(4)
    t1, _, a1 = _track(rng, n=30000, artefact=-250)
    t2, _, a2 = _track(rng, n=30000, artefact=+150)          # opposite sign: no confirmation for an alike track
    t1["los"], t2["los"] = np.array([0.62, 0.14, 0.77]), np.array([0.60, 0.13, 0.79])
    assert np.mean(flag({"t1": t1, "t2": t2})["t1"]["flag"][a1] == 1) > 0.8
    t2["los"] = np.array([-0.62, 0.14, 0.77])                # other pass: any sign confirms
    # (the rim of a 40 m cluster has half of its 50 m neighbourhood outside it: the median there is diluted)
    assert np.mean(flag({"t1": t1, "t2": t2})["t1"]["flag"][a1] == 0) > 0.5


def test_map_layer_hides_unconfirmed_points_by_default(tmp_path):
    import geopandas as gpd

    from geoeyes.api import points
    from geoeyes.io.points import write_points, write_timeseries
    n = 400
    rng = np.random.default_rng(5)
    lon, lat = 105 + rng.uniform(0, 0.01, n), 20 + rng.uniform(0, 0.01, n)
    flag = np.zeros(n, np.float32)
    flag[:30] = 1
    d = tmp_path / "prod"
    d.mkdir()
    uid = np.array([f"p{i}" for i in range(n)])
    cols = {a: np.zeros(n, np.float32) for a in points.ATTRS}
    cols["temporal_coherence"] = np.full(n, 0.9, np.float32)
    g = gpd.GeoDataFrame({"point_uid": uid, "lon": lon, "lat": lat, "vel_los_mm_yr": rng.normal(0, 10, n),
                          **cols, "extra_cross_track": flag},
                         geometry=gpd.points_from_xy(lon, lat), crs="EPSG:4326")
    write_points(d / "points.parquet", g)
    dates = np.array(["2026-06-01", "2026-06-13", "2026-06-25"], "datetime64[D]")
    write_timeseries(d / "timeseries.parquet", uid, dates, rng.normal(0, 1, (n, 3)))
    layer = points.ensure(d, tmp_path / "cache")
    assert points.meta(layer)["cross_track_flagged"] == 30
    hid = np.frombuffer(points.coherence_bin(layer), np.float32)
    shown = np.frombuffer(points.coherence_bin(layer, True), np.float32)
    assert (hid[:30] == points.HIDDEN).all() and (hid[30:] > 0).all() and (shown > 0).all()
    count = lambda b: np.frombuffer(b, np.float32).reshape(-1, 4)[:, 3].sum()   # noqa: E731
    assert count(points.hexbins(layer, 125)) == n - 30 and count(points.hexbins(layer, 125, 0.0, True)) == n
