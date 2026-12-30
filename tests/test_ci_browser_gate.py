from pathlib import Path

import yaml


WORKFLOW = Path(__file__).parents[1] / ".github" / "workflows" / "contract-alpha.yml"


def _steps():
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf8"))
    return workflow["jobs"]["gate-a"]["steps"]


def _step_index(name):
    return next(index for index, step in enumerate(_steps()) if step.get("name") == name)


def test_contract_ci_runs_real_user_browser_gate():
    steps = {step["name"]: step for step in _steps() if "name" in step}
    dependencies = steps["Install Protect browser test dependencies"]["run"]
    browser = steps["Protect real-user browser integration"]["run"]
    assert "services/protect/requirements-test.txt" in dependencies
    assert "python -m playwright install --with-deps chromium" in dependencies
    assert browser == "python -X utf8 tests/wallet/run_protect.py"


def test_release_tags_require_ready_production_manifest():
    steps = {step["name"]: step for step in _steps() if "name" in step}
    release = steps["Production release readiness"]
    assert release["if"] == "startsWith(github.ref, 'refs/tags/')"
    assert release["run"] == "python scripts/release_manifest.py --require-ready"
    assert _step_index("Production release readiness") < _step_index(
        "Contract and full-source dependency gate"
    )
