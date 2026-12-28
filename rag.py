"""Retrieval + answering. Everything runs locally: the only network calls go to Ollama on this machine."""
import json, math, os, re, time, urllib.error, urllib.request
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
OLLAMA = "http://127.0.0.1:11434"
LLM = os.environ.get("LLM", "qwen3.5:2b")
EMBEDDER = "nomic-embed-text"
TOP_K = 4
NOT_FOUND = "This is not covered in the document."

SYSTEM = f"""You answer students' questions about the BITS Pilani Academic Regulations.
Rules:
1. Use ONLY the passages given. Never use outside knowledge.
2. If the passages do not contain the answer, reply exactly: {NOT_FOUND}
3. Otherwise answer in one to three plain sentences and end with the clause you used, like (Clause 4.21).
4. Copy numbers exactly. If a rule has conditions or exceptions, state them."""


def ollama(path, body, timeout=600):
    req = urllib.request.Request(OLLAMA + path, json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(req, timeout=timeout))
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Ollama error: {e.read().decode()}\nDid you run 'ollama pull' for {body.get('model')}?")
    except urllib.error.URLError:
        raise SystemExit("Ollama is not running. Start it, then try again.")


def embed(texts, kind, cpu=False):
    """nomic-embed-text expects a prefix saying whether the text is a document or a query."""
    out = ollama("/api/embed", {"model": EMBEDDER, "input": [f"search_{kind}: {t}" for t in texts],
                                "options": {"num_gpu": 0} if cpu else {}})
    v = np.array(out["embeddings"], dtype=np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


STOP = set("a an and are as at be by can do does for from has have how i if in is it may my of on or "
           "that the their there this to was what when which who will with you".split())


def tokens(text):
    words = re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", text.lower())
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words if w not in STOP]


class BM25:
    """Keyword search: rare query words count more, long passages are penalised."""
    def __init__(self, docs, k1=1.5, b=0.75):
        self.tf = [Counter(d) for d in docs]
        self.len = [len(d) for d in docs]
        self.avg, self.k1, self.b = sum(self.len) / len(docs), k1, b
        df = Counter(w for d in docs for w in set(d))
        self.idf = {w: math.log(1 + (len(docs) - n + .5) / (n + .5)) for w, n in df.items()}

    def scores(self, query):
        out = np.zeros(len(self.tf))
        for i, tf in enumerate(self.tf):
            norm = self.k1 * (1 - self.b + self.b * self.len[i] / self.avg)
            out[i] = sum(self.idf[w] * tf[w] * (self.k1 + 1) / (tf[w] + norm) for w in query if w in tf)
        return out


class Assistant:
    def __init__(self, mode="hybrid", cpu=False):
        assert mode in ("vector", "hybrid")
        self.mode, self.cpu = mode, cpu
        self.chunks = json.load(open(HERE / "data/chunks.json", encoding="utf-8"))
        texts = [f"Clause {c['clause']} | {c['section']}\n{c['text']}" for c in self.chunks]
        self.bm25 = BM25([tokens(t) for t in texts])
        cache = HERE / "data/embeddings.npy"
        self.vectors = np.load(cache) if cache.exists() else None
        if self.vectors is None or len(self.vectors) != len(texts):
            print("Building the search index (first run only)...")
            self.vectors = np.vstack([embed(texts[i:i + 16], "document") for i in range(0, len(texts), 16)])
            np.save(cache, self.vectors)

    def retrieve(self, question, k=TOP_K):
        by_vector = np.argsort(-(self.vectors @ embed([question], "query", self.cpu)[0]), kind="stable")
        if self.mode == "vector":
            best = by_vector[:k]
        else:   # reciprocal rank fusion: add 1/(60+rank) from each ranking
            fused = np.zeros(len(self.chunks))
            keyword = self.bm25.scores(tokens(question))
            by_keyword = [i for i in np.argsort(-keyword, kind="stable") if keyword[i] > 0]
            for ranking in (by_vector, by_keyword):
                for rank, i in enumerate(ranking):
                    fused[i] += 1 / (60 + rank)
            best = np.argsort(-fused, kind="stable")[:k]
        return [self.chunks[i] for i in best]

    def ask(self, question):
        start = time.perf_counter()
        passages = self.retrieve(question)
        found = time.perf_counter()
        context = "\n\n".join(f"[Clause {p['clause']}, PDF page {p['pages'][0]}]\n{p['text']}" for p in passages)
        options = {"temperature": 0, "seed": 7, "num_ctx": 4096, "num_predict": 300}
        if self.cpu:
            options["num_gpu"] = 0
        reply = ollama("/api/chat", {
            "model": LLM, "stream": False, "think": False, "keep_alive": "30m", "options": options,
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": f"Passages:\n{context}\n\nQuestion: {question}"}]})
        answer = re.sub(r"<think>.*?</think>", "", reply["message"]["content"], flags=re.S).strip()
        refused = NOT_FOUND.lower()[:-1] in answer.lower()
        cited = set(re.findall(r"\b\d{1,2}\.\d{2}[a-z]?", " ".join(re.findall(r"[Cc]lauses? [^)\n]*", answer))))
        given = {re.match(r"[\d.]+[a-z]?", p["clause"])[0] for p in passages if p["clause"][0].isdigit()}
        text = " ".join(p["text"] for p in passages)
        return {"answer": answer, "passages": passages, "refused": refused,
                "unsupported": sorted(c for c in cited if c not in given and c not in text),
                "no_citation": not refused and not cited,
                "load_s": reply.get("load_duration", 0) / 1e9,            # loading the model into memory
                "read_s": reply.get("prompt_eval_duration", 0) / 1e9,     # reading the prompt
                "write_s": reply.get("eval_duration", 0) / 1e9,           # writing the answer
                "tokens_read": reply.get("prompt_eval_count", 0),
                "tokens_written": reply.get("eval_count", 0),
                "search_s": found - start, "total_s": time.perf_counter() - start}


if __name__ == "__main__":
    import sys
    r = Assistant().ask(" ".join(sys.argv[1:]))
    print(r["answer"], "\n")
    for p in r["passages"]:
        print(f"  Clause {p['clause']}, PDF page {p['pages'][0]}: {p['text'][:90]!r}...")
    print(f"\n{r['total_s']:.1f} s")
