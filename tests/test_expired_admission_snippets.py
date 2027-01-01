import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ExpiredAdmissionSnippetTests(unittest.TestCase):
    def test_academic_year_boundaries_and_multi_year_programmes(self):
        app = (ROOT / "app.js").read_text(encoding="utf-8")
        start = app.index("function isExpiredAcademicSnippet(text){")
        end = app.index("\nfunction visibleCurrentLines", start)
        function_source = app[start:end]
        # Retain all original expectations on both sides of the actual Rome rollover.
        script = """
let today;
function romeTodayDate(){return today;}
function currentRomeYear(){return Number(today.slice(0,4));}
""" + function_source + """
function check(date){
today=date;
const samples = [
  ["2024–25 admission notice", true],
  ["2025/26 ammissione", true],
  ["2026/27 admission", false],
  ["2025–2027 multi-year admission programme", false],
  ["No new 2026 intake has been announced", false],
  ["2025 admission deadline", true]
];
const year = currentRomeYear();
samples.push([`${year - 1} admission deadline`, true]);
samples.push([`${year} admission`, false]);
samples.push([`${year}/${String(year + 1).slice(-2)} admission`, false]);
samples.push([`${year - 2}–${year - 1} admission`, true]);
return samples.map(([text]) => isExpiredAcademicSnippet(text));
}
console.log(JSON.stringify(['2026-12-31','2027-01-01'].map(check)));
"""
        result = subprocess.run(
            ["node", "-e", script],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            json.loads(result.stdout),
            [[True, True, False, False, False, True, True, False, False, True]] * 2,
        )

    def test_programme_context_and_current_dates_use_separate_evidence(self):
        app = (ROOT / "app.js").read_text(encoding="utf-8")
        def section(first, last):
            return app[app.index(first):app.index(last, app.index(first))]
        script = """
let today = "2027-01-01";
function currentRomeYear(){return Number(today.slice(0,4));}
function romeTodayDate(){return today;}
""" + section("const MONTHS=", "function zhDate") + section(
            "function currentOrFutureAcademicDate", "function countdown"
        ) + section("function isExpiredAcademicSnippet", "function pickDocs") + section(
            "function academicDates", "function consLine"
        ) + """
const assert=require("node:assert/strict");
const prior="Risultati Esami di Ammissione A.A. 2026/2027 – AGGIORNATI AL 13/10/2026";
const current="A.A. 2026/27 iscrizione entro il 10 gennaio 2027";
const file="/uploads/2026/06/bando_2026-27.pdf";
assert.deepEqual(currentDocs([file,"/uploads/2025-26.pdf","/2026/news.pdf"]),[file]);
assert.deepEqual(visibleCurrentLines([prior,current,"2027-01-10", "2026/27 学年 2026 年 8 月 7 日截止"]),[current,"2027-01-10"]);
assert.deepEqual(academicDates({exam_dates:[prior],deadline_lines:[current]}),{deadline:"2027-01-10",exam:""});
assert.deepEqual(academicDates({zh:{x:["尚未公布，往年为 2026 年 9 月 3 日"],d:["2027 年 1 月 5 日"]}}),
  {exam:"",deadline:"2027-01-05"});
for(let year=2027;year<2032;year++){
  today=year+"-01-01";
  assert.equal(isExpiredAcademicSnippet((year-1)+"/"+year+" admission"),false);
  assert.equal(isExpiredAcademicSnippet((year-1)+" admission"),true);
  assert.equal(isExpiredAcademicSnippet((year-2)+"–"+year+" programme"),false);
  today=year+"-11-01";
  assert.equal(isExpiredAcademicSnippet((year-1)+"/"+year+" admission"),true);
}
"""
        subprocess.run(["node", "-e", script], check=True)

    def test_expired_translated_iso_dates_are_not_promoted_to_current_exam_dates(self):
        app = (ROOT / "app.js").read_text(encoding="utf-8")
        start = app.index("function currentOrFutureAcademicDate(value){")
        end = app.index("\nfunction countdown", start)
        helper_source = app[start:end]
        script = """
function currentRomeYear(){return Number(new Intl.DateTimeFormat('en',{timeZone:'Europe/Rome',year:'numeric'}).format(new Date()));}
""" + helper_source + """
const year = currentRomeYear();
console.log(JSON.stringify({year,dates:[
  currentOrFutureAcademicDate(`${year - 1}-03-29`),
  currentOrFutureAcademicDate(`${year}-12-15`),
  currentOrFutureAcademicDate('not-a-date')
]}));
"""
        result = subprocess.run(
            ["node", "-e", script], check=True, capture_output=True, text=True
        )
        result_data = json.loads(result.stdout)
        self.assertEqual(result_data["dates"], ["", f"{result_data['year']}-12-15", ""])


if __name__ == "__main__":
    unittest.main()
