# -*- coding: utf-8 -*-
"""Reduce fetched release metadata to compact CSV tables (one row per release).

Inputs (fetched 2026-12-01 with curl, see ground_truth/release_metadata/FETCH_LOG.txt):
  sqlite_chronology.html   https://www.sqlite.org/chronology.html
  duckdb_releases_p*.json  https://api.github.com/repos/duckdb/duckdb/releases?per_page=100&page=N
Outputs: sqlite_releases.csv, duckdb_releases.csv (version, date, checkin_or_tag, prerelease)
"""
import csv
import glob
import json
import os
import re
import sys

ROW = re.compile(
    r"<tr><td[^>]*><a href='https://sqlite.org/src/timeline\?c=([0-9a-f]+)&y=ci'>(\d{4}-\d{2}-\d{2})</a></td>\s*"
    r"<td[^>]*data-sortkey='(\d+)'>(?:<a href=\"releaselog/[^\"]+\">)?([0-9.]+)(?:</a>)?</td>",
    re.S,
)


def sqlite_rows(html):
    rows = [dict(version=m.group(4), date=m.group(2), checkin_or_tag=m.group(1), prerelease=False)
            for m in ROW.finditer(html)]
    rows.sort(key=lambda r: (r["date"], [int(x) for x in r["version"].split(".")]))
    return rows


def duckdb_rows(pages):
    rows = []
    for p in pages:
        for rel in json.load(open(p, encoding="utf-8")):
            rows.append(dict(version=rel["tag_name"].lstrip("v"), date=(rel.get("published_at") or "")[:10],
                             checkin_or_tag=rel["tag_name"], prerelease=bool(rel.get("prerelease"))))
    rows.sort(key=lambda r: r["date"])
    return rows


def write(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["version", "date", "checkin_or_tag", "prerelease"], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main(meta_dir):
    s = sqlite_rows(open(os.path.join(meta_dir, "sqlite_chronology.html"), encoding="utf-8").read())
    d = duckdb_rows(sorted(glob.glob(os.path.join(meta_dir, "duckdb_releases_p*.json"))))
    write(os.path.join(meta_dir, "sqlite_releases.csv"), s)
    write(os.path.join(meta_dir, "duckdb_releases.csv"), d)
    print(f"sqlite releases: {len(s)} ({s[0]['version']} {s[0]['date']} .. {s[-1]['version']} {s[-1]['date']})")
    print(f"duckdb releases: {len(d)} ({d[0]['version']} {d[0]['date']} .. {d[-1]['version']} {d[-1]['date']}), "
          f"prerelease={sum(r['prerelease'] for r in d)}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "ground_truth",
                                                                "release_metadata"))
