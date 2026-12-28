"""Print the before/after table from the hand-graded result files."""
import csv, json, statistics
from pathlib import Path

rows = {}
for name in ("vector", "hybrid", "hybrid-cpu"):
    path = Path(f"eval/results-{name}.csv")
    if not path.exists():
        continue
    data = list(csv.DictReader(open(path, encoding="utf-8-sig", newline="")))
    system = json.load(open(f"eval/system-{name}.json"))
    n = len(data)
    bad = [r["id"] for r in data if r["grade"].strip().lower() not in ("correct", "partial", "wrong")
           or r["made_up"].strip().lower() not in ("yes", "no")]
    graded = not bad
    if name == "hybrid-cpu":
        print("hybrid-cpu: speed and memory test only, not graded")
    elif bad:
        print(f"{name}: not graded yet (ids {', '.join(bad)})")
    ok = lambda rs: f"{sum(r['grade'].strip().lower() == 'correct' for r in rs)}/{len(rs)}" if graded else "-"
    known = [r for r in data if r["right_clause_found"]]
    secs = [float(r["seconds"]) for r in data]
    rows[name] = {
        "Correct (all)": ok(data),
        **{f"Correct ({t})": ok([r for r in data if r["type"] == t]) for t in ("easy", "hard", "absent")},
        "Partly correct": sum(r["grade"].strip().lower() == "partial" for r in data) if graded else "-",
        "Made something up": f"{sum(r['made_up'].strip().lower() == 'yes' for r in data)}/{n}" if graded else "-",
        "Right clause found": f"{sum(r['right_clause_found'] == 'yes' for r in known)}/{len(known)}",
        "Average time": f"{statistics.mean(secs):.1f} s",
        "Median time": f"{statistics.median(secs):.1f} s",
        "Slowest answer": f"{max(secs):.1f} s",
        "Peak RAM": f"{system['peak_ram_gb']} GB",
        "GPU memory": f"{system['gpu_gb']} GB",
    }
if rows:
    print("\n| Measure | " + " | ".join(rows) + " |\n|---" * 1 + "|---" * len(rows) + "|")
    for key in next(iter(rows.values())):
        print(f"| {key} | " + " | ".join(str(r[key]) for r in rows.values()) + " |")
