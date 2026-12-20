"""User settings: the chosen provider and model.

Stored in ~/.pygig/config.json, next to credentials.json; it never holds secrets.
File format: {"provider": "openai", "model": "gpt-4.1-mini"}
"""

import json
import os

from pygig.auth.credentials import pygig_folder


def config_file():
    """Path of config.json."""
    return pygig_folder() / "config.json"


def read_config():
    """The settings as a dict, or None if there are none or the file is unusable.

    A damaged file is treated as missing, so /model simply sets the settings again.
    """
    path = config_file()
    if not path.exists():
        return None
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None
    if "provider" not in config or "model" not in config:
        return None
    return config


def write_config(config):
    """Write the settings atomically (temporary file, then rename)."""
    folder = pygig_folder()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = folder / "config.json.tmp"
    temp.write_text(json.dumps(config, indent=2), encoding="utf-8")
    os.replace(temp, config_file())
