"""Run all test questions and save the answers for hand grading.

  python evaluate.py --mode vector          baseline
  python evaluate.py --mode hybrid          the one change
  python evaluate.py --mode hybrid --cpu    same system without a GPU
"""
import argparse, csv, re, threading, time
import psutil
from rag import Assistant, EMBEDDER, LLM, TOP_K, ollama, OLLAMA
import json, urllib.request

args = argparse.ArgumentParser()
args.add_argument("--mode", choices=["vector", "hybrid"], required=True)
args.add_argument("--cpu", action="store_true")
args = args.parse_args()
name = args.mode + ("-cpu" if args.cpu else "")


class Memory(threading.Thread):
    """Samples RAM of Ollama + this program every 0.2 s and keeps the peak."""
    peak, running = 0, True

    def run(self):
        while self.running:
            total = psutil.Process().memory_info().rss
            for p in psutil.process_iter(["name", "memory_info"]):
                if re.match(r"(ollama|llama)", (p.info["name"] or "").lower()) and p.info["memory_info"]:
                    total += p.info["memory_info"].rss
            self.peak = max(self.peak, total)
            time.sleep(.2)


def gpu_gb():
    models = json.load(urllib.request.urlopen(OLLAMA + "/api/ps"))["models"]
    return sum(m.get("size_vram", 0) for m in models) / 1e9


with open("eval/questions.csv", encoding="utf-8-sig", newline="") as f:
    questions = [q for q in csv.DictReader(f) if q["question"].strip()]
print(f"{len(questions)} questions, mode={name}, model={LLM}, top_k={TOP_K}")

ollama("/api/generate", {"model": LLM, "keep_alive": 0})    # unload, so the CPU/GPU setting applies
ollama("/api/embed", {"model": EMBEDDER, "input": [], "keep_alive": 0})
bot = Assistant(args.mode, args.cpu)
bot.ask("What is a unit?")                                  # warm-up, not counted
memory = Memory(daemon=True)
memory.start()

rows = []
for q in questions:
    r = bot.ask(q["question"])
    got = [p["clause"] for p in r["passages"]]
    # Excel turns clause 4.20 into 4.2, so put the second decimal back
    want = [re.sub(r"^(\d+\.\d)$", r"\g<1>0", c.strip()) for c in q["expected_clause"].split(";") if c.strip()]
    hit = "" if not want else "yes" if all(any(g == w or g.startswith(w + " ") for g in got) for w in want) else "no"
    rows.append({**q, "answer": r["answer"], "retrieved": "; ".join(got),
                 "pages": "; ".join(str(p["pages"][0]) for p in r["passages"]),
                 "right_clause_found": hit, "refused": "yes" if r["refused"] else "no",
                 "seconds": round(r["total_s"], 2),
                 "grade": "", "made_up": "", "comment": ""})
    print(f"{q['id']:>3} {r['total_s']:5.1f}s  {r['answer'][:90]!r}")
memory.running = False

with open(f"eval/results-{name}.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, rows[0].keys())
    w.writeheader()
    w.writerows(rows)
info = {"model": LLM, "peak_ram_gb": round(memory.peak / 1e9, 2), "gpu_gb": round(gpu_gb(), 2)}
json.dump(info, open(f"eval/system-{name}.json", "w"))
print(info, f"\nNow fill in grade and made_up in eval/results-{name}.csv, then run: python score.py")
