# -*- coding: utf-8 -*-
"""F41 time reference of the SQLancer wall-clock stamps (release v1.1; replaces the host-zone conversion of v1.0).

Two kinds of time stamps exist in the raw run folders:
  1. Harness stamps (run_campaign.py / full_driver.py, Python): cmd.json start_wall / end_wall are ISO 8601 with the
     offset "+00:00" (UTC), and start_wall_epoch / end_wall_epoch are POSIX seconds (time.time(), zone-free).
  2. SQLancer stamps (JVM): the bug-log header "-- Time: yyyy/MM/dd HH:mm:ss" (sqlancer/common/log/
     LoggableFactory.java:27-29, new SimpleDateFormat("yyyy/MM/dd HH:mm:ss").format(new Date())) and the progress
     lines "[yyyy/MM/dd HH:mm:ss] Executed ..." of stdout.log (sqlancer/Main.java:869-870). SimpleDateFormat without
     an explicit zone prints the wall clock of the JVM default zone = the zone of the measuring host, and writes no
     offset. SQLancer commit a513c87781ed879e5aae6bc78f8b6c6056bd7a99.

All runs of this study (pilot, mini-pilot, full study) were measured on one laptop
whose clock zone was UTC+07:00 (Asia/Ho_Chi_Minh; Vietnam has no daylight-saving time, so the offset is constant).
The offset is not written in any single raw field; it is recovered from the data and checked for every run by
event_time_reference_check.py (read at UTC+h, the stamps of a run fall inside [start_wall_epoch, end_wall_epoch]
for h = 7 in every run folder and for no other whole-hour offset in any run folder).

Therefore a SQLancer stamp is converted with the FIXED recording offset below, never with the zone of the machine
that runs the analysis. No function of this module, and no analysis script of the package, reads the local zone
(no time.localtime / time.mktime / naive datetime.astimezone() / naive datetime.timestamp() / fromtimestamp without tz).
v1.0 used datetime.strptime(...).astimezone().timestamp(), which is the same number only on a UTC+7 host.

A new measurement on a host in another zone must set RECORDING_UTC_OFFSET_HOURS to that host's offset (and must not
span a daylight-saving change), or pass utc_offset_hours explicitly.
"""
import calendar
import time

RECORDING_UTC_OFFSET_HOURS = 7
STAMP_FORMAT = "%Y/%m/%d %H:%M:%S"


def recorded_epoch(stamp, utc_offset_hours=RECORDING_UTC_OFFSET_HOURS):
    """POSIX seconds of a SQLancer wall-clock stamp 'yyyy/MM/dd HH:mm:ss' written at UTC+utc_offset_hours.

    time.strptime only parses the fields; calendar.timegm reads them as UTC (pure arithmetic, no zone database, no
    TZ variable, no C-library local time). The result is a float holding an exact integer."""
    return float(calendar.timegm(time.strptime(stamp, STAMP_FORMAT)) - int(utc_offset_hours * 3600))
