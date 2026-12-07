# -*- coding: utf-8 -*-
"""F41 DV4 item 1 (B6): pre-listed oracle-applicability matrix for the 9 full-study units, fixed BEFORE any full-study run.
Source rule (Rigger & Su, NoREC, ESEC/FSE 2020, arXiv 2007.08292, s3.4 'Other features', verbatim): "Our approach does
neither directly apply to DISTINCT clauses nor to queries that compute results over multiple records such as aggregate as
well as window functions".
Cell (unit, NoREC) = NOT-APPLICABLE iff (a) the unit's reporting oracle (ground_truth/candidates.csv) is not NoREC AND
(b) an annotated statement of its known test (builds/v_inputs/<unit>.sql, line carrying a '--' result comment) uses
DISTINCT, GROUP BY, an aggregate function (MIN MAX SUM COUNT AVG TOTAL GROUP_CONCAT), a window (OVER), or a set-semantics
compound (UNION / INTERSECT / EXCEPT not followed by ALL). (a) keeps NoREC-reported units applicable by existence proof
(their minimal tests show COUNT(*) as NoREC's own reduction form).
TLP-WHERE and TLP-AGGREGATE: no cell is pre-listed NOT-APPLICABLE (the TLP paper was not read; no verified source).
"""
import csv, json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)
UNITS = {"A": ["sqlb-0127-7bdbdf0834", "sqlb-0135-e98ffcc629", "sqlb-0137-ffd1c34207"],
         "B": ["sqlb-0158-96d889e356", "sqlb-0170-711e95e19a", "sqlb-0201-7431c82230"],
         "C": ["sqlb-0308-9a57403507", "sqlb-0309-0963392c57", "sqlb-0451-2885acec01"]}
ORACLES = ["NoREC", "TLP-WHERE", "TLP-AGGREGATE"]
PAT = {"DISTINCT": r"\bDISTINCT\b", "GROUP BY": r"\bGROUP\s+BY\b",
       "aggregate": r"\b(MIN|MAX|SUM|COUNT|AVG|TOTAL|GROUP_CONCAT)\s*\(", "window": r"\bOVER\s*\(",
       "set-compound": r"\b(UNION|INTERSECT|EXCEPT)\b(?!\s+ALL\b)"}


def main():
    with open(os.path.join(EXP, "pilot", "minipilot_r6_cells.json"), encoding="utf-8") as f:
        sel = json.load(f)["selected"]
    assert sel == UNITS, "unit list differs from DV3 selection"
    rep = {}
    with open(os.path.join(EXP, "ground_truth", "candidates.csv"), encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            rep[r["id"]] = r["oracle"]
    rows = []
    for br, us in UNITS.items():
        for u in us:
            with open(os.path.join(EXP, "builds", "v_inputs", u + ".sql"), encoding="utf-8") as f:
                ann = [l.split("--")[0] for l in f if "--" in l]
            feats = sorted({k for k, p in PAT.items() for s in ann if re.search(p, s, re.I)})
            for o in ORACLES:
                na = (o == "NoREC" and rep[u] != "NoREC" and bool(feats))
                rows.append(dict(bracket=br, unit=u, reporting_oracle=rep[u], oracle=o, features=";".join(feats),
                                 status="NOT-APPLICABLE (F1 s3.4)" if na else "APPLICABLE"))
    with open(os.path.join(EXP, "dv4", "applicability_matrix_dv4.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(r["bracket"], r["unit"], r["reporting_oracle"], r["oracle"], r["features"] or "-", r["status"])
    na = [(r["unit"], r["oracle"]) for r in rows if r["status"] != "APPLICABLE"]
    print("cells", len(rows), "not-applicable", len(na), na)
    pairs = [("NoREC", "TLP-WHERE"), ("NoREC", "TLP-AGGREGATE"), ("TLP-WHERE", "TLP-AGGREGATE")]
    for a, b in pairs:
        both = [u for us in UNITS.values() for u in us if (u, a) not in na and (u, b) not in na]
        print("pair", a, "vs", b, "units with both oracles applicable", len(both))


if __name__ == "__main__":
    main()
