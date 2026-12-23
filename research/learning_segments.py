"""Language-neutral bilingual drills from page anchors or timed subtitles."""
import argparse
import csv
import json
import re
import unicodedata
from pathlib import Path


def validate(rows, *, pages=None, duration_ms=None):
    if (pages is None) == (duration_ms is None) or not rows:
        raise ValueError("Provide segments and exactly one media extent")
    previous = 0
    for row in rows:
        if not all(isinstance(row.get(k), str) and row[k].strip()
                   for k in ("source", "translation", "role")):
            raise ValueError("Missing source, translation or speaker")
        if pages is not None:
            if "span" in row or not row.get("at"):
                raise ValueError("Missing page anchors")
            previous = 1
            for page, x, y in row["at"]:
                if not (all(type(v) is int for v in (page, x, y)) and
                        previous <= page <= pages and 0 <= x < 1000 and 0 <= y < 1000):
                    raise ValueError("Invalid page or coordinate")
                previous = page
        else:
            start, end = row["span"]
            if ("at" in row or type(start) is not int or type(end) is not int
                    or not previous <= start < end <= duration_ms):
                raise ValueError("Overlapping or out-of-range subtitle")
            previous = end
    return rows


def align_excerpt(phrase, *, page_rows, pages, timed_rows, duration_ms):
    """Locate a complete word sequence in two validated media, retaining all occurrences.

    The caller selects the source edition, roles and section. No fuzzy matching
    or automatic translation. A missing match on either side blocks the link.
    """
    def words(value):
        text = unicodedata.normalize("NFC", value).casefold().replace("’", "'")
        return re.findall(r"[^\W_]+(?:'[^\W_]+)*", text)

    needle = words(phrase)
    if not needle:
        raise ValueError("Empty excerpt")

    def find(rows):
        matches = []
        for i, row in enumerate(rows):
            tokens = words(row["source"])
            if any(tokens[j:j + len(needle)] == needle for j in range(len(tokens) - len(needle) + 1)):
                matches.append(i)
        if not matches:
            raise ValueError("Excerpt missing from selected source")
        return matches

    return {"pages": find(validate(page_rows, pages=pages)),
            "cues": find(validate(timed_rows, duration_ms=duration_ms))}


def timestamp(text):
    match = re.fullmatch(r"(\d{2}):([0-5]\d):([0-5]\d),(\d{3})", text)
    if not match:
        raise ValueError("Bad SRT time")
    hours, minutes, seconds, millis = map(int, match.groups())
    return ((hours * 60 + minutes) * 60 + seconds) * 1000 + millis


def subtitles(text, duration_ms):
    rows = []
    for block in re.split(r"\n\s*\n", text.strip()):
        number, times, source, answer = block.splitlines()
        if int(number) != len(rows) + 1:
            raise ValueError("SRT index gap")
        rows.append(dict(span=list(map(timestamp, times.split(" --> "))),
                         source=source, translation=answer, role="跟读"))
    return validate(rows, duration_ms=duration_ms)


def practice(title, rows):
    for row in rows:
        where = (" / ".join(f"第 {p} 页 ({x},{y})" for p, x, y in row["at"])
                 if "at" in row else "–".join(f"{ms/1000:.3f}s" for ms in row["span"]))
        yield [title, row["role"], where, row["source"], row["translation"], row.get("note", "")]


def main():
    parser = argparse.ArgumentParser(description="Export bilingual recall cards, UTF-8 CSV")
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--duration-ms", type=int)
    args = parser.parse_args()
    cards = []
    if args.input.suffix == ".srt":
        rows = subtitles(args.input.read_text(encoding="utf-8-sig"), args.duration_ms)
        cards.extend(practice(args.input.stem, rows))
    else:
        for record in json.loads(args.input.read_text(encoding="utf-8"))["editions"]:
            if record["phrases"]:
                rows = validate(record["phrases"], pages=len(record["pages"]))
                cards.extend(practice(record["title"], rows))
    if not cards:
        raise ValueError("No learning content")
    with args.output.open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["作品", "角色", "原文位置", "回想提示", "中文答案", "学习笔记"])
        for card in cards:
            writer.writerow(["'" + s if s.lstrip().startswith(("=", "+", "-", "@")) else s for s in card])
    print(f"{len(cards)} cards -> {args.output}")


if __name__ == "__main__":
    main()
