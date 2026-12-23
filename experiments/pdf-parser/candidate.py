"""Offline-only extra hints. Never authorize publication from OCR or a hint."""
import re
from extract_official_opportunity_pages import DATE_MENTION_RE, extract_event_dates

# A specific extension notice, or a submission/form clause with an explicit hour.
CUE = re.compile(
    r"(?:termine di presentazione della domanda .{0,22}prorogato (?:a|al) |"
    r"(?:domande di ammissione dovranno pervenire|modulo per .{0,8}domanda di ammissione)"
    r"[^;!?]{0,185}?entro (?:e non oltre )?le ore \d{1,2}[:.]\d{2} (?:di )?)"
    r"(?:(?:luned|marted|mercoled|gioved|venerd)[iì] |sabato |domenica )?$", re.I)
OTHER = re.compile(r"pagament|versament|esit[oi]|graduatoria|repertorio|risultat[oi]|rata\b", re.I)


def hints(text):
    for date in DATE_MENTION_RE.finditer(text):
        context = text[max(0, date.start()-300):date.start()]
        match = CUE.search(context)
        if match and not OTHER.search(match[0]) and not DATE_MENTION_RE.search(match[0]):
            yield from extract_event_dates(date[0])
