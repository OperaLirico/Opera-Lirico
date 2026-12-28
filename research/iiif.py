"""Read-only library metadata. Canvas count is never an edition's printed page count."""
from hashlib import sha256
import json
import re
from http.client import HTTPException

# Library identifiers from the Bavarian State Library catalogue. No arbitrary fetch URLs.
ROOT = "https://api.digitale-sammlungen.de/iiif/presentation/v2/"
SEEDS = ("bsb00148461","bsb11895104","bsb11153546","bsb11895153","bsb11363027","bsb10580550","bsb10580598")
PUBLIC_MARK = "https://creativecommons.org/publicdomain/mark/1.0/"


# Pin the evidence used for the first local PDF, including the first scheduled check.
REVIEWED = {
    "bsb00148461": dict(title="Auber, Daniel-François-Esprit: Haydée ou Le secret. No. 8, Air",
                        canvases=10, rights=PUBLIC_MARK,
                        sequence="52752cf2224a4f9510349001d0861088d05949c3a643107644b54ff0e65dd4d7")
}


def manifest_url(key):
    if not re.fullmatch(r"bsb[0-9]{8}", key):
        raise ValueError("unapproved library identifier")
    return ROOT + key + "/manifest"


def summary(data, url):
    """Extract ordered IIIF 2/3 identity, never dereference embedded URLs or treat them as rights."""
    v3 = data.get("type") == "Manifest"
    if (not v3 and data.get("@type") != "sc:Manifest") or data.get("id" if v3 else "@id") != url:
        raise ValueError("different manifest")
    label = data["label"]
    if v3:
        label = next(t[0] for t in label.values() if isinstance(t,list) and t)
        pages = data["items"]
    else:
        sequence, = data["sequences"]
        pages = sequence["canvases"]
    if not 0 < len(pages) <= 3000 or not isinstance(label,str) or not label.strip():
        raise ValueError("missing title or pages")
    ids, order = set(), []
    for page in pages:
        if v3:
            if page["type"] != "Canvas" or "duration" in page:
                raise ValueError("not a still-image canvas")
            images = [a["body"] for group in page["items"] for a in group["items"] if a.get("motivation")=="painting"]
            identity = page["id"]
        else:
            if page["@type"] != "sc:Canvas":
                raise ValueError("wrong canvas type")
            images = [a["resource"] for a in page["images"]]
            identity = page["@id"]
        image, = images
        if not isinstance(identity,str) or not identity or identity in ids:
            raise ValueError("duplicate or missing canvas")
        ids.add(identity)
        if image.get("type" if v3 else "@type") != ("Image" if v3 else "dctypes:Image"):
            raise ValueError("not an image")
        order.append((identity, image["id" if v3 else "@id"]))
    rights = data.get("rights" if v3 else "license")
    return dict(title=" ".join(label.split())[:180], canvases=len(ids),
                sequence=sha256(json.dumps(order).encode()).hexdigest(),
                rights=rights if isinstance(rights,str) and rights.startswith("https://") else None)


def rotate(items, previous, day, fetch, seeds=SEEDS):
    """Probe one per UTC date, prioritize unseen records. Never touch the public feed."""
    if previous.get("day") == day:
        return previous
    known = dict(previous.get("records",{}))
    linked = {m[1] for i in items if (m := re.fullmatch(
        r"https://www[.]digitale-sammlungen[.]de/(?:en|de)/(?:details|view)/(bsb[0-9]{8})(?:[?]page=[0-9]+)?",
        i.get("score",{}).get("source_url","")))}
    choices = sorted(linked | set(seeds))
    key = min(choices, key=lambda k: known.get(k,{}).get("attempt",""))
    url = manifest_url(key)
    old = known.get(key,{})
    try:
        row = summary(json.loads(fetch(url)),url)
        prior = REVIEWED.get(key, old.get("baseline",row)) if key in linked else old.get("baseline",row)
        status = ("review_change" if prior != row else "linked" if key in linked and key in REVIEWED else
                  "review_edition" if row["rights"] == PUBLIC_MARK else "check_rights")
        known[key] = dict(attempt=day,status=status,baseline=prior)
        if prior != row:
            known[key]["observed"] = row
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, StopIteration,
            HTTPException, OSError, RecursionError) as err:
        known[key] = dict(old,attempt=day,status="retry",reason=type(err).__name__)
    return dict(day=day,checked=key,records=known)
