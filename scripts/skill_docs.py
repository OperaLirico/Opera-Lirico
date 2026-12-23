"""Manual, digest-checked document review. No installation, archive extraction or execution."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tempfile
from urllib.request import build_opener, HTTPRedirectHandler

ROOT = Path(__file__).resolve().parents[1]
PINS = json.loads((ROOT / "skills/pins.json").read_text(encoding="utf-8"))
LIMIT = 512 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("Unexpected redirect")


def fetch(url):
    with build_opener(NoRedirect()).open(url, timeout=20) as response:
        if response.status != 200 or response.url != url:
            raise ValueError("Unexpected document response")
        return response.read(LIMIT + 1)


def documents(pin, read=fetch):
    repo, rev, files = pin["repo"], pin["commit"], pin["files"]
    if not (re.fullmatch(r"[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+", repo)
            and re.fullmatch(r"[0-9a-f]{40}", rev)
            and pin["license"] in {"MIT", "Apache-2.0"}
            and "LICENSE" in files and any(p.endswith("SKILL.md") for p in files)
            and len(files) <= 12):
        raise ValueError("Incomplete source record")
    result = {}
    for path, digest in files.items():
        if not re.fullmatch(r"(?:[a-zA-Z0-9_-]+/|\.agents/)*(?:LICENSE|[a-zA-Z0-9_-]+\.md)", path):
            raise ValueError("Only reviewed Markdown and license files are allowed")
        body = read(f"https://raw.githubusercontent.com/{repo}/{rev}/{path}")
        if (not 0 < len(body) <= LIMIT or b"\x00" in body
                or hashlib.sha256(body).hexdigest() != digest):
            raise ValueError("Skill document failed integrity review")
        result[path] = body.decode("utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=sorted(PINS))
    name = parser.parse_args().name
    data = documents(PINS[name])
    # Isolate references from Pages and auto-discovery. Never replace an existing directory.
    if Path(tempfile.gettempdir()).resolve().is_relative_to(ROOT):
        raise ValueError("Select a temporary directory outside the site")
    out = Path(tempfile.mkdtemp(prefix="operalab-review-"))
    for name, body in data.items():
        (out / (name.replace("/", "--")+".txt")).write_text(body, encoding="utf-8")
    print(f"Verified {len(data)} reference files for manual review in {out}")


if __name__ == "__main__":
    main()
