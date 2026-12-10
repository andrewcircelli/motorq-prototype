"""Streamlit UI only. Reads inputs, calls logic.py, shows results. No business rules here.

Run: uv run streamlit run app.py
"""
import json
import os
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

import explain
import logic

LOG = Path(__file__).parent / "data" / "decisions.csv"

st.set_page_config(page_title="Rebalance · Action Hub prototype", layout="wide")

# Hosted on Streamlit Cloud, the API key arrives as a secret. Copy it into the environment, where explain.py reads it.
# Locally there's no secrets file, so the key comes from .env instead.
try:
    if "ANTHROPIC_API_KEY" in st.secrets:
        os.environ.setdefault("ANTHROPIC_API_KEY", st.secrets["ANTHROPIC_API_KEY"])
except Exception:
    pass


@st.cache_data(show_spinner="Writing explanation…")
def cached_explanation(facts_json, use_ai):
    return explain.explain_facts(json.loads(facts_json), use_ai)


# ---- Assumptions (sidebar): every change recomputes the whole page ----
sites, routes, base = logic.load()
with st.sidebar:
    st.header("Assumptions")
    st.caption("Defaults come from data/config.json. Change any one and everything recomputes.")
    cfg = dict(base)
    cfg["value_per_rental"] = st.slider("Value of a recovered rental ($)", 50, 400, base["value_per_rental"], 10,
                                        help="Revenue per rental, net of customers who would rebook anyway.")
    cfg["response_rate"] = st.slider("Pricing response rate (%)", 0, 60, int(base["response_rate"] * 100), 1,
                                     help="Share of one-way customers who take the incentive. The biggest unknown.") / 100
    cfg["incentive"] = st.slider("Incentive per redirected customer ($)", 0, 150, base["incentive"], 5)
    cfg["haul_cost_multiplier"] = st.slider("Haul cost multiplier", 0.5, 2.5, base["haul_cost_multiplier"], 0.1,
                                            help="Scales every route's haul cost (fuel, drivers, carriers).")
    cfg["buffer"] = st.slider("Safety buffer per site (trucks)", 0, 5, base["buffer"], 1)
    cfg["credit_share"] = st.slider("Credit to sending site (%)", 0, 100, int(base["credit_share"] * 100), 10,
                                    help="Policy proposal: the sending site is credited this share of the rental.") / 100
    use_ai = st.toggle("AI explanations (checked)", value=True,
                       help="Off, or no API key: plain template. Numbers never come from the model.")

result = logic.plan(sites, routes, cfg)
recs, s = result["recommendations"], result["summary"]

st.title("Rebalance: an Action Hub prototype")
st.caption("All data is synthetic. Numbers show how the tool behaves, not customer results. "
           "Supply = Motorq vehicle status by geofence · Demand = customer reservations, next 7 days.")

# ---- 1. What's happening ----
st.header("1 · What's happening")
k = st.columns(4)
k[0].metric("Trucks short, next 7 days", f"{s['trucks_short']:g}")
k[1].metric("Rental value at risk", f"${s['revenue_at_risk']:,.0f}")
k[2].metric("Trucks recovered by the plan", f"{s['trucks_recovered']:g}")
k[3].metric("Plan beats doing nothing by", f"${s['net_value']:,.0f}",
            help="Total cost this week (rentals lost + haul and incentive spend), doing nothing minus the plan.")

st.subheader("Where each site ends up over the next 7 days")
st.caption("Window: the next 7 days from today's run. In production this reruns nightly (rolling). "
           "Read each row left to right: it's one subtraction.")
p = result["positions"]
pos = pd.DataFrame({
    "site": p["site"] + " " + p["name"],
    "on lot now": p["on_lot"],
    "+ one-way arriving": p["oneway_in"],
    "− one-way leaving": p["oneway_out"],
    "− needed for round trips": p["round_trip_need"],
    "= gap": p["gap"],
    "spare above buffer": p["surplus"],
    "in plain words": [
        f"{r.on_lot:g} + {r.oneway_in:g} − {r.oneway_out:g} − {r.round_trip_need:g} = {r.gap:g} → "
        + (f"{r.short:g} short" if r.short > 0 else f"{r.surplus:g} spare" if r.surplus > 0 else "balanced")
        for r in p.itertuples()],
})
st.dataframe(pos, hide_index=True, width="stretch")
st.caption("On lot now: Motorq vehicle status by geofence. Arriving / leaving / round trips: customer reservations. "
           "Round trips leave and come back, so they count once, as trucks needed on the busiest day. "
           f"Spare = gap minus a safety buffer of {cfg['buffer']} trucks, so a site is never stripped bare.")
for x in result["excluded"]:
    plain = {"on_lot": "trucks on the lot", "oneway_in": "one-way arrivals", "oneway_out": "one-way departures",
             "round_trip_need": "trucks needed for round trips"}
    problem, fields = x["reason"].split(" ", 1)
    what = ", ".join(plain.get(f.strip(), f.strip()) for f in fields.split(","))
    st.warning(f"**{x['name']} is left out of this week's plan:** its reservation data is {problem} ({what}). "
               f"The tool flags it instead of guessing, so a bad data feed can't produce a bad recommendation.")

# ---- 2. What should we do ----
st.header("2 · What should we do")
v = cfg["value_per_rental"]
if recs:
    st.markdown("**Cost of each shortfall this week: doing nothing vs. the recommendation** (lost rentals + money spent)")
    bars = pd.DataFrame(
        [{"site": r["name"], "choice": "Do nothing", "cost": r["cost_of_nothing"]} for r in recs] +
        [{"site": r["name"], "choice": "Recommended", "cost": r["cost_of_nothing"] - r["chosen"]["net"]} for r in recs])
    fig = px.bar(bars, x="site", y="cost", color="choice", barmode="group", text_auto="$,.0f", height=320,
                 color_discrete_map={"Do nothing": "#b0b7bc", "Recommended": "#2e6f8e"})
    fig.update_layout(margin=dict(l=0, r=0, t=10, b=0), legend_title_text="", yaxis_title="$ this week", xaxis_title="")
    st.plotly_chart(fig, width="stretch")
    st.caption(f"The gap between each pair of bars is what the recommendation saves. Together: "
               f"${s['revenue_at_risk']:,.0f} → ${s['revenue_at_risk'] - s['net_value']:,.0f}, "
               f"a saving of ${s['net_value']:,.0f}.")
else:
    st.success("No site is short this week. Doing nothing is the right call.")

for r in recs:
    c = r["chosen"]
    verb = {"haul": f"Haul {c['trucks']:g} trucks from {c['source_name']}",
            "pricing": f"Offer incentive: redirect {c['trucks']:g} one-way returns from {c['source_name']}",
            "do nothing": "Do nothing"}[c["action"]]
    with st.container(border=True):
        st.subheader(f"{r['name']}: {verb}")
        left, right = st.columns([3, 2])
        with left:
            st.markdown("\n".join(f"{i}. {line}" for i, line in enumerate(logic.story(r, result, cfg), 1)))
            st.info(f"**What would change this answer:** {r['break_even']['text']}")
            st.caption(f"Needs approval from: {r['owner']}")
        with right:
            facts = explain.facts(r, cfg)
            text, source, problems = cached_explanation(json.dumps(facts, sort_keys=True, default=str), use_ai)
            st.markdown(f"**For each reader** · _{source}_")
            st.write(text)
            if problems:
                st.caption("Check found: " + "; ".join(problems))
        with st.expander("Show the math: every option considered"):
            possible = [o for o in r["options"] if o["feasible"]]
            opts = pd.DataFrame([{"option": o["action"], "from": o["source_name"], "trucks": o["trucks"],
                                  "cost per truck $": o["cost_per_truck"],
                                  "net per truck $": 0 if o["action"] == "do nothing" else v - o["cost_per_truck"],
                                  "total cost this week $": round(r["cost_of_nothing"] - o["net"]),
                                  "better than doing nothing by $": round(o["net"]),
                                  "": "✓ recommended" if o is c else ""} for o in possible])
            st.dataframe(opts, hide_index=True, width="stretch")
            st.caption(f"net per truck = ${v:,.0f} − cost per truck · better than doing nothing by = trucks × net per truck · "
                       f"total cost this week = lost rentals + money spent")
            for o in [o for o in r["options"] if not o["feasible"]]:
                where = f" from {o['source_name']}" if o["source_name"] else ""
                st.write(f"- Ruled out: **{o['action']}**{where}: {o['reason']}")
        a, b, _ = st.columns([1, 1, 4])
        for col, decision in [(a, "approve"), (b, "reject")]:
            if col.button(decision.capitalize(), key=f"{decision}-{r['site']}"):
                row = {"time": datetime.now().isoformat(timespec="seconds"), "site": r["site"], "decision": decision,
                       "action": c["action"], "source": c["source"], "trucks": c["trucks"], "net_value": round(c["net"]),
                       "owner": r["owner"], "assumptions": json.dumps(cfg)}
                pd.DataFrame([row]).to_csv(LOG, mode="a", header=not LOG.exists(), index=False)
                st.toast(f"Logged: {decision} {r['site']}")

# ---- 3. Who gains, who gives ----
st.header("3 · Network view vs. branch view")
st.dataframe(logic.reconcile(result, cfg).rename(columns={"amount": "$"}), hide_index=True, width="stretch")
st.caption(f"Sending sites give up only trucks above their buffer (assumed to earn $0 this week) and are credited "
           f"{cfg['credit_share']:.0%} of the rentals those trucks earn elsewhere. The credit moves value between "
           f"sites; it never changes the network total. HQ pays haul and incentive costs centrally.")

# ---- Decision log ----
st.header("Decision log")
if LOG.exists():
    st.dataframe(pd.read_csv(LOG).iloc[::-1], hide_index=True, width="stretch")
else:
    st.caption("No decisions yet. Nothing executes; the prototype ends at an approved plan.")
