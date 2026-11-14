"""Google GEM-15 as a [stack] dem source (geometry.dem.load_gem15): cell lookup, the box copy on the 0.5" grid, the
voids (water) filled from GLO-30. Offline: the bucket reads are stubbed."""
import numpy as np
import rasterio

from geoeyes.geometry import dem as dm


def test_group_catalog_of_a_cell():
    assert dm._gem15_group(21, 105) == "p20_p100"          # w105s21: lon 105..106 E, lat 21..22 N
    assert dm._gem15_group(20, 105) == "p20_p100"
    assert dm._gem15_group(-5, -70) == "m10_m100"
    assert dm._gem15_group(37, -122) == "p30_m200"


def test_box_copy_and_voids_filled_from_glo30(tmp_path, monkeypatch):
    items = [{"id": "gem-15_w105s21", "bbox": [105.0, 21.0, 106.0, 22.0], "dsm": "https://x/dsm.tif",
              "dtm": "https://x/dtm.tif"}]
    monkeypatch.setattr(dm, "_gem15_items", lambda group, cache: items)

    def window(url, s, n, w, e):
        H, W = int(round((n - s) / dm.GEM15_STEP)), int(round((e - w) / dm.GEM15_STEP))
        lat = n - (np.arange(H) + 0.5) * dm.GEM15_STEP
        h = np.repeat((100 + 10 * (lat - 21.05) / 0.01)[:, None], W, axis=1).astype(np.float32)   # a slope in lat
        h[:, : W // 3] = np.nan                                                       # a lake on the west third
        return h

    monkeypatch.setattr(dm, "_gem15_window", window)
    base = dm.Dem(np.full((40, 40), 7.0, np.float32), 21.10, 105.80, 0.0025, 0.0025, "EGM2008", "GLO-30 stub")
    monkeypatch.setattr(dm, "load_copernicus30", lambda s, n, w, e, cache: base)
    d = dm.load_gem15(21.04, 21.09, 105.80, 105.86, tmp_path, "dsm", focus=(21.05, 21.07, 105.82, 105.85))
    assert isinstance(d, dm.CompositeDem) and d.datum == "EGM96" and "GEM-15 DSM" in d.source
    tif = next((tmp_path / "gem-15").glob("gem15_dsm_*.tif"))
    with rasterio.open(tif) as ds:
        assert ds.crs.to_epsg() == 4326 and abs(ds.transform.a - dm.GEM15_STEP) < 1e-12
        assert ds.width == round((105.85 - 105.82 + 2 * dm.GEM15_PAD) / dm.GEM15_STEP)
    # inside the focus, on land: the GEM-15 slope; on the lake: GLO-30; outside the focus + margin: GLO-30
    assert abs(float(d.orthometric(21.06, 105.845)) - 110.0) < 0.3
    assert float(d.orthometric(21.06, 105.805)) == 7.0
    assert float(d.orthometric(21.085, 105.84)) != 7.0           # still inside the 0.02 deg margin: GEM-15
    assert float(d.orthometric(21.095, 105.84)) == 7.0           # beyond it: GLO-30


def test_load_dem_dispatches_gem15(monkeypatch, tmp_path):
    called = {}
    monkeypatch.setattr(dm, "load_gem15", lambda s, n, w, e, cache, layer, focus=None, fill="copernicus-30":
                        called.update(layer=layer, focus=focus, fill=fill))
    dm.load_dem("gem-15-dtm", 20.6, 20.8, 105.0, 105.2, cache=tmp_path, focus=(20.64, 20.74, 105.0, 105.16))
    assert called == {"layer": "dtm", "focus": (20.64, 20.74, 105.0, 105.16), "fill": "copernicus-30"}
    dm.load_dem("gem-15-dsm", 20.6, 20.8, 105.0, 105.2, cache=tmp_path, fill="srtm-1")
    assert called["fill"] == "srtm-1"


def test_voids_filled_from_srtm(tmp_path, monkeypatch):
    items = [{"id": "gem-15_w105s21", "bbox": [105.0, 21.0, 106.0, 22.0], "dsm": "https://x/dsm.tif",
              "dtm": "https://x/dtm.tif"}]
    monkeypatch.setattr(dm, "_gem15_items", lambda group, cache: items)
    monkeypatch.setattr(dm, "_gem15_window", lambda url, s, n, w, e: np.full(
        (int(round((n - s) / dm.GEM15_STEP)), int(round((e - w) / dm.GEM15_STEP))), np.nan, np.float32))
    srtm = dm.Dem(np.full((40, 40), 11.0, np.float32), 21.10, 105.80, 0.0025, 0.0025, "EGM96", "SRTM 1\" (stub)")
    monkeypatch.setattr(dm, "load_srtm1", lambda s, n, w, e: srtm)
    monkeypatch.setattr(dm, "load_copernicus30", lambda *a, **k: (_ for _ in ()).throw(AssertionError("GLO-30")))
    d = dm.load_gem15(21.04, 21.09, 105.80, 105.86, tmp_path, "dsm", fill="srtm-1")
    assert float(d.orthometric(21.06, 105.83)) == 11.0 and "inside SRTM 1\"" in d.source


def test_csk_preset_defaults_to_gem15_s1_keeps_srtm():
    from geoeyes.config.loader import load_dict
    base = {"schema": "geoeyes.project/1", "project": {"name": "x", "method": "psi"},
            "aoi": {"bbox": [105.8, 21.0, 105.9, 21.1]}}
    csk = load_dict({**base, "tracks": [{"sensor": "cosmo_skymed", "direction": "ascending"}]})
    s1 = load_dict({**base, "tracks": [{"sensor": "sentinel1", "direction": "ascending", "relative_orbit": 18}]})
    assert (csk.stack.dem, csk.stack.dem_fill) == ("gem-15-dsm", "copernicus-30")
    assert s1.stack.dem == "srtm-1"
    assert dict(s1.ps).get("subtr_tropo") == "auto" and dict(csk.ps).get("subtr_tropo", "y") == "y"   # A4
