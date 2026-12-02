"""CI: check the comparison results folder after the Windows smoke run.

    python scripts/check_smoke.py "<clip>_compare"

CI machines have no graphics chip, so graphics runs (A-D) must fall back to the CPU and say so.
"""

import sys
from pathlib import Path


def main(folder: Path) -> int:
    results = (folder / "results.txt").read_text("utf-8")
    print(results)
    problems = []
    lines = results.splitlines()
    status_col = next(line for line in lines if line.startswith("Run ")).index("Status")
    rows = {line[:4].strip(): line for line in lines if line[:2] in ("A ", "B ", "C ", "D ", "E ")}
    for key in "ABCDE":
        status = rows.get(key, "")[status_col:].split()
        if not status or status[0] != "ok":
            problems.append(f"run {key} is not ok")
    for key in "ABCD":
        if "graphics not used" not in rows.get(key, ""):
            problems.append(f"run {key} fell back to the CPU without saying so")
    if " cpu " not in rows.get("E", "") or "graphics not used" in rows.get("E", ""):
        problems.append("run E did not report a plain cpu run")
    for srt in folder.glob("*.srt"):
        if srt.stat().st_size == 0:
            problems.append(f"{srt.name} is empty")
    if not list(folder.glob("A_*_BOM.srt")):
        problems.append("A BOM copy missing")
    for p in problems:
        print("PROBLEM:", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
