"""Configuration loading with safe built-in defaults, plus logging setup."""
from __future__ import annotations

import copy
import json
import logging
import os
from datetime import timedelta, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
DEFAULT_DB_PATH = ROOT / "data" / "tickets.db"
LOG_DIR = ROOT / "logs"

DEFAULT_SLA: dict[str, Any] = {
    "priorities": {
        "P1": {"label": "Critical", "first_response_minutes": 15},
        "P2": {"label": "High", "first_response_minutes": 60},
        "P3": {"label": "Medium", "first_response_minutes": 240},
        "P4": {"label": "Low", "first_response_minutes": 1440},
    },
    "vip_tiers": ["Enterprise", "VIP"],
}

DEFAULT_AGENT: dict[str, Any] = {
    "display_utc_offset_minutes": 330,
    "sentiment": {
        "positive_threshold": 0.05,
        "negative_threshold": -0.05,
        "strong_negative_threshold": -0.4,
    },
    "duplicates": {
        "window_minutes": 60,
        "text_similarity_threshold": 0.6,
        "same_category_threshold": 0.4,
        "shared_identifier_threshold": 0.25,
    },
    "severity": {
        "high_value_amount": {"INR": 50000, "USD": 1000, "EUR": 1000, "GBP": 1000},
        "repeat_charge_count": 3,
    },
    "limits": {"max_message_chars": 10000, "min_words_for_confident_triage": 4},
}

_logger_ready = False


def get_logger(name: str = "support_agent") -> logging.Logger:
    """Return the package logger (file + console), configured once."""
    global _logger_ready
    log = logging.getLogger("support_agent")
    if not _logger_ready:
        log.setLevel(logging.INFO)
        fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s | %(message)s")
        console = logging.StreamHandler()
        console.setFormatter(fmt)
        log.addHandler(console)
        try:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            fh = RotatingFileHandler(LOG_DIR / "agent.log", maxBytes=1_000_000, backupCount=3)
            fh.setFormatter(fmt)
            log.addHandler(fh)
        except OSError:  # read-only filesystem etc. -> console logging only
            log.warning("Could not create log file; logging to console only")
        log.propagate = False
        _logger_ready = True
    return log if name == "support_agent" else logging.getLogger(name)


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if key.startswith("_"):
            continue
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def _load_json(path: Path, default: dict) -> dict:
    log = get_logger()
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            raise ValueError("top-level JSON value must be an object")
        return _deep_merge(default, data)
    except (OSError, ValueError) as exc:
        log.warning("Config %s unusable (%s); using built-in defaults", path, exc)
        return copy.deepcopy(default)


def load_sla_config(path: Optional[os.PathLike] = None) -> dict:
    cfg = _load_json(Path(path) if path else CONFIG_DIR / "sla_config.json", DEFAULT_SLA)
    # Validate: every priority needs a positive integer response time.
    for key, default in DEFAULT_SLA["priorities"].items():
        entry = cfg["priorities"].get(key, {})
        minutes = entry.get("first_response_minutes")
        if not isinstance(minutes, int) or isinstance(minutes, bool) or minutes <= 0:
            get_logger().warning("Invalid SLA minutes for %s; using default", key)
            cfg["priorities"][key] = copy.deepcopy(default)
    return cfg


def load_agent_config(path: Optional[os.PathLike] = None) -> dict:
    return _load_json(Path(path) if path else CONFIG_DIR / "agent_config.json", DEFAULT_AGENT)


def display_tz(cfg: Optional[dict] = None) -> timezone:
    """Fixed-offset display timezone (default IST, UTC+05:30) - no tzdata needed."""
    minutes = (cfg or DEFAULT_AGENT).get("display_utc_offset_minutes", 330)
    return timezone(timedelta(minutes=int(minutes)))
