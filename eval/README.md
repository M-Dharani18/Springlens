# Evaluation

This folder holds everything used to evaluate SpringLens.

| Folder | Contents |
| --- | --- |
| `final/` | The inputs, scripts and results behind every number in the paper. |
| `archive/` | Earlier runs. They are kept for transparency, and no number in the paper uses them. |
| `tools/` | Inspection, demo and model-test helpers. No table depends on them. |

## Reproducing the paper (run from `eval/final/`)

1. Start the SpringLens backend and ingest both corpora under the `generic` and `ast_framework` strategies.
2. `python fetch_direct.py` does PetClinic retrieval through `/api/test/retrieve` and generation with gemini-3.5-flash-lite. It writes `ragas_raw_subset.json`.
3. `python run_ragas_faithfulness.py` (or `bash run_eval.sh`) scores PetClinic with the primary judge, gemini-3.5-flash-lite.
4. `python generate_and_eval_realworld_gemini.py` (or `bash run_gemini_realworld.sh`) generates and scores the RealWorld answers. It uses the per-question file lists in `experimental_results.json` and reads those files in full from a local RealWorld checkout. Set `RW_REPO_ROOT` in the script to your own path.
5. `python rescore_with_strong_gemini_35_flash.py` re-scores all 200 rows with the strong judge, gemini-3.5-flash.
6. `python entity_coverage_gemini.py` computes code entity coverage.
7. The paired tests are in `statistical_significance_*.csv`. (Add the script that produces them here.)

Warning: steps 3 to 6 overwrite the CSVs in this folder. Copy `final/` before you rerun anything.

| Paper table | File |
| --- | --- |
| IV, V (coverage) | `entity_coverage_gemini.csv`, `entity_coverage_summary.csv` |
| VI, VII (faithfulness) | `ragas_faithfulness_results.csv`, `ragas_faithfulness_strong_judge_results.csv` |
| VIII (paired tests) | `statistical_significance_primary_faithfulness.csv`, `statistical_significance_strong_judge_faithfulness.csv` |
| VI-A coverage p-values | `statistical_significance_entity_coverage.csv` |
