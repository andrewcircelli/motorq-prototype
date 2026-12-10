# Assumptions

Status: **proposed** = Claude suggested, not yet confirmed · **confirmed** = Andrew agreed.
Each one says why it's reasonable and what changes if it's wrong. All data is synthetic.

## Problem and scope

| # | Assumption | Why | If wrong | Status |
|---|---|---|---|---|
| P1 | The three stakeholders share one goal (fewer lost rental days at the lowest cost); they differ in priorities and in what they're measured on | Read from their own words: only revenue management proposes a lever | If they truly want different outcomes, this becomes a policy decision for HQ, not a tool | confirmed |
| P2 | The real conflict is network metric vs. branch metric, not HQ vs. revenue management | If pricing is cheaper, HQ should want it | — | confirmed |
| P3 | Imbalance is a steady flow from one-way rentals, so pricing (changes the flow) competes with hauling (fixes the stock once) | From the brief | — | proposed |
| P4 | It's an Action Hub action type ("rebalance"), a decision queue rather than a chatbot | Motorq's Action Hub FAQ already lists rebalancing | — | confirmed |

## Data

| # | Assumption | Why | If wrong | Status |
|---|---|---|---|---|
| D1 | Supply (trucks available per site) comes from Motorq vehicle status and geofences | That's what Motorq has | — | proposed |
| D2 | Demand (pickups, one-way in/out over the next 7 days) comes from the customer's reservation system; Motorq doesn't have it | Motorq sees vehicles, not bookings | The integration is the main per-customer cost | proposed |
| D3 | One vehicle class | Time box | A pickup can't replace a 26-foot box truck; class is the next dimension | proposed |
| D4 | One 7-day horizon, no day-by-day timing | Time box | Day-level timing can make a haul arrive too late | proposed |

## Economics (editable in the sidebar)

| # | Assumption | Default | Why | If wrong | Status |
|---|---|---|---|---|---|
| E1 | Value of one recovered rental | $150 | Revenue per rental, net of rentals that would rebook anyway | Lower → doing nothing wins more often | proposed |
| E2 | Safety buffer per site | 2 trucks | Never strip a site bare; covers forecast error | — | proposed |
| E3 | Haul cost per truck, per route | $90–$400 by route | Varies by distance | Higher → pricing or doing nothing wins | proposed |
| E4 | Pricing response rate | 25% | **The biggest unknown**; revenue management's whole case depends on it | Shown as a break-even | proposed |
| E5 | Incentive per redirected customer | $40 | The size of the lever | — | proposed |
| E6 | A surplus truck above the buffer earns $0 this week | — | It wouldn't have rented anyway | — | proposed |
| E7 | Transfer credit to the sending site | 50% of the rental's value | A proposed policy, not a fact | — | proposed |
