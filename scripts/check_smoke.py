"""CI: check the comparison results folder after the Windows smoke run.

    python scripts/check_smoke.py "<clip>_compare"

CI machines have no graphics chip, so graphics runs must fall back to the CPU and say so.
"""

import sys
from pathlib import Path


def main(folder: Path) -> int:
    results = (folder / "results.txt").read_text("utf-8")
    print(results)
    problems = []
    rows = {line[:4].strip(): line for line in results.splitlines() if line[:2] in ("A ", "B ", "C ", "D ")}
    for key in "ABD":
        if " ok" not in rows.get(key, ""):
            problems.append(f"run {key} is not ok")
    if " cpu " not in rows.get("B", ""):
        problems.append("run B did not report cpu")
    if "graphics not used" not in rows.get("A", ""):
        problems.append("run A fell back to the CPU without saying so")
    if "failed" in rows.get("C", ""):  # C may be skipped when no dialect model qualified
        problems.append("run C failed")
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
