"""URL Validator - validates URLs for the IRCTC Tourism crawler.

Prevents SSRF, validates allowed domains/file types, and enforces URL structure.
"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlparse

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

ALLOWED_HOSTS: frozenset[str] = frozenset(
    {
        "irctctourism.com",
        "www.irctctourism.com",
    }
)
ALLOWED_DOMAINS: frozenset[str] = ALLOWED_HOSTS

ALLOWED_PDF_EXTENSIONS: frozenset[str] = frozenset({".pdf"})
ALLOWED_DOWNLOAD_EXTENSIONS: frozenset[str] = ALLOWED_PDF_EXTENSIONS

# Private / reserved IP ranges per RFC 1918, RFC 5735, RFC 4193, etc.
_PRIVATE_NETWORKS: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = [
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),  # link-local / cloud metadata
    ipaddress.ip_network("::1/128"),           # IPv6 loopback
    ipaddress.ip_network("fc00::/7"),           # IPv6 ULA
    ipaddress.ip_network("fe80::/10"),          # IPv6 link-local
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),    # shared address space
    ipaddress.ip_network("192.0.0.0/24"),
    ipaddress.ip_network("198.18.0.0/15"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
    ipaddress.ip_network("240.0.0.0/4"),
    ipaddress.ip_network("255.255.255.255/32"),
]


@dataclass(frozen=True)
class ValidationResult:
    """Result returned by all URL-validation methods."""

    is_valid: bool
    reason: str
    normalized_url: Optional[str] = None


class URLValidator:
    """Validates URLs before the crawler uses them."""

    def __init__(
        self,
        allowed_domains: frozenset[str] | set[str] | None = None,
        allowed_hosts: frozenset[str] | set[str] | None = None,
        allowed_schemes: frozenset[str] | set[str] | None = None,
    ) -> None:
        hosts = allowed_hosts if allowed_hosts is not None else allowed_domains
        self.allowed_domains: frozenset[str] = (
            frozenset(h.lower() for h in hosts) if hosts is not None else ALLOWED_DOMAINS
        )
        self.allowed_hosts = self.allowed_domains
        self.allowed_schemes: frozenset[str] = (
            frozenset(s.lower() for s in allowed_schemes)
            if allowed_schemes is not None
            else frozenset({"http", "https"})
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def validate(self, url: str) -> ValidationResult:
        """Full validation pipeline for a web URL.

        Runs structure -> scheme -> SSRF -> domain checks in order.
        """
        result = self._check_structure(url)
        if not result.is_valid:
            return result

        normalized = url.strip()
        parsed = urlparse(normalized)

        result = self._check_scheme(parsed)
        if not result.is_valid:
            return result

        result = self._check_ssrf(parsed)
        if not result.is_valid:
            return result

        result = self._check_domain(parsed)
        if not result.is_valid:
            return result

        return ValidationResult(is_valid=True, reason="Valid", normalized_url=normalized)

    def validate_package_url(self, url: str) -> ValidationResult:
        """Validate a package page URL."""
        return self.validate(url)

    def validate_download_url(self, url: str) -> ValidationResult:
        """Like :meth:`validate` but also checks the path extension is .pdf."""
        result = self.validate(url)
        if not result.is_valid:
            return result

        parsed = urlparse(url.strip())
        path_lower = parsed.path.lower().rstrip("/")
        if not any(path_lower.endswith(ext) for ext in ALLOWED_DOWNLOAD_EXTENSIONS):
            ext = "." + path_lower.rsplit(".", 1)[-1] if "." in path_lower else ""
            return ValidationResult(
                is_valid=False,
                reason=(
                    f"Not a PDF URL (extension '{ext}' not in {sorted(ALLOWED_DOWNLOAD_EXTENSIONS)}): {url}"
                ),
            )
        return ValidationResult(is_valid=True, reason="Valid", normalized_url=result.normalized_url)

    def validate_pdf_url(self, url: str) -> ValidationResult:
        """Validate a PDF download URL."""
        return self.validate_download_url(url)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _check_structure(url: str) -> ValidationResult:
        """Basic structural sanity check."""
        if not url or not isinstance(url, str):
            return ValidationResult(is_valid=False, reason="Empty or invalid URL")

        url = url.strip()
        if not url:
            return ValidationResult(is_valid=False, reason="Empty or invalid URL")

        if len(url) > 2048:
            return ValidationResult(
                is_valid=False, reason="URL exceeds maximum length of 2048 characters"
            )

        if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url):
            return ValidationResult(
                is_valid=False, reason="URL must include a valid scheme (http:// or https://)"
            )

        try:
            parsed = urlparse(url)
        except Exception as exc:  # noqa: BLE001
            return ValidationResult(is_valid=False, reason=f"URL parse error: {exc}")

        if not parsed.netloc:
            return ValidationResult(is_valid=False, reason="URL has no host/netloc component")

        return ValidationResult(is_valid=True, reason="OK")

    def _check_scheme(self, parsed) -> ValidationResult:
        scheme = parsed.scheme.lower()
        if scheme not in self.allowed_schemes:
            return ValidationResult(
                is_valid=False,
                reason=f"Invalid scheme '{scheme}'. Allowed: {sorted(self.allowed_schemes)}",
            )
        return ValidationResult(is_valid=True, reason="OK")

    def _check_domain(self, parsed) -> ValidationResult:
        host = parsed.hostname or ""
        if not host:
            return ValidationResult(is_valid=False, reason="URL has no hostname")

        host_lower = host.lower()
        if host_lower not in self.allowed_domains:
            allowed = any(host_lower.endswith("." + domain) for domain in self.allowed_domains)
            if not allowed:
                return ValidationResult(
                    is_valid=False,
                    reason=(
                        f"Host not allowed: '{host_lower}' "
                        f"(allowed: {sorted(self.allowed_domains)})"
                    ),
                )
        return ValidationResult(is_valid=True, reason="OK")

    @staticmethod
    def _check_ssrf(parsed) -> ValidationResult:
        """Prevent SSRF by blocking private/reserved IP ranges and localhost."""
        host = parsed.hostname or ""
        if not host:
            return ValidationResult(is_valid=False, reason="URL has no hostname")

        localhost_names = {"localhost", "localhost.localdomain"}
        if host.lower() in localhost_names:
            return ValidationResult(
                is_valid=False, reason=f"SSRF: Host '{host}' resolves to localhost"
            )

        try:
            addr = ipaddress.ip_address(host)
        except ValueError:
            return ValidationResult(is_valid=True, reason="OK")

        for network in _PRIVATE_NETWORKS:
            if addr in network:
                return ValidationResult(
                    is_valid=False,
                    reason=f"SSRF: Private IP address rejected: '{addr}' in {network}",
                )

        return ValidationResult(is_valid=True, reason="OK")
