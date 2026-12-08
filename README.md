# Replication package: comparing DBMS logic-bug oracles by rediscovery of known SQLite bugs

Release tag `v1.1-emse-submission` of `https://github.com/ltdungrs/dbms-oracle-rediscovery-sqlite`. It accompanies a manuscript submitted to
*Empirical Software Engineering*. Authors: Dung Le Trung, Dat Lam Quoc, Truong Nguyen Xuan, Quang Le Nhut Thanh, Trung Lam Van, Loi Truong Nguyen Thang (FPT School of Business and Technology, FPT University, Vietnam).

The study ran three SQLancer test oracles (NoREC, TLP-WHERE, TLP-AGGREGATE) on nine known SQLite logic bugs: 27 bug-oracle
cells, 20 seeds per cell, 30 minutes per run, one laptop. The outcome is a negative result: rediscovery of the targeted bug
was sparse, and the registered hypotheses could not be tested or were not supported. This package holds the protocol, the
deviation log, the harness and analysis scripts, the raw run records and the derived numbers, tables and figures.

## Layout

| Path | Content |
|---|---|
| `02_experiments/preregistration_LOCKED.md`, `protocol_lock.md`, `preregistration_draft.md` | Protocol locked before data collection (kept in the project repository; not deposited at an external registry) |
| `02_experiments/DEVIATIONS.md` | Deviation log DV1 to DV5 and DV4-OPS-1, including the entries written after the data were seen |
| `02_experiments/scripts/` | Harness (`full_driver.py`, `run_campaign` helpers), matcher (`MatchReplay.java`), ground-truth scripts, analysis (`compute_metrics.py`, `full_dv4_analyze.py`), tables and figures |
| `02_experiments/ground_truth/`, `builds/`, `dv4/`, `pilot/` | Bug candidates, exclusions, version map, build check-ins and validation gates, applicability matrix, seeds |
| `02_experiments/raw/*.tar.xz` | One archive per raw run folder (34 archives including `02_experiments/smoke.tar.xz`, 77024 files, 1716.3 MB unpacked), each with `<folder>.files.sha256` |
| `02_experiments/raw/FULL_DV4_driver.log`, `_full_dv4_stdout.txt`, `FULL_DV4_launches.txt` | Driver logs of the full study cited by `DEVIATIONS.md` |
| `02_experiments/raw/FULL_DV4_quarantine.log` | One line per run folder that the driver set aside at start-up because it had no `DONE` marker (39 lines); the folders themselves are not included |
| `03_derived/full_dv4/` | `runs.csv`, `metrics.json`, tables (`.csv`, `.tex`), figures, analysis logs |
| `03_derived/pilot/`, `pilot_r6/`, `full_dv4_DRYRUN/` | Pilot, mini-pilot and dry-run outputs |
| `04_manuscript/derived_metrics.json`, `design_constants.yaml`, `05_build/derive_ids.py` | Aggregates quoted in the manuscript text and the script that computes them from `metrics.json` |
| `SHA256SUMS.txt`, `verify_package.py` | Checksums of every file in this repository |
| `OMITTED_FILES.tsv`, `refetch_third_party.py` | Files not redistributed, with their SHA256, and the script that regenerates the bug test cases |

Paths inside the scripts and documents refer to the layout of the authors' project folder; this package keeps the same
relative paths. Internal review notes, the literature collection and the manuscript sources are not part of the package.

## Verify and unpack

```
python -I verify_package.py      # every file against SHA256SUMS.txt
python -I unpack_raw.py          # unpack the raw run folders and check each file against <folder>.files.sha256
```

## Recompute the reported numbers

Python 3.11 (the authors used CPython 3.11.9 on Windows 11) with numpy, pandas, lifelines and matplotlib (versions in
`02_experiments/INSTALL_LOG.txt`). After unpacking:

```
python -I 02_experiments/scripts/compute_metrics.py all 03_derived/full_dv4      # runs.csv, metrics.json, tables/*.csv
python -I 02_experiments/scripts/build_tables.py 03_derived/full_dv4
python -I 02_experiments/scripts/generate_figures.py 03_derived/full_dv4
python -I 05_build/derive_ids.py                                                 # 04_manuscript/derived_metrics.json
```

`compute_metrics.py extract` reads the matcher verdicts stored next to each bug log (`*.match.json`); no JVM is needed.
It requires `03_derived/full_dv4/checksum_verification.json`, which is shipped as produced on the authors' machine.
Re-running the experiment itself needs the toolchain described in `02_experiments/INSTALL_LOG.txt` (Temurin JDK 21, Maven,
SQLancer at commit `a513c877`, sqlite-jdbc, SQLite builds from the check-ins in `02_experiments/builds/checkins.csv`);
those third-party binaries and sources are not redistributed here.

## Time zone and reproducibility

The run records hold two kinds of time stamps. The harness writes UTC: `cmd.json` has `start_wall` / `end_wall` in ISO 8601
with the offset `+00:00` and `start_wall_epoch` / `end_wall_epoch` in POSIX seconds. SQLancer writes the wall clock of the
measuring host without an offset: the `-- Time: yyyy/MM/dd HH:mm:ss` header of a bug log and the `[yyyy/MM/dd HH:mm:ss]`
progress lines of `stdout.log`. All runs were measured on one laptop set to UTC+07:00 (Asia/Ho_Chi_Minh, no daylight-saving
time). The time to an event is the bug-log stamp minus `start_wall_epoch`.

- From release v1.1 on, `02_experiments/scripts/event_time.py` converts every SQLancer stamp with the fixed recording offset
  UTC+07:00. No analysis script reads the time zone of the machine it runs on, and the results do not depend on it.
- The first release (tag `v1.0-emse-submission`) converted these stamps with the local zone of the analysing machine
  (`pilot_analyze.py`, `throughput_proxy.py`). It gave the numbers of the manuscript only on a machine set to UTC+07:00; in
  another zone every event time was shifted by whole hours and the scripts counted no event or wrong event times. The raw
  data were not affected. Use v1.1 or later to recompute.
- v1.1 changes no event, no event time and no value stored in v1.0's `metrics.json`. It adds the unrounded values next to the
  rounded ones (`*_raw` fields and columns), prints table cells rounded once from the unrounded values, and removes the CPU
  time from `metrics.json` so that the file is identical from run to run. `02_experiments/CHANGES_v1.1.md` lists every difference.

Checks that a reader can run after unpacking (no JVM; the second one runs the three commands above three times):

```
python -I 02_experiments/scripts/test_event_time.py                    # unit tests; scans the analysis scripts for local-time calls
python -I 02_experiments/scripts/event_time_reference_check.py         # every run folder: stamps fit the run only at UTC+07:00
python -I 02_experiments/scripts/tz_invariance_check.py <work_dir> --reference 03_derived/full_dv4
```

`tz_invariance_check.py` runs the analysis under `TZ=UTC0`, `TZ=ICT-7` (UTC+7) and `TZ=EST5` (UTC-5) into `<work_dir>` and compares
the SHA256 of `runs.csv`, `throughput_windows.csv`, `metrics.json`, every table and every figure across the three zones and
with the shipped files. On the authors' machine all files were identical. The unrounded `*_raw` values are printed with full
floating-point precision; on another platform or numpy version they may differ in the last digits, in which case compare the
rounded values.

## Checksums and redaction

Each raw run folder carries the `SHA256SUMS.txt` written at run time. Before packaging, the files of every folder were
re-hashed on the authors' working tree against that list: 76958 files listed in the 34 per-folder SHA256SUMS.txt, 76958 identical, 0 different, 0 listed but not in git.

Files that held local absolute paths, the user-home path or the host name of the authors' machine were redacted in this
package. The rules were applied to every text file, in this order (regular expressions on bytes):

| Rule | Pattern | Replacement |
|---|---|---|
| `F41_ROOT` | `(?:[A-Za-z]:\|/[a-z])(?:\\\\\|\\\|/)+CODE(?:\\\\\|\\\|/)+<repo-dir>(?:\\\\\|\\\|/)+specs_learning(?:\\\\\|\\\|/)+research_projects(?:\\\\\|\\\|/)+feature_041_sqlancer` | `<F41_ROOT>` |
| `REPO_ROOT` | `(?:[A-Za-z]:\|/[a-z])(?:\\\\\|\\\|/)+CODE(?:\\\\\|\\\|/)+<repo-dir>` | `<REPO_ROOT>` |
| `USER_HOME` | `(?:[A-Za-z]:\|/[a-z])(?:\\\\\|\\\|/)+Users(?:\\\\\|\\\|/)+[A-Za-z0-9._ -]{1,40}?(?=(?:\\\\\|\\\|/)+\|["\'\s;,)\]]\|$)` | `<USER_HOME>` |
| `UNIX_HOME` | `/home/[A-Za-z0-9._-]+` | `<USER_HOME>` |
| `HOST` | `LAPTOP-[A-Z0-9]{6,10}` | `<HOST>` |
| `REPO_NAME` | `<repo-dir>` | `<REPO>` |
| `USER` | `(?<![A-Za-z0-9])<user>(?![A-Za-z0-9])` | `<USER>` |
| `CODE_DIR` | `[A-Za-z]:(?:\\\\\|\\\|/)+CODE(?=(?:\\\\\|\\\|/)+)` | `<CODE_DIR>` |
| `OTHER_PROGRAM_PATH` | `[A-Za-z]:(?:\\\\\|\\\|/)+Programs(?:\\\\\|\\\|/)+[A-Za-z0-9._-]+` | `<LOCAL_PROGRAMS>` |
| `EMAIL` | `(?<![A-Za-z0-9._%+\-])[A-Za-z0-9][A-Za-z0-9._%+\-]{1,63}@[A-Za-z0-9][A-Za-z0-9\-]*(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,10}(?![A-Za-z0-9])` | `<EMAIL>` |

Consequences:

- 37349 of the 77024 archived raw files were changed by these rules (mostly `cmd.json`, `classpath.argfile`,
  `environment.json`, `README.txt`, `*.match.json`). For these files the SHA256 in the run-time `SHA256SUMS.txt` is the
  digest of the unredacted original and does not match the packaged file. `<folder>.files.sha256` lists, per file, the
  digest of the packaged file, a flag (`-` identical to the original, `R` redacted, `B` binary) and the digest of the
  original. Bug logs (`database*.log`), `events.jsonl`, `DONE` and `throughput.json` are affected only where a path occurred.
- `SHA256SUMS.txt` at the repository root holds the digests of the files as packaged.
- The SQLite database files written by SQLancer during the runs (`databases/*.db`) were never committed; their digests are in
  each folder's `LOCAL_ONLY_SHA256.txt`. Run folders set aside by the watchdog (`_quarantine*`, `_aborted*`) and runtime state
  files of the driver are not included; `DEVIATIONS.md` (DV4-OPS-1) describes them, and `02_experiments/raw/FULL_DV4_quarantine.log`
  lists the folders set aside at driver start-up.

## Third-party material

- The bug list `bugs.json` of https://github.com/sqlancer/bugs has no licence file (checked through the GitHub licence API on
  2026-12-07: HTTP 404). Its text is therefore not redistributed: the bug titles in `ground_truth/candidates.csv` and
  `exclusions.csv` and elsewhere are replaced by `<THIRD_PARTY_TITLE_OMITTED>`, and the test-case files
  (`ground_truth/replay/inputs/`, `builds/v_inputs/`) are omitted. Bugs are identified by their index in `bugs.json` at commit
  `7a1e9edc` and by the links to the SQLite tickets and check-ins. `python -I refetch_third_party.py [--titles]` downloads the
  pinned file, checks its SHA256 and regenerates the omitted test-case files, comparing them with `OMITTED_FILES.tsv`.
- Saved copies of third-party web pages and API responses (SQLite release chronology, DuckDB release list, Maven metadata)
  are omitted; the fetch logs give the URLs and the derived CSV files are included.
- The exploration of a second DBMS (`ground_truth/dbms2/`), which the study did not use, is omitted.
- SQLancer (MIT), SQLite (public domain), sqlite-jdbc (Apache-2.0) and the JDK are not redistributed. The SQL statements in
  the bug logs were generated by SQLancer on the authors' machine during this study.

212 omitted files are listed in `OMITTED_FILES.tsv` with size, SHA256 and reason.

## Licences

- Source code: MIT (`LICENSE`).
- Data, documents, derived tables and figures: CC BY 4.0 (`LICENSE-DATA`). No upstream licence constrains these files: they
  were produced by the authors' runs and scripts, and third-party text was removed as described above.

## Use of generative AI

A generative AI assistant (Claude, Anthropic) assisted with writing the harness and analysis scripts. It produced none of the
study's data: the run records come from the executions logged here, and every reported number is computed by the scripts in
this package from those records.
