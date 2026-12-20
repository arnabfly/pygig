"""API key storage.

Keys are kept in one file in the user's home folder, never in a project folder:
    Windows: C:\\Users\\<name>\\.pygig\\credentials.json
    macOS:   /Users/<name>/.pygig/credentials.json
    Linux:   /home/<name>/.pygig/credentials.json
The PYGIG_HOME environment variable moves this folder (used by the tests).

File format: {"api_keys": {"openai": "sk-...", "groq": "gsk_..."}}
"""

import json
import os
from pathlib import Path


def pygig_folder():
    """Pygig's own folder: ~/.pygig, or PYGIG_HOME if set."""
    if os.environ.get("PYGIG_HOME"):
        return Path(os.environ["PYGIG_HOME"])
    return Path.home() / ".pygig"


def credentials_file():
    """Path of credentials.json."""
    return pygig_folder() / "credentials.json"


def read_keys():
    """All saved keys as a dict, e.g. {"openai": "sk-..."}; {} if none are saved."""
    path = credentials_file()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        raise RuntimeError(f"{path} is damaged. Rename or delete it, then start Pygig again.")
    return data.get("api_keys", {})


def get_key(provider):
    """The saved key for a provider, or "" if there is none."""
    return read_keys().get(provider, "")


def save_key(provider, key):
    """Save or replace one provider's key, keeping the others."""
    keys = read_keys()
    keys[provider] = key
    write_keys(keys)


def remove_key(provider):
    """Delete one provider's key, if present."""
    keys = read_keys()
    if provider in keys:
        del keys[provider]
        write_keys(keys)


def write_keys(keys):
    """Write all keys atomically, readable by the owner only.

    The file is written to a temporary name and then renamed over the old one, so a
    crash can never leave a half-written file. Windows ignores the permission bits;
    there, the user's home folder already restricts access.
    """
    folder = pygig_folder()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = folder / "credentials.json.tmp"
    temp.write_text(json.dumps({"api_keys": keys}, indent=2), encoding="utf-8")
    os.chmod(temp, 0o600)
    os.replace(temp, credentials_file())
