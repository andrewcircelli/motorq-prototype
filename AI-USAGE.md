# How I used AI

*Running log during the session; shaped into the final write-up at the end.*

## Log (time ET · decision · why)

- 13:05 · **Overrode:** the restatement said the three stakeholders want "different fixes." Changed to "same goal, different priorities and metrics." · Only revenue management proposes a lever; the branch manager raises a measurement problem.
- 13:15 · **Added:** design for reuse across customers. Common core vs. per-customer config. · An FDE should make the next customer cheaper, not just deliver for this one.
- 13:15 · **Pushed for:** explicit users, invocation, data sources and access before designing. · Result: a decision queue (Action Hub type), not a chatbot. Demand is the per-customer integration.
- 13:25 · **Asked for:** every assumption listed, and the AI's place and its evaluation stated explicitly. · Result: AI only in explanation (+ optional assistant), checked by code; offline eval scored by code.
- 13:35 · **Accepted:** rebalancing as a new Action Hub action type.
- 13:40 · **Asked for:** simplification for predictability and a mixed (technical + non-technical) audience. · Accepted: one site table, one pricing lever, no transit timing, closed-form break-evens, what-if assistant cut (sliders cover what-ifs).
- 13:40 · **Asked:** where exactly is it invoked? · Locally via Streamlit for the prototype; a nightly job filling the Action Hub queue in production; `uv run python logic.py` shows the engine runs headless.
- 13:44 · **Data fix (found by running it):** Hillcrest was meant to show "do nothing because hauling is too expensive" but showed "no spare trucks," since A and B used up Lakeside first. Gave it its own distant source. · The synthetic data has to prove each case, not just produce output.
- 13:46 · **Checker gap (found in the first live run):** every number was correct, but the model said "pricing is the better lever" at a site where pricing doesn't exist. Added a rule: the text may not mention a lever unavailable at that site, plus a test for it. · A number check alone doesn't catch wrong claims.
- 13:47 · **A test caught a template bug:** the "do nothing" template never said "do nothing." Fixed the template, not the test.
- 13:52 · **Evaluation, run 1:** 33/36 (92%). Failures: the model paraphrased "do nothing," and it mentioned a lever at a site whose source had run out of trucks.
- 13:55 · **Run 2, worse:** 31/36 (86%). Listing every action phrase in the prompt primed the model to mention pricing where it doesn't exist. · Measure every prompt change; don't assume it helps.
- 13:59 · **Run 3:** 34/36 (94%). Fixes: the prompt gives only the chosen action's phrase, and a lever counts as "available" if a route exists, even if the source has no trucks left right now (the old rule flagged correct context). Remaining 2 failures are real errors the checker caught, so the template was shown.
- 14:05 · **Overrode (Andrew, reading the dashboard):** couldn't tell where Northgate's −8 came from, or what window it covers. The math was right but "pickups" was mislabeled (it meant round-trip need on the busiest day), the window wasn't stated, and the table didn't show its subtraction. · Renamed the columns, ordered them as the arithmetic with signs, added a plain-words line per site ("4 + 1 − 4 − 9 = −8 → 8 short"), stated "next 7 days, rolling." If the person reading it can't follow it, it doesn't work.
- 14:15 · **Asked for a walkthrough of one card, then had four gaps fixed:** (1) why Northgate got 6 of 8 (Downtown went first: $110 vs $60 per truck), now shown on the card; (2) "net $360" next to "$1,200" didn't read as a comparison, now "lose $1,200 without action; recover $900, spend $540 → $360 better off"; (3) pricing silently missing, now a row saying why it isn't possible; (4) letters replaced with site names. · The network trade-off was the most important thing on the card, and it was invisible.
