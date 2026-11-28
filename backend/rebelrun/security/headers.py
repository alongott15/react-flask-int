"""HTTP security headers applied to every response."""

from __future__ import annotations

from flask import Response, current_app, request

_CSP = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        # Album art / playlist covers from Spotify's image CDNs (images only).
        "img-src 'self' data: blob: https://*.scdn.co https://*.spotifycdn.com",
        "font-src 'self'",
        "connect-src 'self'",
        "media-src 'self' data: blob:",
        "worker-src 'self'",
        "manifest-src 'self'",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)

_PERMISSIONS = "geolocation=(self), screen-wake-lock=(self), camera=(), microphone=(), payment=(), usb=(), interest-cohort=()"


def apply_security_headers(response: Response) -> Response:
    h = response.headers
    csp = _CSP
    if current_app.config["COOKIE_SECURE"]:
        csp += "; upgrade-insecure-requests"
    h.setdefault("Content-Security-Policy", csp)
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("X-Frame-Options", "DENY")
    h.setdefault("Referrer-Policy", "no-referrer")
    h.setdefault("Permissions-Policy", _PERMISSIONS)
    h.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    h.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    if current_app.config["HSTS_ENABLED"]:
        h.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
    if request.path.startswith("/api/") or request.path.startswith("/cal/"):
        h["Cache-Control"] = "no-store"
        h["Pragma"] = "no-cache"
    h.pop("Server", None)
    return response
