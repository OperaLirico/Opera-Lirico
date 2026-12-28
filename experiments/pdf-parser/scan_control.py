"""Offline localization controls for one admission notice and one facsimile.

Run from repository root with PYTHONPATH=. OMP_THREAD_LIMIT=1. Never writes to the catalogue.
"""
import csv
import io
import re
import subprocess
import tempfile
from pathlib import Path
from time import perf_counter

from repertoire_study import ROOT, digest, load, positions, scan_tokens


def token(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def ocr(path, page):
    tsv = subprocess.run(["tesseract", str(path), "stdout", "-l", "eng", "--psm", "11", "tsv"],
                         check=True, capture_output=True, timeout=60, text=True).stdout
    rows = csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE)
    size = next(rows)
    width, height = int(size["width"]), int(size["height"])
    for row in rows:
        if row["level"] == "5" and row["text"]:
            yield (page, round(1000*int(row["left"])/width),
                   round(1000*int(row["top"])/height), row["text"])


def measure(kind, reference, read):
    start = perf_counter()
    words = list(read())
    hits = []
    for page, x, y, term in reference:
        for i, (p, u, v, word) in enumerate(words):
            if p == page and abs(x-u) <= 25 and abs(y-v) <= 25 and token(word) == token(term):
                hits.append((page, x, y, term))
                words.pop(i)
                break
    print(kind, f"{len(hits)}/{len(reference)}", f"{perf_counter()-start:.2f}s", hits)


if __name__ == "__main__":
    notice = "data/pdfs/4-bando-di-ammissione-a.a.-2026-2027.pdf"
    if digest(notice) != "99f2b3c65f714cfd7c28b2e16f44414e680b8ba1314a03d88b9286f1f9df7b0d":
        raise ValueError("Check Bologna p.2 again")
    date = [(2, 533, 256, "24"), (2, 558, 256, "aprile"), (2, 609, 256, "2026")]
    book = load(".github/study/annotations.json")
    scan = next(e for e in book["editions"] if e["id"] == "loc-2023821331-millard")
    scan_tokens(scan)
    terms = [(*m["at"], book["terms"][m["term"]]["original"]) for m in scan["terms"]]
    with tempfile.TemporaryDirectory() as folder:
        # Prepare images before timing extraction. Use identical input images for future OCR trials.
        image = Path(folder) / "p2"
        subprocess.run(["pdftoppm", "-scale-to", "1800", "-f", "2", "-l", "2", "-singlefile",
                        "-png", str(ROOT / notice), str(image)], check=True, timeout=30)
        measure("notice/pdf", date, lambda: positions(notice))
        measure("notice/ocr", date, lambda: ocr(image.with_suffix(".png"), 2))
        measure("facsimile/pdf", terms, lambda: positions(scan["file"]))
        measure("facsimile/ocr", terms, lambda: (
            w for n, p in enumerate(scan["pages"], 1) for w in ocr(ROOT / p["image"], n)))
