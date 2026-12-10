"""Business logic: every number the app shows is computed here, in plain tested Python.

No Streamlit and no model calls in this file, so it can be tested on its own.

The decision, per short site: haul trucks, pay a pricing incentive, or do nothing.
Each option is valued in dollars against doing nothing.

Window: the next 7 days from today's run (rolling: a nightly run looks 7 days ahead).

    on_lot           trucks parked at the site now                      (Motorq)
    oneway_in        one-way rentals that will end here                 (reservations)
    oneway_out       one-way rentals that start here and won't return   (reservations)
    round_trip_need  trucks needed for round-trip rentals, busiest day  (reservations)

    gap      = on_lot + oneway_in - oneway_out - round_trip_need
    short    = -gap, if gap < 0
    surplus  = gap - buffer, if above the buffer (never strip a site bare)

    haul     net = trucks x (value_per_rental - haul_cost)
    pricing  net = trucks x (value_per_rental - incentive)
             trucks = response_rate x one-way returns heading to a nearby surplus site
    nothing  net = 0, and the shortfall costs short x value_per_rental
"""
import json
from pathlib import Path

import pandas as pd

DATA = Path(__file__).parent / "data"
NUMERIC = ["on_lot", "round_trip_need", "oneway_in", "oneway_out"]


def load(data_dir=DATA):
    sites = pd.read_csv(data_dir / "sites.csv")
    routes = pd.read_csv(data_dir / "routes.csv")
    config = json.loads((data_dir / "config.json").read_text())
    return sites, routes, config


def validate(sites):
    """Split sites into usable rows and excluded rows. Excluded rows keep a visible reason."""
    excluded = []
    keep = []
    for _, row in sites.iterrows():
        missing = [c for c in NUMERIC if pd.isna(row[c])]
        negative = [c for c in NUMERIC if not pd.isna(row[c]) and row[c] < 0]
        if missing:
            excluded.append({"site": row["site"], "name": row["name"], "reason": "missing " + ", ".join(missing)})
        elif negative:
            excluded.append({"site": row["site"], "name": row["name"], "reason": "negative " + ", ".join(negative)})
        else:
            keep.append(row)
    return pd.DataFrame(keep).reset_index(drop=True), excluded


def positions(sites, buffer):
    """Each site's 7-day gap, shortfall and spare trucks above its buffer."""
    df = sites.copy()
    df["gap"] = df["on_lot"] + df["oneway_in"] - df["round_trip_need"] - df["oneway_out"]
    df["short"] = (-df["gap"]).clip(lower=0)
    df["surplus"] = (df["gap"] - buffer).clip(lower=0)
    df["status"] = df.apply(lambda r: "short" if r["short"] > 0 else ("surplus" if r["surplus"] > 0 else "balanced"), axis=1)
    return df


def options_for(site, short, routes, surplus, pool, cfg, names=None, gaps=None):
    """All options for one short site, given what's still available at each source site.

    surplus and pool are dicts: spare trucks and redirectable one-way returns per source site.
    Infeasible options are kept, with a reason, so the user can see why they weren't chosen.
    """
    v = cfg["value_per_rental"]
    names = names or {}
    gaps = gaps or {}
    opts = []
    for _, r in routes[routes["to_site"] == site].iterrows():
        src = r["from_site"]
        if src not in surplus:
            continue  # source site was excluded or isn't in the data
        spare = surplus[src]
        label = f"{src} {names.get(src, '')}".strip()
        cost = r["haul_cost"] * cfg["haul_cost_multiplier"]
        if spare <= 0:
            if src in gaps and gaps[src] - cfg["buffer"] <= 0:
                why = f"{label} needs its trucks: gap {gaps[src]:g}, buffer {cfg['buffer']} → 0 spare"
            else:
                why = f"{label}'s spare trucks already went to other sites"
            opts.append({"action": "haul", "source": src, "source_name": label, "trucks": 0, "net": 0.0,
                         "cost_per_truck": cost, "feasible": False, "reason": why})
        else:
            k = min(short, spare)
            opts.append({"action": "haul", "source": src, "source_name": label, "trucks": k, "net": k * (v - cost),
                         "cost_per_truck": cost, "feasible": True, "reason": ""})
        if r["nearby"] == "yes":
            k = min(short, spare, cfg["response_rate"] * pool[src])
            opts.append({"action": "pricing", "source": src, "source_name": label, "trucks": round(k, 2),
                         "net": k * (v - cfg["incentive"]), "cost_per_truck": cfg["incentive"], "feasible": k > 0,
                         "reason": "" if k > 0 else f"{label} has nothing left to redirect", "pool": pool[src]})
    if not any(o["action"] == "pricing" for o in opts):
        # Shown so the user sees pricing was considered. route=False: the lever doesn't exist at this site.
        opts.append({"action": "pricing", "source": "", "source_name": "", "trucks": 0, "net": 0.0,
                     "cost_per_truck": cfg["incentive"], "feasible": False, "route": False,
                     "reason": "no site with spare trucks is near enough to redirect returns"})
    opts.append({"action": "do nothing", "source": "", "source_name": "", "trucks": 0, "net": 0.0,
                 "cost_per_truck": 0, "feasible": True, "reason": ""})
    return opts


def best(opts):
    """Highest net value wins. Doing nothing (net 0) wins unless an option actually pays."""
    feasible = [o for o in opts if o["feasible"]]
    return max(feasible, key=lambda o: o["net"])  # 'do nothing' is listed last, so it loses ties


def break_even(chosen, opts, cfg):
    """The one number that would flip this recommendation. Each is a single division."""
    v = cfg["value_per_rental"]
    hauls = [o for o in opts if o["action"] == "haul" and o["feasible"]]
    if chosen["action"] == "pricing" and hauls:
        h = max(hauls, key=lambda o: o["net"])
        if h["net"] > 0:
            rate = h["net"] / (chosen["pool"] * (v - cfg["incentive"]))
            return {"name": "response_rate", "value": rate,
                    "text": f"Pricing beats hauling while at least {rate:.0%} of one-way customers take the offer "
                            f"(assumed {cfg['response_rate']:.0%})."}
    if chosen["action"] == "pricing":
        return {"name": "incentive", "value": v,
                "text": f"Pricing pays as long as the incentive stays under ${v:,.0f} per customer."}
    if chosen["action"] == "haul":
        pricing = [o for o in opts if o["action"] == "pricing" and o["feasible"]]
        if pricing:
            rate = chosen["net"] / (pricing[0]["pool"] * (v - cfg["incentive"]))
            if rate <= 1:
                return {"name": "response_rate", "value": rate,
                        "text": f"Pricing would win if at least {rate:.0%} of one-way customers took the offer "
                                f"(assumed {cfg['response_rate']:.0%})."}
        return {"name": "haul_cost", "value": v,
                "text": f"Doing nothing would win if hauling cost more than ${v:,.0f} per truck "
                        f"(now ${chosen['cost_per_truck']:,.0f})."}
    if hauls:
        cheapest = min(o["cost_per_truck"] for o in hauls)
        return {"name": "value_per_rental", "value": cheapest,
                "text": f"Hauling would pay only if a recovered rental were worth more than ${cheapest:,.0f} "
                        f"(now ${v:,.0f})."}
    return {"name": "none", "value": None, "text": "No site has spare trucks to send, so there is nothing to act on."}


def plan(sites, routes, cfg):
    """Greedy allocation across the network.

    Repeat: for every short site still waiting, find its best option with what's left;
    commit the one that earns the most per truck; draw down its source. Stop when none remain.
    A linear program would be optimal; for a handful of sites greedy is traceable by hand.
    """
    valid, excluded = validate(sites)
    pos = positions(valid, cfg["buffer"])
    surplus = dict(zip(pos["site"], pos["surplus"]))
    pool = dict(zip(pos["site"], pos["oneway_in"]))
    names = dict(zip(pos["site"], pos["name"]))
    gaps = dict(zip(pos["site"], pos["gap"]))
    waiting = {r["site"]: r["short"] for _, r in pos.iterrows() if r["short"] > 0}
    recs = []
    while waiting:
        candidates = []
        for site, short in sorted(waiting.items()):
            opts = options_for(site, short, routes, surplus, pool, cfg, names, gaps)
            b = best(opts)
            per_truck = b["net"] / b["trucks"] if b["trucks"] else 0
            candidates.append((per_truck, site, short, b, opts))
        candidates.sort(key=lambda c: (-c[0], c[1]))  # most value per truck first; site name breaks ties
        per_truck, site, short, chosen, opts = candidates[0]
        spare_before = surplus[chosen["source"]] if chosen["source"] else None
        if chosen["action"] != "do nothing":
            surplus[chosen["source"]] -= chosen["trucks"]
            if chosen["action"] == "pricing":
                pool[chosen["source"]] -= chosen["trucks"]
        v = cfg["value_per_rental"]
        recs.append({
            "site": site, "name": names[site], "short": short, "chosen": chosen, "options": opts,
            "order": len(recs) + 1, "per_truck": per_truck, "spare_before": spare_before,
            "still_short": round(short - chosen["trucks"], 2),
            "cost_of_nothing": short * v,
            "owner": {"haul": "Ops", "pricing": "Revenue mgmt", "do nothing": "Ops"}[chosen["action"]],
            "credit_to_source": chosen["trucks"] * v * cfg["credit_share"] if chosen["source"] else 0,
            "break_even": break_even(chosen, opts, cfg),
        })
        del waiting[site]
    recs.sort(key=lambda r: -r["chosen"]["net"])
    return {"positions": pos, "excluded": excluded, "recommendations": recs, "summary": summary(pos, recs, cfg)}


def summary(pos, recs, cfg):
    v = cfg["value_per_rental"]
    short = pos["short"].sum()
    recovered = sum(r["chosen"]["trucks"] for r in recs)
    net = sum(r["chosen"]["net"] for r in recs)
    return {"trucks_short": float(short), "revenue_at_risk": float(short * v), "trucks_recovered": float(recovered),
            "net_value": float(net), "spend": float(recovered * v - net)}


def branch_view(result, cfg):
    """Each site's own gain or loss next to the network's. The credit is a transfer: network total unchanged."""
    rows = {s: {"site": s, "name": n, "trucks_in": 0.0, "trucks_out": 0.0, "rental_value": 0.0, "credit": 0.0}
            for s, n in zip(result["positions"]["site"], result["positions"]["name"])}
    v = cfg["value_per_rental"]
    for r in result["recommendations"]:
        c = r["chosen"]
        if c["action"] == "do nothing":
            continue
        rows[r["site"]]["trucks_in"] += c["trucks"]
        rows[r["site"]]["rental_value"] += c["trucks"] * v - r["credit_to_source"]
        rows[c["source"]]["trucks_out"] += c["trucks"]
        rows[c["source"]]["credit"] += r["credit_to_source"]
    return pd.DataFrame(rows.values())


def story(rec, result, cfg):
    """The recommendation as numbered plain sentences, every number filled in by code."""
    v = cfg["value_per_rental"]
    p = result["positions"].set_index("site").loc[rec["site"]]
    spare0 = dict(zip(result["positions"]["site"], result["positions"]["surplus"]))
    c, name = rec["chosen"], rec["name"]
    need, have = p["round_trip_need"] + p["oneway_out"], p["on_lot"] + p["oneway_in"]
    lines = [
        f"This week {name} needs **{need:g} trucks**: {p['round_trip_need']:g} for customers who bring them back, "
        f"{p['oneway_out']:g} for one-way customers who don't.",
        f"It will have **{have:g}**: {p['on_lot']:g} on the lot now, plus {p['oneway_in']:g} dropped off by one-way customers.",
        f"So it's **{rec['short']:g} short**. Each missing truck is a lost ${v:,.0f} rental, "
        f"so **doing nothing loses ${rec['cost_of_nothing']:,.0f}**.",
    ]
    src = c["source"] or next((o["source"] for o in rec["options"] if o["source"]), "")
    src_name = next((o["source_name"] for o in rec["options"] if o["source"] == src), "")
    if c["action"] == "haul":
        lines.append(f"{src_name} has {spare0[src]:g} trucks it won't need. Moving one costs ${c['cost_per_truck']:,.0f} "
                     f"and saves a ${v:,.0f} rental, so **each truck moved is ${v - c['cost_per_truck']:,.0f} better** "
                     f"than doing nothing.")
    elif c["action"] == "pricing":
        lines.append(f"{src_name} is nearby and has {spare0[src]:g} trucks it won't need. Paying a one-way customer "
                     f"${c['cost_per_truck']:,.0f} to return here instead saves a ${v:,.0f} rental, so **each truck is "
                     f"${v - c['cost_per_truck']:,.0f} better**. We expect {cfg['response_rate']:.0%} of the "
                     f"{c['pool']:g} customers heading to {src_name} to accept: **{c['trucks']:g} trucks**.")
    earlier = [x for x in result["recommendations"]
               if x["order"] < rec["order"] and src and x["chosen"]["source"] == src and x["chosen"]["trucks"]]
    for x in earlier:
        lines.append(f"{x['name']} also wanted {src_name}'s trucks and gets more per truck "
                     f"(${x['per_truck']:,.0f} vs. ${v - c['cost_per_truck']:,.0f} here), so it went first and took "
                     f"{x['chosen']['trucks']:g}." if c["action"] != "do nothing" else
                     f"{x['name']} also wanted {src_name}'s trucks, gets more per truck, and took {x['chosen']['trucks']:g}.")
    if c["action"] == "do nothing":
        paying = [o for o in rec["options"] if o["feasible"] and o["action"] != "do nothing"]
        if paying:
            o = min(paying, key=lambda o: o["cost_per_truck"])
            how = {"haul": "hauling", "pricing": "an incentive"}[o["action"]]
            lines.append(f"The only option is {how} from {o['source_name']} at ${o['cost_per_truck']:,.0f} per "
                         f"truck, more than the ${v:,.0f} rental it saves.")
        else:
            lines.append("No site has a truck left to send.")
        lines.append("**Result: do nothing** and accept the shortfall.")
    else:
        lines.append(f"**Result: {c['trucks']:g} trucks × ${c['net'] / c['trucks']:,.0f} = ${c['net']:,.0f} better than "
                     f"doing nothing.** " + (f"{name} is still {rec['still_short']:g} short." if rec["still_short"] > 0
                                             else f"{name} is fully covered."))
    return lines


def reconcile(result, cfg):
    """Who ends up with what, adding up to the network total.

    Sites: rentals recovered, minus credit paid (receivers) or plus credit received (senders).
    HQ: pays all haul and incentive costs centrally (assumption E9).
    The rows sum to summary()["net_value"]; the credit only moves value between sites.
    """
    view = branch_view(result, cfg)
    view = view[(view["trucks_in"] > 0) | (view["trucks_out"] > 0)]
    rows = [{"who": f"{r.site} {r.name}",
             "how": (f"{r.trucks_in:g} trucks in, ${r.trucks_in * cfg['value_per_rental']:,.0f} recovered" if r.trucks_in else
                     f"{r.trucks_out:g} spare trucks sent") +
                    (f", credit received ${r.credit:,.0f}" if r.credit else "") +
                    (f", credit paid ${r.trucks_in * cfg['value_per_rental'] - r.rental_value:,.0f}" if r.trucks_in else ""),
             "amount": r.rental_value + r.credit} for r in view.itertuples()]
    spend = result["summary"]["spend"]
    rows.append({"who": "HQ", "how": "pays all haul and incentive costs", "amount": -spend})
    rows.append({"who": "Network total", "how": "= the plan's gain over doing nothing", "amount": sum(r["amount"] for r in rows)})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    # Headless run, the same call a nightly job would make: uv run python logic.py
    sites, routes, cfg = load()
    result = plan(sites, routes, cfg)
    for x in result["excluded"]:
        print(f"EXCLUDED {x['site']} {x['name']}: {x['reason']}")
    for r in result["recommendations"]:
        c = r["chosen"]
        print(f"{r['site']} {r['name']:<10} short {r['short']:>4.1f}  -> {c['action']:<10} {c['source'] or '':<2} "
              f"trucks {c['trucks']:>4.1f}  net ${c['net']:>7,.0f}  | {r['break_even']['text']}")
    print(result["summary"])
