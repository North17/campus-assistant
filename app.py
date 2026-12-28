"""Local web page: python app.py, then open http://127.0.0.1:8000"""
import json
import re
import socket
import sys
import threading
import time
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
        elif self.path == "/icon.ico":
            self.send((HERE / "icon.ico").read_bytes(), "image/x-icon")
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


def start_server(host, port):
    """Serve in the background. Host 127.0.0.1 is this laptop only; 0.0.0.0 also lets phones on the Wi-Fi in."""
    server = ThreadingHTTPServer((host, port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def wifi_address():
    """This laptop's address on the Wi-Fi, or None. Nothing is sent: it only asks which network would be used."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        except OSError:
            return None


if __name__ == "__main__":
    wifi = "--wifi" in sys.argv
    print("Loading the model...")
    r = bot.ask("What is a unit?")
    print(f"Warm-up: search {r['search_s']:.1f} s, load {r['load_s']:.1f} s, "
          f"read {r['tokens_read']} tokens in {r['read_s']:.1f} s, "
          f"wrote {r['tokens_written']} tokens in {r['write_s']:.1f} s")
    start_server("0.0.0.0" if wifi else "127.0.0.1", 8000)
    print("Ready: open http://127.0.0.1:8000  (Ctrl+C to stop)")
    if wifi:
        print(f"On a phone on the same Wi-Fi: http://{wifi_address()}:8000")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:        # Ctrl+C
        print("Stopped.")
