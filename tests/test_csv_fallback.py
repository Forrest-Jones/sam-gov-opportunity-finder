"""Public CSV extract fallback when SAM_API_KEY is missing."""
import csv
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import find_opportunities as fo  # noqa: E402


CSV_FIELDS = [
    "NoticeId", "Title", "Sol#", "Department/Ind.Agency", "PostedDate", "Type",
    "BaseType", "SetASideCode", "SetASide", "ResponseDeadLine", "NaicsCode",
    "ClassificationCode", "PopCity", "PopState", "Active", "Link", "Description",
]


def _write_extract(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def test_csv_row_maps_onto_the_api_shape():
    opp = fo.csv_row_to_opp({
        "NoticeId": "abc123",
        "Title": "Tax Preparation Support",
        "Sol#": "W123",
        "Type": "Solicitation",
        "BaseType": "Solicitation",
        "NaicsCode": "541213",
        "ClassificationCode": "R710",
        "SetASide": "Small Business Set Aside - Total",
        "SetASideCode": "SBA",
        "ResponseDeadLine": "2026-12-31T17:00:00-06:00",
        "PostedDate": "2026-12-21 13:58:41",
        "PopCity": "Houston",
        "PopState": "TX",
        "Link": "https://sam.gov/opp/abc123/view",
        "Description": "Prepare returns.",
        "Department/Ind.Agency": "DEPT OF DEFENSE",
    })
    assert opp["noticeId"] == "abc123"
    assert opp["naicsCode"] == "541213"
    assert opp["classificationCode"] == "R710"
    assert opp["typeOfSetAsideDescription"] == "Small Business Set Aside - Total"
    assert opp["placeOfPerformance"]["state"]["code"] == "TX"
    assert opp["description"] == "Prepare returns."
    assert opp["uiLink"].endswith("/view")


def test_csv_fetch_filters_naics_type_and_posted_window(tmp_path, monkeypatch):
    extract = tmp_path / "extract.csv"
    _write_extract(extract, [
        {
            "NoticeId": "keep1", "Title": "Tax help", "PostedDate": "2026-12-20 10:00:00",
            "Type": "Solicitation", "BaseType": "Solicitation",
            "SetASide": "Small Business Set Aside - Total",
            "ResponseDeadLine": "2027-01-15", "NaicsCode": "541213",
            "ClassificationCode": "R710", "PopCity": "Austin", "PopState": "TX",
            "Active": "Yes", "Link": "https://sam.gov/opp/keep1/view",
            "Description": "Need tax help",
        },
        {
            "NoticeId": "skip-naics", "Title": "Roofing", "PostedDate": "2026-12-20 10:00:00",
            "Type": "Solicitation", "NaicsCode": "238160", "ClassificationCode": "Z1AA",
            "PopState": "TX", "Link": "https://sam.gov/opp/skip-naics/view",
        },
        {
            "NoticeId": "skip-award", "Title": "Awarded tax", "PostedDate": "2026-12-20 10:00:00",
            "Type": "Award Notice", "NaicsCode": "541213",
            "Link": "https://sam.gov/opp/skip-award/view",
        },
        {
            "NoticeId": "skip-old", "Title": "Old tax", "PostedDate": "2026-01-01 10:00:00",
            "Type": "Solicitation", "NaicsCode": "541213",
            "Link": "https://sam.gov/opp/skip-old/view",
        },
    ])
    monkeypatch.setenv("SAM_CSV_PATH", str(extract))
    fo._CSV_ROWS = None
    matches = fo.fetch_from_csv("541213", "12/01/2026", "12/22/2026")
    ids = {opp["noticeId"] for opp in matches}
    assert ids == {"keep1"}
    fo._CSV_ROWS = None


def test_missing_key_does_not_block_description_text():
    text = fo.fetch_description({"description": "On-site roof replacement."}, None)
    assert text == "On-site roof replacement."
    assert fo.fetch_description({"description": "https://api.sam.gov/noticedesc"}, None) is None


def test_run_search_without_a_key_uses_the_csv(tmp_path, monkeypatch):
    extract = tmp_path / "extract.csv"
    _write_extract(extract, [{
        "NoticeId": "keep1",
        "Title": "Tax Preparation Support",
        "PostedDate": "2026-12-20 10:00:00",
        "Type": "Solicitation",
        "BaseType": "Solicitation",
        "SetASide": "Small Business Set Aside - Total",
        "ResponseDeadLine": "2027-01-20",
        "NaicsCode": "541213",
        "ClassificationCode": "R710",
        "PopCity": "Houston",
        "PopState": "TX",
        "Active": "Yes",
        "Link": "https://sam.gov/opp/keep1/view",
        "Description": "Prepare federal returns",
    }])
    monkeypatch.setenv("SAM_CSV_PATH", str(extract))
    monkeypatch.setattr(fo, "fetch", lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("API fetch should not run without a key")))
    fo._CSV_ROWS = None
    cfg = {
        "naics_codes": ["541213"],
        "posted_days": 90,
        "deadline_min": 7,
        "deadline_max": 60,
        "limit": 100,
        "max_retries": 1,
        "held_certs": ["small_business"],
        "include_restricted": False,
        "include_expired": False,
        "include_supplies": False,
        "db_path": str(tmp_path / "state.sqlite3"),
        "drafts_dir": str(tmp_path / "drafts"),
        "draft_min_score": 4,
        "generate_drafts": False,
        "send_email": True,
        "always_email": True,
        "from_email": None,
        "app_password": None,
        "keywords": ["tax"],
        "priority_psc": {"R710"},
        "home_states": {"TX"},
        "digest_top_n": 2,
        "profile": "services",
    }
    logs = []
    result = fo.run_search(cfg, None, log=logs.append)
    assert result["ranked"]
    assert result["ranked"][0][2]["noticeId"] == "keep1"
    assert result["emailed"] is False
    assert any("CSV" in line for line in logs)
    assert any("Email digest skipped" in line for line in logs)
    fo._CSV_ROWS = None


def test_amendments_of_the_same_solicitation_collapse_to_one():
    older = {
        "noticeId": "old",
        "solicitationNumber": "W912QR27BA006",
        "title": "Vo-Tech renovation",
        "postedDate": "2026-12-01",
    }
    newer = {
        "noticeId": "new",
        "solicitationNumber": "W912QR27BA006",
        "title": "Vo-Tech renovation",
        "postedDate": "2026-12-18",
    }
    other = {
        "noticeId": "other",
        "solicitationNumber": "OTHER",
        "title": "Different job",
        "postedDate": "2026-12-18",
    }
    collapsed = fo.collapse_duplicate_solicitations({
        "old": older, "new": newer, "other": other,
    })
    assert set(collapsed) == {"new", "other"}


def test_digest_file_records_the_source(tmp_path):
    path = tmp_path / "digest.md"
    opp = {
        "noticeId": "keep1",
        "title": "Tax Preparation Support",
        "type": "Solicitation",
        "naicsCode": "541213",
        "classificationCode": "R710",
        "typeOfSetAsideDescription": "Small Business Set Aside - Total",
        "responseDeadLine": "2027-01-20",
        "uiLink": "https://sam.gov/opp/keep1/view",
        "placeOfPerformance": {"city": {"name": "Houston"}, "state": {"code": "TX"}},
    }
    fo.write_digest_file(
        str(path),
        [(6, "keyword match", opp)],
        {"new_ones": [(6, "keyword match", opp)], "emailed": False, "descriptions": {}},
        "services",
        2,
        "public SAM.gov Contract Opportunities CSV extract (no API key)",
    )
    text = path.read_text()
    assert "Tax Preparation Support" in text
    assert "CSV extract" in text
    assert "Email sent: no" in text
