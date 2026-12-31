"""Recognize a robots document before interpreting its directives. No network I/O."""
import re


class InvalidPolicy(ValueError):
    """The response cannot serve as evidence of a published access policy."""


def policy_text(text):
    """Return original rules without a leading BOM, or defer to the next scan.

    A challenge, login page or server error served as HTTP 200 must never
    become an implicit allow. Leave decisions on actual paths to the caller.
    """
    text = text.removeprefix("\ufeff")
    if re.search(r"<(?:!doctype\s+html|html|head|body|script|form|meta|title)\b", text, re.I):
        raise InvalidPolicy("html_instead_of_robots")
    if not text.strip() or "\x00" in text:
        raise InvalidPolicy("invalid_robots_response")
    agent = False
    sitemap = False
    for raw in text.splitlines():
        line = raw.partition("#")[0].strip()
        if not line:
            continue
        key, sep, value = line.partition(":")
        key = key.strip().lower()
        if not sep or not re.fullmatch(r"[a-z][a-z0-9_-]*", key) or "\ufffd" in line:
            raise InvalidPolicy("invalid_robots_response")
        if key == "user-agent":
            if not value.strip():
                raise InvalidPolicy("invalid_robots_response")
            agent = True
        elif key == "sitemap" and value.strip().lower().startswith(("http://", "https://")):
            sitemap = True
        elif key in ("allow", "disallow") and not agent:
            raise InvalidPolicy("invalid_robots_response")
    if not (agent or sitemap):
        raise InvalidPolicy("invalid_robots_response")
    return text
