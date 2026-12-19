from urllib.parse import urljoin, urlparse

ERP_BASE = "https://erp.iitkgp.ac.in"
ALLOWED_HOST = "erp.iitkgp.ac.in"


def resolve_erp_url(path_or_url: str, base: str = ERP_BASE) -> str:
    """Resolve a path or URL and ensure it stays on https://erp.iitkgp.ac.in.

    Prevents authenticated ERP session cookies from being sent to arbitrary hosts.
    """
    raw = (path_or_url or "").strip()
    if not raw:
        raise ValueError("URL or path cannot be empty.")

    lower = raw.lower()
    if lower.startswith(("javascript:", "data:", "file:", "ftp:")):
        raise ValueError(f"Disallowed URL scheme in '{raw}'.")

    # Ensure base ends properly for urljoin when resolving relative paths
    resolved = urljoin(f"{base.rstrip('/')}/", raw) if not raw.startswith(("http://", "https://")) else raw
    parsed = urlparse(resolved)

    if parsed.scheme != "https":
        raise ValueError(f"Only HTTPS URLs on {ALLOWED_HOST} are allowed (got '{parsed.scheme}').")
    if parsed.username or parsed.password:
        raise ValueError("URLs with embedded credentials are not allowed.")
    if (parsed.hostname or "").lower() != ALLOWED_HOST:
        raise ValueError(
            f"Blocked off-origin URL '{resolved}'. Only {ALLOWED_HOST} is allowed."
        )

    return resolved
