"""Local web page: python app.py, then open http://127.0.0.1:8000"""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from rag import Assistant, HERE, LLM

bot = Assistant()
PAGE = (HERE / "page.html").read_text(encoding="utf-8").replace("{{MODEL}}", LLM)


class Handler(BaseHTTPRequestHandler):
    def send(self, body, kind):
        body = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.send(PAGE, "text/html")

    def do_POST(self):
        question = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["question"][:500]
        try:
            self.send(json.dumps(bot.ask(question)), "application/json")
        except SystemExit as e:
            self.send(json.dumps({"error": str(e)}), "application/json")

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    print("Loading the model...")
    r = bot.ask("What is a unit?")
    print(f"Warm-up: search {r['search_s']:.1f} s, load {r['load_s']:.1f} s, "
          f"read {r['tokens_read']} tokens in {r['read_s']:.1f} s, "
          f"wrote {r['tokens_written']} tokens in {r['write_s']:.1f} s")
    print("Ready: open http://127.0.0.1:8000  (Ctrl+C to stop)")
    HTTPServer(("127.0.0.1", 8000), Handler).serve_forever()
