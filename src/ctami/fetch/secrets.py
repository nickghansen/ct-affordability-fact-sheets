"""Read API keys without ever printing them."""

import os

from ctami.config import ROOT


def read_secret(name: str) -> str:
    """Read a key from the environment, or else from .env."""
    value = os.environ.get(name, "")
    env_file = ROOT / ".env"
    if not value and env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith(f"{name}="):
                value = line.split("=", 1)[1].strip()
    if not value:
        raise RuntimeError(f"{name} is not set: see .env.example")
    return value
