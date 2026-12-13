"""Materialize the supplied reference register without fetching third-party resources."""

import re
from pathlib import Path

from . import encoded

USES = {
    "H-CTX": {17, 19, 28, 29},
    "H-GRAPH": {9, 10, 11, 12, 13, 14, 18, 20, 21, 24, 25, 26, 27, 32, 33, 34},
    "H-EFF": {11, 20, 21, 24, 27, 33, 34},
    "H-TRUST": {
        15,
        16,
        17,
        19,
        22,
        23,
        35,
        36,
        37,
        38,
        39,
        42,
        43,
        48,
        49,
        51,
        55,
        56,
        57,
        58,
        64,
        66,
        67,
    },
    "H-MAS": {15, 16, 46, 47, 48, 50, 52, 53, 65, 67},
    "H-UX": {2, 3, 4, 5, 6, 7, 8, 30, 31, 35, 36, 37, 40, 41, 45, 54},
    "H-OPS": {1, 2, 4, 7, 8, 9, 38, 39, 40, 41, 44, 49, 59, 60, 61, 62, 63, 68, 69},
}


def outputs():
    register = {}
    bibliography = []
    for n, line in enumerate(
        Path("SPEC.md").read_text(encoding="utf8").splitlines(), 1
    ):
        item = re.fullmatch(r"- \*\*\[R(\d+)\] (.+?)\*\* (.+)", line)
        table = re.fullmatch(r"\| R(\d+) \| (.+?) \| (.+?) \| (.+?) \|", line)
        if item:
            number, title, rest = item.groups()
            source, claim = rest.split(" — ", 1)
            urls = re.findall(r"https?://\S+", source)
            limit = "Inherited summary only. Verify source, rights, task and split before adaptation."
        elif table:
            number, source, claim, limit = table.groups()
            title = re.search(r"\[([^\]]+)\]", source)[1]
            urls = re.findall(r"\]\((https?://[^)]+)\)", source)
        else:
            continue
        key = "R" + number
        tasks = [task for task, ids in USES.items() if int(number) in ids]
        if not urls or not tasks or not claim or key in register:
            raise ValueError(key)
        register[key] = dict(
            title=title,
            source_line=n,
            urls=urls,
            claim_and_design_use=claim,
            limitation=limit,
            hypotheses=tasks,
            status="METADATA_ONLY",
            reproduction="NOT_RUN",
            rights="QUARANTINE" if key == "R19" else "REFERENCE_ONLY",
        )
        bibliography.append(
            "@misc{"
            + key
            + ",\n  title = {"
            + title.replace("&", r"\&")
            + "},\n  url = {"
            + urls[0]
            + "}\n}\n"
        )
    if set(register) != {f"R{i}" for i in range(1, 70)}:
        raise ValueError("A11/A15 reference coverage changed")
    return {
        "research/references.bib": "\n".join(bibliography),
        "research/register.json": encoded(register),
    }
