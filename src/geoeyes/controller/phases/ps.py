"""Phase ``ps``: the point engine on a StackStore, ``ps`` (StaMPS-type, ``[ps]`` + ``[selection]``), ``ps_lite``
(``[ps_lite]``), ``sbas`` (``[sbas]`` + ``[network]``, method ``sbas``) or ``arcnet`` (``[arcnet] enabled``, methods
psds / psi: the arc network solution, default for NISAR), on the phase-linked SLC when
``[phase_linking]`` is enabled."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from geoeyes.config.schema import Method
from geoeyes.controller.phases import phase_linking
from geoeyes.core.errors import PhaseError


def engine_of(cfg) -> str:
    if cfg.project.method is Method.PS_LITE:
        return "ps_lite"
    if cfg.project.method is Method.SBAS:
        return "sbas"
    if cfg.arcnet.enabled and cfg.project.method in (Method.PSDS, Method.PSI):
        return "arcnet"
    return "ps"


def arcnet_reference(cfg) -> tuple[tuple[float, float] | None, float]:
    """``[arcnet] reference``, else ``[ps] ref_centre_lonlat`` / ``ref_radius`` (a finite radius), else None."""
    a = cfg.arcnet
    if a.reference is not None:
        return tuple(a.reference), float(a.ref_radius_m)
    ps = dict(cfg.ps)
    c = ps.get("ref_centre_lonlat")
    if c is not None and len(c) == 2:
        try:
            r = float(ps.get("ref_radius", a.ref_radius_m))
        except (TypeError, ValueError):
            r = float(a.ref_radius_m)
        return (float(c[0]), float(c[1])), r if np.isfinite(r) else float(a.ref_radius_m)
    return None, float(a.ref_radius_m)


def run(cfg, store, out_dir: str | Path, *, engine: str | None = None, run_id: str = "", track_id: str = "",
        psrun_id: str = "", cache_root: str | Path | None = None, resume_from: str | Path | None = None,
        from_step: int | None = None, stop_after: int | None = None) -> dict:
    """``engine`` overrides the project method (e.g. ``ps_lite`` on a CSK stack); ``resume_from``: a previous
    ``ps`` run folder whose steps 1-5 are reused (unwrapping and later steps again); ``from_step`` /
    ``stop_after``: the steps of the ``ps`` engine to compute again / to stop after (checkpoints kept)."""
    engine = engine or engine_of(cfg)
    slc_var = "slc"
    if engine == "sbas":
        from geoeyes.processing.sbas.runner import run as sbas_run
        if from_step or stop_after:
            raise PhaseError("ps", "PS steps (from / stop after) are steps of the ps engine, not of sbas")
        src = cfg.sbas.source
        if src == "linked" or (src == "auto" and cfg.phase_linking.enabled):
            if not phase_linking.is_done(cfg, store):
                raise PhaseError("sbas", f"{store.path}: [sbas] uses the phase-linked SLC but phase linking is not "
                                         "done with the current [phase_linking] parameters")
            slc_var = "slc_linked"
        return sbas_run(store, out_dir, cfg.sbas, cfg.network, slc_var=slc_var, run_id=run_id, track_id=track_id,
                        psrun_id=psrun_id)
    if cfg.phase_linking.enabled:
        if not phase_linking.is_done(cfg, store):
            raise PhaseError(engine, f"{store.path}: phase linking enabled but not done with the current "
                                     "[phase_linking] parameters; run phase_linking first")
        slc_var = "slc_linked"
    if engine == "arcnet":
        from geoeyes.processing.arcnet.runner import run as arcnet_run
        if from_step or stop_after:
            raise PhaseError("ps", "PS steps (from / stop after) are steps of the ps engine, not of arcnet")
        ref, radius = arcnet_reference(cfg)
        sel = cfg.selection
        return arcnet_run(store, out_dir, cfg.arcnet, da_max=sel.da_threshold,
                          ds_min=sel.ds_coherence_min if slc_var == "slc_linked" else None, slc_var=slc_var,
                          reference=ref, ref_radius_m=radius, run_id=run_id, track_id=track_id, psrun_id=psrun_id)
    if engine == "ps_lite":
        from geoeyes.processing.ps_lite.runner import run as ps_lite_run
        if from_step or stop_after:
            raise PhaseError("ps", "PS steps (from / stop after) are steps of the ps engine, not of ps_lite")
        return ps_lite_run(store, out_dir, cfg.ps_lite, run_id=run_id, track_id=track_id, psrun_id=psrun_id,
                           slc_var=slc_var, weather=weather_params(cfg, cache_root))
    if engine != "ps":
        raise PhaseError("ps", f"unknown point engine {engine!r} (ps, ps_lite, sbas, arcnet)")
    from geoeyes.processing.ps.runner import run as ps_run
    sel = cfg.selection
    return ps_run(store, out_dir, dict(cfg.ps), da_max=sel.da_threshold, run_id=run_id, track_id=track_id,
                  psrun_id=psrun_id, slc_var=slc_var,
                  ds_tcoh_min=sel.ds_coherence_min if slc_var == "slc_linked" else None, ds_cell=sel.ds_cell,
                  weather=weather_params(cfg, cache_root), resume_from=resume_from, from_step=from_step,
                  stop_after=stop_after)


def weather_params(cfg, cache_root: str | Path | None = None):
    """``[atmosphere] method = "era5" | "cerra" | "gacos"`` -> WeatherParams (None: the linear APS of the engine).
    The caches default to ``<workspace>/cache/era5`` and ``<workspace>/cache/cerra``."""
    import dataclasses

    from geoeyes.processing.atmosphere.weather import WeatherParams
    method = str(cfg.atmosphere.method).strip().lower()
    if method in ("none", "linear", "a_l", "n", ""):
        return None
    if method not in LEGACY_TROPO:
        raise PhaseError("ps", f"[atmosphere] method {cfg.atmosphere.method!r} (none, linear, era5, cerra, gacos)")
    if cache_root is None and not (dict(cfg.atmosphere.era5).get("cache") and dict(cfg.atmosphere.cerra).get("cache")):
        from geoeyes.config.settings import load_settings
        cache_root = load_settings().workspace_layout().cache
    kind, component = LEGACY_TROPO[method]
    p = WeatherParams.from_section(cfg.atmosphere, cache_root)
    return dataclasses.replace(p, method=kind, component=component or p.component)


# [atmosphere] method, including the StaMPS tropo_method codes kept by `geoeyes migrate config`
LEGACY_TROPO = {"era5": ("era5", None), "a_era5": ("era5", "total"), "a_e": ("era5", "total"),
                "a_era5-h": ("era5", "hydro"), "a_eh": ("era5", "hydro"), "a_era5-w": ("era5", "wet"),
                "a_ew": ("era5", "wet"), "cerra": ("cerra", None), "gacos": ("gacos", None), "a_gacos": ("gacos", None)}
