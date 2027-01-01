"""Tiện ích tạo và xác minh JWT HS256 theo chuẩn RFC 7519 (không cần thư viện ngoài)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import time
from typing import Any


class JWTError(RuntimeError):
    """Ném ra khi JWT thiếu, sai cấu trúc, sai thuật toán, sai chữ ký hoặc hết hạn."""


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    if not segment.isascii() or not all(c.isalnum() or c in "-_" for c in segment):
        raise JWTError("INVALID_BASE64URL")
    padding = "=" * (-len(segment) % 4)
    try:
        return base64.urlsafe_b64decode(segment + padding)
    except Exception as exc:
        raise JWTError("INVALID_BASE64URL") from exc


def create_jwt(
    subject: str,
    role: str,
    secret: bytes,
    ttl_seconds: int = 3600,
    now: float | None = None,
) -> str:
    """Phát hành token JWT ký bằng HMAC-SHA256 (HS256)."""
    issued = int(time.time() if now is None else now)
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": subject,
        "role": role,
        "iat": issued,
        "exp": issued + int(ttl_seconds),
    }
    h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    p_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    sig = hmac.new(secret, signing_input, hashlib.sha256).digest()
    return f"{h_b64}.{p_b64}.{_b64url_encode(sig)}"


def verify_jwt(token: str, secret: bytes, now: float | None = None) -> dict[str, Any]:
    """Xác minh chặt chẽ cấu trúc, thuật toán HS256, chữ ký và thời hạn exp của JWT."""
    parts = token.split(".")
    if len(parts) != 3 or not all(parts):
        raise JWTError("MALFORMED_TOKEN")
    h_b64, p_b64, s_b64 = parts

    try:
        header = json.loads(_b64url_decode(h_b64).decode("utf-8"))
        payload = json.loads(_b64url_decode(p_b64).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise JWTError("INVALID_JSON_CLAIMS") from exc

    # Chặn tấn công hạ cấp thuật toán (ví dụ alg="none")
    if not isinstance(header, dict) or header.get("alg") != "HS256" or header.get("typ") != "JWT":
        raise JWTError("UNSUPPORTED_JWT_ALGORITHM")

    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    expected_sig = hmac.new(secret, signing_input, hashlib.sha256).digest()
    actual_sig = _b64url_decode(s_b64)
    if not hmac.compare_digest(expected_sig, actual_sig):
        raise JWTError("INVALID_SIGNATURE")

    if not isinstance(payload, dict) or "exp" not in payload or "sub" not in payload:
        raise JWTError("MISSING_REQUIRED_CLAIMS")

    current = time.time() if now is None else now
    exp = payload["exp"]
    if not isinstance(payload["sub"], str) or not payload["sub"]:
        raise JWTError("INVALID_SUBJECT")
    if type(exp) not in (int, float) or (isinstance(exp, float) and not math.isfinite(exp)):
        raise JWTError("INVALID_EXPIRATION")
    if current >= exp:
        raise JWTError("TOKEN_EXPIRED")

    return payload
