# Token Economics for the "Ofek Cars" Research Agent

**Authors:** RIVKY PERETZ, YEHUDIT POLLACK

Token economics and model choice for an AI research agent: measuring cost, latency and quality, prompt caching, and model routing.
The company, documents, websites and data are fictional.

The full write-up (in Hebrew) is in [REPORT.md](REPORT.md).

## The goal

The research agent passes its quality gate (citations, groundedness, coverage), but every answer ran on Sonnet with no cache. The finance team asked to cut the cost per answer in half, without losing quality and without making the agent slower.
We measured quality, cost and time on the same dataset (30 tasks × 3 trials), added prompt caching, found what broke it, routed questions between Haiku and Sonnet, and added a budget rule to the gate.

## What we built

| Step | File | What it does |
|---|---|---|
| 2a. Prompt caching | `research/llm.py` | `build_request` adds two cache breakpoints: an explicit one on the system prompt (tools + system are the same in every run), and the top-level automatic one (each turn reads the whole conversation so far from the cache). |
| 2b. The cache breaker | `research/prompts.py` | The system prompt started with a run id and the current time, so the prefix was different in every run and no run could read what another run wrote (`prefix` 0%). The header moved to the end of the first user message: the logging team still gets it, and `prefix` went from 0% to 99%. |
| 3b. Router | `research/router.py` (`route`) | Rules on the question text only, no metadata. A multi-part question goes to Sonnet, and so does a price or warranty question that names no year (those topics have a superseded document that Haiku often quotes). Everything else goes to Haiku. |
| 3c. Cascade | `research/router.py` (`needs_escalation`) | Haiku answers first. Five cheap checks on what the run recorded: no answer at all; a cited source that was never fetched; a cited superseded document; fewer cited claims than question parts; a question part that no cited sentence covers. If any check fails, the question runs again on Sonnet. |
| Hybrid (ours) | `research/router.py` (`needs_strong_model`), `research/agent.py`, `research/configs.py` | Multi-part questions go straight to Sonnet, because Haiku fails them every time and the cascade paid twice for them. Every other question goes through the cascade. |
| 6. Budget gate | `gate.py` (`check`), `thresholds.json` | `cost_per_task` ≤ 0.008 and `latency_p95` ≤ 15. Fail closed: a missing value is a failure, and so is a rule with no `max`. |

## Results

30 research tasks (including 10 we wrote) × 3 trials, simulated model (`LLM_BACKEND=sim`, deterministic). Each configuration is a Langfuse experiment and starts with a cold cache.

| Config | $ / answer | vs baseline | p50 | p95 | cache | prefix | on Haiku | escalated | pass rate |
|---|---|---|---|---|---|---|---|---|---|
| baseline | 0.0163 | | 9.3s | 13.9s | 0% | 0% | 0% | | 0.93 |
| cached (before the fix) | 0.0128 | −21% | 9.1s | 13.5s | 47% | 0% | 0% | | 0.93 |
| cached | 0.0106 | −35% | 9.0s | 13.4s | 64% | 99% | 0% | | 0.93 |
| haiku | 0.0005 | −97% | 4.4s | 5.6s | 66% | 99% | 100% | | **0.73** |
| opus | 0.0212 | +30% | 13.1s | **19.8s** | 64% | 99% | 0% | | 0.93 |
| routed | 0.0061 | −62% | 5.7s | 13.4s | 64% | 98% | 50% | | 0.93 |
| cascade | 0.0032 | −80% | 4.6s | **17.0s** | 65% | 99% | 78% | 22% | 0.93 |
| **hybrid (chosen)** | **0.0048** | **−71%** | **4.6s** | **13.5s** | 64% | 98% | 68% | 9% | **0.93** |

**Where Haiku fails:** `stale` (1.00 → 0.40), `synthesis` (1.00 → 0.50) and `seo_bait` (1.00 → 0.67). It quotes the superseded 2024 price list, and it answers only one part of a multi-part question.

**The decision** (`compare_configs.py ... --max-p95 15`: at most 3 points lost in pass rate, no category drops by more than 20 points): `haiku` is out on quality, `opus` and `cascade` are out on p95, and **`hybrid` is the cheapest allowed configuration: 71% cheaper than baseline**, with the same quality in every category and a p50 twice as fast. At 2,000 questions a day that is about $288 a month instead of $978.

**Gate:** `baseline` is blocked on cost (0.01629 > 0.008), `cascade` on latency (p95 17.02 > 15), and `haiku` on quality and regressions. `hybrid` passes and is the approved baseline (28/30 tasks).

**Pull requests** (base branch `lesson-5`, gate run by GitHub Actions):
- [PR #3](https://github.com/rivky9523/research-evals/pull/3): `ACTIVE = "hybrid"`. ✅ Pass.
- [PR #4](https://github.com/rivky9523/research-evals/pull/4): `ACTIVE = "haiku"`. ❌ Regression: `must_not_say 0.900 < 0.95; vital_covered 0.806 < 0.85; task_pass_rate 0.733 < 0.9`, plus 6 tasks that passed in hybrid and fail now (y01, t01, m05, m06, m07, m10).

## Screenshots

| | |
|---|---|
| Terminal output of `python compare_configs.py baseline cached haiku opus routed cascade hybrid --max-p95 15`: the decision | ![decision](screenshots/compare-configs-decision.png) |
| Terminal output of `python gate.py --config baseline`: blocked on cost | ![gate baseline](screenshots/gate-baseline-blocked.png) |
| Terminal output of `python gate.py --config cascade`: blocked on p95 latency | ![gate cascade](screenshots/gate-cascade-blocked.png) |
| Terminal output of `python gate.py --config hybrid`: passed | ![gate hybrid](screenshots/gate-hybrid-passed.png) |
| [PR #3](https://github.com/rivky9523/research-evals/pull/3), `ACTIVE = "hybrid"`: the gate passes | ![passed pr](screenshots/passed-pr-comment.png) |
| [PR #3](https://github.com/rivky9523/research-evals/pull/3), Checks tab: the `gate` job succeeded | ![passed checks](screenshots/passed-pr-checks.png) |
| [PR #4](https://github.com/rivky9523/research-evals/pull/4), `ACTIVE = "haiku"`: the gate blocks it on quality and regressions | ![blocked pr](screenshots/blocked-pr-comment.png) |
| [PR #4](https://github.com/rivky9523/research-evals/pull/4), Checks tab: the `gate` job failed | ![blocked checks](screenshots/blocked-pr-checks.png) |

## How to run

Python 3.10+.

```
pip install -r requirements.txt
copy .env.example .env          # Mac/Linux: cp. Fill in the Langfuse keys.
python check_setup.py
python build_dataset.py         # uploads the 30 tasks to Langfuse
python bench.py --config baseline,cached,haiku,opus,routed,cascade,hybrid
python compare_configs.py baseline cached haiku opus routed cascade hybrid --max-p95 15
python gate.py --config baseline            # blocked: cost
python gate.py --config hybrid --approve    # passes, writes baseline.json
```

No Claude API key is needed: the agent and the judges run on a free, deterministic simulated model (Haiku, Sonnet and Opus sizes, real prices, a cache with the Claude API rules).
Without Langfuse keys everything still runs locally, and the results are saved to `runs/`.

## Project layout

| Path | Contents |
|---|---|
| `research/` | The agent: tools and loop (`agent.py`), the request and the models (`llm.py`), prompts (`prompts.py`), router and cascade (`router.py`), configurations (`configs.py`), prices (`pricing.py`), the simulated cache (`sim_cache.py`) |
| `corpus/` | The documents the agent searches: company docs and three "web" pages |
| `evals/` | Tasks, code evaluators, judges, experiment runner |
| `bench.py`, `compare_configs.py` | Measure configurations (quality, cost, time) and pick one under explicit rules |
| `gate.py`, `thresholds.json`, `baseline.json` | The quality and budget gate |
| `.github/workflows/eval-gate.yml` | The GitHub Actions workflow (runs the gate on every PR) |
| `screenshots/` | The screenshots above |
| `REPORT.md` | The report (Hebrew) |

`.env` (keys) and `runs/` (local results) are not committed.
