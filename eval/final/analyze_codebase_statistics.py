#!/usr/bin/env python3
"""Exploratory subgroup analysis for SpringLens, using existing saved scores.
Place beside recompute_statistical_significance.py in eval/final/.
Requires numpy, pandas, scipy. No API calls or backend changes.
Separate analyses are retrospective, not pre-specified confirmatory tests.
Holm correction is applied within each five-comparison metric/codebase family,
not across the entire exploratory analysis.
"""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd
import numpy as np
from recompute_statistical_significance import CONDITIONS, METRICS, EXPECTED_IDS, load_scores, analyze

PET = {q for q in EXPECTED_IDS if q.startswith("PETCLINIC_")}
REAL = EXPECTED_IDS-PET

def sha256(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1024*1024), b""):
            h.update(block)
    return h.hexdigest()

def verify_sources(inp):
    report=json.loads((inp/"petclinic_provenance_report.json").read_text(encoding="utf-8"))
    for _,filename,_ in METRICS:
        if sha256(inp/filename)!=report["source_files_sha256"][filename]:
            raise ValueError(f"Final score file has changed since provenance check: {filename}")
    if sha256(inp/"petclinic_final_scored_inputs.json")!=report["canonical_file_sha256"]:
        raise ValueError("Canonical dataset hash does not match provenance report.")
    print("Verified: final score files and canonical dataset match provenance report.")

def load_recall(path, col):
    df=pd.read_csv(path,usecols=["id","condition",col])
    if len(df)!=120 or df.duplicated(["id","condition"]).any():
        raise ValueError("Expected 120 unique PetClinic recall rows")
    if set(df.id)!=PET or set(df.condition)!=set(CONDITIONS):
        raise ValueError("Unexpected PetClinic IDs or conditions")
    df[col]=pd.to_numeric(df[col],errors="raise")
    if not np.isfinite(df[col]).all() or not df[col].between(0,1).all():
        raise ValueError("Invalid recall values")
    wide=df.pivot(index="id",columns="condition",values=col).sort_index()
    if wide.shape!=(30,4) or wide.isna().any().any():
        raise ValueError("Missing PetClinic recall scores")
    return wide[CONDITIONS]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input-dir",type=Path,default=Path(__file__).resolve().parent)
    p.add_argument("--recall-csv",type=Path,default=None)
    p.add_argument("--output-dir",type=Path,default=None)
    args=p.parse_args()
    inp=args.input_dir.resolve()
    out=(args.output_dir or inp/"codebase_statistics").resolve()
    if out.exists():
        p.error(f"Choose unused output folder; refusing to overwrite {out}")
    verify_sources(inp)
    stats=[]; summary=[]
    def add(wide, codebase, metric):
        table=analyze(wide)
        table.insert(0,"metric",metric)
        table.insert(0,"codebase",codebase)
        stats.append(table)
        for c in CONDITIONS:
            summary.append(dict(codebase=codebase,metric=metric,condition=c,
                n_questions=len(wide),mean_percent=round(float(wide[c].mean()*100),4)))
        row=table[(table.condition_A=="C4")&(table.condition_B=="C1")].iloc[0]
        print(f"{codebase:10} {metric:29} n={int(row.n_pairs):2} "
              f"C1={row.mean_B*100:6.2f}% C4={row.mean_A*100:6.2f}% "
              f"delta={row.delta_percent:+6.2f} pp  W={row.wilcoxon_w:5.1f} "
              f"p={row.wilcoxon_p:.5f} Holm={row.wilcoxon_p_holm_all_five:.5f} "
              f"d_z={row.cohens_d:+.3f} non-tied={int(row.n_non_tied)}")
    for metric,filename,col in METRICS:
        wide=load_scores(inp/filename,col)
        for group,ids in (("PetClinic",PET),("RealWorld",REAL)):
            add(wide.loc[sorted(ids)],group,metric)
    recall=(args.recall_csv or inp/"context_recall_results/context_entity_recall_per_question.csv").resolve()
    add(load_recall(recall,"full_context_entity_recall"),"PetClinic","context_entity_recall")
    out.mkdir(parents=True,exist_ok=False)
    pd.concat(stats,ignore_index=True).to_csv(out/"codebase_pairwise_statistics.csv",index=False)
    pd.DataFrame(summary).to_csv(out/"codebase_condition_means.csv",index=False)
    print("Saved pairwise statistics and condition means to",out)
    print("Interpretation: subgroup and recall analyses are exploratory; no original data were modified.")

if __name__=="__main__":
    main()
