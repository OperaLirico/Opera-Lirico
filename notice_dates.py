"""Calendar dates in organiser notices. No guessing missing years or machine-local zones."""
import re
import unicodedata
from datetime import date

ITALIAN_MONTHS = {name: n for n, name in enumerate(
    "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split(), 1)}
MONTHS = dict(ITALIAN_MONTHS)
for names in (
    "january february march april may june july august september october november december",
    "januar februar märz april mai juni juli august september oktober november dezember",
    "janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
    "jan feb mar apr may jun jul aug sep oct nov dec",
    "jan feb mär apr mai jun jul aug sept okt nov dez",
    "janv févr mars avr mai juin juil août sept oct nov déc",
    "gen feb mar apr mag giu lug ago set ott nov dic",
):
    MONTHS.update({m: i for i, m in enumerate(names.split(), 1)})
MONTHS.update(jänner=1, jaenner=1, maerz=3, marz=3, fevrier=2, fevr=2, aout=8, decembre=12)
MONTH = "(?:" + "|".join(sorted(MONTHS, key=len, reverse=True)) + ")"
_DAY = r"\d{1,2}(?:er|st|nd|rd|th|\.)?"
_YEAR = r"20\d{2}"
_JOIN = r"\s*(?:[–—\-/]|\b(?:al|au|à|bis|to|and|und|et|e)\b|,)\s*"
_NAME = rf"(?:di\s+)?{MONTH}\.?"
# Preserve whole spans, including a shared month or a shared year. No capturing
# groups here because consumers split the surrounding prose on these matches.
_TEXT = rf"(?:{_DAY}(?:\s+{_NAME})?{_JOIN})?{_DAY}\s+{_NAME},?\s+{_YEAR}"
_US = rf"{_NAME}\s+{_DAY}(?:{_JOIN}(?:{_NAME}\s+)?{_DAY})?,?\s+{_YEAR}"
_NUM = rf"(?:{_YEAR}-\d{{1,2}}-\d{{1,2}}|\d{{1,2}}[./-]\d{{1,2}}[./-]{_YEAR})"
_SHORT_NUM = rf"\d{{1,2}}\.\d{{1,2}}\.?\s*[-–—]\s*\d{{1,2}}\.\d{{1,2}}\.{_YEAR}"
DATE_MENTION_RE = re.compile(rf"(?<!\d)(?:{_SHORT_NUM}|{_NUM}|{_TEXT}|{_US})(?!\d)", re.I)
SIGNAL_RE = re.compile(rf"{DATE_MENTION_RE.pattern}|\b{_YEAR}\b", re.I)


def full_date_parts(text):
    """Return each explicit day/month/year triple, including invalid dates for expiry checks."""
    parts = []
    for match in DATE_MENTION_RE.finditer(unicodedata.normalize("NFC", text or "")):
        span = match[0].lower()
        numbers = list(map(int, re.findall(r"\d+", span)))
        if re.fullmatch(_SHORT_NUM, span):
            d1, m1, d2, m2, y = numbers
            if (m1, d1) <= (m2, d2):
                parts.extend(((d1, m1, y), (d2, m2, y)))
            continue
        if re.fullmatch(_NUM, span):
            parts.append(tuple(reversed(numbers)) if len(span.split("-")[0]) == 4 else tuple(numbers))
            continue
        year = numbers.pop()
        months = [MONTHS[m] for m in re.findall(MONTH, span)]
        if len(months) == 1:
            months *= len(numbers)
        # December to January without both explicit years is ambiguous.
        if len(months) == 2 and months[0] > months[1]:
            continue
        parts.extend((day, month, year) for day, month in zip(numbers, months))
    return parts


def parsed_dates(parts):
    for day, month, year in parts:
        try:
            yield date(int(year), int(month), int(day))
        except ValueError:
            continue


def extract_event_dates(text):
    return sorted({day.isoformat() for day in parsed_dates(full_date_parts(text))})


# A second fully specified date can close a German registration window.
# Keep the introductory clause local, so course dates after it do not qualify.
REGISTRATION_WINDOW_RE = re.compile(
    rf"\b(?:anmeldung|bewerbung)(?: ist)?(?: (?:geöffnet|möglich))? (?:vom|von|ab) "
    rf"{DATE_MENTION_RE.pattern}\s+bis(?: zum)?\s*$", re.I)

APPLICATION_RE = re.compile(
    r"\b(?:anmelde(?:schluss|schluß|frist)|bewerbungs(?:schluss|schluß|frist)|einsendeschluss|"
    r"(?:anmeld\w*|bewerb\w*|einreich\w*)[^.;!?]{0,50}?\bbis(?: zum)?|"
    r"candidatures? (?:doivent être |sont )?(?:déposées?|adressées?)(?: via [^.;!?]{1,48})? au plus tard le|"
    r"date limite (?:de |des |d['’])?(?:dépôt|envoi|inscription|candidature)\w*|"
    r"cl[oô]ture des? (?:inscriptions?|candidatures?)|(?:inscriptions?|candidature[s]?|postuler)"
    r".{0,55}?(?:jusqu['’]au|avant le|au plus tard le)|"
    r"apply by|applications? (?:close[sd]?|due)|(?:application|registration) deadline)\b", re.I)
NON_APPLICATION_RE = re.compile(
    r"\b(?:frühbucher\w*|rabatt\w*|ermäßig\w*|zahlung\w*|überweis\w*|ergebnis\w*|"
    r"programmänderung\w*|bekanntgabe|geburtsdatum|tarif (?:préférentiel|réduit)|"
    r"réduction|résultats?|paiement|acompte|modification du programme|date de naissance|"
    r"early[ -]bird|discount|payment|repertoire changes?|results?|notification)\b", re.I)
# Supporting documents often close later than the initial application.
# Keep these cues specific so a request to include references in a full application stays eligible.
REFERENCE_DUE_RE = re.compile(
    r"\b(?:deadline for (?:submitting )?(?:references?|referees?|(?:letters? of )?recommendations?|reference letters?)|"
    r"(?:references?|referees?|(?:letters? of )?recommendations?|reference letters?) (?:submission deadline|deadline|due|must be (?:sent|received|submitted) by)|"
    r"scadenza (?:per )?(?:le |delle )?lettere di referenza|frist für empfehlungsschreiben|"
    r"date limite (?:de dépôt )?des lettres de recommandation)\b", re.I)
OPENING_RE = re.compile(
    r"\b(?:anmeldebeginn|bewerbungsbeginn|(?:anmeldung|bewerbung) ab|ouverture des (?:inscriptions|candidatures)|"
    r"inscriptions? à partir du|applications? open)\b", re.I)

CANCELLED_RE = re.compile(
    r"\b(?:evento annullato|audizione annullata|audizioni annullate|concorso annullato|bando revocato|masterclass annullata|"
    r"(?:event|competition|audition|course|master ?class|summer school) (?:has been |is )?cancell?ed|"
    r"(?:meisterkurs|kurs|meisterklasse|(?:klavier|gesangs)?wettbewerb|vorsingen) (?:ist |wurde )?(?:abgesagt|fällt aus)|"
    r"(?:stage|académie|master ?class|concours|auditions?) (?:est |sont |a été |ont été )?annulée?s?)\b", re.I)
