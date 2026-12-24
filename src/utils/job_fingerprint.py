import hashlib
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


def application_fingerprint(extraction: dict | None) -> str | None:
    """Identify a specific application destination, when one is available."""
    if not extraction:
        return None
    links = [extraction.get("apply_link"), *(extraction.get("apply_links") or [])]
    for link in links:
        if not isinstance(link, str):
            continue
        try:
            url = urlsplit(link.strip())
            host = (url.hostname or "").lower()
            if url.scheme not in {"http", "https"} or not host or url.username or url.password:
                continue
            if any(host == domain or host.endswith("." + domain) for domain in (
                "whatsapp.com", "wa.me", "telegram.me", "t.me", "instagram.com",
                "facebook.com", "linkedin.com", "twitter.com", "x.com",
            )):
                continue
            # Require an identifiable job or form, excluding generic careers pages.
            query = [(k, v) for k, v in parse_qsl(url.query, keep_blank_values=True)
                     if not k.lower().startswith("utm_") and k.lower() not in {"gclid", "fbclid"}]
            job_id = re.search(r"/(?:jobs?|positions?|requisitions?|job-details)/[^/]*\d[^/]*(?:/|$)", url.path, re.I)
            query_id = any(k.lower() in {"jobid", "job_id", "requisitionid", "reqid"} and v for k, v in query)
            form_id = host == "docs.google.com" and re.match(r"/forms/(?:u/\d+/)?d/(?:e/)?[^/]+/", url.path)
            if not (job_id or query_id or form_id):
                continue
            host = host.removeprefix("www.")
            if url.port:
                host += f":{url.port}"
            canonical = urlunsplit(("https", host, url.path.rstrip("/"), urlencode(sorted(query)), ""))
            return hashlib.sha256(canonical.encode()).hexdigest()
        except ValueError:
            continue
    return None
