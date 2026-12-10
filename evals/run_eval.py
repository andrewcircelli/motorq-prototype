"""Offline evaluation of the AI explanations. Needs ANTHROPIC_API_KEY. Run: uv run python evals/run_eval.py

Scenarios: the base data plus three assumption changes that flip decisions.
Each recommendation is explained RUNS times. Scoring is plain code (the same checker the app uses):
no model grades the model.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import explain  # noqa: E402
import logic  # noqa: E402

RUNS = 3
SCENARIOS = {
    "base": {},
    "low response (9%)": {"response_rate": 0.09},
    "expensive hauling (2x)": {"haul_cost_multiplier": 2.0},
    "high rental value ($400)": {"value_per_rental": 400},
}

sites, routes, base = logic.load()
total = passed = 0
failures = []
for name, overrides in SCENARIOS.items():
    cfg = {**base, **overrides}
    for rec in logic.plan(sites, routes, cfg)["recommendations"]:
        f = explain.facts(rec, cfg)
        for _ in range(RUNS):
            problems = explain.check(explain.ask_model(f), f)
            total += 1
            passed += not problems
            if problems:
                failures.append(f"{name} / {rec['site']}: {problems}")

print(f"{passed}/{total} explanations passed the check ({passed / total:.0%}).")
print("\n".join(failures) or "No failures.")
