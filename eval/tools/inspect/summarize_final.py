import pandas as pd
import os

eval_dir = os.path.dirname(os.path.abspath(__file__))
res_path = os.path.join(eval_dir, "ragas_faithfulness_results.csv")
strong_path = os.path.join(eval_dir, "ragas_faithfulness_strong_judge_results.csv")

df = pd.read_csv(res_path)
print("="*75)
print(f"📊 SPRINGLENS BENCHMARK EVALUATION SUMMARY (TOTAL ROWS: {len(df)})")
print("="*75)

print("\n1. BREAKDOWN BY CODEBASE CORPUS & EXPERIMENTAL CONDITION:")
print("-" * 75)
p_summary = df.groupby(['project', 'condition'])['faithfulness'].agg(['count', 'mean'])
p_summary['mean'] = (p_summary['mean'] * 100).map("{:.2f}%".format)
p_summary.columns = ['Sample Size (N)', 'Primary Judge Faithfulness']
print(p_summary.to_string())

print("\n" + "="*75)
print("2. OVERALL DUAL-JUDGE FAITHFULNESS SUMMARY (ALL 200 TEST CASES):")
print("=" * 75)

o_summary = df.groupby('condition')['faithfulness'].agg(['count', 'mean'])
o_summary['Primary Judge (flash-lite)'] = (o_summary['mean'] * 100).map("{:.2f}%".format)

if os.path.exists(strong_path):
    df_strong = pd.read_csv(strong_path)
    strong_means = df_strong.groupby('condition')['faithfulness_strong_judge'].mean() * 100
    o_summary['Independent Judge (flash)'] = strong_means.map("{:.2f}%".format)

cond_names = {
    'C1': 'C1: Token Dense (Baseline)',
    'C2': 'C2: Token Hybrid',
    'C3': 'C3: AST Dense',
    'C4': 'C4: Proposed SpringLens Full'
}
o_summary['Condition Description'] = [cond_names.get(c, c) for c in o_summary.index]

display_cols = ['Condition Description', 'Sample Size (N)', 'Primary Judge (flash-lite)']
if 'Independent Judge (flash)' in o_summary.columns:
    display_cols.append('Independent Judge (flash)')

o_summary['Sample Size (N)'] = o_summary['count']
print(o_summary[display_cols].to_string())
print("="*75 + "\n")
