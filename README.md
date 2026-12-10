# Rebalance: an Action Hub prototype

> **All data is synthetic.** Numbers show how the tool behaves, not customer results.

**Live app: https://motorq-rebalance.streamlit.app/**

A truck rental company loses rental days because one-way rentals drain some branches and pile trucks up at others. This prototype turns data they already have into a decision. For each short branch, it compares **haul, price, or do nothing** in dollars, recommends the best option, shows the number that would change its mind, and shows what it costs the branch giving up trucks. A person approves; nothing executes.

The one-page note, with the design as an appendix, is [docs/Rebalancing-note-Andrew-Circelli.pdf](docs/Rebalancing-note-Andrew-Circelli.pdf). [NOTE.md](NOTE.md) is the longer text version. The system map is [docs/system-map.html](docs/system-map.html).

## How it works

```mermaid
flowchart LR
  M[Motorq vehicle status<br/>trucks per site] --> P
  R[Customer reservations<br/>next 7 days] --> P
  C[Config<br/>costs, levers, policy] --> P
  subgraph CODE [Plain code: logic.py]
    P[Site position<br/>short or surplus] --> O[Options per short site<br/>haul / price / do nothing] --> A[Greedy allocation<br/>+ break-even]
  end
  A --> Q[Ranked queue]
  Q --> E[AI explanation<br/>explain.py]
  E --> K{Checker<br/>numbers + claims}
  K -- pass --> U[Planner sees it]
  K -- fail --> T[Template] --> U
  U --> L[Approve / reject<br/>decisions.csv]
```

| Question the page answers | Where |
|---|---|
| What's happening? | KPIs and the site table: who is short, by how much, and what it costs |
| What should we do? | One card per short site: all options, the chosen one, its net value, who approves |
| Why? | The explanation (AI, verified; or the template) and "what would change this answer" |
| Who gains, who gives? | Network view vs. branch view, with the transfer credit |

## The synthetic sites: each one proves a case

| Site | Case |
|---|---|
| A Northgate | Short 8 → **haul** from D (cheap route). Gets 6, because B used 2 of D's trucks first. |
| B Downtown | Short 3 → **pricing** wins (nearby surplus D) |
| C Hillcrest | Short 1 → **do nothing** (a $380 haul for a $150 rental) |
| D Lakeside | Surplus that A and B **compete for** |
| E Westfield | **Missing data** → excluded, with the reason shown |
| F Riverside / G Parkview | Distant surplus / balanced: **no action** |

## Code and AI

| | Code | AI |
|---|---|---|
| Positions, options, allocation, break-evens, approvals | ✅ every number | — |
| Explanation for HQ, the branch and revenue management | template fallback | ✅ writes the text; **checked by code** |

**The checker** ([explain.py](explain.py)) rejects AI text if any number isn't a computed fact, if it doesn't name the chosen action, or if it mentions a lever that doesn't exist at that site. The third rule was added after a real failure during the build. The text had correct numbers but recommended pricing where pricing wasn't possible.

## Run it

```
uv sync
cp .env.example .env              # optional: add ANTHROPIC_API_KEY; without it the app uses templates
uv run streamlit run app.py       # the app
uv run python logic.py            # the engine headless, as a nightly job would call it
uv run pytest                     # 21 tests, no API key needed
uv run python evals/run_eval.py   # offline evaluation of the AI explanations (needs the key)
```

| File | Job |
|---|---|
| [logic.py](logic.py) | Every calculation. No UI, no model. |
| [explain.py](explain.py) | Model call, checker, template |
| [app.py](app.py) | Streamlit UI only |
| [data/](data/) | `sites.csv`, `routes.csv`, `config.json` |
| [ASSUMPTIONS.md](ASSUMPTIONS.md) | Every assumption, and what changes if it's wrong |
| [AI-USAGE.md](AI-USAGE.md) | How I used AI to build this |
