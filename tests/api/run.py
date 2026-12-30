import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[2]
API = ROOT / "contracts/openapi"
FIXTURES = ROOT / "contracts/fixtures"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_problems():
    fixture = read(FIXTURES / "http.json")
    schema = read(API / "problem-details.schema.json")
    Draft202012Validator.check_schema(schema)
    validate = Draft202012Validator(schema, format_checker=FormatChecker())
    validate.validate(fixture["problem"])
    for change in fixture["invalid_problem_changes"]:
        assert not validate.is_valid(fixture["problem"] | change), change


if __name__ == "__main__":
    check_problems()
