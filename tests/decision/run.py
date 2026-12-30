"""Run from repository root. --write regenerates the checked-in schemas, SQL and fixtures."""
import argparse
import json
import shutil
import subprocess
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

from schemas import schemas
from vectors import decisions, digest, projections, replays

HERE = Path("tests/decision")
FIXTURES = Path("contracts/fixtures/decision-vectors.json")


def fresh(e, ctx):
    facts = ctx["facts"]
    amount = facts["amount_minor"]
    if not isinstance(amount, int) or not 0 < amount < 2**53:
        return False
    if (e["decision_envelope_hash"] != digest({k:v for k,v in e.items() if k != "decision_envelope_hash"})
            or e["intent_hash"] != digest(facts)
            or any(e[k] != facts[k] for k in ("tenant_id", "intent_id", "intent_version"))
            or e["decision_id"] != ctx["decision"] or e["supersedes"] != ctx["prior"]):
        return False
    if e["action"] is None:
        return True
    risk = e["risk_assessment"]
    expiry = e["expires_at"]
    return (
        e["evaluated_at"] <= ctx["now"] < expiry <= ctx["deadline"]
        and e["policy_version"] == ctx["policy"] and e["authority_epochs"] == ctx["epochs"]
        and e["reason_instance_ids"] == ctx["reasons"]
        and (e["action"] != "DENY" or ctx["deny_supported"])
        and (not e["fallback_rule_id"] or e["fallback_rule_id"] == ctx["fallback"])
        and (not e["review_scope"] or e["review_scope"] == ctx["scope"])
        and all(c["expires_at"] >= expiry and set(c["reason_instance_ids"]) <= set(ctx["reasons"])
                and c["challenge_id"] in (None,ctx["challenge"]) for c in e["required_controls"])
        and e["feature_snapshot_id"] == ctx["snapshot"] and e["model_version"] == ctx["model"]
        and (not risk or risk["feature_snapshot_id"] == e["feature_snapshot_id"]
             and all(r["source_ref"] == ctx["source"] and r["reason_instance_id"] in ctx["reasons"]
                     for r in risk["reason_instances"])))


def check(rows, validators):
    for v in rows["decisions"]:
        e = v["envelope"]
        shape = validators["decision-envelope"].is_valid(e)
        if shape != v["shape"] or (shape and fresh(e, v["context"])) != v["accept"]:
            raise ValueError(v["name"], list(validators["decision-envelope"].iter_errors(e)))
    for v in rows["projections"]:
        if validators[v["schema"]].is_valid(v["payload"]) != v["accept"]:
            raise ValueError(v)
    results = dict(DONE="REPLAY", EXPIRED="IDEMPOTENCY_REPLAY_EXPIRED",
                   REVOKED="FORBIDDEN", IN_PROGRESS="OPERATION_IN_PROGRESS")
    for v in rows["replays"]:
        outcome = results[v["status"]] if digest(v["request"]) == v["stored_hash"] else "IDEMPOTENCY_CONFLICT"
        if outcome != v["expected"]:
            raise ValueError(v)
    print("Python / JSON Schema passed", {k:len(rows[k]) for k in rows}, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--api-root", type=Path, default=Path("."))
    args = parser.parse_args()
    http = json.loads((args.api_root / "contracts/fixtures/http.json").read_text(encoding="utf8"))
    rows = dict(decisions=list(decisions()), projections=list(projections(http)), replays=list(replays()))
    data = "{\n" + ",\n".join(f'"{key}": [\n' + ",\n".join(
        json.dumps(item, separators=(",", ":")) for item in items) + "\n]" for key,items in rows.items()) + "\n}\n"
    sql = (HERE / "template.sql").read_text(encoding="utf8")
    inline = json.dumps({k:rows[k] for k in ("decisions", "replays")}, separators=(",", ":"))
    sql = sql.replace("/*VECTORS*/", inline.replace('},{"name":', '},\n{"name":'))
    for path, expected in [*schemas(), (FIXTURES, data), (HERE / "vectors.sql", sql)]:
        if args.write:
            Path(path).write_text(expected, encoding="utf8", newline="\n")
        if Path(path).read_text(encoding="utf8") != expected:
            raise ValueError(f"stale {path}: regenerate with tests/decision/run.py --write")

    problem = args.api_root / "contracts/openapi/problem-details.schema.json"
    validators = {}
    for p in [*(Path(name) for name,_ in schemas()), problem]:
        schema = json.loads(p.read_text(encoding="utf8"))
        Draft202012Validator.check_schema(schema)
        validators[p.name.split(".")[0]] = Draft202012Validator(schema, format_checker=FormatChecker())
    check(rows, validators)
    subprocess.run([shutil.which("npm"), "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=HERE, check=True)
    subprocess.run(["node", "--experimental-strip-types", HERE/"vectors.ts", problem], check=True)
    subprocess.run([shutil.which("mvn"), "-B", "-q", "org.apache.maven.plugins:maven-dependency-plugin:3.8.1:copy-dependencies"],
                   cwd=HERE, check=True)
    subprocess.run(["java", "-cp", HERE/"target/dependency/*", HERE/"Vectors.java", problem], check=True)


if __name__ == "__main__":
    main()
