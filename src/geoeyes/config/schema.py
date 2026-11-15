"""``project.toml`` schema (ARCHITECTURE §14.1). The validated ``ProjectConfig`` is immutable and is
the only configuration object passed down the pipeline; no module reads config files itself.

Engine parameter tables (``[ps]`` = StaMPS engine, ``[ps_lite]`` = Capella workflow) keep the
parameter names of the algorithms they come from, so results stay traceable to the literature and
to the legacy code. ``[legacy.*]`` holds keys of the old in.json/control.json that have no home in
the new schema yet; it is carried along unchanged and shrinks as phases are ported.
"""
from __future__ import annotations

import re
from datetime import date
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from geoeyes.core.types import OrbitDirection

SCHEMA_ID = "geoeyes.project/1"
PROJECT_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
SUBSWATH_RE = re.compile(r"^(IW[1-3]|EW[1-5])$")


class Sensor(StrEnum):
    SENTINEL1 = "sentinel1"
    COSMO_SKYMED = "cosmo_skymed"
    TERRASAR_X = "terrasar_x"
    CAPELLA = "capella"
    ICEYE = "iceye"
    UMBRA = "umbra"
    ALOS = "alos"
    NISAR = "nisar"                 # L band, GSLC (geocoded SLC) from ASF; track = NISAR track number


class Method(StrEnum):
    PSI = "psi"
    SBAS = "sbas"
    PSDS = "psds"
    COMSAR = "comsar"
    PS_LITE = "ps_lite"


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Organization(_Section):
    name: str = ""
    email: str = ""


class ProjectSection(_Section):
    name: str
    method: Method
    description: str = ""
    organization: Organization | None = None   # optional (ADR-016)

    @field_validator("name")
    @classmethod
    def _slug(cls, v: str) -> str:
        if not PROJECT_NAME_RE.match(v):
            raise ValueError("project name must be 1-64 chars of a-z, 0-9, '_' or '-', starting alphanumeric")
        return v


class AoiSection(_Section):
    bbox: tuple[float, float, float, float] | None = None   # west, south, east, north (EPSG:4326)
    file: str = ""                                          # GeoJSON/GPKG polygon, relative to project dir
    # processing corridor (geometry.corridor): GeoJSON polygon relative to the project dir, written by
    # ``geoeyes corridor`` or the map brush; bursts are kept where they touch it (the bbox stays the crop until K3)
    corridor: str = ""

    @field_validator("bbox")
    @classmethod
    def _bbox(cls, v):
        if v is not None:
            w, s, e, n = v
            if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
                raise ValueError(f"invalid bbox {v}")
        return v


class TrackConfig(_Section):
    sensor: Sensor
    direction: OrbitDirection
    relative_orbit: int | None = None
    frame: int | None = None
    subswaths: tuple[str, ...] = ()

    @field_validator("direction", mode="before")
    @classmethod
    def _direction(cls, v):
        return OrbitDirection.parse(v) if isinstance(v, str) else v

    @field_validator("subswaths")
    @classmethod
    def _subswaths(cls, v):
        for s in v:
            if not SUBSWATH_RE.match(s):
                raise ValueError(f"invalid subswath {s!r}")
        return v

    @property
    def track_id(self) -> str:
        parts = [self.sensor.value, self.direction.short]
        if self.relative_orbit is not None:
            parts.append(f"{self.relative_orbit:03d}")
        elif self.frame is not None:
            parts.append(f"f{self.frame}")
        return "-".join(parts)


class AcquireSection(_Section):
    date_range: tuple[date, date] | None = None
    max_per_month: int = Field(0, ge=0)        # 0 = no limit
    archive: str = ""                          # shared raw-imagery root ("" = workspace archive)
    opendata: str = ""                         # open-data stack id (`geoeyes opendata stacks`), e.g. "iceye:x53-..."
    opendata_margin_m: float | None = Field(None, ge=0)   # around the AOI when the product is cut; None: per source
                                                          # (ICEYE 500 m, Umbra 50 m: opendata.fetch.MARGIN_M)

    @model_validator(mode="after")
    def _order(self):
        if self.date_range and self.date_range[0] > self.date_range[1]:
            raise ValueError("acquire.date_range: start after end")
        if self.opendata and ":" not in self.opendata:
            raise ValueError("acquire.opendata: a stack id '<source>:<name>' (see `geoeyes opendata stacks`)")
        return self


class SbasNetwork(_Section):
    redundant_pairs: bool = True
    redundant_max_days: int = Field(24, ge=0)
    max_temporal_days: int = Field(0, ge=0)
    # pairs shorter than this are not used: over crops the shortest pairs carry a phase bias that does not close
    # (fading signal) and a chain of them flattens a subsidence rate (0 = keep all)
    min_temporal_days: int = Field(0, ge=0)


class NetworkSection(_Section):
    reference: date | Literal["auto"] = "auto"
    max_perp_m: float = Field(150.0, gt=0)
    max_temporal_days: int = Field(0, ge=0)
    extent_min_ratio: float = Field(0.95, ge=0, le=1)
    sbas: SbasNetwork = SbasNetwork()


class StackSection(_Section):
    engine: Literal["snap", "native"] = "native"          # snap: legacy configs only, not available (blocked)
    geometry: Literal["radar", "map"] | None = None       # None = sensor default (TSX: map; ADR-005)
    dem: str = "srtm-1"         # srtm-1 | copernicus-30 (both downloaded when missing) | lidar-3dep (USGS lidar DSM
                                # over the AOI, US only) | gem-15-dsm / gem-15-dtm (Google 15 m over the AOI, inside
                                # GLO-30) | folder of .hgt | GeoTIFF
    # the DEM around gem-15-* / lidar-3dep and in their voids (water, low texture; GEM-15 also outside its coverage)
    dem_fill: Literal["copernicus-30", "srtm-1"] = "copernicus-30"
    esd: bool = True
    multilook: tuple[int, int] = (1, 1)
    merge_subswaths: bool = False
    merge_subswaths_max_match_dist_deg: float = 3e-4
    process_range: tuple[str, ...] = ()
    reestimate: bool = True
    renew: bool = True
    # native: new scenes are coregistered and appended, the unchanged dates copied from the previous build;
    # a new reference (master), AOI, DEM or subswath set always coregisters every date again
    incremental: bool = True
    # Sentinel-1 native: "split_spectrum" estimates the ionospheric phase of every secondary by range
    # split-spectrum and removes it (geoeyes.processing.stack.native.iono; dusk passes near the equatorial anomaly)
    # "gunw": NISAR only, the ionospherePhaseScreen of NISAR's GUNW pairs (sensors.nisar.gunw)
    ionosphere: Literal["none", "split_spectrum", "gunw"] = "none"
    # the ionosphere is estimated over the whole bursts: a plane around the AOI with Gaussian weights of
    # ionosphere_smooth_m (default), a quadratic surface or a plane over the bursts, or a Gaussian surface
    ionosphere_model: Literal["local", "quadratic", "plane", "smooth"] = "local"
    ionosphere_smooth_m: float = Field(10000.0, gt=0)
    # stripmap / spotlight (COSMO-SkyMed, Capella, ICEYE): residual offset left by the orbits after the geometric
    # coregistration, one constant per secondary or "terrain" (a plane in height, line and sample; mountains).
    # Tenerife ICEYE (1.7 km relief, up to 0.47 lines/km): mean coherence +0.002 only, lower slopes -0.008, so off
    # by default; the azimuth misregistration of a few tenths of a pixel costs little coherence at ICEYE resolution
    coreg_model: Literal["constant", "terrain"] = "constant"
    # complex oversampling of the correlation tiles before amplitude detection (stripmap residual offset). 1 = amplitude
    # as sampled; 2 removes a whole-pixel bias seen on synthetic speckle sampled at 1.25x (up to 0.15 px). Hanoi CSK
    # (2026-11-14): <= 0.025 px left on every date with 1 after two passes, no coherence change, so 1 by default
    coreg_oversample: int = Field(1, ge=1, le=4)
    # interpolation of the secondaries after the carrier is removed (stripmap builder: CSK, Capella, ICEYE; TOPS
    # still the spline): cubic B-spline or Lanczos (windowed sinc, 2 x radius taps per axis). Simulated on CSK
    # (docs/en/research/resampling-kernel.md): coherence loss 2e-3 (spline), 7e-4 (Lanczos 4), 6e-6 (Lanczos 8)
    resample_kernel: Literal["spline", "lanczos"] = "spline"
    resample_radius: int = Field(8, ge=2, le=32)
    byteswap: int = 1
    options: dict[str, Any] = {}                          # engine/sensor-specific extras


class PhaseLinkingSection(_Section):
    enabled: bool = False
    estimator: Literal["evd", "emi", "mle", "pta", "adaptive", "psds", "comsar"] = "adaptive"
    half_window: tuple[int, int] = (7, 7)
    shp_test: Literal["ad", "ks", "bws"] = "ad"           # Anderson-Darling | Kolmogorov-Smirnov | (bws not ported)
    shp_alpha: float = Field(0.05, gt=0, lt=1)
    min_shp: int = Field(25, ge=1)
    ps_da_max: float = Field(0.25, ge=0)                  # PS (amplitude dispersion) keep their SLC; 0 = link all
    adaptive_coherence_threshold: float = Field(0.6, ge=0, le=1)
    tile_size: int = Field(512, ge=16)
    ministack_size: int = Field(5, ge=2)
    gaussian_sigma: float = Field(0.0, ge=0)              # post-filter; 0 = off
    gaussian_scope: Literal["linked", "all"] = "linked"   # linked pixels only (PS untouched) | all (legacy)
    nlinsar: dict[str, Any] | None = None                 # None = off
    # date pairs ["YYYY-MM-DD", "YYYY-MM-DD"] whose coherence over the SHP family, |C_ij|, is kept as
    # pl_pair_coherence (change detection over distributed scatterers); a few pairs: each is one float per pixel
    store_pairs: tuple[tuple[str, str], ...] = ()
    options: dict[str, Any] = {}


class SelectionSection(_Section):
    da_threshold: float = Field(0.42, gt=0)        # 0.42: as the HCMC Sentinel-1 product (2026-10-30)
    robust_da: bool = True
    # distributed scatterers from phase linking: per ds_cell x ds_cell block the pixel of highest linking
    # temporal coherence, if >= ds_coherence_min; None = PS only. Ignored when phase linking is off
    ds_coherence_min: float | None = Field(None, gt=0, le=1)
    ds_cell: int = Field(3, ge=1)
    forced_points: str = ""
    mask: str = ""
    water_mask: Literal["none", "model", "static"] = "none"
    water_model: dict[str, Any] = {}


class SbasSection(_Section):
    """``[sbas]``: small-baseline time series on a multilooked grid (``processing.sbas``; used when
    ``[project] method = "sbas"``). The pair network comes from ``[network]`` (``max_perp_m``, ``max_temporal_days``)
    and ``[network.sbas]`` (redundant short pairs)."""

    looks_az: int = Field(2, ge=1)                  # Sentinel-1: 2 × 8 looks ≈ 28 × 30 m
    looks_rg: int = Field(8, ge=1)
    n_nearest: int = Field(3, ge=1)                 # with max_temporal_days = 0: the next n dates of each date
    source: Literal["auto", "slc", "linked"] = "auto"   # auto: the phase-linked SLC when phase linking is enabled
    coherence_window: int = Field(5, ge=1)
    min_pair_coherence: float = Field(0.2, ge=0, le=1)      # a pixel of a pair below it: no value in that pair
    goldstein_alpha: float = Field(0.5, ge=0, le=1)
    goldstein_fft: int = Field(32, ge=8)
    irls_iter: int = Field(50, ge=1)
    closure_max_share: float = Field(0.3, ge=0, le=1)       # pairs with more bad-closure pixels are dropped
    closure_pixel_mask: bool = True                         # mask a pair's value where it closes badly locally
    # per pair, the phase linear in height (stratified troposphere). "auto": off where the terrain is flat (relief
    # p5-p95 < troposphere_min_relief_m: nothing to measure, and the fit takes height-correlated subsidence, HCMC);
    # elsewhere removed without its steady trend over the dates (a real troposphere has none, so it cannot change
    # the velocities). true: removed as fitted (legacy); false: off
    troposphere: bool | Literal["auto"] = "auto"
    troposphere_min_relief_m: float = Field(100.0, ge=0)
    # per pixel, the DEM error estimated from the series (c + v·t + K·B⊥, Fattahi & Amelung 2013) and its term
    # K·B⊥ removed: with B⊥ up to max_perp_m and DEM errors of tens of metres (buildings) it otherwise stays in
    # the series and, where B⊥ drifts with time, in the velocity
    dem_error: bool = True
    link_islands: bool = True                               # tie disconnected islands by integer cycles
    min_pair_fraction: float = Field(0.7, gt=0, le=1)       # a pixel needs this share of the pairs
    min_mean_coherence: float = Field(0.3, ge=0, le=1)      # output mask: mean pair coherence
    min_temporal_coherence: float = Field(0.7, ge=0, le=1)  # output mask: Pepe & Lanari temporal coherence
    # lon, lat of a stable reference (3 × 3 pixels); None: the median of the most coherent 10 % of pixels, a scene
    # reference that is biased when the deforming area covers much of the scene: set it for real work
    reference: tuple[float, float] | None = None
    # places that must have a series whatever the masks (surveyed landslides, structures): a GeoJSON file of points
    # (polygons: their centroid) or [[lon, lat], ...]. The multilooked pixels within force_radius_m of each place
    # (at least the nearest one, if within 3 × the radius) are inverted and written even when they fail
    # min_pair_fraction / min_mean_coherence / min_temporal_coherence: type "FORCED", extra_forced = 1, with their
    # temporal and mean coherence so that the reader can judge them; pixels that pass keep type "SBAS"
    force_points: str | list[tuple[float, float]] | None = None
    force_radius_m: float = Field(30.0, ge=0)


class ArcnetSection(_Section):
    """``[arcnet]``: the arc network solution (``processing.arcnet``) in place of the ps engine when ``enabled``
    (methods psds / psi): Delaunay edges between the points (PS by ``[selection] da_threshold``, DS by
    ``ds_coherence_min`` on the phase-linked SLC), the velocity difference of every edge from its wrapped phase by a
    periodogram, integrated over the network. No date is unwrapped in space. Default for NISAR (preset): on 7-10
    date stacks it removed the cycle errors of the spatial unwrapping (docs/en/research/nisar-ql6.md N3)."""

    enabled: bool = False
    cell_m: float = Field(20.0, gt=0)                  # one point (the best) per cell
    edge_max_m: float = Field(150.0, gt=0)             # Delaunay edges up to this length: short arcs
    bridge_max_m: float = Field(1000.0, ge=0)          # parts cut off by gaps tied by arcs up to this (0: off)
    bridge_links: int = Field(6, ge=2)                 # candidate bridge arcs per part (2 must pass)
    bridge_min_points: int = Field(50, ge=1)           # smaller parts are not bridged
    v_max_mm_yr: float = Field(600.0, gt=0)            # periodogram range of the edge velocity difference
    v_step_mm_yr: float = Field(1.0, gt=0)
    # height term of the edges: "auto" = ±60 m when 30 m of height is worth more than 0.5 rad on some date
    # (C band); off at L band (NISAR: kh ~0.003 rad/m)
    dh_max_m: float | Literal["auto"] = "auto"
    dh_step_m: float = Field(2.0, gt=0)
    false_alarm: float = Field(0.01, gt=0, lt=0.5)     # share of random arcs above the γ threshold
    outlier_sigma: float = Field(3.0, gt=0)            # edges with larger residuals dropped, solve repeated
    # temporal coherence of a point's series against its line; "auto": the γ random phases reach on these dates
    # (the edge threshold). Below it the phase noise of some date reached ±π and wrapped: a one-date step of ~0.9
    # cycle (hundreds of mm/yr over a short series). A real one-date event (a slide) is left out as well
    min_point_coherence: float | Literal["auto"] = "auto"
    # lon, lat of a stable area (radius ref_radius_m); None: [ps] ref_centre_lonlat / ref_radius when set, else
    # the mean of the network
    reference: tuple[float, float] | None = None
    ref_radius_m: float = Field(300.0, gt=0)
    # "auto": the ramp selection of the ps engine on the series; "plane": as auto, and the velocity plane always
    # removed (small frames with local deformation, where the frame test cannot call a ramp planar)
    deramp: Literal["none", "auto", "plane"] = "none"
    deramp_allow_planar: bool = False


class PsLiteSection(_Section):
    """Capella workflow (ADR-020); names and defaults of ``modules.ps_stack.run_stack``."""

    window: tuple[int, int, int, int] | None = None
    ref_date: str = "auto"
    dem: str | None = None
    dem_datum: str = "EGM96"
    sign: str = "auto"
    da_max: float = 0.4
    sd_max: float | None = 0.45
    ps_cell: tuple[int, int] = (4, 6)
    uw_cell: tuple[int, int] = (16, 24)
    amp_floor_pct: float = 10.0
    phase_std_max: float = 0.8
    ifg_std_max: float = 1.5
    tropo: bool = False
    remove_plane: bool = False
    gs_alpha: float = 0.8
    gs_win: int = 32
    gs_passes: int = 1
    irls_iter: int = 50
    unwrap_method: Literal["s1", "capella"] = "s1"
    tcoh_min: float = 0.7
    ref_latlon: tuple[float, float] | None = None
    ref_radius_m: float = 200.0
    aps_sigma_m: float = 1000.0
    geo_step: tuple[int, int] = (8, 12)
    block_lines: int = 256
    exclude_dates: tuple[str, ...] = ()
    # EXPERIMENTAL: height error from the wrapped phase *before* spatial unwrapping (StaMPS-style),
    # for small height ambiguities. Did not rescue a 3.5-year CSK series (2026-10-22); off = original method.
    topo_first: bool = False
    topo_first_dh_max: float = 100.0
    topo_first_smooth_cells: int = 3
    # "box": neighbour mean on the unwrapping grid + periodogram (original); "gamma": the StaMPS step-2
    # estimator (CLAP-filtered patch phase, iterated topofit with ambiguity score, spatial K regularisation)
    topo_first_method: Literal["box", "gamma"] = "box"
    topo_first_grid_m: float = 50.0
    # "ps": unwrap the (cell-averaged) PS phase; "patch": unwrap the CLAP-filtered patch phase of the
    # topo-first "gamma" estimator and add each PS's wrapped residual back (StaMPS unwrap_patch_phase)
    unwrap_input: Literal["ps", "patch"] = "ps"
    # height error used to geolocate the PS: "local" (its plane over the scene removed), "full", "off"
    geolocate_dem_error: Literal["local", "full", "off"] = "local"


class PsUpdateSection(_Section):
    """Incremental ``ps`` (docs/en/guide/incremental.md): acquisitions appended after the last date of the previous
    run are added to its points instead of running the engine on the whole stack again."""

    enabled: bool = True
    # a full engine run after this many dates added by updates (the selection, the DEM errors and the APS of the
    # earlier dates are not re-estimated by an update)
    full_every: int = Field(4, ge=1)


class AtmosphereSection(_Section):
    # APS removed in the second unwrapping pass: none/linear = the engine's linear (topography-correlated)
    # APS; era5 | cerra | gacos = weather model, the linear APS where it has no data (cerra: Europe only)
    method: str = "none"
    # era5/gacos per interferogram: "auto" = only where it explains the pass-1 residual phase better than the
    # linear APS (linear elsewhere); "all" = every interferogram
    select: Literal["auto", "all"] = "auto"
    # cache (default <workspace>/cache/era5), auto_download (true), buffer_deg (2.0), component
    # (total | hydro | wet), pressure_levels, workers (4), fallback_utc ("HH:MM:SS" for stacks without times)
    era5: dict[str, Any] = {}
    gacos: dict[str, Any] = {}            # dir: folder of <YYYYMMDD>.ztd(.rsc|.tif) products
    cerra: dict[str, Any] = {}            # cache (default <workspace>/cache/cerra); max_wait_min (20) in the CDS queue


class PostprocessSection(_Section):
    decompose_3d: Literal["auto", "off"] = "auto"
    alerts: dict[str, Any] = {}
    # hazard zoning with rainfall (geoeyes hazard): see geoeyes.hazard.HazardParams and
    # docs/en/research/rainfall-insar-hazard.md
    hazard: dict[str, Any] = {}
    # AI (geoeyes susceptibility / geoeyes forecast): see geoeyes.ml and docs/en/research/ai-*.md
    susceptibility: dict[str, Any] = {}
    forecast: dict[str, Any] = {}
    # kinds of motion of the hazard cells, risk to buildings: geoeyes.ml.behaviour / geoeyes.ml.risk and
    # docs/en/research/behaviour-and-risk.md
    behaviour: dict[str, Any] = {}
    risk: dict[str, Any] = {}
    # people and buildings on sinking ground / in an event's flood (Source Cooperative layers): geoeyes.hazard.exposure
    exposure: dict[str, Any] = {}
    # linear infrastructure and consolidation: geoeyes.ml.lines / geoeyes.ml.consolidation and
    # docs/en/research/lines-and-consolidation.md
    lines: dict[str, Any] = {}
    consolidation: dict[str, Any] = {}
    # vertical and east-west motion from two geometries, soft-soil thickness: geoeyes.ml.decompose /
    # geoeyes.ml.geology and docs/en/research/two-geometries-and-soft-soil.md
    decompose: dict[str, Any] = {}
    geology: dict[str, Any] = {}


class ValidationSection(_Section):
    gnss: dict[str, Any] = {}
    # points, setup (CSV paths relative to the project), timezone, edge_m, start, end:
    # see geoeyes.validation.corner_reflector
    corner_reflector: dict[str, Any] = {}


class ReportSection(_Section):
    copy_to: str = ""


class ExportSection(_Section):
    # pmtiles: vector tiles (QGIS 3.32+, the web app's tiled mode for large products); kmz: Google Earth;
    # 3dtiles: 3D Tiles point cloud with a Cesium viewer page
    formats: tuple[Literal["gpkg", "shp", "csv", "las", "qml", "pmtiles", "kmz", "3dtiles"], ...] = ("gpkg", "pmtiles")


class ProductSection(_Section):
    # spatial outliers left out of the product: |v - median of the neighbours| > max(dv_min, z x MAD), the
    # neighbours being the k nearest points within radius_m (geoeyes.products.spatial_filter)
    spatial_filter: bool = True
    spatial_filter_radius_m: float = Field(200.0, gt=0)
    spatial_filter_k: int = Field(30, ge=3)
    spatial_filter_min_neighbours: int = Field(8, ge=3)
    spatial_filter_dv_min: float = Field(10.0, ge=0)        # mm/yr
    spatial_filter_z: float = Field(4.0, gt=0)


class ComputeSection(_Section):
    backend: Literal["auto", "numpy", "cupy"] = "auto"
    workers: int = Field(0, ge=0)          # 0 = auto
    memory_gb: float = Field(0, ge=0)      # 0 = auto


class PipelineSection(_Section):
    disabled: tuple[str, ...] = ()         # optional phases switched off (water_mask, validate, ...)


class ProjectConfig(_Section):
    schema_: str = Field(SCHEMA_ID, alias="schema")
    project: ProjectSection
    aoi: AoiSection = AoiSection()
    tracks: tuple[TrackConfig, ...]
    acquire: AcquireSection = AcquireSection()
    network: NetworkSection = NetworkSection()
    stack: StackSection = StackSection()
    phase_linking: PhaseLinkingSection = PhaseLinkingSection()
    selection: SelectionSection = SelectionSection()
    ps: dict[str, Any] = {}
    ps_lite: PsLiteSection = PsLiteSection()
    sbas: SbasSection = SbasSection()
    arcnet: ArcnetSection = ArcnetSection()
    ps_update: PsUpdateSection = PsUpdateSection()
    atmosphere: AtmosphereSection = AtmosphereSection()
    postprocess: PostprocessSection = PostprocessSection()
    validation: ValidationSection = ValidationSection()
    report: ReportSection = ReportSection()
    export: ExportSection = ExportSection()
    product: ProductSection = ProductSection()
    compute: ComputeSection = ComputeSection()
    pipeline: PipelineSection = PipelineSection()
    overrides: dict[str, dict[str, Any]] = {}     # per subswath, deep-merged (resolve_subswath)
    legacy: dict[str, Any] = {}

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    @field_validator("schema_")
    @classmethod
    def _schema(cls, v: str) -> str:
        if v != SCHEMA_ID:
            raise ValueError(f"unsupported schema {v!r} (expected {SCHEMA_ID!r})")
        return v

    @model_validator(mode="after")
    def _consistency(self):
        if not self.tracks:
            raise ValueError("at least one [[tracks]] entry is required")
        sensors = {t.sensor for t in self.tracks}
        if self.project.method is Method.PS_LITE and not sensors <= {Sensor.CAPELLA, Sensor.UMBRA}:
            raise ValueError("method 'ps_lite' is the short-stack workflow of Capella and Umbra (ADR-020, ADR-029)")
        if Sensor.CAPELLA in sensors and self.project.method is not Method.PS_LITE:
            raise ValueError("Capella projects use method 'ps_lite' (ADR-020)")
        for key in self.overrides:
            if not SUBSWATH_RE.match(key):
                raise ValueError(f"overrides.{key}: keys must be subswaths (IW1..IW3)")
        return self

    @property
    def sensors(self) -> frozenset[Sensor]:
        return frozenset(t.sensor for t in self.tracks)
