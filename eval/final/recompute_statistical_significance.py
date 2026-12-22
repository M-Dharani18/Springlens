#!/usr/bin/env python3
"""Reconstructed SpringLens statistical analysis (not the original author script).

Uses saved per-question scores; no LLM calls or hard-coded paper results.
Install: python -m pip install pandas numpy scipy
Place in eval/final/ and run: python recompute_statistical_significance.py
The original CSVs are read-only; new CSVs go to recomputed_significance/.
Holm adjustment is computed separately over all five comparisons per metric.
"""
from pathlib import Path
import argparse
import math
import numpy as np
import pandas as pd
from scipy.stats import wilcoxon, ttest_rel

CONDITIONS = ["C1", "C2", "C3", "C4"]
PAIRS = [
    ("C4", "C1", "SpringLens Full (C4) vs Baseline (C1)"),
    ("C2", "C1", "Token + Hybrid (C2) vs Baseline (C1) [Hybrid Effect]"),
    ("C3", "C1", "AST + Dense (C3) vs Baseline (C1) [AST Effect]"),
    ("C4", "C2", "AST + Hybrid (C4) vs Token + Hybrid (C2) [AST Effect on Hybrid]"),
    ("C4", "C3", "AST + Hybrid (C4) vs AST + Dense (C3) [Hybrid Effect on AST]"),
]
METRICS = [
    ("primary_faithfulness", "ragas_faithfulness_results.csv", "faithfulness"),
    ("strong_judge_faithfulness", "ragas_faithfulness_strong_judge_results.csv", "faithfulness_strong_judge"),
    ("entity_coverage", "entity_coverage_gemini.csv", "entity_coverage"),
]
EXPECTED_IDS = {f"PETCLINIC_Q{i:02d}" for i in range(1,31)} | {f"REALWORLD_Q{i:02d}" for i in range(1,21)}

def load_scores(path, metric):
    df = pd.read_csv(path, usecols=["id", "condition", metric])
    if len(df) != 200 or df.duplicated(["id", "condition"]).any():
        raise ValueError(f"{path.name}: expected 200 unique question-condition rows")
    if set(df.id) != EXPECTED_IDS or set(df.condition) != set(CONDITIONS):
        raise ValueError(f"{path.name}: unexpected question IDs or conditions")
    df[metric] = pd.to_numeric(df[metric], errors="raise")
    if not np.isfinite(df[metric]).all() or not df[metric].between(0, 1).all():
        raise ValueError(f"{path.name}: missing, non-finite or out-of-range scores")
    wide = df.pivot(index="id", columns="condition", values=metric).sort_index()
    if wide.shape != (50, 4) or wide.isna().any().any():
        raise ValueError(f"{path.name}: incomplete paired data")
    return wide[CONDITIONS]

def normal_wilcoxon(diff):
    # The stored results match the two-sided normal approximation, dropping
    # zero differences, without continuity correction. Specify it explicitly
    # rather than relying on SciPy's version-dependent default method.
    if np.all(diff == 0):
        return 0.0, 1.0
    try:
        result = wilcoxon(diff, zero_method="wilcox", correction=False,
                          alternative="two-sided", method="asymptotic")
    except ValueError:  # older SciPy calls this method "approx"
        result = wilcoxon(diff, zero_method="wilcox", correction=False,
                          alternative="two-sided", method="approx")
    return float(result.statistic), float(result.pvalue)

def holm(values):
    values = np.asarray(values, dtype=float)
    order = np.argsort(values)
    adjusted = np.empty(len(values))
    adjusted[order] = np.minimum(1.0, np.maximum.accumulate(
        (len(values) - np.arange(len(values))) * values[order]))
    return adjusted

def analyze(wide):
    rows, raw_p = [], []
    for a, b, description in PAIRS:
        x, y = wide[a].to_numpy(), wide[b].to_numpy()
        diff = x-y
        w, p = normal_wilcoxon(diff)
        sd = float(np.std(diff, ddof=1))
        if sd == 0:
            t, tp, d = (0., 1., 0.) if np.all(diff == 0) else (
                math.copysign(math.inf, float(diff.mean())), 0.,
                math.copysign(math.inf, float(diff.mean())))
        else:
            t_result = ttest_rel(x, y)
            t, tp = float(t_result.statistic), float(t_result.pvalue)
            d = float(diff.mean()/sd)  # paired Cohen's d_z
        raw_p.append(p)
        rows.append(dict(comparison=description, condition_A=a, condition_B=b,
                         mean_A=round(float(x.mean()),4), mean_B=round(float(y.mean()),4),
                         delta_percent=round(float(diff.mean()*100),2),
                         wilcoxon_w=w, wilcoxon_p=round(p,5),
                         ttest_t=round(t,3), ttest_p=round(tp,5), cohens_d=round(d,3),
                         significance=("* (p < 0.05)" if p < .05 else "ns (p >= 0.05)"),
                         n_pairs=len(diff), n_non_tied=int(np.count_nonzero(diff))))
    for row,padj in zip(rows,holm(raw_p)):
        row["wilcoxon_p_holm_all_five"] = round(float(padj), 5)
        row["holm_significant_0_05"] = bool(padj < .05)
    return pd.DataFrame(rows)

def compare_existing(old_path, new):
    if not old_path.is_file():
        print("  No original results CSV to compare.")
        return True
    old = pd.read_csv(old_path)
    keys = ["condition_A","condition_B"]
    columns = ["mean_A","mean_B","delta_percent","wilcoxon_w","wilcoxon_p",
               "ttest_t","ttest_p","cohens_d"]
    if old.duplicated(keys).any() or len(old)!=5:
        raise ValueError(f"{old_path.name}: expected five unique reference comparisons")
    merged = old.merge(new, on=keys, suffixes=("_orig","_new"), validate="one_to_one")
    if len(merged)!=5:
        raise ValueError(f"{old_path.name}: reference comparisons do not match")
    mismatches=[]
    for _,row in merged.iterrows():
        for c in columns:
            if not np.isclose(row[c+"_orig"],row[c+"_new"], rtol=0, atol=1e-9):
                mismatches.append(f"{row.condition_A} vs {row.condition_B}: {c}: "
                                  f"original={row[c+'_orig']}, new={row[c+'_new']}")
    if mismatches:
        print("  NUMERIC DIFFERENCES:\n    "+"\n    ".join(mismatches))
    else:
        print("  All 8 numeric columns match for all 5 original comparisons.")
    # Text labels are standardized; the source CSV contains inconsistent
    # non-significance labels. Holm columns and pair counts are newly added.
    return not mismatches

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir",type=Path,default=Path(__file__).resolve().parent)
    parser.add_argument("--output-dir",type=Path,default=None)
    args=parser.parse_args()
    inp=args.input_dir.resolve()
    out=(args.output_dir or inp/"recomputed_significance").resolve()
    if out==inp:
        parser.error("Output directory must differ from the input directory.")
    out.mkdir(parents=True,exist_ok=True)
    okay=True
    for name,filename,metric in METRICS:
        table=analyze(load_scores(inp/filename,metric))
        target=out/f"statistical_significance_{name}.csv"
        if target.exists():
            raise FileExistsError(f"Refusing to overwrite {target}; choose a new output directory.")
        table.to_csv(target,index=False)
        print(f"{name}: {target}")
        okay=compare_existing(inp/target.name,table) and okay
    if not okay:
        raise SystemExit("Some values differ; investigate before using these results in the paper.")
    print("Done. Original inputs and results were not modified.")

if __name__=="__main__":
    main()
