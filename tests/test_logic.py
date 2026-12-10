"""Decision-core tests. Each expected number is worked out by hand in the comment beside it."""
import pandas as pd
import pytest

import logic

SITES, ROUTES, CFG = logic.load()


def run(**overrides):
    return logic.plan(SITES, ROUTES, {**CFG, **overrides})


def rec(result, site):
    return next(r for r in result["recommendations"] if r["site"] == site)


def test_position_arithmetic():
    pos = logic.positions(logic.validate(SITES)[0], buffer=2).set_index("site")
    assert pos.loc["A", "gap"] == -8   # 4 + 1 - 9 - 4
    assert pos.loc["D", "surplus"] == 8  # gap 9 + 8 - 5 - 2 = 10, minus buffer 2
    assert pos.loc["G", "status"] == "balanced"  # 6 + 2 - 6 - 2 = 0


def test_missing_data_is_excluded_with_reason():
    excluded = logic.validate(SITES)[1]
    assert excluded == [{"site": "E", "name": "Westfield", "reason": "missing round_trip_need"}]


def test_negative_value_is_excluded_with_reason():
    bad = SITES.copy()
    bad.loc[bad["site"] == "A", "round_trip_need"] = -3
    excluded = logic.validate(bad)[1]
    assert {"site": "A", "name": "Northgate", "reason": "negative round_trip_need"} in excluded


def test_haul_wins_at_A():
    r = rec(run(), "A")
    assert r["chosen"]["action"] == "haul" and r["chosen"]["source"] == "D"
    assert r["chosen"]["net"] == 360  # 6 trucks x ($150 - $90); B took 2 of D's 8 first


def test_pricing_wins_at_B():
    r = rec(run(), "B")
    assert r["chosen"]["action"] == "pricing"
    assert r["chosen"]["net"] == pytest.approx(220)  # 25% x 8 returns = 2 trucks x ($150 - $40)


def test_do_nothing_wins_at_C():
    r = rec(run(), "C")
    assert r["chosen"]["action"] == "do nothing"  # haul costs $380 for a $150 rental
    assert r["cost_of_nothing"] == 150


def test_balanced_site_gets_no_recommendation():
    sites = {r["site"] for r in run()["recommendations"]}
    assert "G" not in sites and "D" not in sites and "F" not in sites


def test_site_with_no_spare_trucks_is_not_a_source():
    opts = rec(run(), "A")["options"]
    from_g = next(o for o in opts if o["source"] == "G")
    assert not from_g["feasible"]  # G is balanced: nothing above its buffer


def test_allocation_never_draws_below_buffer():
    for overrides in [{}, {"response_rate": 0.9}, {"buffer": 0}, {"haul_cost_multiplier": 0.1}]:
        result = run(**overrides)
        used = {}
        for r in result["recommendations"]:
            if r["chosen"]["source"]:
                used[r["chosen"]["source"]] = used.get(r["chosen"]["source"], 0) + r["chosen"]["trucks"]
        surplus = dict(zip(result["positions"]["site"], result["positions"]["surplus"]))
        for site, n in used.items():
            assert n <= surplus[site] + 1e-9


def test_break_even_actually_flips_the_decision():
    be = rec(run(), "B")["break_even"]["value"]  # 3 x $30 / (8 x $110) = 10.2%
    assert be == pytest.approx(90 / 880)
    assert rec(run(response_rate=be + 0.01), "B")["chosen"]["action"] == "pricing"
    assert rec(run(response_rate=be - 0.01), "B")["chosen"]["action"] != "pricing"


def test_expensive_hauling_makes_doing_nothing_win():
    r = rec(run(haul_cost_multiplier=2.0), "A")  # $180 per truck > $150 per rental
    assert r["chosen"]["action"] == "do nothing"


def test_zero_demand_produces_no_recommendations():
    quiet = SITES.assign(round_trip_need=0, oneway_out=0).dropna()
    assert logic.plan(quiet, ROUTES, CFG)["recommendations"] == []


def test_network_totals_and_credit_is_a_transfer():
    result = run()
    assert result["summary"]["net_value"] == pytest.approx(580)  # 360 + 220 + 0
    view = logic.branch_view(result, CFG).set_index("site")
    assert view.loc["D", "credit"] == pytest.approx(600)  # 8 trucks x $150 x 50%
    assert view["rental_value"].sum() + view["credit"].sum() == pytest.approx(8 * 150)


def test_reconcile_adds_up_to_the_network_total():
    for share in [0, 0.5, 1]:
        cfg = {**CFG, "credit_share": share}
        result = logic.plan(SITES, ROUTES, cfg)
        table = logic.reconcile(result, cfg).set_index("who")
        assert table.loc["HQ", "amount"] == pytest.approx(-620)  # 6 x $90 + 2 x $40
        assert table.loc["Network total", "amount"] == pytest.approx(580)  # same at any credit share
    table = logic.reconcile(run(), CFG).set_index("who")
    assert "$900 recovered, credit paid $450" in table.loc["A Northgate", "how"]  # 6 x $150; 50% of it


def test_northgate_story_has_the_hand_checked_numbers():
    result = run()
    text = " ".join(logic.story(rec(result, "A"), result, CFG))
    for phrase in ["needs **13 trucks**", "It will have **5**", "**8 short**", "loses $1,200",
                   "$60 better", "took 2", "6 trucks × $60 = $360", "still 2 short"]:
        assert phrase in text, phrase
