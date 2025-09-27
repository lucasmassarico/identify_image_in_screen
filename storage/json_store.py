from __future__ import annotations
import json
from pathlib import Path
from typing import Any, Tuple
from pydantic import ValidationError
from domain.models import AppConfig, AppSettings, Rule

DATA_DIR = Path("data")
CONFIG_PATH = DATA_DIR / "config.json"
UI_STATE_PATH = DATA_DIR / "ui_state.json"

DEFAULT_CONFIG = AppConfig(
    app=AppSettings(),
    rules=[]
)


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    Path("templates").mkdir(parents=True, exist_ok=True)
    Path("logs").mkdir(parents=True, exist_ok=True)


def load_config() -> AppConfig:
    ensure_dirs()
    if not CONFIG_PATH.exists():
        save_config(DEFAULT_CONFIG)
        return DEFAULT_CONFIG
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return AppConfig.model_validate(data)
    except (json.JSONDecodeError, ValidationError) as e:
        # backup bad file
        CONFIG_PATH.rename(CONFIG_PATH.with_suffix(".bad.json"))
        save_config(DEFAULT_CONFIG)
        return DEFAULT_CONFIG


def save_config(cfg: AppConfig) -> None:
    ensure_dirs()
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg.model_dump(mode="json"), f, ensure_ascii=False, indent=2)


def load_ui_state() -> dict[str, Any]:
    ensure_dirs()
    if not UI_STATE_PATH.exists():
        return {}
    try:
        return json.loads(UI_STATE_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def save_ui_state(state: dict[str, Any]) -> None:
    ensure_dirs()
    UI_STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
