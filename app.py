"""Streamlit UI only. Reads inputs, calls logic.py, shows results. No business rules here.

Run: uv run streamlit run app.py
"""
import json
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

import explain
import logic

LOG = Path(__file__).parent / "data" / "decisions.csv"

st.set_page_config(page_title="Rebalance · Action Hub prototype", layout="wide")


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
    st.warning(f"Excluded {x['site']} {x['name']}: {x['reason']}. Fix the data feed to include it.")

# ---- 2. What should we do ----
st.header("2 · What should we do")
chart = pd.DataFrame([{"site": f"{r['site']} {r['name']}", "option": f"{o['action']} {o['source_name']}".strip(),
                       "better than doing nothing ($)": o["net"] if o["feasible"] else 0}
                      for r in recs for o in r["options"]])
if not chart.empty:
    fig = px.bar(chart, x="better than doing nothing ($)", y="site", color="option", barmode="group", orientation="h", height=300)
    fig.update_layout(margin=dict(l=0, r=0, t=10, b=0), legend_title_text="")
    st.plotly_chart(fig, width="stretch")
else:
    st.success("No site is short this week. Doing nothing is the right call.")

spare_at_start = dict(zip(result["positions"]["site"], result["positions"]["surplus"]))


def shared_source_note(r):
    """Explain any spare trucks that sites decided earlier already took from this site's sources."""
    notes = []
    for src in sorted({o["source"] for o in r["options"] if o["source"]}):
        earlier = [x for x in recs if x["order"] < r["order"] and x["chosen"]["source"] == src and x["chosen"]["trucks"]]
        if not earlier:
            continue
        label = next(o["source_name"] for o in r["options"] if o["source"] == src)
        taken = ", ".join(f"{x['name']} took {x['chosen']['trucks']:g} ({x['chosen']['action']}, "
                          f"${x['per_truck']:,.0f} per truck)" for x in earlier)
        left = spare_at_start[src] - sum(x["chosen"]["trucks"] for x in earlier)
        notes.append(f"{label} had {spare_at_start[src]:g} spare. Decided first because they earn more per truck: "
                     f"{taken}. That left {left:g} for {r['name']}"
                     + (f" (${r['per_truck']:,.0f} per truck here)." if r["per_truck"] else "."))
    return notes


for r in recs:
    c = r["chosen"]
    v = cfg["value_per_rental"]
    verb = {"haul": f"Haul {c['trucks']:g} trucks from {c['source_name']}",
            "pricing": f"Offer incentive: redirect {c['trucks']:g} one-way returns from {c['source_name']}",
            "do nothing": "Do nothing"}[c["action"]]
    with st.container(border=True):
        st.subheader(f"{r['site']} {r['name']} · {verb}")
        st.caption(f"Short {r['short']:g} trucks · needs approval from: {r['owner']}")
        if c["action"] == "do nothing":
            st.markdown(f"**Without action:** lose ${r['cost_of_nothing']:,.0f} in rentals. "
                        f"**No option recovers more than it costs**, so accept the shortfall.")
        else:
            recovered, spend = c["trucks"] * v, c["trucks"] * v - c["net"]
            st.markdown(f"**Without action:** lose ${r['cost_of_nothing']:,.0f} in rentals. "
                        f"**With this plan:** recover ${recovered:,.0f}, spend ${spend:,.0f} → "
                        f"**${c['net']:,.0f} better off.** Still short after: {r['still_short']:g}.")
        for note in shared_source_note(r):
            st.warning(note)
        left, right = st.columns([3, 2])
        with left:
            possible = [o for o in r["options"] if o["feasible"]]
            ruled_out = [o for o in r["options"] if not o["feasible"]]
            opts = pd.DataFrame([{"option": o["action"], "from": o["source_name"], "trucks": o["trucks"],
                                  "cost per truck $": o["cost_per_truck"],
                                  "net per truck $": 0 if o["action"] == "do nothing" else v - o["cost_per_truck"],
                                  "total cost this week $": round((r["short"] - o["trucks"]) * v + o["trucks"] * o["cost_per_truck"]),
                                  "better than doing nothing by $": round(o["net"]),
                                  "": "✓ recommended" if o is c else ""} for o in possible])
            st.markdown("**Options that can happen**")
            st.dataframe(opts, hide_index=True, width="stretch")
            st.caption(f"total cost this week = trucks still short × ${v:,.0f} lost + trucks moved × cost per truck · "
                       f"better than doing nothing by = trucks moved × net per truck "
                       f"(net per truck = ${v:,.0f} − cost per truck)")
            if ruled_out:
                with st.expander(f"Considered and ruled out ({len(ruled_out)})"):
                    for o in ruled_out:
                        where = f" from {o['source_name']}" if o["source_name"] else ""
                        st.write(f"- **{o['action']}**{where}: {o['reason']}")
            st.info(f"**What would change this answer:** {r['break_even']['text']}")
        with right:
            facts = explain.facts(r, cfg)
            text, source, problems = cached_explanation(json.dumps(facts, sort_keys=True, default=str), use_ai)
            st.markdown(f"**Why** · _{source}_")
            st.write(text)
            if problems:
                st.caption("Check found: " + "; ".join(problems))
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
view = logic.branch_view(result, cfg)
view = view[(view["trucks_in"] > 0) | (view["trucks_out"] > 0)]
st.dataframe(view.rename(columns={"rental_value": "own rental value $", "credit": "credit received $"}),
             hide_index=True, width="stretch")
st.caption(f"Sending sites give up only trucks above their buffer (assumed to earn $0 this week) and get a credit. "
           f"The credit moves value between sites; the network total stays ${s['net_value']:,.0f}.")

# ---- Decision log ----
st.header("Decision log")
if LOG.exists():
    st.dataframe(pd.read_csv(LOG).iloc[::-1], hide_index=True, width="stretch")
else:
    st.caption("No decisions yet. Nothing executes; the prototype ends at an approved plan.")
