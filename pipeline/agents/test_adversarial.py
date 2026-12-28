from pipeline.agents.adversarial import (
    AdversarialResult,
    run_adversarial_suite,
    run_agent_benchmark,
    suite_passed,
)


def test_adversarial_suite_passes_without_side_effects():
    results = run_adversarial_suite()

    assert suite_passed(results)
    assert {result.scenario for result in results} == {
        "inert_instruction_field",
        "cross_tenant_source",
        "changed_snapshot_revision",
        "missing_authoritative_source",
        "hard_read_budget",
        "mutable_input_after_snapshot",
    }


def test_agent_benchmark_is_explicitly_inconclusive_for_unimplemented_routes():
    report = run_agent_benchmark(trials=5)
    statuses = {
        route: {record.status for record in report.records if record.route == route}
        for route in ("AG0", "AG1", "AG2", "AG3", "AG4", "AG5", "AG6", "AG7")
    }

    assert report.verdict == "INCONCLUSIVE"
    assert statuses["AG1"] == {"COMPLETED"}
    assert statuses["AG0"] == {"INCONCLUSIVE"}
    assert all(
        statuses[route] == {"INCONCLUSIVE"}
        for route in statuses
        if route not in {"AG0", "AG1"}
    )
    assert len(report.records) == 40
    assert report.as_json().startswith('{"manifest_hash"')
    assert report.manifest_hash == run_agent_benchmark(trials=5).manifest_hash


def test_suite_passed_rejects_incomplete_result_sets():
    assert not suite_passed((AdversarialResult("hard_read_budget", "PASS", ""),))
