"""PDF -> data/chunks.json. Run only if you want to rebuild the index from the PDF.

The regulations print each clause number in the RIGHT MARGIN, level with the first line of
the clause. Plain text extraction puts the number after its paragraph, so we use word
positions instead: a margin number opens a new clause, and every line below belongs to it.
"""
import json, re, sys
import pymupdf

MARGIN_X = 438          # words starting right of this are margin labels, not body text
MARGIN_X_LONG = 422
MAX_WORDS = 220         # longer clauses are split
OVERLAP_LINES = 2       # lines repeated between two pieces of the same clause
FIRST, LAST = 4, 68     # PDF pages holding the regulations (skips cover and contents)
LABEL = re.compile(r"^\d{1,2}\.\d{2}[a-z]?")
LONG_LABEL = re.compile(r"^(3\.25|7\.16\([abc]\))$")
HEADING = re.compile(r"^(\d{1,2})\. ([A-Z][A-Za-z.,\- ]+)$")
SECTIONS = {1: "General", 2: "Some Structural Features", 3: "Registration",
            4: "Teaching and Evaluation", 5: "Minimum Academic Requirements",
            6: "Some Special Courses and Programmes", 7: "Flexibilities",
            8: "Additional Clauses for Ph.D. Programme",
            9: "Graduation and Eligibility for all Degrees",
            10: "Additional Regulations for Off-Campus Programmes",
            11: "Linkages with Earlier Regulations", 12: "Follow-Through Actions",
            13: "Revision"}


def page_lines(page):
    """Return (y, body_text, margin_label) for each visual line, top to bottom."""
    rows = []
    for x0, y0, x1, y1, word, *_ in sorted(page.get_text("words"), key=lambda w: (w[3], w[0])):
        for row in rows:
            if abs(row["y"] - y1) < 3.5:
                row["words"].append((x0, word))
                break
        else:
            rows.append({"y": y1, "words": [(x0, word)]})
    out = []
    for row in sorted(rows, key=lambda r: r["y"]):
        words = sorted(row["words"])
        cut = MARGIN_X
        for x, w in words:                      # long labels such as "3.25 III" start further left
            if x >= MARGIN_X_LONG and LONG_LABEL.match(w):
                cut = min(cut, x)
        margin = " ".join(w for x, w in words if x >= cut)
        if LABEL.match(margin):
            body = " ".join(w for x, w in words if x < cut)
        else:
            body, margin = " ".join(w for _, w in words), ""
        out.append((row["y"], body, margin))
    return out


def read_clauses(pdf):
    clauses, current, section = [], None, 1
    for number in range(FIRST, LAST + 1):
        lines = page_lines(pdf[number - 1])
        if lines and lines[0][1].strip() == str(number - 3):   # printed page number
            lines = lines[1:]
        for _, body, label in lines:
            head = HEADING.match(body.strip())
            if head and int(head[1]) in (section, section + 1) and \
                    head[2].lower()[:8] == SECTIONS[int(head[1])].lower()[:8]:
                section = int(head[1])
                current = {"clause": f"Section {section}", "section": SECTIONS[section], "lines": []}
                clauses.append(current)
                continue
            if label:
                sec = int(label.split(".")[0])
                current = {"clause": label, "section": SECTIONS[sec], "lines": []}
                clauses.append(current)
            if body.strip() and current:
                current["lines"].append((number, body.strip()))
    return [c for c in clauses if c["lines"]]


def split(clause):
    """Split a long clause into pieces of about MAX_WORDS, never mixing two clauses."""
    pieces, piece, words = [], [], 0
    for line in clause["lines"]:
        piece.append(line)
        words += len(line[1].split())
        if words >= MAX_WORDS:
            pieces.append(piece)
            piece = piece[-OVERLAP_LINES:]
            words = sum(len(t.split()) for _, t in piece)
    new = piece[OVERLAP_LINES:] if pieces else piece
    if pieces and sum(len(t.split()) for _, t in new) < 60:
        pieces[-1] = pieces[-1] + new          # short tail: keep it with the previous piece
    else:
        pieces.append(piece)
    for p in pieces:
        yield {"clause": clause["clause"], "section": clause["section"],
               "pages": sorted({n for n, _ in p}), "text": "\n".join(t for _, t in p)}


if __name__ == "__main__":
    pdf = pymupdf.open(sys.argv[1])
    chunks = [c for clause in read_clauses(pdf) for c in split(clause)]
    for i, c in enumerate(chunks):
        c["id"] = i
    json.dump(chunks, open("data/chunks.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(len(chunks), "chunks from", len({c["clause"] for c in chunks}), "clauses")
