# Copyright (C) 2026 Enrico Miot (EndrX)
# Licensed under GNU GPL v3 or later — see the LICENSE file or <https://www.gnu.org/licenses/>
# SPDX-License-Identifier: GPL-3.0-or-later

"""SKAI app settings: which local model each Skorpion app uses, and whether its AI is on.

One file, the same in every Python SKAI app (copy it as it is; JavaScript apps follow
SKAI_APPS.md, which describes the same rules). Standard library only.

SKAI Manager writes the choices in ~/.config/skorpion-suite/settings.json:

    "skai_enabled": true,                   # all SKAI features on/off (missing = on)
    "vision_enabled": true,                 # the engine of the vision models on/off (missing = on)
    "skai_apps": {
        "sk_notes": {"enabled": true,       # this app on/off (missing = on)
                     "chat_model": "",      # "" = automatic: the chat model with the most parameters
                     "embed_model": "",     # "" = automatic, "off" = none, or a model name
                     "vision_model": ""}    # "" = automatic, or an id of skai_vision.MODELS
    }

An app finds out what to use with app_config(), pick_chat_model() and pick_embed_model().
To be listed in SKAI Manager an app calls register_app() once at start (or its package
installs the same JSON in /usr/share/skorpion-suite/apps.d/): nothing in SKAI Manager has
to change for a new app."""

import json
import os
import pathlib
import re

DEFAULT_HOST = "http://localhost:11434"
EMBED_OFF = "off"
KINDS = ("chat", "embedding", "vision")   # vision: skai_vision.py, it does not run in the AI engine


def _xdg(var, default):
    value = os.environ.get(var, "")
    return pathlib.Path(value) if value and os.path.isabs(value) else pathlib.Path.home() / default


SETTINGS_FILE = _xdg("XDG_CONFIG_HOME", ".config") / "skorpion-suite" / "settings.json"
USER_APPS_DIR = _xdg("XDG_DATA_HOME", ".local/share") / "skorpion-suite" / "apps.d"


def system_apps_dirs():
    """/usr/share/skorpion-suite/apps.d and the other XDG data dirs, most important first."""
    dirs = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return [pathlib.Path(d) / "skorpion-suite" / "apps.d" for d in dirs.split(":") if d]


# ── settings ──────────────────────────────────────────────────────────────

def read_settings():
    """The whole settings file as a dict ({} when it is missing or not valid)."""
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def app_config(app_id, settings=None):
    """What SKAI Manager chose for one app:
    {"enabled", "chat_model", "embed_model", "vision_model", "vision", "host"}. enabled is False
    when either the switch of all SKAI features or the app's own switch is off, vision when the
    vision engine is off."""
    data = read_settings() if settings is None else settings
    apps = data.get("skai_apps")
    entry = apps.get(app_id) if isinstance(apps, dict) else None
    entry = entry if isinstance(entry, dict) else {}
    return {
        "enabled": data.get("skai_enabled", True) is not False and entry.get("enabled", True) is not False,
        "chat_model": str(entry.get("chat_model") or ""),
        "embed_model": str(entry.get("embed_model") or ""),
        "vision_model": str(entry.get("vision_model") or ""),
        "vision": data.get("vision_enabled", True) is not False,
        "host": str(data.get("host") or DEFAULT_HOST),
    }


# ── models (entries of the AI engine's /api/tags) ────────────────────────────────

_PARAMETERS = re.compile(r"(?:(\d+)\s*x\s*)?([\d.]+)\s*([KMBT]?)", re.IGNORECASE)
_SCALE = {"": 1, "K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}
_EMBED_NAME = re.compile(r"embed|minilm|bge-|bge:|mxbai|nomic-embed|snowflake-arctic-embed|granite-embedding", re.I)
_EMBED_FAMILY = {"bert", "nomic-bert", "xlm-roberta", "jina-bert-v2"}


def parameter_count(model):
    """Parameters of one /api/tags entry ("14.8B", "494.03M", "8x7B"); 0 when unknown."""
    text = str((model.get("details") or {}).get("parameter_size") or "").strip()
    match = _PARAMETERS.match(text)
    if not match:
        return 0.0
    experts, size, unit = match.groups()
    try:
        return float(size) * _SCALE[unit.upper()] * (int(experts) if experts else 1)
    except ValueError:
        return 0.0


def is_embedding_model(model):
    """True for an embedding model (it can't chat). Decided from the name and the family,
    so no extra /api/show call is needed."""
    details = model.get("details") or {}
    families = {str(f).lower() for f in (details.get("families") or [])} | {str(details.get("family") or "").lower()}
    return bool(_EMBED_NAME.search(str(model.get("name") or model.get("model") or ""))
                or families & _EMBED_FAMILY)


def _name(model):
    return str(model.get("name") or model.get("model") or "")


def _installed(wanted, models):
    """The installed name for `wanted` ("qwen2.5" also matches "qwen2.5:latest"), or ""."""
    names = [_name(m) for m in models]
    for candidate in (wanted, wanted + ":latest"):
        if candidate in names:
            return candidate
    return ""


def biggest(models):
    """The entry with the most parameters (the size on disk breaks ties), None for none."""
    if not models:
        return None
    return max(models, key=lambda m: (parameter_count(m), m.get("size", 0) or 0))


def chat_models(models):
    return [m for m in models if not is_embedding_model(m)]


def embed_models(models):
    return [m for m in models if is_embedding_model(m)]


def pick_chat_model(app_id, models, settings=None):
    """Chat model for the app: the one chosen in SKAI Manager when it is installed, else
    the installed chat model with the most parameters. "" when there is none."""
    chosen = app_config(app_id, settings)["chat_model"]
    chat = chat_models(models)
    if chosen:
        found = _installed(chosen, chat)   # an embedding model can't chat: never taken
        if found:
            return found
    best = biggest(chat)
    return _name(best) if best else ""


def pick_embed_model(app_id, models, settings=None):
    """Embedding model for the app: None when it is turned off in SKAI Manager or none is
    installed; else the chosen one when installed, else the biggest embedding model."""
    chosen = app_config(app_id, settings)["embed_model"]
    if chosen == EMBED_OFF:
        return None
    emb = embed_models(models)
    if chosen:
        found = _installed(chosen, emb)
        if found:
            return found
    best = biggest(emb)
    return _name(best) if best else None


# ── app registry ──────────────────────────────────────────────────────────

def register_app(app_id, name, description="", kinds=("chat",), detect=None, managed_storage=None):
    """Writes the app's descriptor in ~/.local/share/skorpion-suite/apps.d/<app_id>.json, so
    SKAI Manager lists it. Only written when it changed; never raises (an app must start
    also when the folder can't be written)."""
    data = {"id": app_id, "name": name, "description": description,
            "models": [k for k in kinds if k in KINDS] or ["chat"]}
    if detect:
        data["detect"] = list(detect)
    if managed_storage:
        data["managed_storage"] = managed_storage
    try:
        path = USER_APPS_DIR / f"{app_id}.json"
        text = json.dumps(data, indent=2) + "\n"
        if path.exists() and path.read_text(encoding="utf-8") == text:
            return
        USER_APPS_DIR.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        pass
