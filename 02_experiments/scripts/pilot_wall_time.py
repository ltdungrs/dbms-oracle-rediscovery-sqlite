# -*- coding: utf-8 -*-
"""F41 pilot: driver-log wall-time segments (stdout -> 03_derived/pilot/wall_time_stdout.txt). usage: python -I pilot_wall_time.py RAW/PILOT_20261202_driver.log"""
import datetime as d, sys
L=open(sys.argv[1],encoding="utf-8").read().splitlines()
t=lambda s: d.datetime.fromisoformat(s.split()[0].replace("Z","+00:00"))
starts=[l for l in L if " start power " in l]; fin=[l for l in L if "driver finished" in l]
for s in starts: print("driver start", s.split()[0])
for f in fin: print("driver end  ", f[:60])
a=t(next(l for l in L if l.startswith("2026-12-02T01:40:53"))); b=t(fin[-1])
r=t(next(l for l in L if l.startswith("2026-12-02T02:28:56"))); ab=t(next(l for l in L if "driver finished (ABORTED)" in l and l.startswith("2026-12-02T02:26")))
c1a=t(L[0]); c1b=t(next(l for l in L if "CELL_DONE PILOT_20261202_c1" in l))
print("c1 segment 01:26:54->CELL_DONE c1:", c1b-c1a, round((c1b-c1a).total_seconds()/3600,3),"h")
print("aborted c2 segment 01:40:53->02:26:28:", ab-a, round((ab-a).total_seconds()/3600,3),"h")
print("relaunch segment 02:28:56->04:00:54:", b-r, round((b-r).total_seconds()/3600,3),"h")
print("wall from 01:40:53 to final driver finished:", b-a, round((b-a).total_seconds()/3600,3),"h")
print("pilot compute wall (c1 + relaunch segment, excl. aborted):", (c1b-c1a)+(b-r), round(((c1b-c1a)+(b-r)).total_seconds()/3600,3),"h")
