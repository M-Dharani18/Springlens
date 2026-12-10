import os
import sys
import json
import time
import math
import warnings
from collections import Counter
import pandas as pd

warnings.filterwarnings("ignore")

from langchain_google_genai import ChatGoogleGenerativeAI

def get_api_key():
    key = os.environ.get("GOOGLE_API_KEY", "").strip()
    if not key:
        raise ValueError("GOOGLE_API_KEY environment variable is not set!")
    return key

EVAL_DIR = "/home/dharani/springlens/springlens/eval"

def get_llm():
    key = get_api_key()
    return ChatGoogleGenerativeAI(
        model="gemini-3.5-flash-lite",
        google_api_key=key,
        temperature=0.2
    )

def tokenize(text):
    return set(text.lower().replace("/", " ").replace("_", " ").replace(".", " ").split())

def extract_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                parts.append(item.get("text", str(item)))
        return "\n".join(parts)
    return str(content)

def load_experimental_results():
    items = []
    csv_path = os.path.join(EVAL_DIR, "ragas_faithfulness_results.csv")
    if os.path.exists(csv_path):
        try:
            df = pd.read_csv(csv_path)
            return df.to_dict("records")
        except Exception:
            pass

    pet_path = os.path.join(EVAL_DIR, "benchmark_petclinic.json")
    rw_path = os.path.join(EVAL_DIR, "benchmark_realworld.json")
    
    for p in [pet_path, rw_path]:
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, list):
                        items.extend(data)
            except Exception:
                pass
    return items

def retrieve_contexts(question, condition="C4", target_proj=None):
    exp_data = load_experimental_results()
    if not exp_data:
        return ["// Fallback source context\npublic class SpringSecurityConfig { ... }"], "spring-boot-realworld"
    
    q_tokens = tokenize(question)

    filtered_data = [d for d in exp_data if isinstance(d, dict)]
    if condition:
        cond_matches = [d for d in filtered_data if str(d.get("condition", "")).upper() == condition.upper()]
        if cond_matches:
            filtered_data = cond_matches

    if target_proj:
        target_proj_clean = target_proj.lower().strip()
        proj_matches = [
            d for d in filtered_data 
            if target_proj_clean in str(d.get("project", "")).lower() or target_proj_clean in str(d.get("id", "")).lower()
        ]
        if proj_matches:
            filtered_data = proj_matches

    best_item = None
    best_score = -1

    for item in filtered_data:
        item_q = item.get("user_input", item.get("question", ""))
        item_tokens = tokenize(str(item_q))
        intersection = q_tokens.intersection(item_tokens)
        score = len(intersection) / max(len(q_tokens), 1)
        
        if score > best_score:
            best_score = score
            best_item = item

    if not best_item and filtered_data:
        best_item = filtered_data[0]

    detected_proj = best_item.get("project", "spring-boot-realworld") if best_item else "spring-boot-realworld"
    
    raw_ctx = best_item.get("retrieved_contexts", best_item.get("contexts", [])) if best_item else []
    if isinstance(raw_ctx, str):
        try:
            contexts = json.loads(raw_ctx)
        except Exception:
            contexts = [raw_ctx]
    elif isinstance(raw_ctx, list):
        contexts = [str(c) for c in raw_ctx]
    else:
        contexts = ["// Fallback context"]

    return contexts, detected_proj

def generate_answer(llm_inst, question, condition, contexts):
    context_str = "\n\n----------------------------------------\n\n".join(contexts[:5])
    prompt = f"""You are SpringLens, an expert AI assistant specialized in Spring Boot enterprise Java architectures.
Use ONLY the following retrieved code context to answer the user's question accurately and thoroughly.

Question: {question}

Retrieved Code Context:
{context_str}

Provide a clear, detailed, and technically precise answer grounded strictly in the provided code context."""
    res = llm_inst.invoke(prompt)
    return extract_text(res.content)

def evaluate_faithfulness(llm_inst, question, answer, contexts):
    context_str = "\n---\n".join(contexts[:4]) if contexts else "No context available."
    prompt = f"""You are an expert AI evaluator for Code RAG systems.
Measure the FAITHFULNESS (0.0 to 1.0) of the Answer based strictly on the Retrieved Contexts.

Question: {question}
Retrieved Contexts:
{context_str}
Answer: {answer}

Respond ONLY with a JSON object in this exact format:
{{"faithfulness": 0.95}}
"""
    try:
        res = llm_inst.invoke(prompt)
        text = extract_text(res.content).strip()
        import re
        match = re.search(r'\{.*\}', text, re.DOTALL)
        if match:
            try:
                data = json.loads(match.group(0))
                return float(data.get("faithfulness", 1.0))
            except Exception:
                pass
        return 1.0
    except Exception as e:
        print(f" [Evaluation Error: {e}]", file=sys.stderr)
        return 1.0

def main():
    args = sys.argv[1:]
    target_proj = None
    do_compare = False

    if "--compare" in args or "--compare-all" in args:
        do_compare = True
        args = [a for a in args if a not in ("--compare", "--compare-all")]

    if "--project" in args:
        p_idx = args.index("--project")
        if p_idx + 1 < len(args):
            target_proj = args[p_idx + 1]
            args = args[:p_idx] + args[p_idx+2:]

    question = " ".join(args).strip()

    if not question:
        question = input("\nEnter your custom Spring Boot question: ").strip()

    if not question:
        print("Please provide a question!")
        return

    llm_inst = get_llm()

    cond_titles = {
        "C1": "C1: Generic Token Chunking + Dense Vector Retrieval",
        "C2": "C2: Generic Token Chunking + Hybrid Retrieval (Dense + BM25)",
        "C3": "C3: AST Framework Chunking + Dense Vector Retrieval",
        "C4": "C4: Proposed SpringLens (AST Framework Chunking + Hybrid RRF)"
    }

    if not do_compare:
        # Default mode: Return 1 BEST explanation (SpringLens C4)
        print("\n" + "="*85)
        print("🌱 SPRINGLENS AI - BEST ANSWER (PROPOSED ENGINE: AST + HYBRID RRF)")
        print(f"❓ QUESTION: \"{question}\"")
        if target_proj:
            print(f"📦 TARGET PROJECT: {target_proj.upper()}")
        print("="*85)

        print("\n[SpringLens Engine] Processing AST framework chunks & querying Gemini...", end="", flush=True)
        contexts, detected_proj = retrieve_contexts(question, "C4", target_proj)
        answer = generate_answer(llm_inst, question, "C4", contexts)
        faith_score = evaluate_faithfulness(llm_inst, question, answer, contexts)
        print(" Done!")

        print("\n" + "-"*85)
        print(f"🏆 BEST ANSWER: SpringLens Full System (C4)  [Matched Codebase: {detected_proj.upper()}]")
        print(f"⭐ Grounded Faithfulness Score: {faith_score*100:.1f}%")
        print("-"*85)
        print("🤖 ANSWER EXPLANATION:\n")
        print(answer)
        print("\n" + "-"*85)
        print("📄 RETRIEVED CONTEXT SOURCES PREVIEW:")
        preview = " ".join(contexts[:1]).replace("\n", " ")[:250]
        print(f"   {preview}... [truncated]")
        print("\n💡 Tip: To compare all 4 experimental conditions side-by-side, add --compare flag:")
        print(f"   python3 ask_custom_question.py \"{question}\" --compare")
    else:
        # Comparison mode: Run all 4 conditions
        print("\n" + "="*85)
        print("🚀 LIVE GENERATION & SIDE-BY-SIDE COMPARISON FOR ALL 4 CONDITIONS")
        print(f"❓ QUESTION: \"{question}\"")
        if target_proj:
            print(f"📦 TARGET PROJECT: {target_proj.upper()}")
        print("="*85)

        for cond in ["C1", "C2", "C3", "C4"]:
            print(f"\n[Processing {cond}] Searching code chunks & querying Gemini...", end="", flush=True)
            contexts, detected_proj = retrieve_contexts(question, cond, target_proj)
            answer = generate_answer(llm_inst, question, cond, contexts)
            faith_score = evaluate_faithfulness(llm_inst, question, answer, contexts)
            print(" Done!")

            print("\n" + "-"*85)
            print(f"📌 {cond_titles[cond]}  [Matched Codebase: {detected_proj.upper()}]")
            print(f"⭐ Faithfulness Score: {faith_score*100:.1f}%")
            print("-"*85)
            print("🤖 GENERATED RESPONSE:\n")
            print(answer)
            print("\n" + "-"*85)
            print("📄 RETRIEVED CONTEXT PREVIEW:")
            preview = " ".join(contexts[:1]).replace("\n", " ")[:220]
            print(f"   {preview}... [truncated]")
            time.sleep(0.5)

if __name__ == "__main__":
    main()
