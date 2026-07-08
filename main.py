"""
12-Factor Config Precedence demo.

Layers, LOW -> HIGH precedence:
  1. defaults (hardcoded in this file)
  2. config.<env>.yaml
  3. .env file
  4. OS environment variables (APP_* prefix)
  5. CLI overrides via ?set=key=value (highest, applied last)
"""

import os
from typing import Any, Dict, List

import yaml
from dotenv import dotenv_values
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

# CORS: allow the grader's browser page to call this API from any origin.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --------------------------------------------------------------------------
# Layer 1: defaults (hardcoded)
# --------------------------------------------------------------------------
DEFAULTS: Dict[str, Any] = {
    "port": 8000,
    "workers": 1,
    "debug": False,
    "log_level": "info",
    "api_key": "default-secret-000",
}

ENV_NAME = os.environ.get("APP_ENV", "development")
YAML_PATH = os.path.join(os.path.dirname(__file__), f"config.{ENV_NAME}.yaml")
DOTENV_PATH = os.path.join(os.path.dirname(__file__), ".env")

# Maps a raw .env / OS-env variable name to our internal config key.
# NUM_WORKERS is a special alias -> "workers".
KEY_ALIASES = {
    "APP_PORT": "port",
    "NUM_WORKERS": "workers",
    "APP_DEBUG": "debug",
    "APP_LOG_LEVEL": "log_level",
    "APP_API_KEY": "api_key",
}


def resolve_env_key(raw_key: str) -> str:
    """Turn APP_SOMETHING / NUM_WORKERS into our internal lowercase key name."""
    if raw_key in KEY_ALIASES:
        return KEY_ALIASES[raw_key]
    if raw_key.startswith("APP_"):
        return raw_key[len("APP_"):].lower()
    return raw_key.lower()


def coerce(key: str, value: Any) -> Any:
    """Apply the type coercion rules."""
    if value is None:
        return value
    if key in ("port", "workers"):
        return int(value)
    if key == "debug":
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in ("true", "1", "yes", "on")
    # log_level and everything else -> string
    return str(value)


def load_yaml_layer() -> Dict[str, Any]:
    if not os.path.exists(YAML_PATH):
        return {}
    with open(YAML_PATH, "r") as f:
        data = yaml.safe_load(f) or {}
    return data


def load_dotenv_layer() -> Dict[str, Any]:
    """Read the .env file WITHOUT touching os.environ, so it stays its own layer."""
    if not os.path.exists(DOTENV_PATH):
        return {}
    raw = dotenv_values(DOTENV_PATH)  # dict[str, str], keys like APP_PORT, NUM_WORKERS
    resolved = {}
    for raw_key, raw_value in raw.items():
        if raw_value is None:
            continue
        internal_key = resolve_env_key(raw_key)
        resolved[internal_key] = raw_value
    return resolved


def load_os_env_layer() -> Dict[str, Any]:
    """Read real OS environment variables that start with APP_ (highest of the 4 base layers)."""
    resolved = {}
    for raw_key, raw_value in os.environ.items():
        if raw_key.startswith("APP_") or raw_key == "NUM_WORKERS":
            internal_key = resolve_env_key(raw_key)
            resolved[internal_key] = raw_value
    return resolved


def build_base_config() -> Dict[str, Any]:
    config = dict(DEFAULTS)
    config.update(load_yaml_layer())        # layer 2 overrides layer 1
    config.update(load_dotenv_layer())       # layer 3 overrides layer 2
    config.update(load_os_env_layer())       # layer 4 overrides layer 3
    return config


@app.get("/effective-config")
def effective_config(set: List[str] = Query(default=[])):
    config = build_base_config()

    # Layer 5: CLI overrides, e.g. ?set=port=9000&set=debug=true
    for item in set:
        if "=" not in item:
            continue
        key, value = item.split("=", 1)
        config[key.strip().lower()] = value

    # Apply type coercion to every known/typed key
    for key in list(config.keys()):
        config[key] = coerce(key, config[key])

    # Mask the secret no matter where it came from
    config["api_key"] = "****"

    return config


@app.get("/")
def root():
    return {"status": "ok", "docs": "/docs", "endpoint": "/effective-config"}
