import json
from pathlib import Path


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf8"))
