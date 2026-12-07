# LOCKED PRE-REGISTRATION — F41 R4-A

> LOCKED 2026-12-02T07:15:36+07:00 by research-orchestrator, BEFORE any pilot/campaign data (02_experiments/raw/ contains no campaign data at lock time).
> Content below is byte-identical to preregistration_draft.md at lock time; sha256(draft UTF-8) = 988967322622d308a2b286f641e2c29b5024c21b744d441bf914bb7d14a1dbe3.
> Basis: scoop ruled PARTIAL-with-delta (01_literature/scoop_feature_041_r5.txt); user approved pilot 2026-12-02. Any later change = dated deviation entry, never an edit here.

---

# F41 — pre-registration DRAFT (R4-A, 2026-12-02; supersedes the r3 draft, which stays in git history)

STATUS: DRAFT, NOT LOCKED. To be LOCKED (committed with a dated "LOCKED <date>" header and the lock commit hash recorded
in 06_reviews/) once the scoop clears (01_literature/scoop_feature_041_r5.txt status changes from PENDING-SCOOP), and
BEFORE any pilot data exists. Scoop ruling 2026-12-02: PARTIAL (scoop_feature_041_r5.txt section 4) -> the scoop no
longer blocks the lock; the novelty framing is the sharpened delta of brief_R4A.md section 1a (non-crash logic bugs via
oracles, oracle-vs-oracle, comparability metric M6 against Madadi et al. FSE 2026). No pilot run may start before that lock commit. The user approved the downloads and the
pilot on 2026-12-02 (relayed by main); the pilot is HELD for the scoop. `protocol_lock.md` (2026-11-29) describes the old
T1+T2 design and is superseded by this file at lock time (dated deviation entry, section 8). Design source:
06_reviews/brief_R4A.md (admission_r4.md section 3, Option R4-A).

```
PRE-REGISTRATION DRAFT — F41-R4A
├── 1. Objects under test
│   ├── Tester: SQLancer at one pinned commit (hash written here at lock), MIT licence.
│   ├── Oracles: up to 3 logic oracles per DBMS as available at that commit (TLP-WHERE, NoREC, TLP-HAVING/aggregate where
│   │     supported). Exact per-DBMS list frozen here at lock. PQS excluded.
│   ├── Systems: SQLite and DuckDB, in-process via JDBC release jars from Maven Central; SHA256 manifest of every jar.
│   └── Ground truth: sqlancer/bugs bugs.json, SQLite/DuckDB logic-oracle bugs with status "fixed...". Bug-version =
│         (release that contains the bug, bug id). Admitted only if its test case gives the wrong result on the buggy
│         release jar and the correct result on the fixing release jar (scripted; every rejection logged with reason).
│
├── 2. Hypotheses (verbatim from admission_r4.md section 3, priors stated before any data)
│   ├── H-R1 (prior ~50 %, stated before data): among bug-versions rediscovered by >= 2 oracles, the oracle with the
│   │     lower RMST differs across bug-versions for >= 30 % of oracle pairs.
│   ├── H-R2 (prior ~50 %): a single-run comparison disagrees with the N=20 reference for >= 20 % of bug-versions.
│   └── Both outcomes are reported. Outcome A (H-R1/H-R2 hold): single/few-run DBMS logic-oracle comparisons are
│         unreliable (evaluation guidance with measured k). Outcome B (they fail): small-k comparisons suffice, with the
│         measured k and CIs (replication-style result).
│
├── 3. Operational definitions (frozen with the hypotheses)
│   ├── Run: one (bug-version, oracle, seed), --num-threads 1, budget tau = 1,800 s; event = first violation whose
│   │     minimised case fails on the buggy jar and passes on the fixing jar; otherwise right-censored at tau.
│   │     Unmatched violations logged as "other", never counted.
│   ├── RMST: restricted mean survival time at tau from the KM curve of the N = 20 runs of a cell.
│   ├── Reference order of an oracle pair on a bug-version: sign of the N=20 RMST difference; "significant" if the
│   │     95 % bootstrap CI (10,000 resamples, seed 41) excludes 0.
│   ├── H-R1 statistic (M5): among evaluable pairs (both oracles rediscover the bug-version in >= 1 run on >= 2
│   │     bug-versions), the share with a significant order in one direction on >= 1 bug-version and in the opposite
│   │     direction on >= 1 other bug-version. Supported iff M5 >= 0.30.
│   ├── k-run order: draw k of the 20 runs per oracle without replacement (2,000 draws per pair and bug-version,
│   │     numpy default_rng(41)); order = sign of the k-run RMST difference (k = 1: compare the two censored times).
│   ├── P_disagree(k) per (pair, bug-version) with a significant reference order = share of draws whose order differs.
│   ├── H-R2 statistic: mean over bug-versions of P_disagree(1) (averaged over that bug-version's pairs).
│   │     Supported iff >= 0.20. Primary: draws where both runs are censored (tie) are excluded from the denominator;
│   │     sensitivity: ties counted as disagreement. Both reported.
│   ├── k*_0.9: smallest k in 1..10 with 1 - P_disagree(k) >= 0.90 (per DBMS and pooled; "> 10" if none).
│   └── M6 (secondary, no hypothesis; comparability with Madadi et al. FSE 2026, 10.1145/3797112): mean split-half
│         reliability of the oracle ranking by N=20 RMST across random equal halves of the bug-versions (2,000 splits,
│         numpy default_rng(41)), agreement statistic as defined in that paper (formula transcribed and fixed in the
│         analysis script committed before lock), per DBMS and pooled.
│
├── 4. Seeds, N, budgets
│   ├── Seeds: SQLancer --random-seed from numpy default_rng(41) integers, list published at lock; seed i reused across
│   │     oracles (paired).
│   ├── Pilot: step 1 = replay all candidate bugs on buggy/fixing jars; step 2 = 10 runs x 30 min on 3 surviving cells
│   │     drawn by default_rng(41); cap 15 CPU-h, 3.75 h wall at 4 JVMs (06_reviews/brief_R4A_numbers_stdout.txt).
│   │     GO iff >= 6 bug-versions per DBMS pass step 1 AND >= 50 % of step-2 cells have >= 1 rediscovery in 30 min.
│   │     Pilot runs are NOT pooled into the full study.
│   └── Full study: 12 bug-versions (6 per DBMS) x 3 oracles x N = 20 x 30 min = 360 CPU-h (same stdout file).
│
├── 5. Stopping and resource rules
│   ├── At most 4 concurrent JVMs (8 when no other GPU/CPU job is running), affinity on assigned logical CPUs,
│   │     BELOW_NORMAL priority, -Xmx2g each.
│   ├── A run stops at tau or at the first matched rediscovery.
│   ├── Abort the campaign if free disk < 20 GB or CPU package temperature > 95 C for 5 min.
│   └── No interim significance looks; interim checks only for crash/infra failures.
│
├── 6. Analysis plan (python: lifelines, numpy, scipy; scripts dry-run on synthetic data and committed BEFORE lock)
│   ├── KM per cell with 95 % CI; RMST differences with bootstrap CI; log-rank within bug-version, Holm across
│   │     bug-versions (descriptive support for RQ3).
│   ├── P_disagree(k), k = 1..10, per DBMS and pooled, bootstrap CI over bug-versions; k*_0.9.
│   ├── H-R1 / H-R2 decisions exactly as section 3.
│   └── Exploratory only (no hypothesis): statements/s and DB-state size per 60 s window.
│
├── 7. Exclusion rules (by script, every exclusion logged)
│   ├── Run excluded if: JVM crash unrelated to the DBMS, host sleep detected (wall vs monotonic gap > 30 s), or jar
│   │     SHA256 mismatch. Re-run once with the same seed; a second failure is reported, not hidden.
│   └── Bug-version excluded if the ground-truth check in section 1 fails.
│
└── 8. Deviations: any change after lock is a dated deviation entry in this file's successor; no silent edits.
      Pre-lock changes (r3 -> R4-A, 2026-12-02): H1-H4 of r3 removed (C3/T1 withdrawn by kill-on-hit, H3 demoted to
      exploratory); H-R1/H-R2 added verbatim; N=20 and tau=30 min kept. Same day, after scoop r5 (PARTIAL): M6 added
      as a secondary comparability metric; no hypothesis or threshold changed.
```
