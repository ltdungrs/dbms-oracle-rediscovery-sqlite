F41 DV4 analysis DRY-RUN (runbook S3; DEVIATIONS.md DV4 item 7). LABEL: DRY-RUN — NOT CITABLE, NOT DATA.
Purpose: prove scripts/full_dv4_analyze.py runs end to end before any full-study analysis. No significance look at full-study data.
pilot_minipilot_cells/  run on the 3 committed mini-pilot cells (raw/MINIPILOT_R6_20261202_c1..c3), --no-judge.
                        Cross-check: events and RMST of the 3 cells equal 03_derived/pilot_r6/metrics.json (0451 NoREC 0/1800.0,
                        0201 TLP-WHERE 6/1270.0, 0309 TLP-AGGREGATE 8/1004.0). H-R1/H-R2: no unit has 2 oracles -> not testable (expected).
synthetic/              27 synthetic cells (exponential times, numpy default_rng(20261202)), n_boot 1000 instead of the locked
                        10,000 (speed); exercises H-R1 (M5), H-R2 (P_disagree(k), k*_0.9), applicable-only vs all-cells scopes.
m6_formula_scan_stdout.txt  M6 is NOT implemented: the Madadi et al. FSE 2026 agreement formula, which prereg s3 says was fixed
                        in an analysis script before lock, is not found in any tracked .py; the single hit (06_reviews/r5/prob_r5.py line 4) is the investor blocker label "B5+M6", not a formula (open item for research-producer).
