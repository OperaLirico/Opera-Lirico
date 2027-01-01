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
        script = """
function currentRomeYear(){return Number(new Intl.DateTimeFormat('en',{timeZone:'Europe/Rome',year:'numeric'}).format(new Date()));}
""" + function_source + """
const year = currentRomeYear();
const samples = [
  [`${year-2}–${String(year-1).slice(-2)} admission notice`, true],
  [`${year-1}/${String(year).slice(-2)} ammissione`, true],
  [`${year}/${String(year+1).slice(-2)} admission`, false],
  [`${year-1}–${year+1} multi-year admission programme`, false],
  [`No new ${year} intake has been announced`, false],
  [`${year-1} admission deadline`, true]
];
samples.push([`${year - 1} admission deadline`, true]);
samples.push([`${year} admission`, false]);
samples.push([`${year}/${String(year + 1).slice(-2)} admission`, false]);
samples.push([`${year - 2}–${year - 1} admission`, true]);
console.log(JSON.stringify(samples.map(([text]) => isExpiredAcademicSnippet(text))));
"""
        result = subprocess.run(
            ["node", "-e", script],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            json.loads(result.stdout),
            [True, True, False, False, False, True, True, False, False, True],
        )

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
