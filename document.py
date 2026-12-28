"""The PDF side panel: page pictures, and where each clause sits on its page."""
import re
import threading
from functools import lru_cache

import pymupdf

from ingest import page_lines
from rag import HERE

PDF_FILE = HERE / "data/regulations.pdf"
LINE_HEIGHT = 13        # points; page_lines gives the bottom of each line


class Document:
    def __init__(self, chunks):
        self.pdf = pymupdf.open(PDF_FILE)
        self.lock = threading.Lock()                # PyMuPDF must not be used by two threads at once
        self.marks = [self.find_marks(c) for c in chunks]      # same order as chunk ids
        self.clauses = self.group_by_clause(chunks)

    @lru_cache(maxsize=None)
    def lines(self, number):
        """(y, text) for every line with text on a page, top to bottom."""
        return [(y, text.strip()) for y, text, _ in page_lines(self.pdf[number - 1]) if text.strip()]

    def find_marks(self, chunk):
        """Find the longest run of page lines that belong to this chunk, on each of its pages.

        Top and bottom are fractions of the page height, so the browser can place them at any zoom.
        """
        wanted, marks = set(chunk["text"].split("\n")), []
        for number in chunk["pages"]:
            best, run = [], []
            for y, text in self.lines(number):
                run = run + [y] if text in wanted else []
                if len(run) > len(best):
                    best = run
            if best:
                height = self.pdf[number - 1].rect.height
                marks.append({"page": number, "top": (best[0] - LINE_HEIGHT) / height,
                              "bottom": (best[-1] + 3) / height})
        return marks

    def group_by_clause(self, chunks):
        """Clause number -> marks for the whole clause, joining the pieces of long clauses."""
        clauses = {}
        for chunk, marks in zip(chunks, self.marks):
            number = re.match(r"\d{1,2}\.\d{2}[a-z]?", chunk["clause"])
            if not number:
                continue
            pages = clauses.setdefault(number[0], {})
            for m in marks:
                old = pages.get(m["page"], m)
                pages[m["page"]] = {"page": m["page"], "top": min(old["top"], m["top"]),
                                    "bottom": max(old["bottom"], m["bottom"])}
        return {number: list(pages.values()) for number, pages in clauses.items()}

    @lru_cache(maxsize=None)
    def page_image(self, number):
        with self.lock:
            return self.pdf[number - 1].get_pixmap(dpi=150).tobytes("png")
