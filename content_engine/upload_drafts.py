#!/usr/bin/env python3
"""Upload generated social drafts to the authenticated Cloudflare review queue."""
from __future__ import annotations
import base64, json, os, urllib.request, urllib.error, http.cookiejar
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "social-drafts"
BASE = os.environ.get("OPS_DASHBOARD_URL", "https://opera-lirico-ops.wl19971007.workers.dev").rstrip("/")
PASSWORD = os.environ.get("OPS_DASHBOARD_PASSWORD", "")

def request(opener, path, payload=None):
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        BASE + path, data=data, method="GET" if payload is None else "POST",
        headers={"Accept": "application/json", "Origin": BASE, "User-Agent": "OperaLiricoDraftUploader/1.0", **({"Content-Type": "application/json"} if data else {})},
    )
    try:
        with opener.open(req, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read(2048).decode("utf-8", errors="replace")
        raise RuntimeError(f"Dashboard request failed: HTTP {exc.code}; response: {detail[:500]}") from None

def main():
    if not PASSWORD or len(PASSWORD) < 32:
        raise SystemExit("OPS_DASHBOARD_PASSWORD is missing or too short.")
    index_path = OUT / "index.json"
    if not index_path.exists():
        raise SystemExit("Draft index was not generated.")
    index = json.loads(index_path.read_text(encoding="utf-8"))
    market = OUT / "market.json"
    if not index.get("items") and not market.exists():
        print("No eligible new content. Nothing to upload.")
        return
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    request(opener, "/api/login", {"password": PASSWORD})
    if market.exists():
        receipt = request(opener, "/api/market/snapshot", json.loads(market.read_text(encoding="utf-8")))
        if receipt.get("ok") is not True:
            raise RuntimeError("Private snapshot was not accepted")
        print("Private operating snapshot accepted.")
    uploaded = refreshed = skipped = 0
    for item in index["items"]:
        image_path = OUT / item["image"]
        text_path = OUT / item["markdown"]
        payload = {
            "id": item["id"],
            "title": item["title"],
            "category": item["category"],
            "source_url": item["source_url"],
            "application_url": item.get("application_url", ""),
            "caption": text_path.read_text(encoding="utf-8"),
            "image_base64": base64.b64encode(image_path.read_bytes()).decode("ascii"),
        }
        req = urllib.request.Request(
            BASE + "/api/content/drafts", data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            method="POST", headers={"Content-Type": "application/json", "Accept": "application/json", "Origin": BASE, "User-Agent": "OperaLiricoDraftUploader/1.0"},
        )
        try:
            with opener.open(req, timeout=45) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read(2048).decode("utf-8", errors="replace")
            raise RuntimeError(f"Draft upload failed: HTTP {exc.code}; response: {detail[:500]}") from None
        if not result.get("ok"):
            raise RuntimeError(f"Upload failed for {item['id']}")
        if result.get("skipped"):
            skipped += 1
        elif result.get("refreshed"):
            refreshed += 1
        else:
            uploaded += 1
    if refreshed and os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as handle:
            handle.write("migrated=true\n")
    print(f"Private drafts created={uploaded} links_updated={refreshed} unchanged={skipped}")

if __name__ == "__main__":
    main()
