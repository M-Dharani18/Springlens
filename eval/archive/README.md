# Archive: earlier runs, not used in the paper

These files are kept for transparency. No table, figure or number in the paper comes from them.
Scripts here still contain paths from the original development machine, and they are not maintained.

## llama_explain_run/
This was the first full run through the backend `/api/test/explain` endpoint, with a local Ollama llama3.2:1b generator.
It produced `final/experimental_results.json`.
The final RealWorld pipeline still reuses that file's `sources_retrieved` lists, which are the files retrieved per question and condition.
Its answers and entity-coverage values were replaced by the Gemini runs in `final/`.
`experimental_results_v1_baseline.json` and `experimental_results_PREFIX_partial_backup.json` are earlier and partial versions of that run.

## superseded_scripts/
These scripts were replaced by the scripts in `final/`:
- `fetch_ragas_subset.py`: a first 5-question PetClinic subset, replaced by `fetch_direct.py`.
- `run_ragas_resume.py`: an attempt using the RAGAS library, replaced by the direct-prompt judge in `run_ragas_faithfulness.py`.
- `run_realworld_faithfulness.py` and `run_realworld_eval.sh`: scored the llama answers, replaced by `generate_and_eval_realworld_gemini.py`.

## SPRINGLENS_AI_HANDOVER_CONTEXT.md
These are working notes written during development. Some figures and claims in it are outdated. The paper and `final/` are authoritative.
