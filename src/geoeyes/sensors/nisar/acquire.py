"""NISAR GSLC acquisition for a track: the ASF catalogue over the AOI and the AOI subsets in the archive
(``<archive>/nisar/<track_id>/YYYYMMDD/<granule>_aoi.h5``), read remotely (only the chunks of the window)."""
from __future__ import annotations

import json
import logging
from datetime import date
from pathlib import Path

from geoeyes.core.errors import DataError

log = logging.getLogger(__name__)
SUFFIX = "_aoi.h5"
MARKER = "subset.json"
MARGIN_M = 300.0


def scene_file(folder: Path) -> Path:
    hits = sorted(Path(folder).glob(f"NISAR_*GSLC*{SUFFIX}"))
    if not hits:
        raise DataError(f"{folder}: no NISAR GSLC subset (*{SUFFIX})")
    return hits[-1]


def request(ref, bbox, margin_m: float, pols) -> dict:
    return {"granule": ref.granule, "aoi": [round(float(v), 6) for v in bbox], "margin_m": float(margin_m),
            "pols": list(pols)}


def is_current(folder: Path, want: dict) -> bool:
    m = folder / MARKER
    if not m.exists():
        return False
    rec = json.loads(m.read_text(encoding="utf-8"))
    return all(rec.get(k) == v for k, v in want.items()) and (folder / f"{want['granule']}{SUFFIX}").exists()


def fetch(refs, root: Path, bbox, *, margin_m: float = MARGIN_M, pols=("HH",), progress=None) -> list[dict]:
    """Subset every granule of ``refs`` not yet in ``root`` (same granule, AOI, margin and polarizations)."""
    from geoeyes.sensors.nisar.gslc import subset
    from geoeyes.sensors.nisar.remote import session
    sess, out = None, []
    for i, r in enumerate(refs, 1):
        folder = Path(root) / f"{r.date:%Y%m%d}"
        want = request(r, bbox, margin_m, pols)
        if is_current(folder, want):
            out.append({"date": str(r.date), "granule": r.granule, "bytes": 0, "cached": True})
            continue
        sess = sess or session()
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob(f"*{SUFFIX}"):                 # another release / AOI of the same date
            old.unlink()
        res = subset(r.url, folder / f"{r.granule}{SUFFIX}", bbox, margin_m=margin_m, pols=tuple(pols), sess=sess)
        (folder / MARKER).write_text(json.dumps({**want, "window": list(res["window"])}, indent=1), encoding="utf-8")
        log.info("NISAR %s: %s, window %s, %.0f MB", r.date, r.granule, res["window"], res["bytes"] / 1e6)
        out.append({"date": str(r.date), "granule": r.granule, "bytes": res["bytes"], "cached": False})
        if progress:
            progress(i, len(refs), r.granule)
    return out


def missing(refs, root: Path, bbox, *, margin_m: float = MARGIN_M, pols=("HH",)) -> list[date]:
    return [r.date for r in refs if not is_current(Path(root) / f"{r.date:%Y%m%d}", request(r, bbox, margin_m, pols))]
