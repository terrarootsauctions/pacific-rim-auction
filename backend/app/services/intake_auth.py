"""Shared-secret check for machine intake (the SI / other automation posting leads). Standard library only."""
import hmac


def token_ok(provided, expected) -> bool:
    """True only when a non-empty expected token is configured and the caller's token matches (constant time)."""
    if not expected or not provided:
        return False
    return hmac.compare_digest(str(provided).encode("utf-8"), str(expected).encode("utf-8"))
