"""Local web page: python app.py, then open http://127.0.0.1:8000"""
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from document import PDF_FILE, Document
from rag import HERE, LLM, Assistant

bot = Assistant()
document = Document(bot.chunks)
PAGE = (HERE / "page.html").read_text(encoding="utf-8").replace("{{MODEL}}", LLM)


class Handler(BaseHTTPRequestHandler):
    def send(self, body, kind, status=200):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, data):
        self.send(json.dumps(data).encode(), "application/json")

    def do_GET(self):
        page = re.fullmatch(r"/page/(\d{1,3})\.png", self.path)
        if self.path == "/":
            self.send(PAGE.encode(), "text/html; charset=utf-8")
        elif self.path == "/document":
            self.send_json({"pages": len(document.pdf), "clauses": document.clauses})
        elif self.path == "/regulations.pdf":
            self.send(PDF_FILE.read_bytes(), "application/pdf")
        elif page and 1 <= int(page[1]) <= len(document.pdf):
            self.send(document.page_image(int(page[1])), "image/png")
        else:
            self.send(b"Not found", "text/plain", 404)

    def do_POST(self):
        question = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["question"][:500]
        try:
            result = bot.ask(question)
            result["passages"] = [{**p, "marks": document.marks[p["id"]]} for p in result["passages"]]
            self.send_json(result)
        except SystemExit as e:
            self.send_json({"error": str(e)})

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    print("Loading the model...")
    r = bot.ask("What is a unit?")
    print(f"Warm-up: search {r['search_s']:.1f} s, load {r['load_s']:.1f} s, "
          f"read {r['tokens_read']} tokens in {r['read_s']:.1f} s, "
          f"wrote {r['tokens_written']} tokens in {r['write_s']:.1f} s")
    print("Ready: open http://127.0.0.1:8000  (Ctrl+C to stop)")
    try:
        ThreadingHTTPServer(("127.0.0.1", 8000), Handler).serve_forever()
    except KeyboardInterrupt:        # Ctrl+C
        print("Stopped.")
