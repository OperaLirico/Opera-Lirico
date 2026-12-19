import json
import unittest

# Official application and PDF entry points were rechecked against publisher pages on 2026-11-10.
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

def expected_status(row):
    cutoff=row.get("application_deadline_at") or row["application_deadline_date"]
    return "archived" if cutoff[:10]<DATA["updated_at"][:10] else "published"

from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "data" / "opportunities.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "data" / "opportunity.schema.json").read_text(encoding="utf-8"))
APP = (ROOT / "app.js").read_text(encoding="utf-8")
ALLOWED_TYPES = set(SCHEMA["properties"]["opportunity_type"]["enum"])
ALLOWED_VOICES = set(SCHEMA["properties"]["voice_types"]["items"]["enum"])


def parse_aware(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise AssertionError(f"datetime must include timezone: {value}")
    return parsed


class OpportunityDataTests(unittest.TestCase):
    def test_verified_fees_and_conflicting_deadlines(self):
        items = {x["id"]: x for x in DATA["items"]}
        spoleto = items["spoleto-libere-audizioni-2027"]
        self.assertEqual(spoleto["fee_eur"], 75)
        self.assertTrue(spoleto["deadline_conflict"])
        self.assertIn("deadline:record.deadline_conflict?null:deadline", APP)
        seghizzi = items["seghizzi-24-canto-cameristico-2027"]
        self.assertEqual(seghizzi["fee_eur"], 40)
        self.assertEqual(seghizzi["application_deadline_date"], "2027-04-20")

    def test_drafts_do_not_promote_conflicting_or_elapsed_dates(self):
        from content_engine.generate import eligible
        item = {"id":"sample","title":"Sample","source_url":"https://example.it","source_name":"Sample",
                "publisher_status":"official","review_status":"verified","publication_status":"published",
                "application_deadline_date":"2099-12-31"}
        self.assertTrue(eligible(item,"音乐机会"))
        self.assertFalse(eligible(dict(item,deadline_conflict=True),"音乐机会"))
        self.assertFalse(eligible(dict(item,application_deadline_date="2000-01-01"),"声乐大师班"))
        self.assertFalse(eligible(dict(item,registration_status="preview"),"声乐大师班"))

    def test_dataset_shape_and_unique_ids(self):
        self.assertIsInstance(DATA, dict)
        self.assertIsInstance(DATA.get("items"), list)
        ids = [item.get("id") for item in DATA["items"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(ids), 1)

    def test_records_match_schema_contract(self):
        required = set(SCHEMA["required"])
        properties = set(SCHEMA["properties"])
        for item in DATA["items"]:
            with self.subTest(opportunity=item.get("id")):
                self.assertTrue(required.issubset(item))
                self.assertFalse(set(item) - properties, "unexpected schema properties")
                self.assertIn(item["opportunity_type"], ALLOWED_TYPES)
                self.assertIn(item["publisher_status"], {"official", "third_party", "unknown"})
                self.assertIn(item["review_status"], {"pending_manual_review", "verified", "rejected"})
                self.assertIn(item["publication_status"], {"draft", "published", "archived"})
                self.assertTrue(item["title"].strip())
                self.assertTrue(item["title_zh"].strip())
                self.assertTrue(item["source_name"].strip())
                self.assertTrue(item["evidence"])

    def test_conservatory_admission_filters_use_explicit_official_text(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        styles = (ROOT / "styles.css").read_text(encoding="utf-8")
        self.assertIn('id="consLevelFilter"', html)
        self.assertIn('id="consAudienceFilter"', html)
        self.assertIn("consLevelFilter", APP)
        self.assertIn("consAudienceFilter", APP)
        self.assertIn("studenti internazionali", APP)
        self.assertIn("triennio", APP)
        self.assertIn("biennio", APP)
        self.assertIn("propedeutic", APP)
        self.assertIn(".cons-filter-label", styles)

    def test_published_records_must_be_verified_official(self):
        for item in DATA["items"]:
            if item["publication_status"] == "published":
                with self.subTest(opportunity=item["id"]):
                    self.assertEqual(item["review_status"], "verified")
                    self.assertEqual(item["publisher_status"], "official")

    def test_all_published_records_have_first_party_evidence(self):
        for item in DATA["items"]:
            if item["publication_status"] != "published":
                continue
            evidence_urls = {e["url"] for e in item["evidence"]}
            with self.subTest(opportunity=item["id"]):
                self.assertTrue(
                    item["announcement_url"] in evidence_urls
                    or item.get("official_pdf_url") in evidence_urls
                )
                for evidence in item["evidence"]:
                    self.assertTrue(evidence["excerpt"].strip())
                    self.assertTrue(evidence["url"].startswith("https://"))

    def test_dates_are_timezone_aware_and_chronological(self):
        for item in DATA["items"]:
            checked = parse_aware(item["checked_at"])
            if item.get("last_verified_at"):
                self.assertLessEqual(checked, parse_aware(item["last_verified_at"]))
            deadline = item.get("application_deadline_at")
            deadline_date = item.get("application_deadline_date")
            if deadline:
                self.assertGreater(parse_aware(deadline), checked)
            if deadline_date:
                self.assertGreaterEqual(date.fromisoformat(deadline_date), checked.astimezone(ZoneInfo("Europe/Rome")).date())
                self.assertIsNone(deadline)
            opened = item.get("application_open_at")
            if opened and deadline:
                self.assertLessEqual(parse_aware(opened), parse_aware(deadline))
            audition = item.get("audition_start_at")
            if audition and deadline:
                self.assertLess(parse_aware(deadline), parse_aware(audition))
            end = item.get("audition_end_at")
            if audition and end:
                self.assertLessEqual(parse_aware(audition), parse_aware(end))

    def test_urls_and_voice_types_are_valid(self):
        url_fields = ("source_url", "announcement_url", "application_url", "official_pdf_url")
        for item in DATA["items"]:
            with self.subTest(opportunity=item["id"]):
                for field in url_fields:
                    if item.get(field):
                        parsed = urlparse(item[field])
                        self.assertEqual(parsed.scheme, "https")
                        self.assertTrue(parsed.netloc)
                for voice in item.get("voice_types", []):
                    self.assertIn(voice, ALLOWED_VOICES)
                if "fee_eur" in item:
                    self.assertGreaterEqual(item["fee_eur"], 0)

    def test_frontend_loads_structured_data_and_applies_publication_gate(self):
        self.assertIn("data/opportunities.json", APP)
        self.assertIn("record.publication_status!=='published'", APP)
        self.assertIn("record.review_status!=='verified'", APP)
        self.assertIn("record.publisher_status!=='official'", APP)
        self.assertIn("Date.parse(deadline)<Date.now()", APP)
        self.assertIn("record.application_deadline_date", APP)
        self.assertIn("deadlineIsDateOnly:dateOnly", APP)
        self.assertIn("o.deadlineIsDateOnly?o.deadline>=today", APP)

    def test_chinese_titles_and_full_section_search_are_wired(self):
        self.assertIn("record.title_zh||record.title", APP)
        self.assertIn("o.originalTitle", APP)
        self.assertIn("c.requirements||[]", APP)
        self.assertIn("function currentDocs(list)", APP)
        self.assertIn("Math.max(...years)>=2026", APP)

    def test_opportunity_cards_show_notes_and_official_pdf_links(self):
        self.assertIn("record.notes", APP)
        self.assertIn("officialPdfUrl:record.official_pdf_url", APP)
        self.assertIn("o.officialPdfUrl", APP)
        self.assertIn("下载官方简章 PDF", APP)
        self.assertIn("const evidence=(record.evidence||[])", APP)
        self.assertIn("/^https:\\/\\//i.test(item.url)", APP)
        self.assertIn("publicExcerpt(item.excerpt).slice(0,320)", APP)
        self.assertIn("公告原文", APP)
        self.assertIn("读原文 ↗", APP)
        self.assertIn(".opportunity-evidence", (ROOT / "styles.css").read_text(encoding="utf-8"))

    def test_carlo_felice_2027_academy_is_one_consolidated_record(self):
        records = [item for item in DATA["items"]
                   if item.get("application_url") == "https://www.carlofelice.it/audizioni-e-concorsi/domanda-dammissione-accademia-alto-perfezionamento-per-cantanti-lirici-e-pianisti-accompagnatori-2027/"
                   and item.get("opportunity_type") == "young_artist"]
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record["id"], "carlofelice-academy-2027")
        self.assertEqual(record["audition_start_at"], "2027-01-10T00:00:00+01:00")
        self.assertEqual(record["audition_end_at"], "2027-01-11T23:59:00+01:00")
        self.assertIn("至少录取10名歌唱家", record["eligibility_summary"])
        self.assertIn("全日制", record["eligibility_summary"])

    def test_spoleto_81st_competition_uses_official_age_fee_deadline_and_dates(self):
        record = next(item for item in DATA["items"]
                      if item["id"] == "spoleto-81st-international-singing-competition-2027")
        self.assertEqual(record["publication_status"], expected_status(record))
        self.assertEqual(record["publisher_status"], "official")
        self.assertEqual(record["age_min"], 18)
        self.assertNotIn("age_max", record)  # Official sources disagree on the reference date.
        self.assertIn("2027 年 1 月 1 日", record["eligibility_summary"])
        self.assertIn("英文简章写的是 2 月 1 日", record["eligibility_summary"])
        self.assertEqual(record["fee_eur"], 100)
        self.assertEqual(record["application_deadline_at"], "2027-02-01T23:59:00+01:00")
        self.assertEqual(record["audition_start_at"], "2027-02-16T00:00:00+01:00")
        self.assertEqual(record["audition_end_at"], "2027-02-20T23:59:00+01:00")
        self.assertIn("100 份有效申请", record["eligibility_summary"])
        self.assertIn("非竞赛试唱", record["notes"])
        self.assertIn("2027 年 2 月 21 日举行", record["notes"])
        self.assertIn("报名费 €75", record["notes"])
        self.assertNotIn("免费", record["notes"])

    def test_teatro_massimo_contralto_exam_date_conflict_is_not_silently_published(self):
        record = next(item for item in DATA["items"]
                      if item["id"] == "teatro-massimo-2-contralti-2026")
        self.assertEqual(record["publication_status"], "archived")
        self.assertEqual(record["review_status"], "verified")
        self.assertNotIn("audition_start_at", record)
        self.assertIn("12月19日", record["notes"])
        self.assertIn("12月20日", record["notes"])
        self.assertTrue(record["official_pdf_url"].endswith("BandoSelezione_2Contralti_TM_2026.pdf"))

    def test_natural_language_search_is_kept_off_the_student_ui_until_ready(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertNotIn('placeholder="例如：30岁 男高音 免费 比赛"', html)
        self.assertNotIn('id="opportunityIntent"', html)
        self.assertIn("function parseOpportunityIntent(raw='')", APP)
        self.assertIn("function ageMatchesOpportunity(age,opportunity)", APP)
        self.assertIn("intent.voice", APP)
        self.assertIn("intent.type", APP)
        self.assertIn("intent.age", APP)
        self.assertIn("intent.free", APP)
        self.assertIn("terms.replace(/意大利/g,'italia')", APP)
        self.assertNotIn("fetch(", APP[APP.index("function parseOpportunityIntent"):APP.index("function renderCalls")])

    def test_open_calls_show_all_current_opportunities_and_keep_verification_freshness(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        styles = (ROOT / "styles.css").read_text(encoding="utf-8")
        render = APP[APP.index("function renderCalls"):APP.index("/* ---------- conservatories ---------- */")]
        self.assertNotIn('id="opportunityTypeFilter"', html)
        self.assertNotIn('id="opportunityVoiceFilter"', html)
        self.assertNotIn('id="opportunitySearch"', html)
        self.assertNotIn('id="opportunityCount"', html)
        self.assertNotIn("opportunityTypeFilter", APP)
        self.assertNotIn("opportunityVoiceFilter", APP)
        self.assertNotIn("opportunitySearch", APP)
        self.assertIn("box.innerHTML=current.length?current.map", render)
        self.assertNotIn("current.filter(", render)
        self.assertIn("contentUpdatedAt:record.content_updated_at||null", APP)
        self.assertIn("官方公告更新：", render)
        self.assertIn("${contentUpdateNote}${verificationDateNote(o.verificationCheckedAt)}", render)
        card = render.split('<article class="opportunity-card" id="record-', 1)[1].split("</article>", 1)[0]
        self.assertIn("${contentUpdateNote}", card)
        self.assertIn("${verificationDateNote(o.verificationCheckedAt)}", card)
        self.assertIn("verificationCheckedAt:record.last_verified_at||record.checked_at", APP)
        self.assertNotIn("contentUpdatedAt:record.last_verified_at", APP)
        self.assertNotIn("本站已超过 7 天未核对该公告", APP)
        disclosure = card.split('<details class="opportunity-evidence">', 1)[1].split('</details>', 1)[0]
        self.assertIn("${verificationDateNote(o.verificationCheckedAt)}", disclosure)
        self.assertIn("${sources", disclosure)
        self.assertIn("报名截止日期暂未公布", APP)
        self.assertIn(".opportunity-verified", styles)

    def test_verification_date_is_item_scoped_and_omits_invalid_values(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        helper = APP[APP.index("function verificationDateNote"):APP.index("function renderCalls")]
        self.assertIn("查阅于 ", helper)
        self.assertIn("value&&Number.isFinite(Date.parse(value))", helper)
        self.assertIn(":'';", helper)
        self.assertNotIn("查阅于 ", html)
        self.assertEqual(APP.count("查阅于 "), 2)

    def test_publisher_update_time_is_never_replaced_by_a_background_check(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("数据读取时间不是公告更新时间", APP)
        self.assertIn("data.content_updated_at||''", APP)
        self.assertNotIn("data.last_content_change", APP)
        self.assertIn("本站数据最近更新", APP)
        self.assertIn("非院校公告发布日期", APP)
        self.assertIn("deadlineIsDateOnly:true", APP)
        self.assertNotIn("${iso}T23:59:00+01:00", APP)
        self.assertIn("查阅于 ${esc(formatVerificationDate(item.checkedAt))}", APP)
        self.assertNotIn("核验时间：", APP)

    def test_published_records_have_an_application_or_official_pdf_link(self):
        for item in DATA.get("items", []):
            if item.get("publication_status") == "published":
                with self.subTest(opportunity=item.get("id")):
                    self.assertTrue(item.get("application_url") or item.get("official_pdf_url"))

    def test_application_and_pdf_links_are_https(self):
        for item in DATA.get("items", []):
            for field in ("application_url", "official_pdf_url"):
                value = item.get(field)
                if value:
                    with self.subTest(opportunity=item.get("id"), field=field):
                        self.assertTrue(value.startswith("https://"))



    def test_manual_conservatory_status_overrides_generated_status(self):
        self.assertIn("if(note&&['open','closed','unknown'].includes(note.status))item.manual_status=note.status;", APP)

    def test_newly_verified_italian_competitions_and_auditions_are_published(self):
        by_id = {item["id"]: item for item in DATA["items"]}
        expected = {
            "agora-lyric-world-competition-2027",
            "gaetano-zinetti-opera-singing-competition-2027",
            "umberto-borso-international-opera-singing-prize-2027",
            "amigdala-xvi-opera-singing-online-2027",
            "spoleto-libere-audizioni-2027",
            "carlofelice-choir-mezzosoprani-2027",
            "carlofelice-choir-tenors-2027",
            "carlofelice-choir-soprani-contralti-2027",
        }
        self.assertTrue(expected.issubset(by_id))
        for item_id in expected:
            item = by_id[item_id]
            with self.subTest(opportunity=item_id):
                self.assertEqual(item["publisher_status"], "official")
                self.assertEqual(item["review_status"], "verified")
                self.assertEqual(item["publication_status"], expected_status(item))
                self.assertTrue(item["application_url"].startswith("https://"))
                self.assertTrue(item["evidence"])


class MasterclassDateStatusTests(unittest.TestCase):
    def test_ended_masterclasses_are_archived(self):
        masterclasses = json.loads((ROOT / "data" / "masterclasses.json").read_text(encoding="utf-8"))
        today = date.fromisoformat(masterclasses["updated_at"][:10])
        for item in masterclasses["items"]:
            end_at = item.get("end_at") or item.get("start_at")
            if end_at and datetime.fromisoformat(end_at).date() < today:
                with self.subTest(masterclass=item.get("id")):
                    self.assertEqual(item["publication_status"], "archived")

    def test_undated_preview_masterclasses_are_counted_as_upcoming(self):
        self.assertIn("return !eventEnd||isCurrentOrUndated(eventEnd);", APP)
        self.assertIn('item.registration_status==="preview"', (ROOT / "masterclasses.html").read_text(encoding="utf-8"))

    def test_past_deadlines_are_archived_in_opportunity_data(self):
        today = date.fromisoformat(DATA["updated_at"][:10])
        for item in DATA["items"]:
            deadline = item.get("application_deadline_at") or item.get("application_deadline_date")
            if not deadline:
                continue
            parsed = datetime.fromisoformat(deadline.replace("Z", "+00:00")) if "T" in deadline else date.fromisoformat(deadline)
            is_past = parsed.date() < today if isinstance(parsed, datetime) else parsed < today
            if is_past:
                with self.subTest(opportunity=item.get("id")):
                    self.assertEqual(item["publication_status"], "archived")


if __name__ == "__main__":
    unittest.main()
