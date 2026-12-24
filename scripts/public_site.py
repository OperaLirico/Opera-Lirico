"""One reviewed publication target for links, monitoring and search submission."""
from pathlib import Path

LEGACY_BASE = "https://operalirico.github.io/Opera-Lirico/"
PUBLIC_BASE = (Path(__file__).resolve().parents[1] / "public-base.txt").read_text(encoding="utf-8").strip()
if PUBLIC_BASE not in (LEGACY_BASE, "https://operalab.art/"):
    raise ValueError("Unexpected OperaLab public base URL")
