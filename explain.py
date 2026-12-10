"""The AI layer: the model explains a recommendation that logic.py already computed.

It never computes or changes a number. Its text is checked by plain code:
  1. every number in the text must match a computed fact (within rounding)
  2. the text must name the action the code chose
If either check fails, or there's no API key, the template explanation is shown instead.
"""
import os
import re

from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-sonnet-5-5"
ACTION_WORDS = {"haul": ["haul"], "pricing": ["pricing", "incentive"], "do nothing": ["do nothing"]}
LEVER_WORDS = {"haul": ["haul"], "pricing": ["pricing", "incentive", "discount", "price"]}


def facts(rec, cfg):
    """The only numbers the model is allowed to use, all computed by logic.py."""
    c = rec["chosen"]
    return {
        "site": f"{rec['site']} {rec['name']}",
        "action": c["action"],
        "action_words": {"haul": "haul", "pricing": "pricing incentive", "do nothing": "do nothing"}[c["action"]],
        "source_site": c["source_name"],
        "trucks_short": rec["short"],
        "trucks_recovered": c["trucks"],
        "still_short": rec["still_short"],
        "net_value_usd": round(c["net"]),
        "cost_per_truck_usd": round(c["cost_per_truck"]),
        "value_per_rental_usd": cfg["value_per_rental"],
        "cost_of_doing_nothing_usd": round(rec["cost_of_nothing"]),
        "credit_to_sending_site_usd": round(rec["credit_to_source"]),
        "assumed_response_rate_pct": round(cfg["response_rate"] * 100),
        "break_even": rec["break_even"]["text"],
        "levers_available_here": ", ".join(available(rec)) or "none",
    }


def available(rec):
    """Levers that have a route to this site, even if the source has no trucks left right now."""
    return sorted({o["action"] for o in rec["options"] if o["action"] != "do nothing" and o.get("route", True)})


def template(f):
    """Plain-code fallback. Always correct, a bit stiff."""
    if f["action"] == "do nothing":
        hq = (f"HQ: do nothing at {f['site']} and accept a shortfall of {f['trucks_short']:g}. No option pays for itself; "
              f"the shortfall costs about ${f['cost_of_doing_nothing_usd']:,}.")
        branch = f"Branch: no trucks move, so no other site is affected."
    else:
        verb = "Haul" if f["action"] == "haul" else "Offer a one-way incentive to redirect"
        hq = (f"HQ: {verb} {f['trucks_recovered']:g} trucks from {f['source_site']} to {f['site']}. "
              f"Net value ${f['net_value_usd']:,} against doing nothing, at ${f['cost_per_truck_usd']:,} per truck.")
        branch = (f"Branch: {f['source_site']} gives up {f['trucks_recovered']:g} spare trucks above its buffer "
                  f"and is credited ${f['credit_to_sending_site_usd']:,}.")
    return f"{hq}\n\n{branch}\n\nRevenue management: {f['break_even']}"


PROMPT = """You explain a fleet rebalancing recommendation to three readers at a truck rental company.
Write exactly three short paragraphs, starting "HQ:", "Branch:" and "Revenue management:".
- HQ cares about network dollars. Branch managers care about their own site's trucks and credit.
  Revenue management cares about when pricing beats hauling.
- Use ONLY the numbers in the facts below. Do not calculate, round differently, or add new numbers.
- Name the recommended action using the exact words in action_words.
- Only mention levers listed in levers_available_here.
- Under 120 words in total.

Facts:
{facts}"""


def ask_model(f):
    from anthropic import Anthropic

    client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], timeout=30)
    lines = "\n".join(f"- {k}: {v}" for k, v in f.items())
    response = client.messages.create(model=MODEL, max_tokens=2000,
                                      messages=[{"role": "user", "content": PROMPT.format(facts=lines)}])
    # The response can include a thinking block first; keep only the text blocks.
    return "".join(b.text for b in response.content if b.type == "text")


def numbers_in(text):
    """Every number written in the text: '$1,200' -> 1200, '25%' -> 25, '10.2' -> 10.2."""
    return [float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*\.?\d*", text)]


def check(text, f):
    """Return a list of problems. An empty list means the text passed."""
    allowed = set()
    for v in f.values():
        if isinstance(v, (int, float)):
            allowed.add(float(v))
        elif isinstance(v, str):
            allowed.update(numbers_in(v))
    problems = [f"number {n:g} is not in the computed facts" for n in numbers_in(text)
                if not any(abs(n - a) <= 0.5 for a in allowed)]
    lower = text.lower()
    if not any(w in lower for w in ACTION_WORDS[f["action"]]):
        problems.append(f"does not name the chosen action ({f['action']})")
    for lever, words in LEVER_WORDS.items():
        if lever not in f["levers_available_here"] and any(w in lower for w in words):
            problems.append(f"mentions {lever}, which isn't available at this site")
    return problems


def explain(rec, cfg, use_ai=True):
    """Returns (text, source, problems). source is 'AI, verified', 'template' or 'template (AI failed check)'."""
    return explain_facts(facts(rec, cfg), use_ai)


def explain_facts(f, use_ai=True):
    if not use_ai or not os.environ.get("ANTHROPIC_API_KEY"):
        return template(f), "template", []
    try:
        text = ask_model(f)
    except Exception as e:  # network, auth, rate limit: the app must still work
        return template(f), "template (AI unavailable)", [str(e)[:120]]
    problems = check(text, f)
    if problems:
        return template(f), "template (AI failed check)", problems
    return text, "AI, verified", []


if __name__ == "__main__":
    # Smoke test: uv run python explain.py
    import logic

    sites, routes, cfg = logic.load()
    for r in logic.plan(sites, routes, cfg)["recommendations"]:
        text, source, problems = explain(r, cfg)
        print(f"--- {r['site']} [{source}] {problems}\n{text}\n")
