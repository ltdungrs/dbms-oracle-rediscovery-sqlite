# F41 — deviations from the LOCKED pre-registration (19e009cc)

preregistration_LOCKED.md is never edited. Each entry below is dated, committed on its own, and written BEFORE the data it
governs exists.

```
DEVIATIONS — F41-R4A
└── DV1 (2026-12-02, research-worker; user decision option (a) relayed by main 2026-12-02; written and committed
    │    BEFORE any pilot data — 02_experiments/raw/ holds no campaign file at this commit)
    ├── 1. Primary design becomes SQLite-only
    │   ├── Reason: DuckDB has 0 replayable bug-versions. Every DuckDB candidate in bugs.json predates the first
    │   │     public duckdb_jdbc jar on Maven Central (0.1.8); on the 6 jars 0.1.8-0.2.3 the 7 DuckDB tests whose
    │   │     outcome changes give 6 DIFFERENT-CAUSE + 1 UNDETERMINED and 0 CONFIRMED.
    │   │     Evidence: commits 77c7d2db (replay) and 7757ec2d (direction check);
    │   │     ground_truth/replay/direction_check.csv, direction_check_stdout_2026-12-02.txt.
    │   ├── Prereg section 1 "Systems: SQLite and DuckDB" -> SQLite only. Every "per DBMS and pooled" statistic
    │   │     (k*_0.9, P_disagree(k), M6) is computed for SQLite only; "pooled" equals SQLite.
    │   └── A second DBMS (option c) is being evaluated separately (ground_truth/dbms2/, another worker). It can
    │         enter the design only through a further dated deviation entry committed before any of its data.
    │
    ├── 2. GO rule, step 1 ("≥ 6 bug-versions per DBMS pass step 1")
    │   ├── Applied to SQLite only. Step 1 = the replay + direction check already run (77c7d2db, 7757ec2d), read as
    │   │     "admitted bug-version" = verdict CONFIRMED (wrong result on the buggy-candidate jar, correct on the
    │   │     fixed-candidate jar) and oracle != PQS (prereg excludes PQS).
    │   ├── Count: 20 CONFIRMED non-PQS SQLite pairs = 19 distinct tests (sqlb-0156 is byte-identical to sqlb-0155
    │   │     on the same jar pair and is collapsed into sqlb-0155). Reporting oracle of the 19: NoREC 16,
    │   │     TLP-aggregate 2, TLP-DISTINCT 1 (stdout of scripts/pilot_select_cells.py). 19 ≥ 6 -> step-1 criterion
    │   │     met for SQLite. The DuckDB clause is not applicable (DBMS removed by item 1), not "passed".
    │   └── The full-study size (locked: 12 bug-versions, 6 per DBMS) is NOT changed here; its SQLite-only form is
    │         left to a separate dated deviation before any full-study run, after the pilot verdict.
    │
    ├── 3. Oracles that remain comparable
    │   ├── Run oracles for sqlite3, frozen in scripts/run_campaign.py ORACLE_ARGS (commit bc44b4fa, before any pilot
    │   │     data): NoREC (--oracle NoREC), TLP-WHERE (--oracle WHERE), TLP-AGGREGATE (--oracle AGGREGATE). PQS
    │   │     excluded per prereg. TLP-DISTINCT is NOT a run oracle, so sqlb-0451 can only be rediscovered by the
    │   │     three oracles above.
    │   ├── Imbalance: 16 of 19 bug-versions were reported by NoREC, 2 by TLP-aggregate, 0 by TLP-WHERE. The
    │   │     oracle-vs-oracle comparison is NoREC vs TLP (WHERE, AGGREGATE) on bugs mostly found by NoREC.
    │   └── Consequence for H-R1 (power): with one DBMS there are only 3 oracle pairs (was 6). An oracle pair is
    │         evaluable only if both oracles rediscover >= 2 common bug-versions; with so few TLP-reported bugs some or
    │         all TLP pairs may be non-evaluable. M5 granularity becomes 1/3 or 1/2: "M5 >= 0.30" is met by a single
    │         flipping pair, so H-R1 is fragile and has low power. This is reported as a limitation; the threshold
    │         is NOT changed. If fewer than 1 pair is evaluable, H-R1 is reported as not testable (not as failed).
    │
    ├── 4. Readings of ambiguous locked text, fixed now (before pilot data)
    │   ├── Cell = (bug-version, oracle) on the bug-version's buggy-candidate jar (brief_R4A.md: "surviving (bug-version
    │   │     x oracle) cells"). Universe = 19 bug-versions x 3 oracles = 57 cells, sorted by (bug id, oracle name).
    │   │     Draw = numpy default_rng(41).choice(57, size=3, replace=False), kept in draw order
    │   │     (scripts/pilot_select_cells.py; numpy 2.4.6). Result: indices [36, 53, 47] =
    │   │       c1 sqlb-0198-457edffc5a x NoREC      on sqlite-jdbc 3.30.1 (fixing jar 3.31.1)
    │   │       c2 sqlb-0309-0963392c57 x TLP-WHERE  on sqlite-jdbc 3.31.1 (fixing jar 3.32.3.2)
    │   │       c3 sqlb-0257-3fad4d5efb x TLP-WHERE  on sqlite-jdbc 3.30.1 (fixing jar 3.31.1)
    │   ├── Seeds: the locked text says the seed list is "published at lock"; it was not. Pilot seeds =
    │   │     numpy default_rng(41).integers(1, 2**31 - 1, size=10) (fresh generator instance), the same 10 seeds in
    │   │     every cell (paired): 1426227163, 2049023890, 1779849301, 1649121606, 1520472979, 270520119, 545861647,
    │   │     1775943390, 717035210, 1823368392. Pilot runs are not pooled into the full study (unchanged).
    │   ├── Matcher (prereg section 3 "event"): a bug log is an event iff its logged oracle check (NoREC
    │   │     optimized/unoptimized counts, TLP-WHERE original vs partitions, TLP-AGGREGATE original vs metamorphic,
    │   │     with SQLancer a513c877's own comparison rules) shows the violation when its logged statements are
    │   │     replayed in a fresh file database on the buggy-candidate jar AND does not show it on the fixing jar
    │   │     (scripts/sqlancer_matcher.py + MatchReplay.java). Deviations inside this reading:
    │   │     (a) the UNREDUCED logged case is replayed (the harness does not enable SQLancer's reducer), not a
    │   │         minimised case;
    │   │     (b) granularity is the jar bracket: violations of different bugs fixed between the same two jars are
    │   │         indistinguishable, so an "event" means "a discrepancy fixed within this bug-version's jar bracket",
    │   │         not "this exact bug id" — cells on the same jar pair and oracle share their event definition;
    │   │     (c) logs without an oracle mismatch block (unexpected-error / crash logs) are "other", never events;
    │   │         replay statement errors are tolerated (SQLancer also logs statements that failed).
    │   │     Validation before the pilot (not data): on the 16 committed SMOKE bug logs (3.28.0, NoREC, seed 1;
    │   │     fixing jar 3.30.1 used only for this check) the matcher gave 4 MATCHED, 10 NOT_FIXED, 2 OTHER_NONLOGIC.
    │   ├── Event time = the bug log's "-- Time:" line (local clock, 1 s resolution) minus the run's start wall clock
    │   │     (cmd.json), matcher ON (a run stops at the first MATCHED log, prereg section 5). Bug logs not yet judged
    │   │     when the run stopped are judged afterwards by the same matcher; the event is the earliest MATCHED
    │   │     "-- Time:". No event -> censored at tau = 1,800 s.
    │   └── Pilot GO clause 2: "cell has >= 1 rediscovery in 30 min" = at least one of its 10 runs has an event at
    │         <= 1,800 s. GO iff >= 50 % of the 3 cells (i.e. >= 2) satisfy it, together with item 2.
    │
    ├── 5. Execution (resource rules unchanged in substance)
    │   ├── 30 runs, at most 4 concurrent SQLancer JVMs (-Xmx2g, --num-threads 1, ActiveProcessorCount=1), all pinned to
    │   │     logical CPUs 8-11, BELOW_NORMAL; matcher JVMs pinned to the same 4 CPUs (CPU footprint stays 4 logical
    │   │     CPUs; other workers share the host). Runs are queued cell by cell (c1, c2, c3; seeds within a cell in
    │   │     random.Random(41) order) so each cell is committed as soon as it finishes; one raw/<run_id>/ per cell.
    │   ├── Abort if the laptop is on battery (checked before every run and every 30 s), free disk < 20 GB, or a
    │   │     host-sleep gap is detected (run excluded and re-run once). CPU temperature is not readable without admin
    │   │     rights on this host; the > 95 C rule is not monitored (limitation, recorded here).
    │   └── SQLancer scratch databases (databases/*.db) and pruned *-cur.log stay local, listed with sha256 in each
    │         raw README.txt; bug logs, matcher sidecars, cmd/events/stdout/stderr are committed.
    │
    └── 6. Unchanged: hypotheses H-R1/H-R2 and their priors, all thresholds (M5 >= 0.30, P_disagree(1) >= 0.20,
          k*_0.9 at 0.90, GO 50 %), all metric definitions (RMST, bootstrap 10,000 / seed 41, 2,000 draws, M6),
          tau = 1,800 s, N = 20, exclusion rules, and "pilot runs are NOT pooled into the full study".
```

```
DEVIATIONS — F41-R4A (continued)
└── DV2 (2026-12-02, research-worker; user approved the CockroachDB download 2026-12-02, relayed by main; written and
    │    committed BEFORE any CockroachDB replay output exists — ground_truth/dbms2/ holds no crdb replay file at this commit)
    ├── 1. CockroachDB is added as the candidate second DBMS (amends DV1 item 1, option c)
    │   ├── Reason: DuckDB has 0 replayable bug-versions (DV1 item 1). TiDB is borderline: 6 of 12 pre-stated pairs
    │   │     differ, only 2 strictly direction-confirmed (commit f31a5969, ground_truth/dbms2/tidb_replay_results.csv),
    │   │     below the >= 6 needed. CockroachDB has 12 fixed logic-oracle bugs in bugs.json @7a1e9edc (NoREC 5, TLP 6,
    │   │     PQS 1 -> 11 non-PQS) and a SQLancer a513c877 provider (sqlancer/cockroachdb).
    │   └── Builds: 6 official linux-amd64 tgz from binaries.cockroachdb.com (v20.1.0-alpha.20200123, -beta.1, -beta.2,
    │         -beta.4, -rc.1, v20.1.1; 435,613,723 bytes total, sha256 in INSTALL_LOG.txt), run single-node, insecure,
    │         127.0.0.1 only, under the already-installed WSL2 Ubuntu-24.04, from tools/crdb/ (gitignored).
    │
    ├── 2. Pre-stated buggy/fixed pairs (ground_truth/dbms2/crdb_pairs_prestated.csv, scripts/dbms2_crdb_pairs.py,
    │   │     committed before this entry and before any binary was run)
    │   ├── Rule: buggy = the latest release of the 6 that does NOT contain the fix; fixed = the next release of the 6,
    │   │     which DOES contain it. Containment verified per pair by the master merge commit's tag list (github.com
    │   │     branch_commits) or, for release-20.1 backports, the backport PR number in the GitHub compare API commit
    │   │     messages buggy...fixed. 12/12 pairs verified (11 non-PQS).
    │   ├── Pairs: 260, 266, 268, 269 (NoREC) alpha.20200123 -> beta.1; 276 (NoREC) beta.2 -> beta.4;
    │   │     298 (TLP aggregate), 307 (TLP HAVING), 359 (TLP aggregate), 295 (PQS, replayed but never counted)
    │   │     beta.4 -> rc.1; 358, 366, 377 (TLP WHERE) rc.1 -> v20.1.1.
    │   └── Departures from the TiDB rule (f31a5969): the buggy candidate is chosen by fix absence, not by "tagged before
    │         the report date" (for 260-269 and 358/366/377 the buggy build is tagged a few days AFTER the report but
    │         verifiably lacks the fix); 298's bugs.json fix link (#46494) is a CLOSED PR, the merged equivalent #46456
    │         (same title) is used.
    │
    ├── 3. Replay + direction check (mirrors the SQLite method, 77c7d2db / 7757ec2d)
    │   ├── Inputs: bugs.json 'test' with the server normalisation of scripts/dbms2_build_inputs.py (trailing ';' and a
    │   │     trailing '-- ...' comment removed; comment-only lines dropped); nothing else changed.
    │   ├── One server at a time, a FRESH store directory per (bug, release); statements run through
    │   │     scripts/ReplayServer.java (postgresql-42.5.1 JDBC, sslmode=disable, user root), then the server is stopped
    │   │     cleanly (cockroach quit / SIGTERM) and the store deleted.
    │   ├── REPLAY_DIFFERENTIAL = per-statement outcome signature differs between the buggy and fixed build.
    │   ├── Direction verdict per differential pair = the predicate logic of scripts/direction_check.py unchanged
    │   │     (CONFIRMED / REVERSED / DIFFERENT-CAUSE / UNDETERMINED), with the reporter annotation of each original
    │   │     test line attached to the statement on that line.
    │   └── Identical tests on the same pair are collapsed (as sqlb-0156 into sqlb-0155 in DV1).
    │
    └── 4. GO rule for CockroachDB (prereg GO step 1, "≥ 6 bug-versions per DBMS")
        ├── CockroachDB enters the design only if >= 6 DISTINCT non-PQS bug-versions are CONFIRMED by item 3.
        │     Otherwise it stays out and the primary design remains SQLite-only (DV1 item 1); the count is reported
        │     either way.
        ├── If it enters, its run oracles, cells and seeds are frozen in a further dated entry before any CockroachDB
        │     campaign data; the SQLite pilot (DV1 items 4-5) and its GO verdict are not affected by this entry.
        └── Unchanged: everything listed in DV1 item 6.
```

```
DEVIATIONS — F41-R4A (continued)
└── DV3 (2026-12-02, research-producer; user option A relayed by main 2026-12-02: fix investor r5 blockers B5/M6/M5
    │    (06_reviews/investor_round5.md, f65e2b14) before round 6. Written and committed ALONE, BEFORE any data under
    │    these definitions: no parent/fix check-in build, no relabel output, no mini-pilot run exists at this commit.
    │    Counts: 06_reviews/r6/units_r6_stdout.txt; sizes: 06_reviews/r6/downloads_r6_stdout.txt (commit b0e51c02))
    ├── 1. B5 — the event gets bug-level identity
    │   ├── 1.1 Options evaluated on this laptop (Windows 11, JDK 21, SQLancer a513c877, WSL2 Ubuntu-24.04)
    │   │   ├── (i) per-bug parent/fix check-in builds of SQLite. Feasible. Facts checked 2026-12-02: WSL has gcc 13.3
    │   │   │     and make, but no tclsh and no Windows cross compiler; no gcc/cl on Windows. The SQLancer JVM stays on
    │   │   │     the Windows JDK, so each build is a Windows DLL cross-compiled in WSL with mingw-w64, loaded by
    │   │   │     sqlite-jdbc through its custom-library system properties (org.sqlite.lib.path / org.sqlite.lib.name;
    │   │   │     the worker confirms the names in SQLiteJDBCLoader of each run jar before the first build). JNI glue
    │   │   │     = NativeDB.c (+ NativeDB.h from javac -h) and the compile flags of the sqlite-jdbc Makefile at the
    │   │   │     git tag equal to the run jar (3.28.0, 3.30.1, 3.31.1). Source per check-in = fossil tarball from
    │   │   │     sqlite.org with exclusions (HEAD on check-in f898d04c: full 10,930,725 B; ex=test/* 4,704,309 B;
    │   │   │     ex=test/*,ext/lsm1/*,ext/fts5/test/*,doc/*,art/*,autoconf/*,mptest/* 3,790,126 B). Builds: 20
    │   │   │     check-in pairs (19 tests; 0155/0156 share one test, two fix check-ins) + 3 release check-ins = 43.
    │   │   │     Time per build 4 min = ESTIMATE (amalgamation via tclsh + mingw -O2 compile), measured on the first
    │   │   │     pair before the batch; 43 builds ~2.9 h, one heavy job at a time.
    │   │   └── (ii) per-bug signature matcher. Needs no download, but alone it is not credible: campaign logs are
    │   │         UNREDUCED (DV1 4(a)); the SQLancer flag --use-reducer is "EXPERIMENTAL ... Implemented for TLP WHERE
    │   │         and NoREC only" (smoke/sqlancer_help_a513c877/main_help.txt l.142-144), so AGGREGATE/HAVING logs
    │   │         cannot be reduced; and the 19 minimal known tests are not drawn from the log distribution, so a
    │   │         false-match rate measured only on them does not bound the error on campaign logs. Ground-truth labels
    │   │         for real logs exist only through (i).
    │   ├── 1.2 Decision: (i) PRIMARY for SQLite (identity by construction: the SUT is the build just before the fix
    │   │     and the discriminator is the single fix check-in). (ii) SECONDARY, used only to carry identity to
    │   │     CockroachDB, and accepted only if it passes item 1.5 against (i)-labelled SQLite logs. CockroachDB
    │   │     per-commit builds are not pursued (Go/Bazel toolchain, multi-GB; availability of 2020 per-commit binaries
    │   │     not verified).
    │   ├── 1.3 Definitions under (i)
    │   │   ├── Identity unit u = one distinct known SQLite test t_u (19 candidates) with fix check-in F_u
    │   │   │     (candidates.csv fix_reference, full hash in sqlite_fix_dates.csv) and P_u = primary parent of F_u
    │   │   │     read from https://www.sqlite.org/src/info/<F_u> (page sha256 recorded).
    │   │   ├── Builds B(P_u), B(F_u): amalgamation generated from the check-in tree, compiled with the run-jar tag
    │   │   │     flags + NativeDB.c into one DLL; sha256 manifest of every tarball and DLL; tools/ stays gitignored.
    │   │   ├── V0 toolchain fidelity (precondition): the release check-ins of 3.28.0, 3.30.1 and 3.31.1 built the same
    │   │   │     way must reproduce, on all 19 known tests, the per-statement outcome signatures of the release jars
    │   │   │     (replay/replay_results.csv). A mismatch means a build-configuration error: fix and repeat; no V1 or
    │   │   │     run before V0 passes.
    │   │   ├── V1 identity: t_u replayed on B(P_u) and B(F_u), verdict by scripts/direction_check.py unchanged; u is
    │   │   │     admitted iff CONFIRMED. 0155/0156: the one test is checked on both pairs (90f7c477..., c7da1c01...);
    │   │   │     admitted iff CONFIRMED on exactly one pair, else excluded as unidentifiable.
    │   │   ├── V2 discrimination (false-match rate of (i) on the known tests): every admitted t_i on every admitted
    │   │   │     pair j != i (all brackets). Off-diagonal CONFIRMED = false match; rate = count / (n(n-1)) with Wilson
    │   │   │     95 % CI. Units linked by any off-diagonal CONFIRMED are merged into one unit (lowest id kept) before
    │   │   │     selection. Threshold: rate <= 0.05, else the (i) event is not bug-specific -> NO-GO (item 4).
    │   │   ├── Run SUT: a cell (u, oracle) runs SQLancer on B(P_u), not on the release jar. Event = first bug log whose
    │   │   │     logged oracle check (MatchReplay, DV1 item 4 unchanged) shows the violation on B(P_u) and not on
    │   │   │     B(F_u). Unreduced replay, event time from "-- Time:", "other" logs, early stop at the first event:
    │   │   │     all as DV1 item 4.
    │   │   └── Relabel of the existing pilot logs (instrument validation, NOT campaign data, never pooled): the 41
    │   │         judged pilot logs (33 MATCHED + 8 NOT_FIXED, downloads_r6_stdout.txt) are replayed on every admitted
    │   │         pair of their bracket; (i)-label = the one unit whose pair confirms, "other" (none) or "multi" (> 1).
    │   │         Reported: share of pilot first events attributed to the cell's own unit (c1 0198, c2 0309, c3 0257).
    │   │         Descriptive, no threshold.
    │   ├── 1.4 (ii) signature matcher, fixed now; its script is committed before it is applied to any log
    │   │   ├── F(text) = set of features from a fixed tokenizer: SQL keywords (uppercased, from the SQLancer
    │   │   │     sqlite3/cockroachdb grammar keyword lists at a513c877), function names (identifier followed by "("),
    │   │   │     operators, COLLATE <name>, CAST target type, column type names, DDL properties (WITHOUT ROWID,
    │   │   │     UNIQUE, PRIMARY KEY, INDEX, partial-index WHERE, VIEW, generated column, CHECK, DEFAULT). Literals,
    │   │   │     numbers, table and column names are dropped.
    │   │   ├── Signature sigma_u = F(t_u) (the whole minimal test in bugs.json).
    │   │   ├── For a bracket-level MATCHED log l (DV1 matcher on the bracket's release binaries): F(l) = F(all CREATE
    │   │   │     statements in l + the failing oracle query). l is assigned to u iff sigma_u is a subset of F(l) and u
    │   │   │     is in l's bracket; if several qualify, the unique one with the largest |sigma_u|; a tie = AMBIGUOUS;
    │   │   │     none = UNASSIGNED. AMBIGUOUS and UNASSIGNED are never events.
    │   │   └── One attempt only: no tuning after the validation set is seen; a revised matcher needs a new dated entry
    │   │         and a fresh labelled set.
    │   └── 1.5 (ii) acceptance, measured BEFORE any CockroachDB run
    │       ├── Labelled set L = SQLite bracket-level MATCHED logs of the pilot (33) and of the mini-pilot (its logs are
    │       │     also judged on the bracket's release jars), each labelled by (i) as in item 1.3.
    │       ├── precision = correct / assigned; false-match rate FMR = 1 - precision; recall = correct / (logs whose
    │       │     (i)-label is exactly one unit of the bracket).
    │       ├── Accept iff ALL: n_assigned >= 20; FMR <= 0.10 AND its Wilson 95 % upper bound <= 0.25; recall >= 0.50;
    │       │     known-test check (each known test of a multi-unit bracket treated as a log): >= 90 % correct over the
    │       │     19 SQLite tests and 0 wrong assignments over CRDB 0260, 0266, 0268, 0366, 0377 and TiDB 0318, 0351.
    │       └── Accepted -> CockroachDB enters (item 2). Not accepted -> CockroachDB stays out, the design is SQLite-only
    │             (DV1 item 1) and the CRDB replay is reported as ground-truth evidence only (no CRDB runs).
    │
    ├── 2. M6 — cell = (identity unit, oracle); duplicates removed; counts in independent units
    │   ├── Locked "12 bug-versions (6 per DBMS) x 3 oracles x N = 20" is replaced. Under the old bracket event each
    │   │     DBMS had 3 units (SQLite 5/11/3, CRDB 3/1/2), so >= 9 of 18 locked cells per DBMS were duplicates (0.50).
    │   ├── SQLite: 9 units = 3 per bracket (A 3.28.0->3.30.1, B 3.30.1->3.31.1, C 3.31.1->3.32.3.2), drawn after
    │   │     V1/V2 from the admitted units sorted by id with numpy default_rng(41).choice(..., 3, replace=False) per
    │   │     bracket in the order A, B, C; C has exactly 3 candidates (0308, 0309, 0451) and gives all admitted ones.
    │   │     A bracket with < 3 admitted units gives all of them and the shortfall is filled by the same draw from B,
    │   │     then A. 27 cells x N = 20 = 540 runs. One parent build per unit -> 0 duplicated (SUT, oracle, seed)
    │   │     triples; seeds paired across the 3 oracles within a unit as locked. Seed list = default_rng(41).integers
    │   │     (1, 2**31 - 1, size=20) on a fresh generator, published in the selection stdout before any run.
    │   ├── CockroachDB (only if item 1.5 accepts): 6 identity units (0260, 0266, 0268 NoREC; 0307 TLP-HAVING;
    │   │     0366, 0377 TLP-WHERE); run oracles NOREC, WHERE, HAVING (CockroachDBOracleFactory at a513c877); runs per
    │   │     (bracket, oracle, seed) = 3 x 3 x 20 = 180, always to tau (units are scored post hoc, so no early stop);
    │   │     18 analysed cells; units of one bracket share runs, so CRDB inference is clustered by bracket (bootstrap
    │   │     over the 3 brackets; the CRDB independent n is 3 clusters, stated as such).
    │   ├── Eligibility / GO step 1 in independent units: SQLite enters confirmatory analysis iff >= 6 admitted units
    │   │     remain after V1 and the V2 merges (19 candidates). CRDB per-DBMS statistics iff item 1.5 accepts AND
    │   │     all 6 identity units stand (any exclusion makes CRDB descriptive only).
    │   └── Pooled statistics only when both DBMSs enter, combining per-DBMS estimates with equal weight per DBMS
    │         (not per cell).
    │
    ├── 3. M5 — TLP-rich units by a pre-stated rule; H-R1 fallback
    │   ├── (a) every admitted SQLite unit reported by a TLP-family oracle enters the selection (all of bracket C);
    │   │     (b) the CRDB TLP units 0307, 0366, 0377 enter with CockroachDB; (c) TiDB units enter only if strictly
    │   │     direction-CONFIRMED under the f31a5969 rule (0318, 0351 only) AND item 1.5 accepts with 0 wrong on them
    │   │     AND CockroachDB entered AND the user approves the extra ~18.3 h (06_reviews/cost_r6.md); even then TiDB
    │   │     is an exploratory supplement only (2 units, one buggy build), never in per-DBMS or pooled tests.
    │   ├── TLP-reported share: SQLite 3/19 = 0.158 in the pool -> 3/9 = 0.333 in the design; CRDB 3/6.
    │   └── H-R1: evaluable-pair definition unchanged. A DBMS with fewer than 2 evaluable oracle pairs (of 3) gets H-R1
    │         reported per-DBMS DESCRIPTIVE (per-unit RMST order with CIs, no M5 decision). A pooled M5 decision is made
    │         only if both DBMSs entered and >= 2 pooled pairs are evaluable; threshold M5 >= 0.30 unchanged; no
    │         qualifying DBMS -> "not testable" (not "failed"), as DV1 item 3.
    │
    ├── 4. Mini-pilot (decides GO for the full study; not pooled)
    │   ├── Preconditions: V0 passed, V1/V2 done, the 9 units drawn (item 2).
    │   ├── 3 cells, one per SQLite oracle: NoREC, TLP-WHERE, TLP-AGGREGATE. Units drawn with default_rng(41) after the
    │   │     selection, distinct: AGGREGATE from the admitted bracket-C units, then NoREC and TLP-WHERE from the
    │   │     remaining selected units. SUT, event and stop as item 1.3.
    │   ├── 10 runs per cell, tau = 1,800 s, the 10 DV1 pilot seeds, <= 4 JVMs, DV1 item 5 resource rules, one heavy
    │   │     job at a time, abort below 4 GB free RAM.
    │   ├── Wall (06_reviews/r6/cost_r6_stdout.txt): 1.6 h pilot pattern / 3.3 h central (bug-level event halves the
    │   │     gap to tau) / 4.3 h cap if all censored. This exceeds the investor's 1.5-2.5 h because TLP-AGGREGATE is
    │   │     unpiloted; 10 runs are kept to keep the locked GO resolution.
    │   ├── GO iff ALL: G1 >= 6 admitted SQLite units after V1 and V2 merges; G2 V2 off-diagonal false-match rate
    │   │     <= 0.05; G3 >= 2 of the 3 cells have >= 1 bug-level event at <= 1,800 s.
    │   ├── NO-GO: G1 or G2 fails -> bug identity is not achievable; reported to the user (investor r5 rule:
    │   │     DO-NOT-INVEST FINAL). G3 fails -> bug-level rediscovery is too rare at tau; no change of tau without a new
    │   │     dated entry and a user decision.
    │   └── After the mini-pilot: item 1.5 decides CockroachDB entry, and cost_r6.md is recomputed with the measured
    │         per-oracle run means before any full-study run.
    │
    ├── 5. m3 (temperature not monitored): proxy added. statements/s per 60 s window is logged per run (already
    │     exploratory); a run is flagged if throughput stays < 50 % of its own first-5-minute median for >= 5
    │     consecutive windows; flagged runs are re-run once with the same seed (extends prereg section 7).
    │
    ├── 6. Downloads needed for (i) (total > 200 MB -> user approval BEFORE fetching; nothing fetched yet)
    │   ├── WSL apt (Ubuntu 24.04 archive, apt-cache Size): gcc-mingw-w64-x86-64-posix 35.4 MB,
    │   │     gcc-mingw-w64-x86-64-posix-runtime 14.0 MB, binutils-mingw-w64-x86-64 6.1 MB, mingw-w64-x86-64-dev
    │   │     3.8 MB, tcl8.6 + libtcl8.6 1.0 MB -> 60.3 MB (about 322 MB installed in WSL).
    │   ├── sqlite.org fossil tarballs, 43 check-ins x 3.79 MB = 163.0 MB (fallback ex=test/* only: 202.3 MB).
    │   ├── sqlite-jdbc sources at tags 3.28.0 / 3.30.1 / 3.31.1 (NativeDB.c, Java sources, Makefile): < 1 MB.
    │   └── Total 224.3 MB (263.6 MB with the fallback); largest single item 35.4 MB.
    │
    └── 7. Unchanged: H-R1/H-R2 and their priors, all thresholds (M5 >= 0.30, P_disagree(1) >= 0.20, k*_0.9 at 0.90,
          GO 50 %), metric definitions (RMST, bootstrap 10,000 / seed 41, 2,000 draws, M6), tau = 1,800 s, N = 20,
          exclusion rules (extended only by item 5), "pilot runs are NOT pooled into the full study".
```

```
DEVIATIONS — F41-R4A (continued)
└── DV4 (2026-12-02, research-producer; user decision 2026-12-02 relayed by main: "ĐỒNG Ý 1. Làm DV4 rồi chạy đầy đủ chỉ
    │    với SQLite, nhắm EMSE". Implements investor round 6 section 6 (06_reviews/investor_round6.md, 958d572b).
    │    Written and committed ALONE, BEFORE any full-study data: no run under this entry exists at this commit.
    │    Derived numbers: dv4/full_study_seeds_dv4_stdout.txt, dv4/applicability_matrix_dv4_stdout.txt,
    │    06_reviews/full_study_eta_stdout.txt)
    ├── 1. B6 — H-R1 counts efficiency flips only; applicability matrix pre-listed
    │   ├── (a) Comparable unit for an oracle pair (o1, o2): both cells are APPLICABLE in the matrix of (b) AND each of
    │   │     o1, o2 has >= 1 bug-level event in its 20 runs on that unit. Only comparable units carry an order for H-R1.
    │   │     Evaluable pair = >= 2 comparable units. M5 = share of evaluable pairs with a significant order (95 %
    │   │     bootstrap CI of the RMST difference excludes 0; 10,000 resamples, seed 41, as locked) in one direction on
    │   │     >= 1 comparable unit and in the opposite direction on >= 1 other comparable unit. Threshold M5 >= 0.30
    │   │     unchanged.
    │   ├── (b) Applicability matrix (scripts/dv4_applicability.py -> dv4/applicability_matrix_dv4.csv). Source rule:
    │   │     Rigger & Su, NoREC, ESEC/FSE 2020 (arXiv 2007.08292) s3.4: "Our approach does neither directly apply to
    │   │     DISTINCT clauses nor to queries that compute results over multiple records such as aggregate as well as
    │   │     window functions". (unit, NoREC) is NOT-APPLICABLE iff the unit was not reported by NoREC AND an annotated
    │   │     statement of its known test uses DISTINCT / GROUP BY / an aggregate / a window / a set-semantics compound
    │   │     (UNION, INTERSECT, EXCEPT without ALL). Result: 3 of 27 cells NOT-APPLICABLE = NoREC x {0308 GROUP BY,
    │   │     0309 aggregate, 0451 UNION}. No TLP cell is pre-listed (no verified TLP applicability source was read).
    │   │     Units with both oracles applicable: NoREC-WHERE 6, NoREC-AGGREGATE 6, WHERE-AGGREGATE 9.
    │   ├── (c) NOT-APPLICABLE cells are still run (the design stays a full 9 x 3 cross) and are reported in a separate
    │   │     applicability table (events / 20, RMST), never as an order, a flip or an H-R2 reference order. An
    │   │     APPLICABLE cell with 0 events is reported in the same table as "applicable, not rediscovered at tau".
    │   ├── (d) H-R1 decision: SQLite is the only DBMS (item 5), so DV3 item 3's "pooled M5 decision only if both DBMSs
    │   │     entered" is replaced by: an M5 decision is made on SQLite iff >= 2 of the 3 pairs are evaluable under (a);
    │   │     otherwise H-R1 is "not testable" (not "failed") and the per-unit RMST orders with CIs are reported
    │   │     descriptively.
    │   └── (e) H-R2, k*_0.9 and M6: primary = computed over APPLICABLE cells only (pairs on units where both oracles are
    │         applicable); the locked computation over all cells is reported as a sensitivity analysis. Thresholds
    │         unchanged (P_disagree(1) >= 0.20, 0.90).
    │
    ├── 2. M8 — fresh full-study seeds, disjoint from every pilot seed (replaces the DV3 item 2 seed list)
    │   ├── Rule (scripts/dv4_seeds.py): rng = numpy.random.default_rng(20261202) (recorded master seed); draw
    │   │     rng.integers(1, 2**31 - 1) one at a time; skip a value already used or published; keep the first 20.
    │   │     Forbidden set = every seed in every cmd.json under raw/ (incl. _aborted_*), smoke/, pilot/ (72 files,
    │   │     11 distinct seeds) UNION the 10 DV1 pilot seeds UNION the 20 DV3 full-study seeds = 21 values. The
    │   │     script asserts 20 distinct kept values and 0 overlap with the forbidden set (stdout: overlap 0, skipped 0).
    │   ├── Seeds (index 1..20): 272451034, 811612006, 1533971507, 342842432, 1960627063, 164152500, 1094673918,
    │   │     1751407374, 348866114, 791589506, 1926129943, 982537750, 1469747191, 6981687, 1832759994, 1568107517,
    │   │     604413400, 1148200433, 372107943, 1025870353 (dv4/full_study_seeds_dv4.json; numpy 2.2.6).
    │   └── Paired as locked: seed index i is the same for the 3 oracles of a unit and for all 9 units. No full-study run
    │         re-uses a mini-pilot (B(P_u), oracle, seed) triple. Pilot and mini-pilot runs are not pooled (unchanged).
    │
    ├── 3. M10 — throughput proxy: DV3 item 5 breach recorded; IMPLEMENTED (with a pre-stated fallback)
    │   ├── Breach: the mini-pilot (raw/MINIPILOT_R6_20261202_*) ran with --print-progress-information false
    │   │     (scripts/run_campaign.py argv); every run's stdout.log is 0 bytes, so DV3 item 5 was not applied to any of
    │   │     its 30 runs. The mini-pilot GO (G1-G3) does not depend on item 5; the breach is reported in the paper.
    │   ├── Measured: the driver passes --print-progress-information true. The worker reads the progress line format and
    │   │     interval in SQLancer a513c877 source (file and line recorded in the smoke README) and parses, per run,
    │   │     the cumulative executed-query counter from stdout.log. Series = queries/s per 60 s window from run start.
    │   ├── Threshold (DV3 item 5, unchanged): a run is FLAGGED if its window throughput is < 50 % of the median of its
    │   │     windows 1-5 for >= 5 consecutive windows. Runs that end before 10 complete windows cannot be flagged
    │   │     (stated, counted).
    │   ├── Action: the driver computes the flag when a run ends; a flagged run is re-run once with the same seed at the
    │   │     end of its cell's queue. Primary analysis uses the re-run; the flagged original stays in raw/ and enters a
    │   │     sensitivity analysis; a re-run flagged again is kept, listed and reported, not hidden. Flag counts per cell
    │   │     are reported.
    │   ├── Smoke test BEFORE the full run (not data, never pooled): one 900 s run, matcher off, seed 1, on B(P_0127) x
    │   │     NoREC; pass iff stdout.log is non-empty, >= 14 windows are parsed, and the flag function returns a value.
    │   │     Output committed under smoke/SMOKE_DV4_throughput/.
    │   └── Fallback, fixed now: if the smoke fails after one fix attempt, item 5 is DROPPED for the full study by this
    │         entry (no further deviation needed) and thermal throttling / host contention is a named threat to
    │         validity (CPU temperature is unreadable without admin rights, DV1 item 5). The outcome is committed before
    │         the first full-study run.
    │
    ├── 4. M9 — G3 read correctly: the mini-pilot GO passed G3 at the minimum, 2 of 3 cells, and only 2 cells were
    │     informative. The NoREC cell landed on 0451, NOT-APPLICABLE under item 1(b) (0/10 events, RMST 1,800 s by design;
    │     scripts/dv3_select.py draws NoREC "from remaining selected units", which included bracket C). NoREC bug-level
    │     rediscovery on A/B units is therefore UNMEASURED before the full study. No unit-choice rule is needed: the full
    │     study crosses every unit with every oracle.
    │
    ├── 5. Scope — SQLite only (user decision 2026-12-02)
    │   ├── CockroachDB is DEFERRED: DV3 item 1.5 (signature-matcher acceptance) is not run and no CockroachDB campaign
    │   │     is run; DV2/DV3 CRDB items stay pre-registered but inactive. The TiDB supplement (DV3 3(c)) is deferred too.
    │   ├── Every "per DBMS and pooled" statistic = SQLite (as DV1 item 1). One DBMS is a named limitation of the paper
    │   │     (external validity; investor r6 m4). Re-activating CockroachDB needs a new dated entry, a user decision and
    │   │     the DV3 1.5 result committed before any CockroachDB run.
    │   └── The CockroachDB replay (DV2) is reported as ground-truth evidence only.
    │
    ├── 6. Full-study design (replaces prereg 4 "Full study" and DV3 item 2 for SQLite)
    │   ├── 9 identity units (DV3 selection, pilot/minipilot_r6_cells.json): A 0127, 0135, 0137; B 0158, 0170, 0201;
    │   │     C 0308, 0309, 0451. 3 oracles (NoREC, TLP-WHERE, TLP-AGGREGATE; ORACLE_ARGS bc44b4fa). 27 cells x N = 20 =
    │   │     540 runs. SUT = B(P_u), discriminator = B(F_u), from the existing DV3 builds (builds/build_results.jsonl,
    │   │     41 builds; load probe 41/41 in builds/validation_gates_stdout.txt). No rebuild.
    │   ├── tau = 1,800 s; early stop at the first bug-level event (DV3 1.3); event time and matcher as DV1 item 4 / DV3
    │   │     1.3; censored at tau otherwise.
    │   ├── Execution: <= 4 JVMs on logical CPUs 8-11, BELOW_NORMAL, -Xmx2g, one heavy job at a time on the host, abort
    │   │     under 4 GB free RAM, on battery, or under 20 GB free disk; host-sleep gap -> run excluded and re-run once
    │   │     (prereg 7). Cell order = random.Random(41).shuffle of the 27 cells sorted by (unit, oracle); seeds within a
    │   │     cell in index order. One raw/FULL_DV4_<unit>_<oracle>/ per cell, committed when the cell completes.
    │   └── Wall time ESTIMATE (06_reviews/full_study_eta_stdout.txt, mini-pilot walls, utilisation 0.844, x1.05):
    │         central 63.8 h, optimistic 45.4 h, worst 74.9 h, bound 84.6 h.
    │
    ├── 7. Analysis plan = preregistration_LOCKED.md s3 and s6 as amended by DV1 items 1, 3, 4; DV3 items 1.3, 2 (SQLite
    │     part), 3 (SQLite part), 5; and DV4 items 1-3 and 6. Scripts (survival.py and the analysis script) are run on
    │     synthetic data and committed before the first full-study analysis; no interim significance looks.
    │
    └── 8. Unchanged: H-R1/H-R2 wording and priors, all thresholds (M5 >= 0.30, P_disagree(1) >= 0.20, k*_0.9 at 0.90),
          RMST, bootstrap 10,000 / seed 41, 2,000 draws, M6 definition, tau, N = 20, exclusion rules (as extended by
          DV3 item 5 and item 3 here), "pilot runs are NOT pooled into the full study".
```

```
DEVIATIONS — F41-R4A (continued)
└── DV4-OPS-1 (2026-12-04, research-orchestrator, OPERATIONAL ONLY; producer review requested in NEEDS_USER.md)
    │    Scope: how the DV4 full-study driver schedules runs under RAM pressure. Applies to every run STARTED by a
    │    driver launched after the commit that adds this entry (first such driver start: see raw/FULL_DV4_driver.log,
    │    "start pid ... RAM control" line, 2026-12-04). Runs DONE before that are untouched.
    ├── 1. Why (evidence: 06_reviews/full_dv4_ram_rootcause_stdout.txt, 02_experiments/scripts/memory_root_cause.py)
    │   ├── The "free RAM < 4 GB -> kill all campaign JVMs and exit" guard (item 6 "Execution" above) fired 5 times
    │   │     (2026-12-03 06:40, 19:50, 22:19, 23:31, 23:45 UTC), each time discarding 4 in-flight runs; the old
    │   │     watchdog cap (3 relaunches / 6 h) then left the study dead 23:45Z -> 10:18Z 2026-12-04.
    │   ├── -Xmx2g WAS applied to every campaign JVM (243/243 cmd.json argv): the heap is capped; no leak.
    │   ├── Cause = RAM budget: implied per-JVM footprint median 0.31-0.45 GB in the early cells but 1.9-2.0 GB
    │   │     (max 2.55 GB) in sqlb-0308/0309 TLP-WHERE, i.e. those cells fill the 2 GB heap; 4 x ~2.5 GB + matcher
    │   │     JVMs on top of a desktop that left only 12.2-14.2 GB free with 0 campaign JVMs -> free RAM hovered at
    │   │     4-6 GB and any desktop jitter crossed 4 GB.
    │   └── The same seeds were aborted repeatedly because aborted runs are re-queued at the front of their cell and
    │         are therefore the in-flight runs at the next abort (queue position, not a seed property).
    ├── 2. Change (full_driver.py docstring "RAM control"; tests 02_experiments/scripts/test_full_driver_ram.py)
    │   ├── Admission: a run starts only if free RAM >= 8 GB AND free RAM - projected growth of in-flight runs -
    │   │     the new run's reserve >= 6 GB (reserve 2.6 GB, or 1.15 x the cell's observed max private bytes once
    │   │     >= 2 DONE runs of the cell were sampled, clamped to [1.0, 2.6] GB). Otherwise wait. Effective
    │   │     concurrency can therefore be 1-4 (prereg/DV4 allow "at most 4").
    │   ├── Hard floor 4 GB (2 consecutive 10 s samples): preempt ONE run, the youngest non-solo one (by age only,
    │   │     never by outcome). Its folder goes to raw/_quarantine_<UTC>/ with a PREEMPTED line in
    │   │     FULL_DV4_quarantine.log and the seed is re-run from scratch, front of its cell queue = the runbook
    │   │     PARTIAL rule (runbook s1 "Resumability"). A run that already stopped on MATCHED is kept (valid result).
    │   ├── Emergency floor 2.5 GB: old behaviour (kill all, exit).
    │   ├── A run with >= 2 environmental aborts (PARTIAL + PREEMPTED lines) runs SOLO (alone, never preempted).
    │   ├── Drain file raw/FULL_DV4_DRAIN: no new admission; exit when nothing is in flight.
    │   └── DONE gains an "ops" object (max_private_gb, solo, inflight_at_admission, env_aborts_before); no existing
    │         DONE key changes.
    ├── 3. NOT changed: run argv (-Xmx2g, SerialGC, ActiveProcessorCount=1, 1 thread, affinity 8-11, BELOW_NORMAL),
    │     tau 1,800 s, seeds and their order within a cell, cell order, oracle args, matcher, early-stop rule, flag /
    │     host-sleep re-run rules, exclusion rules, analysis plan. No -Xmx change (heap was already capped).
    └── 4. Threat to record in the paper: per-JVM throughput may differ slightly when fewer than 4 JVMs share the 4
          logical CPUs 8-11. Concurrency already varied before this entry (cell tails, aborts); every run keeps its
          per-60 s throughput windows (throughput.json) and now its in-flight count at admission (DONE "ops"), so a
          sensitivity check (detection vs. inflight_at_admission) is possible without new runs.
```

```
DEVIATIONS — F41-R4A (continued)
└── DV5 (2026-12-07, research-producer; written AFTER the DV4 data and the P06 analysis were seen, during the audit
    │    06_reviews/review_round1.md. Nothing above is edited. Every item is a disclosure or a reading of frozen text;
    │    no threshold, hypothesis, run or exclusion changes. Evidence: 06_reviews/review_round1_evidence/
    │    producer_recheck_stdout.txt; ids below are keys of 03_derived/full_dv4/metrics.json.)
    ├── 1. M6 is a POST-DATA implementation (breach of prereg s3, disclosed)
    │   ├── Breach: prereg s3 states the Madadi et al. formula was "transcribed and fixed in the analysis script
    │   │     committed before lock". No script contained it at lock or before the first full-study run
    │   │     (03_derived/full_dv4_DRYRUN/m6_formula_scan_stdout.txt; docstring of scripts/full_dv4_analyze.py). DV3
    │   │     item 7 and DV4 item 8 ("M6 definition unchanged") therefore referred to text only. The formula was
    │   │     transcribed by research-worker on 2026-12-07, after all 27 cells were complete
    │   │     (03_derived/full_dv4/m6_paper_provenance.json).
    │   ├── Pinned before data by the locked text: split-half over bug-versions, random equal halves, 2,000 splits,
    │   │     numpy default_rng(41), ranking of the oracles by N = 20 RMST, agreement statistic "as defined in that
    │   │     paper" (10.1145/3797112). Producer check 2026-12-07: Eq. 2, 3, 4, 6, 7 and Table 1 of the PDF (sha256 in
    │   │     the provenance file, same hash re-fetched) match the transcription.
    │   ├── NOT pinned before data, chosen on 2026-12-07: performance m = -RMST; RMST ties broken at random (paper
    │   │     Eq. 6) and redrawn at every split; half size floor(|B|/2) for odd |B| (paper Eq. 4); splits drawn with
    │   │     repetition (the paper samples unique pairs; exhaustive value reported next to each estimate); DV4 1(e)
    │   │     "applicable cells" read as "units where all 3 oracles are APPLICABLE".
    │   └── Status: M6 stays secondary with no hypothesis and no threshold, and is reported as "post-data
    │         implementation", never as confirmatory. It is reported with its tie counts (fields units_with_tied_rmst,
    │         splits_with_tied_mean_rank of *.m6.*.gamma) because the ranking in most units is decided by the random
    │         tie-break.
    ├── 2. H-R2 / k*_0.9 scope: frozen text vs the pre-data script
    │   ├── Text (prereg s3; DV4 1(e)): P_disagree(k) is computed per (pair, bug-version) "with a significant reference
    │   │     order", primary on pairs where both oracles are APPLICABLE. The condition ">= 1 event each" appears only
    │   │     in DV4 1(a), which is scoped to H-R1 ("Only comparable units carry an order for H-R1").
    │   ├── Script: scripts/full_dv4_analyze.py (bc5d18dfd, committed before the first full-study run) also drops, for
    │   │     H-R2, every pair-unit in which one oracle has 0 events. That narrowing was never entered as a deviation.
    │   ├── Reading fixed here: the text governs. Registered primary = ids *.hr2.applicable_text.*; locked all-cells
    │   │     sensitivity = *.hr2.all_text.*. The script variant (*.hr2.applicable.*, *.hr2.all.*) is reported next
    │   │     to it as a pre-data, undisclosed narrowing (sensitivity).
    │   └── Both variants predate the data. The H-R2 decision is the same under both (decision fields of
    │         primary.hr2.applicable_text.P_disagree_1 and primary.hr2.applicable.P_disagree_1, and of their
    │         _ties_as_disagree twins); k*_0.9 differs between them and both values are reported.
    ├── 3. Throughput-flag rule (DV3 item 5 / DV4 item 3): reading, no change
    │   ├── Primary dataset: DV4 item 3 "Action" says "Primary analysis uses the re-run; the flagged original stays in
    │   │     raw/ and enters a sensitivity analysis; a re-run flagged again is kept, listed and reported, not hidden."
    │   │     Primary = re-run substituted (ids primary.*); sensitivity = originals (ids sens_orig.*).
    │   ├── Trigger: the rule is stated on window throughput only ("< 50 % of the median of its windows 1-5 for >= 5
    │   │     consecutive windows") with no condition on the cause. A run whose SUT or generator stalls (windows at 0
    │   │     queries/s) meets it and is flagged like any other. Dataset expl_nohang.* (re-run not used for terminal
    │   │     zero-throughput originals) is EXPLORATORY and decides nothing.
    │   └── Disclosure: the proxy was added to catch thermal throttling / host contention (DV3 item 5). The data show
    │         it mostly re-fires on the same seed (flags.rerun_flagged_again, flags.orig_and_rerun_same_onset_window),
    │         so it measures workload behaviour at least as much as host state. Reported as a limitation; host
    │         throttling stays a named threat (CPU temperature unreadable, DV1 item 5).
    ├── 4. Prereg s6 exploratory item "DB-state size per 60 s window" was not recorded by the driver
    │     (expl.db_state_size_per_window). Only queries/s per window exists (DV4 item 3: the executed-query counter
    │     stands in for "statements/s").
    ├── 5. DV4-OPS-1 (producer review requested there): accepted as operational. Its item 4 threat is carried into the
    │     paper; expl.events_by_inflight_at_admission is EXPLORATORY and confounded with cell.
    └── 6. Unchanged: hypotheses, priors, thresholds, tau, N, seeds, cells, matcher, exclusion rules, H-R1 rule
          (DV4 1(a)/(d)), and every number in metrics.json.
```

```
DEVIATIONS — F41-R4A (continued)
└── DV6 (2026-12-07, research-producer as P-Writer; written AFTER the data, the analysis, producer review round 3 and
    │    the investor final evaluation were seen. Nothing above is edited. A record of an omission; no threshold,
    │    hypothesis, run, exclusion or number changes. Source of the finding: 06_reviews/investor_final.md, criterion I-3.)
    ├── 1. Second-tool baseline (SQLRight) not run and not recorded until now
    │   ├── Earlier plan: protocol_lock.md section 11 ("SQLRight Baseline", marked mandatory for Phase 1 on 2026-11-30)
    │   │     and 03_investor_review/INVESTOR_CHECKLIST.md items 3.1 / 3.2 named SQLRight (coverage-guided, with
    │   │     oracle) as a required baseline, to run after the SQLancer campaign.
    │   ├── What happened: the R4-A restructure of 2026-12-02 (06_reviews/brief_R4A.md) changed the study to a
    │   │     comparison of three oracles inside one tester (SQLancer) with bug-level ground truth.
    │   │     preregistration_LOCKED.md (19e009cc), DV1-DV5 and the manuscript contain no second-tool baseline. The
    │   │     removal of the SQLRight baseline was never entered as a deviation.
    │   ├── State: no SQLRight build, run or result exists in this project. No SQLsmith run exists either.
    │   └── Consequence, carried into the paper (threats to validity, external): the study compares oracles of one
    │         tool; it gives no evidence about other tools or generators, and no between-tool reference point for the
    │         rediscovery rates.
    ├── 2. Shared seeds and effective sample size (disclosure, no analysis added)
    │   ├── Design fact (DV4, dv4/full_study_seeds_dv4.json): the same 20 seeds are used in every cell.
    │   ├── Observation (investor final evaluation, section 4): runs of different units with the same seed and oracle
    │   │     show near-identical verdict counts in the inspected cases; the same oracle report can recur across units.
    │   └── Consequence, carried into the paper (results section on rediscovery; threats, statistical): run and report
    │         counts overstate the number of independent observations. No effective sample size was estimated; no
    │         id was added to metrics.json.
    └── 3. Unchanged: every number in metrics.json and derived_metrics.json, every table and figure of 03_derived/.
```
