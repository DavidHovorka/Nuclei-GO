"""Loading and validation of the analysis configuration file."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pyproj import CRS
from pyproj.exceptions import CRSError

DOSE_SOURCES = ("csv", "geotiff")


class ConfigError(ValueError):
    """Raised when the configuration file is missing values or has invalid ones.

    Messages name the offending key only, never file paths or values, so they are safe to show and log.
    """


@dataclass(frozen=True)
class InputConfig:
    csv: str
    geotiff: str | None
    archive: Path | None
    base_dir: Path
    crs: str

    def resolve(self, name: str) -> Path:
        return self.base_dir / name


@dataclass(frozen=True)
class SpectrumConfig:
    live_time_s: float = 180.0
    channel_width_kev: float = 3.0


@dataclass(frozen=True)
class DoseConfig:
    source: str = "csv"
    smoothing_sigma_m: float = 0.0


@dataclass(frozen=True)
class IsolineConfig:
    levels_usv_h: tuple[float, ...] = (1.0, 10.0, 100.0)


@dataclass(frozen=True)
class Config:
    input: InputConfig
    output_dir: Path
    spectrum: SpectrumConfig
    dose: DoseConfig
    isolines: IsolineConfig


def _section(raw: dict[str, Any], key: str, allowed: set[str], required: bool = False) -> dict[str, Any]:
    value = raw.get(key)
    if value is None:
        if required:
            raise ConfigError(f"missing section '{key}'")
        return {}
    if not isinstance(value, dict):
        raise ConfigError(f"section '{key}' must be a mapping")
    if set(value) - allowed:
        raise ConfigError(f"unknown key in '{key}'; allowed keys: {', '.join(sorted(allowed))}")
    return value


def _positive(section: str, key: str, value: Any, allow_zero: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise ConfigError(f"'{section}.{key}' must be a finite number")
    if value < 0 or (value == 0 and not allow_zero):
        raise ConfigError(f"'{section}.{key}' must be {'non-negative' if allow_zero else 'positive'}")
    return float(value)


def _name(section: str, key: str, value: Any, required: bool) -> str | None:
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"'{section}.{key}' must be a non-empty string")
    return value


def _crs(value: Any) -> str:
    name = _name("input", "crs", value, required=True)
    try:
        crs = CRS.from_user_input(name)
    except CRSError as exc:
        raise ConfigError("'input.crs' is not a valid coordinate reference system") from exc
    if not crs.is_projected:
        raise ConfigError("'input.crs' must be a projected system with coordinates in metres")
    return name


def parse_config(raw: Any, base_dir: Path) -> Config:
    """Validate a parsed YAML document. Relative paths are resolved against ``base_dir``."""
    if not isinstance(raw, dict):
        raise ConfigError("configuration must be a mapping")
    top_level = {"input", "output_dir", "spectrum", "dose", "isolines"}
    if set(raw) - top_level:
        raise ConfigError(f"unknown top-level key; allowed keys: {', '.join(sorted(top_level))}")

    inp = _section(raw, "input", {"archive", "csv", "geotiff", "crs"}, required=True)
    archive = _name("input", "archive", inp.get("archive"), required=False)
    input_cfg = InputConfig(
        csv=_name("input", "csv", inp.get("csv"), required=True),
        geotiff=_name("input", "geotiff", inp.get("geotiff"), required=False),
        archive=base_dir / archive if archive else None,
        base_dir=base_dir,
        crs=_crs(inp.get("crs", "EPSG:3045")),
    )

    output_dir = _name("output_dir", "output_dir", raw.get("output_dir", "results"), required=True)

    spec = _section(raw, "spectrum", {"live_time_s", "channel_width_kev"})
    spectrum = SpectrumConfig(
        live_time_s=_positive("spectrum", "live_time_s", spec.get("live_time_s", 180.0)),
        channel_width_kev=_positive("spectrum", "channel_width_kev", spec.get("channel_width_kev", 3.0)),
    )

    dose_raw = _section(raw, "dose", {"source", "smoothing_sigma_m"})
    source = dose_raw.get("source", "csv")
    if source not in DOSE_SOURCES:
        raise ConfigError(f"'dose.source' must be one of: {', '.join(DOSE_SOURCES)}")
    if source == "geotiff" and input_cfg.geotiff is None:
        raise ConfigError("'dose.source' is geotiff but 'input.geotiff' is not set")
    dose = DoseConfig(
        source=source,
        smoothing_sigma_m=_positive("dose", "smoothing_sigma_m", dose_raw.get("smoothing_sigma_m", 0), True),
    )

    iso = _section(raw, "isolines", {"levels_uSv_h"})
    levels = iso.get("levels_uSv_h", [1, 10, 100])
    if not isinstance(levels, list) or not levels:
        raise ConfigError("'isolines.levels_uSv_h' must be a non-empty list")
    parsed = sorted({_positive("isolines", "levels_uSv_h", v) for v in levels})

    return Config(
        input=input_cfg,
        output_dir=base_dir / output_dir,
        spectrum=spectrum,
        dose=dose,
        isolines=IsolineConfig(levels_usv_h=tuple(parsed)),
    )


def load_config(path: Path) -> Config:
    if not path.is_file():
        raise ConfigError("configuration file not found")
    with path.open(encoding="utf-8") as handle:
        try:
            raw = yaml.safe_load(handle)
        except yaml.YAMLError as exc:
            raise ConfigError("configuration file is not valid YAML") from exc
    return parse_config(raw, path.resolve().parent)
