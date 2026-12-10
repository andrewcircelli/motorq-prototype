"""The checker is tested on fixed strings, so no API key or model call is needed."""
import explain
import logic

SITES, ROUTES, CFG = logic.load()
RECS = {r["site"]: r for r in logic.plan(SITES, ROUTES, CFG)["recommendations"]}
B = explain.facts(RECS["B"], CFG)  # pricing, 2 trucks from D, net $220
C = explain.facts(RECS["C"], CFG)  # do nothing; pricing not available here

GOOD_B = ("HQ: Use a pricing incentive to redirect 2 trucks from D. Net value $220.\n"
          "Branch: D is credited $150.\nRevenue management: pricing wins above 10% response (assumed 25%).")


def test_checker_passes_a_correct_explanation():
    assert explain.check(GOOD_B, B) == []


def test_checker_catches_a_wrong_number():
    corrupted = GOOD_B.replace("$220", "$2,200")
    assert explain.check(corrupted, B) == ["number 2200 is not in the computed facts"]


def test_checker_catches_the_wrong_action():
    problems = explain.check("HQ: Do nothing. Net value $220.", B)
    assert "does not name the chosen action (pricing)" in problems


def test_checker_catches_a_lever_that_does_not_exist_here():
    # A real failure seen during the build: correct numbers, but it recommended pricing where none exists.
    text = "HQ: do nothing at Hillcrest. Pricing is the better lever here. Doing nothing costs $150."
    assert explain.check(text, C) == ["mentions pricing, which isn't available at this site"]


def test_template_always_passes_its_own_check():
    for rec in RECS.values():
        f = explain.facts(rec, CFG)
        assert explain.check(explain.template(f), f) == []


def test_no_ai_means_template():
    text, source, problems = explain.explain(RECS["B"], CFG, use_ai=False)
    assert source == "template" and "2 trucks" in text
