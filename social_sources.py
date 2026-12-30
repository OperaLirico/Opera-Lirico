"""Public search only. Account hints and post text never confer publisher status."""
import re
import unicodedata
from urllib.parse import urlsplit, parse_qs

NETWORKS = ("instagram", "facebook")
COMMON = {"aiammusica", "qodeinteractive", "aiam-associazione-italiana-attivita-musicali-102648518454623",
          "sharer", "share", "reel", "reels", "p", "events", "groups", "explore", "accounts", "login", "watch"}
TERMS = ('("audizioni" OR "bando" OR "masterclass") '
         '("canto lirico" OR "cantanti lirici" OR "artisti del coro") Italia')
SPECIALS = ('("pianoforte" OR "maestro collaboratore" OR "pianista accompagnatore") ("bando" OR "masterclass" OR "concorso")',
            '("ricerca cantanti" OR "sostituzione urgente" OR "audizioni a ruoli" OR "casting opera")',
            '("selezione artisti del coro" OR "audizioni coro" OR "voci liriche" OR "opera studio")',
            '("iscrizioni aperte" OR "scadenza" OR "proroga") ("masterclass canto" OR "cantanti lirici")')


def norm(value):
    text = unicodedata.normalize("NFKD", value or "").casefold()
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in text if not unicodedata.combining(c))))


def network(host):
    host = (host or "").lower()
    return next((name for name in NETWORKS if host in {name+".com", "www."+name+".com",
                 "m."+name+".com", "it-it."+name+".com"}), "")


def untrusted_publisher(item):
    """Social and index links can point us to a source, never replace one."""
    if item.get("publisher_type") == "social_media":
        return True
    for key in ("url", "source_url", "final_url", "announcement_url", "official_pdf_url"):
        try:
            host = (urlsplit(item.get(key) or "").hostname or "").rstrip(".").lower()
        except ValueError:
            return True
        if any(host == root or host.endswith("." + root) for root in
               ("instagram.com", "facebook.com", "fb.com", "fb.me", "news.google.com", "tiktok.com")):
            return True
    return False


def accounts(organizations):
    # The association and website theme link to themselves from every member page.
    # An ambiguous profile is not attributed to any of the organizations.
    hints = {}
    for org in organizations:
        for link in org.get("social_profiles", []):
            try:
                url = urlsplit(link)
                site = network(url.hostname)
                if not site or url.username or url.port or url.scheme not in ("https", "http"):
                    continue
                handle = url.path.strip("/").lower()
                if handle == "profile.php" and site == "facebook":
                    handle = parse_qs(url.query).get("id", [""])[0]
                if not re.fullmatch(r"[a-z0-9_.-]{2,100}", handle) or handle in COMMON:
                    continue
                if handle.endswith((".php", ".html")) or not re.search("[0-9a-z]", handle):
                    continue
                hints.setdefault((site,handle),set()).add(org["name"])
            except (TypeError, ValueError):
                continue
    return [{"platform":site,"handle":handle,"name":next(iter(names))}
            for (site,handle),names in sorted(hints.items()) if len(names)==1]


def searches(profiles, cursor, batch=6):
    queries = []
    for site in NETWORKS:
        handles = [x["handle"] for x in profiles if x["platform"]==site]
        prefix = f"site:{site}.com "
        queries.append(("Italia", prefix+TERMS, f"social:{site}:calls"))
        queries.append(("Italia", prefix+SPECIALS[cursor % len(SPECIALS)]+" Italia", f"social:{site}:roles"))
        if handles:
            selected = [handles[(cursor*batch+i) % len(handles)] for i in range(min(batch,len(handles)))]
            search = " OR ".join(f'"{h}"' for h in selected)
            queries.append(("Italia", prefix+f"({search}) (audizioni OR canto OR soprano OR masterclass OR pianoforte OR accompagnatore)",
                            f"social:{site}:profiles:"+",".join(selected)))
    return queries


def priority_domains(leads, sources):
    """Match names to approved hosts only. Never fetch a URL obtained from a post."""
    blob = " | ".join(norm(x["title"] + " " + x.get("description", "")) for x in leads if network(x.get("publisher_domain"))
                      and x.get("freshness_status")=="recent" and x.get("review_status")!="rejected")
    blob = " " + blob + " "
    domains = set()
    for source in sources:
        if " " + norm(source["domain"]) + " " in blob:
            domains.add(source["domain"])
        for name in source.get("source_names", []):
            label = norm(name)
            if len(label) >= 10 and " "+label+" " in blob:
                domains.add(source["domain"])
    return domains
