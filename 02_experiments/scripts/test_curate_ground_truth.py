# -*- coding: utf-8 -*-
"""Tests for curate_ground_truth.py on a synthetic fixture shaped like sqlancer/bugs bugs.json (no real data)."""
import csv
import json
import os

import curate_ground_truth as cg

FIXTURE = [
    {"date": "2020-03-05", "dbms": "SQLite", "links": {"bugtracker": "https://www.sqlite.org/src/tktview?name=abc123def0"},
     "oracle": "NoREC", "reporter": "x", "status": "fixed", "test": ["SELECT 1;"], "title": "a"},
    {"date": "2020-03-06", "dbms": "SQLite", "links": ["https://www.sqlite.org/src/info/0123456789abcdef"],
     "oracle": "PQS", "reporter": "x", "status": "fixed (in documentation)", "test": [], "title": "b"},
    {"date": "2021-07-01", "dbms": "DuckDB", "links": {"bugtracker": "https://github.com/duckdb/duckdb/issues/2000",
                                                     "fix": "https://github.com/duckdb/duckdb/commit/abcdef1234"},
     "oracle": "TLP (WHERE)", "reporter": "x", "status": "fixed", "test": [], "title": "c"},
    {"date": "2021-07-02", "dbms": "DuckDB", "links": [], "oracle": "crash", "reporter": "x", "status": "fixed",
     "test": [], "title": "d"},
    {"date": "2021-07-03", "dbms": "SQLite", "links": [], "oracle": "hang", "reporter": "x", "status": "fixed",
     "test": [], "title": "e"},
    {"date": "2021-07-04", "dbms": "MySQL", "links": [], "oracle": "PQS", "reporter": "x", "status": "fixed",
     "test": [], "title": "f"},
    {"date": "2019-01-01", "dbms": "DuckDB", "links": [], "oracle": "TLP (HAVING)", "reporter": "x",
     "status": "fixed", "test": [], "title": "g"},
]


def _write_rel(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["version", "date", "checkin_or_tag", "prerelease"], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def test_curate_filters_and_parses(tmp_path):
    inp = tmp_path / "bugs.json"
    inp.write_text(json.dumps(FIXTURE), encoding="utf-8")
    srel, drel = tmp_path / "s.csv", tmp_path / "d.csv"
    _write_rel(srel, [dict(version="3.31.0", date="2020-01-22", checkin_or_tag="x", prerelease="False"),
                      dict(version="3.31.1", date="2020-01-27", checkin_or_tag="y", prerelease="False")])
    _write_rel(drel, [dict(version="0.2.7", date="2021-06-14", checkin_or_tag="v0.2.7", prerelease="False"),
                      dict(version="0.2.8", date="2021-07-01", checkin_or_tag="v0.2.8", prerelease="True")])
    rc = cg.main(["--input", str(inp), "--out-dir", str(tmp_path / "out"), "--sqlite-releases", str(srel),
                  "--duckdb-releases", str(drel)])
    assert rc == 0
    rows = list(csv.DictReader(open(tmp_path / "out" / "candidates.csv", encoding="utf-8")))
    assert [r["title"] for r in rows] == ["a", "c", "g"]
    a, c, g = rows
    assert a["fix_reference_kind"] == "sqlite_ticket" and a["fix_reference"] == "abc123def0"
    assert c["fix_reference_kind"] == "github_commit" and c["fix_reference"] == "duckdb/duckdb/abcdef1234"
    assert a["candidate_release"] == "3.31.1"
    assert c["candidate_release"] == "0.2.7"
    assert g["candidate_release"] == ""
    assert all(r["needs_version_mapping"] == "True" for r in rows)
    excl = list(csv.DictReader(open(tmp_path / "out" / "exclusions.csv", encoding="utf-8")))
    assert sorted(e["title"] for e in excl) == ["b", "d", "e"]


def test_schema_mismatch_returns_2(tmp_path):
    inp = tmp_path / "x.json"
    inp.write_text(json.dumps({"note": "n", "bugs": [], "counts": {}}), encoding="utf-8")
    assert cg.main(["--input", str(inp), "--out-dir", str(tmp_path / "o")]) == 2
    assert not os.path.exists(tmp_path / "o" / "candidates.csv")
