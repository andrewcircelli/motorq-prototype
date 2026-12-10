# Rebalancing truck rentals: one-page note

*All data is synthetic. Figures show how the tool behaves, not customer results.*

**Live app:** https://motorq-rebalance.streamlit.app/ · **Code:** https://github.com/andrewcircelli/motorq-prototype

## The real problem

The visible symptom is trucks in the wrong place. The underlying problem is that **nobody compares the three responses (haul, price, do nothing) in the same unit, dollars**, so each group defaults to the lever its own metric rewards. HQ, branches and revenue management don't disagree on the goal (fewer lost rental days at the lowest cost). They differ in **what they're measured on**:

- **HQ** wants central decisions, and weighs haul cost against idle days.
- **Revenue management** claims pricing is cheaper. That's a testable claim, not a conflict with HQ.
- **The branch manager** raises a measurement problem: losing even an idle truck hurts their numbers. That's the real tension: **the network metric vs. the branch metric.**

Key assumptions (full list in [ASSUMPTIONS.md](ASSUMPTIONS.md)):
- Supply comes from Motorq vehicle status by geofence. Demand comes from the customer's reservation system.
- One vehicle class, one 7-day window.
- A spare truck above a safety buffer earns $0 this week.
- The pricing response rate (25%) is the biggest unknown, so the tool reports it as a break-even rather than hiding it.

## What I built

A new **Action Hub action type, "rebalance"**: a ranked decision queue, not a chatbot.
- For each short site it values each option against doing nothing, picks the best, and allocates scarce surplus across the network (greedy: most value per truck first).
- It states the number that would flip each decision, e.g. "pricing beats hauling while at least 10% of one-way customers respond."
- It shows each branch's own gain or loss next to the network total, with a proposed **transfer credit** to the sending branch. The credit answers the branch manager's objection without changing the network result.
- Approval is routed to the lever's owner (Ops or revenue management) and logged with the inputs it was based on.

On the synthetic network: 12 trucks short ($1,800 at risk). The plan recovers 8 for a net $580. One site is deliberately left alone, because a $380 haul for a $150 rental doesn't pay.

**Deliberately left out:**
- **Uncertainty over the week (the biggest limit):** the prototype makes one decision from a snapshot. Customers may not take the incentive, and bookings cancel after a haul is ordered. The real system is a loop: decide, watch what actually happens through Motorq vehicle data (where one-way trucks land, which trucks sit idle), and re-decide nightly. Motorq's data is most valuable in that loop.
- **Distance:** haul costs and "nearby" are hand-set, not computed from miles. In production, Motorq location data provides both.
- **Vehicle classes and day-level timing:** they double the inputs without changing the method.
- **Mixing levers at one site:** price first, then haul the remainder. It's the next step.
- **A linear program:** greedy gets the same answer here, and you can follow it by hand.
- **The what-if chat assistant:** the sliders answer what-ifs deterministically.
- **Auth, a database, and executing actions:** the prototype ends at an approved plan.

## Deterministic vs. AI

| | Why |
|---|---|
| **Code:** positions, options, allocation, break-evens, approval | Every step has an exact answer. Money decisions must be repeatable and auditable. |
| **AI:** one explanation in three framings (HQ, branch, revenue management) | The conflict is about framing: the same decision read against three metrics. The model writes it readably. The template is the fallback, so the AI improves quality but isn't a dependency. |

**The model never produces a number anyone acts on.** It sees only computed facts. Code checks its text: every number must be a computed fact, the text must name the chosen action, and it must not mention a lever that doesn't exist at that site. That last rule came from a real failure during the build: the numbers were right, but the text recommended pricing where none was possible. If any check fails, the template is shown, labeled as such. **Offline evaluation** (4 scenarios × 3 runs, scored by the same code): 92% passed → 86% after a prompt change that backfired → **94%** after a fix. The 2 remaining failures were real errors (pricing mentioned where it doesn't exist), and the checker caught both.

## Reuse and the path to production

- **Common core** (build once): fleet position from Motorq signals, the lever-agnostic intervention engine, break-evens, the checker, the evaluation harness and the approval log.
- **Per customer:** a reservation connector, a config file (routes, costs, levers, credit policy, approval roles), and a calibration pilot.

**Next steps:**
1. Run the engine nightly on live Motorq data.
2. Pilot in one region.
3. Track outcomes (did the moved trucks rent?) to measure realized value, and calibrate the response rate.
4. Add a what-if assistant that calls the engine as read-only tools.
