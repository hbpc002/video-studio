"""Application configuration."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# Secret for encrypting provider API keys (Fernet). Auto-generate if unset.
# NOTE: generating a key on every start is non-persistent; set SECRET_KEY in env.
DEFAULT_SECRET = b"video-studio-dev-secret-do-not-use-in-prod"


def _secret_key() -> bytes:
    v = os.environ.get("SECRET_KEY", "").strip()
    if not v:
        return DEFAULT_SECRET
    # Accept raw bytes or base64-ish strings; we just need a stable 32-byte value.
    b = v.encode() if isinstance(v, str) else v
    if len(b) < 32:
        b = b.ljust(32, b"0")
    return b[:32]


# Fernet requires a urlsafe-base64 32-byte key. We derive it via sha256 for
# arbitrary secret strings.
import base64
import hashlib

FERNET_KEY = base64.urlsafe_b64encode(hashlib.sha256(_secret_key()).digest())

DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{BASE_DIR / 'video_studio.db'}")

# Aegra server location.
AEGRA_URL = os.environ.get("AEGRA_URL", "http://aegra:2026")

# Output volume (host path exposed for asset preview/download).
OUTPUT_DIR = Path(os.environ.get("OUTPUT_DIR", "/app/output"))
BGM_DIR = Path(os.environ.get("BGM_DIR", "/app/bgm"))

# How often the task poller checks Aegra run/thread state (seconds).
POLL_INTERVAL = float(os.environ.get("POLL_INTERVAL", "3"))
