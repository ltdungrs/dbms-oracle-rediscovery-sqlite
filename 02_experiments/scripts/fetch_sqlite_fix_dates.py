# -*- coding: utf-8 -*-
"""Fetch the check-in date (UTC) of each SQLite candidate's fix check-in from https://www.sqlite.org/src/info/<hash>.
curl is used because python urllib rejects sqlite.org's certificate (see release_metadata/FETCH_LOG.txt); verification
is NOT disabled. Ticket-only references are fetched from /src/tktview and the ticket's latest change date is NOT used.
usage: python -I fetch_sqlite_fix_dates.py CANDIDATES_CSV OUT_CSV"""
import csv, hashlib, re, subprocess, sys, time

rows = [r for r in csv.DictReader(open(sys.argv[1], encoding="utf-8")) if r["dbms"] == "SQLite"]
out = []
for r in rows:
    if r["fix_reference_kind"] != "sqlite_checkin":
        out.append(dict(id=r["id"], fix_reference=r["fix_reference"], kind=r["fix_reference_kind"], url="", http="SKIP ticket-only",
                        fix_date_utc="", full_hash="", response_sha256=""))
        continue
    url = f"https://www.sqlite.org/src/info/{r['fix_reference']}"
    p = subprocess.run(["curl", "-s", "-w", "\n%{http_code}", url], capture_output=True)
    body, code = p.stdout.rsplit(b"\n", 1)
    html = body.decode("utf-8", "replace")
    m = re.search(r"Date:</th><td>.*?data-content=\"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)", html, re.S)
    fh = re.search(r'id="hash-ci">([0-9a-f<wbr>]+)</span>', html)
    out.append(dict(id=r["id"], fix_reference=r["fix_reference"], kind=r["fix_reference_kind"], url=url, http=code.decode(),
                    fix_date_utc=m.group(1) if m else "", full_hash=fh.group(1).replace("<wbr>", "") if fh else "",
                    response_sha256=hashlib.sha256(body).hexdigest()))
    print(r["id"], code.decode(), out[-1]["fix_date_utc"], flush=True)
    time.sleep(1)
w = csv.DictWriter(open(sys.argv[2], "w", newline="", encoding="utf-8"), fieldnames=list(out[0]), lineterminator="\n")
w.writeheader(); w.writerows(out)
