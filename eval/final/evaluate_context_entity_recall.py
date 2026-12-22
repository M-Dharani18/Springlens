#!/usr/bin/env python3
"""Exploratory lexical expected-entity recall for SpringLens PetClinic.
Uses the final scored CSV's stored contexts and matched answers, not regenerated
answers. No model/API calls, dependencies or changes to existing data.
This metric measures entity mentions, not semantic relevance or correctness.
The raw JSON is checked separately for provenance mismatches.
"""
import argparse
import ast
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

# CSV contains long contexts, potentially larger than the default field limit.
limit = sys.maxsize
while True:
    try:
        csv.field_size_limit(limit)
        break
    except OverflowError:
        limit //= 10

CONDS = ("C1", "C2", "C3", "C4")
IDS = {f"PETCLINIC_Q{i:02d}" for i in range(1, 31)}
KEYS = {(q, c) for q in IDS for c in CONDS}

def load_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def load_json(path):
    with path.open(encoding="utf-8-sig") as f:
        return json.load(f)

def indexed(rows, label):
    d = {}
    for row in rows:
        key = (row["id"], row["condition"])
        if key[0] not in IDS:
            continue
        if key in d:
            raise ValueError(f"{label}: duplicate {key}")
        d[key] = row
    if set(d) != KEYS:
        raise ValueError(f"{label}: expected exactly 120 unique PetClinic pairs; missing {sorted(KEYS-set(d))}")
    return d

def parse_contexts(value):
    if isinstance(value, str):
        # The existing scoring script writes str(list), not necessarily JSON.
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            value = ast.literal_eval(value)
    if not isinstance(value, list) or not value or any(not isinstance(c, str) or not c.strip() for c in value):
        raise ValueError("Expected a nonempty list of nonempty context strings")
    return value

def match(text, expected):
    # Same case-insensitive substring convention as entity_coverage_gemini.py.
    # Joining with delimiters avoids spurious matches across chunk boundaries.
    text = text.lower()
    found = [e for e in expected if e.lower() in text]
    missing = [e for e in expected if e.lower() not in text]
    return len(found)/len(expected), found, missing

def write_csv(path, rows):
    with path.open("x", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    inp = args.input_dir.resolve()
    out = (args.output_dir or inp/"context_recall_results").resolve()
    if out == inp:
        parser.error("output folder must be separate from inputs")
    if out.exists():
        parser.error(f"output already exists: {out}; choose a fresh directory")
    benchmark = load_json(inp/"benchmark_petclinic.json")
    bm = {q["id"]: q for q in benchmark}
    if len(benchmark) != 30 or set(bm) != IDS:
        raise ValueError("Expected exactly 30 unique PetClinic benchmark questions")
    for q in benchmark:
        e = q["expected_entities"]
        if not isinstance(e, list) or not e or any(not isinstance(s, str) or not s.strip() for s in e):
            raise ValueError(f"Invalid expected entities: {q['id']}")
    scored = indexed(load_csv(inp/"ragas_faithfulness_results.csv"), "final scored CSV")
    raw = indexed(load_json(inp/"ragas_raw_subset.json"), "raw JSON")
    detailed, provenance = [], []
    for qid, cond in sorted(KEYS):
        q, r, orig = bm[qid], scored[qid,cond], raw[qid,cond]
        exp = q["expected_entities"]
        chunks = parse_contexts(r["retrieved_contexts"])
        raw_chunks = parse_contexts(orig["contexts"])
        full = "\n\n".join(chunks)
        first5 = "\n\n".join(chunks[:5])
        a = r["response"]
        if not a.strip():
            raise ValueError(f"Empty final answer: {qid} {cond}")
        f, found, missing = match(full, exp)
        f5, found5, missing5 = match(first5, exp)
        ar, _, _ = match(a, exp)
        raw_f, _, _ = match("\n\n".join(raw_chunks), exp)
        detailed.append(dict(id=qid, condition=cond, category=q["category"],
            entities_total=len(exp), full_context_entity_recall=f,
            first5_context_entity_recall=f5, answer_entity_coverage=ar,
            stored_context_count=len(chunks), stored_context_characters=len(full),
            answer_characters=len(a), expected_entities=json.dumps(exp,ensure_ascii=False),
            found_in_stored_context=json.dumps(found,ensure_ascii=False),
            missing_from_stored_context=json.dumps(missing,ensure_ascii=False),
            found_in_first5=json.dumps(found5,ensure_ascii=False),
            missing_from_first5=json.dumps(missing5,ensure_ascii=False)))
        provenance.append(dict(id=qid,condition=cond, raw_answer_matches_final=(orig["answer"]==a),
            raw_contexts_match_final=(raw_chunks==chunks),
            raw_question_matches_final=(orig["question"]==r["user_input"]),
            benchmark_question_matches_final=(q["question"]==r["user_input"]),
            raw_context_count=len(raw_chunks), final_context_count=len(chunks),
            raw_context_entity_recall=raw_f, final_context_entity_recall=f))
    summary=[]
    by_condition=defaultdict(list)
    for row in detailed:
        by_condition[row["condition"]].append(row)
    for c in CONDS:
        rows=by_condition[c]
        summary.append(dict(condition=c,n=len(rows),
            full_context_entity_recall_percent=100*mean(r["full_context_entity_recall"] for r in rows),
            first5_context_entity_recall_percent=100*mean(r["first5_context_entity_recall"] for r in rows),
            answer_entity_coverage_percent=100*mean(r["answer_entity_coverage"] for r in rows),
            mean_stored_context_count=mean(r["stored_context_count"] for r in rows),
            mean_stored_context_characters=mean(r["stored_context_characters"] for r in rows)))
    # Compare to the existing answer coverage scores (rounded per row).
    published=inp/"entity_coverage_gemini.csv"
    coverage_mismatch=[]
    if published.exists():
        old=indexed(load_csv(published),"published answer coverage CSV")
        for row in detailed:
            key=(row["id"],row["condition"])
            if abs(float(old[key]["entity_coverage"])-round(row["answer_entity_coverage"],4))>1e-8:
                coverage_mismatch.append(key)
    out.mkdir(parents=True,exist_ok=False)
    write_csv(out/"context_entity_recall_per_question.csv",detailed)
    write_csv(out/"context_entity_recall_summary.csv",summary)
    write_csv(out/"context_provenance_check.csv",provenance)
    print("PetClinic: 30 questions x 4 conditions = 120 scored records")
    print("Lexical expected-entity recall, macro-averaged by question; original denominator retained.")
    print(f"{'Cond':<5} {'Full saved %':>12} {'First five %':>12} {'Answer %':>10} {'Chunks':>9} {'Chars':>10}")
    for r in summary:
        print(f"{r['condition']:<5} {r['full_context_entity_recall_percent']:12.2f} "
              f"{r['first5_context_entity_recall_percent']:12.2f} {r['answer_entity_coverage_percent']:10.2f} "
              f"{r['mean_stored_context_count']:9.2f} {r['mean_stored_context_characters']:10.0f}")
    print("\nProvenance check (raw JSON versus final scored CSV):")
    for col in ("raw_answer_matches_final","raw_contexts_match_final","raw_question_matches_final","benchmark_question_matches_final"):
        print(f"  {col}: {sum(r[col] for r in provenance)}/120 match")
    if published.exists():
        print(f"Answer coverage versus original CSV: {120-len(coverage_mismatch)}/120 match")
        if coverage_mismatch:
            print("WARNING: coverage mismatches:",coverage_mismatch)
    print("Full saved context refers to stored strings, not independently verified API prompts.")
    print("First five reflects the documented judge context limit.")
    print("Character counts are not token counts.")
    print(f"Saved three CSVs in {out}; original inputs unchanged.")

if __name__ == "__main__":
    main()
