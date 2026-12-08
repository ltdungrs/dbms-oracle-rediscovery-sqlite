# Changes from release v1.0 to v1.1

Scope: analysis scripts and derived files only. No run was repeated; no raw run record was changed. Each item names
the log that holds the evidence (all under `03_derived/full_dv4/logs/`).

```
v1.1
├── 1 Time reference of the SQLancer stamps (defect in v1.0)
│   ├── v1.0: pilot_analyze.local_epoch and throughput_proxy.local_epoch converted "yyyy/MM/dd HH:mm:ss" with the
│   │     local zone of the analysing machine. Correct only at UTC+07:00, the zone of the measuring laptop.
│   ├── v1.1: 02_experiments/scripts/event_time.py, fixed recording offset UTC+07:00; both helpers call it.
│   │     No analysis script reads the local zone (test_event_time.py, T5).
│   ├── Why UTC+07:00: event_time_reference_check_stdout.txt (every run folder; the stamps fit the run only at +7)
│   ├── Effect on the numbers: none. runs.csv and throughput_windows.csv are byte-identical to v1.0;
│   │     diff_metrics_v1.0_to_v1.1_stdout.txt reports no changed value in any field that v1.0 had.
│   └── Proof of zone independence: tz_invariance_check_stdout.txt (TZ = UTC0, ICT-7, EST5), test_event_time_stdout.txt
│
├── 2 Rounding in the generated tables
│   ├── v1.0 formatted some cells from values that were already rounded for metrics.json / the csv files.
│   ├── v1.1: compute_metrics.py writes the unrounded value next to every rounded one (<field>_raw in metrics.json,
│   │     <column>_raw in tables/*.csv); build_tables.py rounds once from the unrounded value, half away from zero.
│   └── Every changed cell, old -> new: table_cell_diff_v1.0_to_v1.1_stdout.txt
│
├── 3 Number format of the tables (one rule per kind of column; build_tables.py docstring)
│   ├── seconds 0 decimals; probabilities, M5 and gamma 3 decimals; CI bounds of P_disagree(k) 2 decimals
│   └── p-values 3 decimals, "<0.001" below 0.001 (v1.0 printed four significant digits, some in e-notation)
│
├── 4 Wording
│   ├── "registered primary" -> "pre-specified primary" in the notes of tab_03 and tab_04 and in the legend of
│   │     fig_03 (the protocol was locked in the project repository, not deposited at a registry)
│   └── fig_03: axis label and threshold label typeset as in the text; legend "(1 unit)" / "(2 units)"
│
├── 5 Repeatable files
│   ├── metrics.json no longer stores the CPU time of the analysis (meta.cpu_s_analyze removed; it is in the log)
│   ├── metrics.json meta gains event_time_reference and rounding
│   └── figure PDFs are written without a creation date
│
├── 6 Added files
│   ├── 02_experiments/raw/FULL_DV4_quarantine.log (list of the run folders set aside at driver start-up)
│   ├── 02_experiments/scripts/event_time.py, test_event_time.py, event_time_reference_check.py,
│   │     tz_invariance_check.py, full_dv4_diff_metrics_r3.py
│   └── this file
│
└── 7 Not changed
    ├── raw run folders, matcher verdicts, checksum_verification.json
    ├── every id and every pre-existing field of metrics.json; every pre-existing column of tables/*.csv
    └── fig_01, fig_02 and fig_E1 show the same content (PNG files byte-identical to v1.0)
```
