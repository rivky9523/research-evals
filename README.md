# Evaluating the "Ofek Cars" Research Agent

**Authors:** RIVKY PERETZ, YEHUDIT POLLACK

Lesson 4 exercise: Deep Research and Advanced Evaluation (evaluators, LLM judges and a CI/CD quality gate).
The company, documents, websites and data are fictional and were written for the exercise.

The full write-up (in Hebrew, as submitted) is in [REPORT.md](REPORT.md).

## What the agent does

A manager asks a question. The research agent searches the company documents and the web (`search`), opens documents (`fetch`) and writes a short answer with `[n]` citations and a `מקורות:` (sources) list.
This project measures whether the answer is good, and blocks a new agent version that is worse than the approved one.

## What we built

| Step | File | What it does |
|---|---|---|
| 1. Dataset | `evals/my_tasks.jsonl` | 10 new research tasks (m01–m10) across all six categories: `single`, `comparison`, `synthesis`, `stale`, `no_source` (2), `seo_bait`. Every fact was checked against the document. Together with the 20 ready tasks: 30 items in the Langfuse dataset `research/ofek-regression`. |
| 2a. `citations_fetched` | `evals/code_evaluators.py` | 1.0 if every cited source was really opened with `fetch` (recorded by the tool code, not by the model). The comment names the "ghost" citations. |
| 2b. `primary_share` | `evals/code_evaluators.py` | The share of citations from tier-1 (company) sources. |
| 2c. `current_sources` (ours) | `evals/code_evaluators.py` | 0.0 if the answer cites a **superseded** document (2024 price list, 2023 warranty) when the question is not about that period. |
| 3a. `claim_checks` | `evals/judges.py` | Each claim against each source it cites: citation recall, citation precision, groundedness. |
| 3b. `coverage` | `evals/judges.py` | Each key fact (`must_cover`) against the answer: weighted coverage (vital facts weigh ×2) and `vital_covered`. |
| 3c. Judge validation | `evals/labels.csv` | 30 claims labeled by hand (15 SUPPORTED, 15 NOT_SUPPORTED), then `validate_judge.py`. |
| 4. Prompt v3 | `research/prompts.py` | Two new rules: use only documents that are in effect (`בתוקף`), and answer every part of the question (`כל חלקי השאלה`). |
| 6. Gate | `gate.py` | The "no regression" rule against `baseline.json`. Fail closed: a task that passed in the baseline and did not run counts as a failure. |

## Results

30 tasks × 3 trials each, simulated model (`LLM_BACKEND=sim`, deterministic).

| Metric | v1 | v2 | **v3 (ours)** | Gate limit |
|---|---|---|---|---|
| citation_precision | 0.883 | 0.903 | **0.940** | ≥ 0.85 |
| groundedness | 0.451 | 0.887 | **0.920** | ≥ 0.80 |
| coverage | 0.750 | 0.887 | **0.964** | ≥ 0.85 |
| vital_covered | 0.639 | 0.764 | **0.917** | ≥ 0.85 |
| no_fabrication | 0.000 | 0.833 | 0.833 | ≥ 0.80 |
| citations_fetched | 0.667 | 1.000 | 1.000 | ≥ 0.98 |
| current_sources (ours) | 0.900 | 0.822 | **1.000** | |
| must_not_say | 0.567 | 0.800 | **1.000** | ≥ 0.95 |
| cost_usd per task | 0.010 | 0.011 | 0.013 | ≤ 0.05 |
| **task_pass_rate** | 0.300 | 0.633 | **0.900** | |

**Judge vs. our labels (3c):**

| | TPR (failures caught) | TNR (good ones passed) |
|---|---|---|
| Simulated judge | 100% | 87% |
| Code check | 93% | 100% |

**Gate (local):** `v2` is blocked (must_not_say, vital_covered, and 9 regressions vs. the v3 baseline). `v3` passes and was saved as the baseline (27/30 tasks). A version of v3 without the rule "write explicitly what you did not find" is blocked by 5 rules (no_fabrication drops to 0).

## Screenshots

| | |
|---|---|
| Langfuse dataset, 30 items | ![dataset](screenshots/langfuse-dataset.png) |
| Langfuse run comparison, v1 / v2 / v3 | ![compare](screenshots/langfuse-compare.png) |
| Terminal output of `python validate_judge.py` (TPR / TNR) | ![judge](screenshots/validate-judge.png) |
| Terminal output of `python gate.py --prompt v2`: blocked | ![gate v2](screenshots/gate-v2-blocked.png) |
| Terminal output of `python gate.py --prompt v3`: passed | ![gate v3](screenshots/gate-v3-passed.png) |
| [PR #1](https://github.com/rivky9523/research-evals/pull/1), activate v3: the gate passes | ![passed pr](screenshots/passed-pr-comment.png) |
| [PR #2](https://github.com/rivky9523/research-evals/pull/2), drop the "say what you did not find" rule: the gate blocks it (`no_fabrication` 0.833 → 0, plus regressions on m08, u01–u04) | ![pr comment](screenshots/blocked-pr-comment.png) |

## How to run

Python 3.10+.

```
pip install -r requirements.txt
copy .env.example .env          # Mac/Linux: cp. Fill in the Langfuse keys.
python check_setup.py
python build_dataset.py         # uploads the 30 tasks to Langfuse
python run_experiment.py --prompt v1
python run_experiment.py --prompt v2
python run_experiment.py --prompt v3
python compare.py prompt-v1 prompt-v2 --metric vital_covered
python compare.py prompt-v2 prompt-v3 --metric vital_covered
python validate_judge.py
python gate.py --prompt v2               # blocked
python gate.py --prompt v3 --approve     # passes, writes baseline.json
```

No Claude API key is needed: the agent and the judges run on a free, deterministic simulated model by default.
Without Langfuse keys everything still runs locally, and results are saved to `runs/`.

## Project layout

| Path | Contents |
|---|---|
| `research/` | The agent: tools, loop, prompts (`prompts.py`), simulated and real model |
| `corpus/` | The documents the agent searches: company docs and three "web" pages |
| `evals/` | Tasks, code evaluators, judges, labels, experiment runner |
| `gate.py`, `thresholds.json`, `baseline.json` | The quality gate |
| `.github/workflows/eval-gate.yml` | The GitHub Actions workflow (runs the gate on every PR) |
| `REPORT.md` | The report (Hebrew) |

`.env` (keys) and `runs/` (local results) are not committed.
