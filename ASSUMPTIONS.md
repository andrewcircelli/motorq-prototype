# Assumptions

All data is synthetic. ★ = the assumptions most likely to flip a decision; the app shows a break-even for each.

## The problem

| # | Assumption | If wrong |
|---|---|---|
| P1 | HQ, branches and revenue management share one goal (fewer lost rental days at the lowest cost). They differ in priorities and in what they're measured on. | It becomes a policy decision for HQ, not a tool |
| P2 | The real conflict is the network metric vs. the branch metric. HQ vs. revenue management isn't one: if pricing is cheaper, HQ wants it. | — |
| P3 | Imbalance is a steady flow from one-way rentals. Pricing changes the flow; hauling fixes the stock once. | — |
| P4 | The output is a decision queue (an Action Hub "rebalance" action type), not a chatbot. | — |

## The data

| # | Assumption | If wrong |
|---|---|---|
| D1 | Supply (`on_lot`) is Motorq vehicle status, summed per site by geofence | — |
| D2 | Demand comes from the customer's reservation system (Motorq doesn't have it): one-way arrivals, one-way departures, and trucks needed for round trips, over the next 7 days from today's run (rolling, rerun nightly) | This connector is the main per-customer cost |
| D5 | Round trips leave and come back, so they count once: trucks needed on the busiest day. One-way departures leave for good. Gap = on lot + arriving − leaving − round-trip need. | If round trips are long, the busiest-day number understates need |
| D3 | One vehicle class | A pickup can't replace a 26-foot box truck; class is the next dimension |
| D4 | One 7-day window; every haul arrives in time | A day-level model can make a haul too late |
| D6 | Reservations are treated as certain: no cancellations, no-shows or late bookings | A cancellation after a haul wastes that truck's haul cost. Fix: rerun nightly (cancel hauls not yet made) and discount demand by the typical cancellation rate |

## The economics (sidebar, editable)

| # | Assumption | Default | If wrong |
|---|---|---|---|
| E1 ★ | Value of a recovered rental: revenue net of customers who'd rebook anyway | $150 | Lower → doing nothing wins more often |
| E2 | Safety buffer: trucks a site always keeps. It only protects **sending** sites: a site at gap 0 (like Parkview) is below its buffer but isn't flagged short. | 2 | Treating the buffer as a target would flag more sites as short and need more trucks |
| E3 ★ | Haul cost per truck, by route (× a multiplier) | $70–$380 | Higher → pricing or doing nothing wins |
| E4 ★ | **Pricing response rate**: share of one-way customers who take the incentive. Customers decide, not the company. | 25% | **The biggest unknown.** If nobody accepts, no money is spent (paid only on acceptance), but the spare trucks set aside for the incentive could have been hauled elsewhere. Mitigation: watch where one-way trucks actually land (Motorq location data) and switch to a haul mid-week. Revenue management can test the rate with a price trial. |
| E5 | Incentive, paid only to customers who switch | $40 | — |
| E6 | Pricing works only from a *nearby* surplus site. A drop fee's extra revenue from non-switchers is ignored (conservative). | — | Pricing is slightly undervalued |
| E7 | A spare truck above the buffer earns $0 this week | — | That's the branch manager's dispute |
| E9 | HQ pays haul and incentive costs centrally | — | Charging the receiving branch would make branches resist taking trucks: the same incentive problem in reverse |
| E10 | "Nearby" (needed for pricing) means the short site is close to where customers bound for the surplus site end their trips, e.g. the same metro, about 15 miles. It's a hand-set yes/no flag. Distance isn't modeled, and the synthetic haul costs aren't proportional to distance (Lakeside → Downtown is "nearby" but costs more to haul than Lakeside → Northgate). | — | In production, haul cost and "nearby" both come from real distances, which Motorq location and trip data provide |
| E8 | Transfer credit to the sending site: a proposed policy, not a fact | 50% | Changes who gains, not the network total |

## The method

| # | Assumption | If wrong |
|---|---|---|
| M1 | One action per short site: the best single option | Mixing (price first, haul the rest) can recover more; next step |
| M2 | Greedy allocation: the most value per truck goes first | A linear program is optimal at scale; same answer on this data |
