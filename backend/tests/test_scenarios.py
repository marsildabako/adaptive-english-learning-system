"""Scenario tests for the adaptive learner model."""

import run_scenarios as rs


def test_all_scenarios_pass():
    rs.results.clear()
    for scenario in (rs.scenario_a, rs.scenario_b, rs.scenario_c,
                     rs.scenario_d, rs.scenario_e, rs.scenario_f):
        scenario()
    failed = [r for r in rs.results if r["result"] != "PASS"]
    assert not failed, failed
