"""Shared checks for public pages, before extracting or caching any fields."""
import re
import urllib.parse


def clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def login_form(title, text, url):
    """Distinguish a sign-in form from public instructions for applicants."""
    path = urllib.parse.urlsplit(url).path.rstrip("/").lower().split("/")[-1]
    return (path in {"login", "accedi", "wp-login.php"}
            and re.match(r"^(?:log[ -]?in|accedi)\b", clean_text(title), re.I) is not None
            and re.search(r"\bpassword\b|effettua il login", clean_text(text)[:250], re.I) is not None)


def challenge_page(title, text, url=""):
    # A full HTTP response can consist entirely of the site's wait screen.
    heading = clean_text(title).lower().rstrip(" .…!")
    start = clean_text(text)[:240].lower()
    return (login_form(title, text, url) or heading in {"one moment, please... loader", "one moment, please", "just a moment",
                        "attention required! | cloudflare", "verify you are human", "access denied"}
            or start.startswith(("one moment, please... please wait while your request is being verified",
                                 "checking your browser before accessing", "verify you are human")))


def blocked_snapshot(item):
    return challenge_page(item.get("title"), item.get("page_text") or
                          " ".join(item.get("fallback_lines") or item.get("relevant_lines") or []),
                          item.get("url") or "")
