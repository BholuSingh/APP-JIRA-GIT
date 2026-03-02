"""App Store Connect API auth: ES256 JWT generation, cached until ~60s before expiry."""

from __future__ import annotations

import time
from pathlib import Path

import jwt

from oxi_mcp.config import ASC_ISSUER_ID, ASC_KEY_ID, ASC_PRIVATE_KEY

# Cache: (token_string, expires_at_ts)
_cached: tuple[str, float] | None = None
_BUFFER_SECONDS = 60  # refresh when within 60s of expiry


def _load_private_key() -> str:
    """Load private key from env: inline PEM or path to .p8 file."""
    key = ASC_PRIVATE_KEY or ""
    key = key.strip()
    if not key:
        raise ValueError("ASC_PRIVATE_KEY is not set")
    # If it looks like a file path (no newlines, ends with .p8 or short and path exists)
    if "\n" not in key and (key.endswith(".p8") or len(key) < 200):
        p = Path(key)
        if p.exists():
            return p.read_text()
    return key


def get_jwt() -> str:
    """Return a valid JWT for App Store Connect API. Cached until ~60s before expiry."""
    global _cached
    now = time.time()
    if _cached is not None:
        token, expires_at = _cached
        if expires_at > now + _BUFFER_SECONDS:
            return token
    # Build and sign
    key_content = _load_private_key()
    # Apple .p8 is PEM with header "-----BEGIN PRIVATE KEY-----"
    payload = {
        "iss": ASC_ISSUER_ID,
        "iat": int(now),
        "exp": int(now) + 20 * 60,  # 20 min
        "aud": "appstoreconnect-v1",
    }
    token = jwt.encode(
        payload,
        key_content,
        algorithm="ES256",
        headers={"kid": ASC_KEY_ID},
    )
    if isinstance(token, bytes):
        token = token.decode("utf-8")
    expires_at = now + 20 * 60
    _cached = (token, expires_at)
    return token
