"""Settings for CareRoute.

This is the only module that reads `.env`. It never prints or logs values.
Real environment variables win over `.env`, so tests and run.sh can override.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

_KEYS = (
    "PARAM2_MODE",
    "BHARATGEN_API_KEY",
    "BHARATGEN_API_BASE",
    "PARAM2_MODEL",
    "BHARATGEN_AUTH_HEADER",
    "BHARATGEN_AUTH_PREFIX",
    "HF_TOKEN",
    "PARAM2_LOCAL_PATH",
    "PARAM2_TIMEOUT",
)


def _env_file() -> Path:
    return Path(os.environ.get("CAREROUTE_ENV_FILE", str(ROOT / ".env")))


def _read_env_file() -> dict[str, str]:
    path = _env_file()
    if not path.is_file():
        return {}
    try:
        from dotenv import dotenv_values
    except ImportError:  # pragma: no cover - python-dotenv is in requirements
        return {}
    return {k: v for k, v in dotenv_values(path).items() if v is not None}


@dataclass(frozen=True)
class Settings:
    mode: str
    api_key: str
    api_base: str
    model: str
    auth_header: str
    auth_prefix: str
    hf_token: str
    local_path: str
    timeout: float

    def __repr__(self) -> str:  # never show the key or token
        return f"Settings(mode={self.mode!r}, api_base_set={bool(self.api_base)}, model={self.model!r})"

    __str__ = __repr__


def settings() -> Settings:
    vals = _read_env_file()
    for key in _KEYS:
        if key in os.environ:
            vals[key] = os.environ[key]
    try:
        timeout = float(vals.get("PARAM2_TIMEOUT") or 60)
    except ValueError:
        timeout = 60.0
    prefix = vals.get("BHARATGEN_AUTH_PREFIX")
    return Settings(
        mode=(vals.get("PARAM2_MODE") or "api").strip().lower(),
        api_key=(vals.get("BHARATGEN_API_KEY") or "").strip(),
        api_base=(vals.get("BHARATGEN_API_BASE") or "").strip().rstrip("/"),
        model=(vals.get("PARAM2_MODEL") or "").strip(),
        auth_header=(vals.get("BHARATGEN_AUTH_HEADER") or "Authorization").strip(),
        # dotenv strips the trailing space of "Bearer ", so add it back.
        auth_prefix=("Bearer " if prefix is None else (prefix.strip() + " " if prefix.strip() else "")),
        hf_token=(vals.get("HF_TOKEN") or "").strip(),
        local_path=(vals.get("PARAM2_LOCAL_PATH") or "").strip(),
        timeout=timeout,
    )


def data_dir() -> Path:
    return Path(os.environ.get("CAREROUTE_DATA_DIR", str(ROOT / "data")))


def var_dir() -> Path:
    return Path(os.environ.get("CAREROUTE_VAR_DIR", str(ROOT / "var")))


def frontend_dist() -> Path:
    return Path(os.environ.get("CAREROUTE_FRONTEND_DIST", str(ROOT / "src" / "frontend" / "dist")))


def evaluation_results() -> Path:
    return Path(os.environ.get("CAREROUTE_EVAL_RESULTS", str(ROOT / "evaluation" / "results.json")))
