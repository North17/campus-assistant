# Campus rules assistant

Ask a question about the BITS Pilani Academic Regulations and get a short answer, along with the clauses, PDF pages and passages it was based on. Everything runs locally. After setup it works without an internet connection.

Student project. Not an official BITS Pilani service.

## Run it

You need Python 3.10+ and [Ollama](https://ollama.com/download), with about 2 GB of free disk space. No GPU is required.

```
ollama pull qwen3.5:2b
ollama pull nomic-embed-text
git clone https://github.com/North17/campus-assistant.git
cd campus-assistant
pip install -r requirements.txt
python app.py
```

The first start can take a couple of minutes while the model loads into memory. Wait for "Ready", then open http://127.0.0.1:8000. To ask from the terminal: `python rag.py "How many courses can I take with a 9-unit thesis?"`

**Desktop icon (Windows).** Run `python create_shortcut.py` once. The icon starts Ollama and the assistant without a command window, and closing its small window stops the assistant.

**On a phone.** Choose "Use on a phone" in that window, or run `python app.py --wifi`, then open the address it shows on a phone on the same Wi-Fi. The model still runs on the laptop. Anyone on that Wi-Fi can use it while this is on.

## How it works

1. **Reading the PDF** (`ingest.py`). The regulations print clause numbers in the right margin, and plain text extraction puts them after the paragraph they belong to. This reads word positions instead, so each passage is one clause (or part of a long one) with its number and page. The result is already in `data/`.
2. **Finding passages** (`rag.py`). Two searches run: by meaning (embeddings) and by keyword (BM25). Their rankings are merged and the top 4 passages are kept.
3. **Answering** (`rag.py`). A 1.9-billion-parameter model answers from those passages only, or says the document doesn't cover it. The page warns you if the answer cites a clause the model wasn't shown.
4. **Checking the source** (`document.py`). The PDF opens in a side panel. Clicking a clause number in the answer, or "Show in PDF" on a passage, jumps to that clause and highlights it.

## Results

25 questions written before any tuning: 10 easy, 10 hard, 5 with no answer in the document. I checked every answer against the PDF; an AI tool suggested some of the grades first. The one change is the search method: meaning only (before) against meaning plus keyword (after).

| Measure | Before: meaning only | After: meaning + keyword | After, no GPU |
|---|---|---|---|
| Correct (all) | 15/25 | 17/25 | - |
| Correct (easy) | 6/10 | 7/10 | - |
| Correct (hard) | 4/10 | 5/10 | - |
| Correct (absent) | 5/5 | 5/5 | - |
| Partly correct | 6 | 3 | - |
| Made something up | 7/25 | 6/25 | - |
| Right clause found | 14/20 | 13/20 | 13/20 |
| Average time | 1.3 s | 2.0 s | 17.7 s |
| Median time | 1.2 s | 1.3 s | 17.4 s |
| Slowest answer | 3.9 s | 21.1 s | 28.0 s |
| Peak RAM | 3.3 GB | 3.43 GB | 4.14 GB |
| GPU memory | 2.95 GB | 2.95 GB | 0.0 GB |

Laptop: Intel i7-14650HX, 16 GB RAM, RTX 4060 (8 GB). "Made something up" counts any answer containing something the document doesn't say, even if the main answer is right. "Right clause found" is an automatic check and is strict: when an answer needs two clauses, both must be found. The no-GPU run tests speed and memory only.

**What this shows.** Adding keyword search moved the score from 15 to 17 out of 25. Each question is worth 4 points, so a gap of two may be chance. It fixed questions 6, 8, 12 and 19, but broke 3 and 20, because keyword matches pushed the right clause out of the top 4. Both versions correctly refused all 5 questions the document doesn't answer. The assistant still makes something up in about one answer in four, so it should be used with its sources in view, not on its own.

Every question, answer and grade is in `eval/`.

To repeat it (this overwrites the graded files in `eval/`):

```
python evaluate.py --mode vector
python evaluate.py --mode hybrid
python evaluate.py --mode hybrid --cpu
python score.py
```

## Three worst failures

These are from the "after" version.

1. **Question 11: two E grades, CGPA 6.8.** It says this is "not an issue" while quoting the rule against it. The student is in fact placed under the Academic Counselling Board (clauses 5.02 and 5.03). This is the most harmful answer, because it reassures someone in trouble. The model misread clause 5.02, and clause 5.03 was never retrieved.
2. **Question 18: staying one extra semester to finish a minor.** It says no. Clause 2.09 allows it, with conditions. Search returned the clauses about minors and missed 2.09, and the model answered confidently anyway.
3. **Question 10: PhD thesis time limit.** It gives 14 semesters, the absolute maximum, instead of the usual 10. The right clause was found, but it contains both numbers and the model picked the wrong one.

**What I would fix next**

- Retrieve more passages, then use a small reranking model to keep the best ones (questions 3, 18 and 20).
- When a clause points to another clause, fetch that one too (question 11).
- Check each answer against its passages before showing it, and refuse if they disagree (questions 10 and 11).
- Remove the example clause number from the prompt. The model sometimes copied it as a real citation.

## Source and tools

- Document: *Academic Regulations*, BITS Pilani, eighteenth printing, March 2023. Copyright BITS Pilani; the PDF and its text are in `data/` so the project runs offline. Check the official document before acting on an answer.
- To rebuild the index: `python ingest.py data/regulations.pdf`, then delete `data/embeddings.npy`.
- AI tools used: Claude (Anthropic) wrote most of the code and this README with me, suggested topics and draft answers for the test questions, and suggested some grades. I wrote the questions, ran the tests on my laptop and made the final grading decisions.
