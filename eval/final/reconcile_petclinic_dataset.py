#!/usr/bin/env python3
"""Reconstruct a canonical PetClinic input dataset from final scored records.

No LLM calls, no new scoring, no edits to any original file. The script verifies
that the two judge datasets identify the same scored answers and contexts, then
exports the final PetClinic inputs and a provenance report. The reconstruction
does not establish when or why the raw JSON answers changed.
Python standard library only.
"""
import argparse
import ast
import csv
import hashlib
import json
import math
import sys
from pathlib import Path
from datetime import datetime, timezone

limit = sys.maxsize
while True:
    try:
        csv.field_size_limit(limit)
        break
    except OverflowError:
        limit //= 10

P_IDS = {f"PETCLINIC_Q{i:02d}" for i in range(1, 31)}
R_IDS = {f"REALWORLD_Q{i:02d}" for i in range(1, 21)}
CONDS = {"C1", "C2", "C3", "C4"}
ALL_KEYS = {(q,c) for q in P_IDS | R_IDS for c in CONDS}
PET_KEYS = {(q,c) for q in P_IDS for c in CONDS}
INPUTS = {
    "benchmark":"benchmark_petclinic.json",
    "raw":"ragas_raw_subset.json",
    "primary":"ragas_faithfulness_results.csv",
    "secondary":"ragas_faithfulness_strong_judge_results.csv",
    "coverage":"entity_coverage_gemini.csv",
}

def read_json(path):
    with path.open(encoding="utf-8-sig") as f:
        return json.load(f)

def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def index(rows, expected, name):
    result = {}
    for row in rows:
        k = row["id"], row["condition"]
        if k in result:
            raise ValueError(f"{name}: duplicate key {k}")
        result[k] = row
    if set(result) != expected:
        raise ValueError(f"{name}: expected {len(expected)} records; missing {sorted(expected-set(result))}; unexpected {sorted(set(result)-expected)}")
    return result

def contexts(value):
    if isinstance(value,str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            value = ast.literal_eval(value)
    if not isinstance(value,list) or not value or any(not isinstance(c,str) or not c.strip() for c in value):
        raise ValueError("Invalid stored context list")
    return value

def score(value):
    v = float(value)
    if not math.isfinite(v) or not 0 <= v <= 1:
        raise ValueError("Invalid judge score")
    return v

def coverage(answer, expected):
    answer = answer.lower()
    return round(sum(e.lower() in answer for e in expected)/len(expected),4)

def hashfile(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input-dir",type=Path,default=Path(__file__).resolve().parent)
    p.add_argument("--output-dir",type=Path,default=None)
    a=p.parse_args()
    inp=a.input_dir.resolve()
    out=(a.output_dir or inp).resolve()
    canonical=out/"petclinic_final_scored_inputs.json"
    report=out/"petclinic_provenance_report.json"
    for f in (canonical,report):
        if f.exists():
            p.error(f"Refusing to overwrite {f}; use --output-dir for a fresh location.")
    paths={k:inp/v for k,v in INPUTS.items()}
    source_hashes={v.name:hashfile(v) for v in paths.values()}
    primary=index(read_csv(paths["primary"]),ALL_KEYS,"primary")
    secondary=index(read_csv(paths["secondary"]),ALL_KEYS,"secondary")
    raw=index(read_json(paths["raw"]),PET_KEYS,"raw PetClinic")
    original_coverage=index(read_csv(paths["coverage"]),ALL_KEYS,"answer coverage")
    benchmark_rows=read_json(paths["benchmark"])
    benchmark={r["id"]:r for r in benchmark_rows}
    if len(benchmark_rows)!=30 or set(benchmark)!=P_IDS:
        raise ValueError("Expected 30 unique PetClinic benchmark questions.")
    judge_differences=[]
    primary_copy_count=0
    for k in sorted(ALL_KEYS):
        x,y=primary[k],secondary[k]
        for col in ("user_input","response","strategy","retrieval","project"):
            if x[col]!=y[col]:
                judge_differences.append((k,col))
        if contexts(x["retrieved_contexts"])!=contexts(y["retrieved_contexts"]):
            judge_differences.append((k,"retrieved_contexts"))
        if not x["response"].strip() or not y["response"].strip():
            judge_differences.append((k,"empty_response"))
        primary_score=score(x["faithfulness"])
        score(y["faithfulness_strong_judge"])
        if all(math.isclose(primary_score,score(y[col]),rel_tol=0,abs_tol=1e-12)
               for col in ("faithfulness","faithfulness_flash_lite")):
            primary_copy_count+=1
        else:
            judge_differences.append((k,"primary score copy"))
    if judge_differences:
        print("FAILED: primary and secondary records differ:")
        for k,col in judge_differences:print(f"  {k}: {col}")
        raise SystemExit("No canonical output written. Investigate the listed differences.")
    print("PASS: primary and secondary judge input records agree on all 200 question-condition pairs.")
    print(f"PASS: primary score copies agree on {primary_copy_count}/200 records.")
    rows=[]; raw_answer_differences=[]; problems=[]
    for k in sorted(PET_KEYS):
        qid,cond=k
        r,old,b=primary[k],raw[k],benchmark[qid]
        final_contexts=contexts(r["retrieved_contexts"])
        if not (r["user_input"]==old["question"]==b["question"]):
            problems.append((k,"question mismatch"))
        if contexts(old["contexts"])!=final_contexts:
            problems.append((k,"context mismatch"))
        for field in ("strategy","retrieval","project"):
            if r[field]!=old[field]:
                problems.append((k,f"{field} mismatch"))
        if old["answer"]!=r["response"]:
            raw_answer_differences.append(dict(id=qid,condition=cond))
        expected=b["expected_entities"]
        if not isinstance(expected,list) or not expected or any(not isinstance(e,str) or not e.strip() for e in expected):
            problems.append((k,"invalid expected_entities"))
            continue
        if not math.isclose(coverage(r["response"],expected),score(original_coverage[k]["entity_coverage"]),rel_tol=0,abs_tol=1e-8):
            problems.append((k,"existing answer entity coverage mismatch"))
        rows.append(dict(id=qid,category=b["category"],question=r["user_input"],
            answer=r["response"],contexts=final_contexts,condition=cond,
            project=r["project"],strategy=r["strategy"],retrieval=r["retrieval"]))
    if problems:
        for k,col in problems:print(f"  {k}: {col}")
        raise SystemExit("No canonical output written. Investigate the listed differences.")
    print("PASS: all 120 PetClinic raw contexts and benchmark questions agree with final scored rows.")
    print("PASS: all 120 PetClinic answer entity coverage values reproduced.")
    print(f"Raw JSON answers different from final scores: {len(raw_answer_differences)}/120")
    if {v.name:hashfile(v) for v in paths.values()}!=source_hashes:
        raise SystemExit("Source files changed during analysis; no output written.")
    out.mkdir(parents=True,exist_ok=True)
    with canonical.open("x",encoding="utf-8") as f:
        json.dump(rows,f,indent=2,ensure_ascii=False)
        f.write("\n")
    metadata={
        "created_utc":datetime.now(timezone.utc).isoformat(),
        "description":"Canonical PetClinic scored inputs reconstructed from existing final primary CSV; verified against final secondary CSV. This is not the original generation log.",
        "source_files_sha256":source_hashes,
        "canonical_file_sha256":hashfile(canonical),
        "canonical_records":len(rows),
        "primary_secondary_input_agreement":200,
        "primary_score_copy_agreement":primary_copy_count,
        "petclinic_raw_context_agreement":120,
        "petclinic_question_agreement":120,
        "petclinic_original_answer_entity_coverage_agreement":120,
        "petclinic_raw_answer_agreement":120-len(raw_answer_differences),
        "raw_answer_differences":raw_answer_differences,
        "limitation":"The saved records agree, but actual LLM prompt execution and the reason/timing of raw answer changes are not independently verified. No experiment was rerun; no score was replaced.",
    }
    with report.open("x",encoding="utf-8") as f:
        json.dump(metadata,f,indent=2,ensure_ascii=False)
        f.write("\n")
    assert read_json(canonical)==rows
    assert {v.name:hashfile(v) for v in paths.values()}==source_hashes
    print(f"Saved {canonical}")
    print(f"Saved {report}")
    print("Original inputs and result files have not changed.")

if __name__=="__main__":
    main()
