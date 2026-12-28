"""Desktop app: starts everything without a command window. Closing this window stops the assistant.

Run create_shortcut.py once to put an icon for it on the desktop.
"""
import ctypes
import os
import subprocess
import threading
import tkinter as tk
import urllib.request
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAPTOP_PORT, PHONE_PORT = 8000, 8001
URL = f"http://127.0.0.1:{LAPTOP_PORT}"
GREEN = "#17594a"


def is_running(url):
    try:
        urllib.request.urlopen(url, timeout=1)
        return True
    except OSError:
        return False


def start_ollama():
    """Start Ollama if it is not already running, and wait until it answers."""
    address = "http://127.0.0.1:11434"
    if is_running(address):
        return
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        subprocess.Popen(["ollama", "serve"], creationflags=no_window,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except FileNotFoundError:
        raise RuntimeError("Ollama is not installed. Get it from ollama.com/download.")
    for _ in range(30):
        if is_running(address):
            return
        threading.Event().wait(1)
    raise RuntimeError("Ollama did not start. Open it from the Start menu, then try again.")


class Launcher:
    def __init__(self):
        self.app = self.error = self.phone_server = None
        if os.name == "nt":     # without this, the taskbar shows Python's icon instead of ours
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CampusRulesAssistant")
        self.window = tk.Tk()
        self.window.withdraw()  # stay hidden until it is in place
        self.window.title("Campus rules assistant")
        self.window.configure(bg="white", padx=26, pady=20)
        self.window.resizable(False, False)
        if os.name == "nt":
            self.window.iconbitmap(default=str(HERE / "icon.ico"))

        tk.Label(self.window, text="Campus rules assistant", bg="white", fg=GREEN,
                 font=("Segoe UI", 16, "bold")).pack(anchor="w")
        self.status = tk.Label(self.window, text="Starting. The first time can take a couple of minutes.",
                               bg="white", font=("Segoe UI", 11), wraplength=340, justify="left")
        self.status.pack(anchor="w", pady=(4, 14))
        self.open_button = self.button("Open assistant", lambda: webbrowser.open(URL), GREEN, "white")
        self.phone_button = self.button("Use on a phone", self.toggle_phone, "#e4efea", GREEN)
        self.phone_text = tk.Label(self.window, bg="white", font=("Segoe UI", 11), wraplength=340, justify="left")
        self.phone_text.pack(anchor="w", pady=(8, 0))
        tk.Label(self.window, text="Closing this window stops the assistant.", bg="white", fg="#5a6762",
                 font=("Segoe UI", 9)).pack(anchor="w", pady=(10, 0))
        self.centre()
        threading.Thread(target=self.start, daemon=True).start()
        self.check_started()

    def centre(self):
        self.window.update_idletasks()      # work out the window's size first
        self.window.minsize(self.window.winfo_reqwidth(), 0)    # keep this width when the text changes
        x = (self.window.winfo_screenwidth() - self.window.winfo_reqwidth()) // 2
        y = (self.window.winfo_screenheight() - self.window.winfo_reqheight()) // 2
        self.window.geometry(f"+{x}+{y}")
        self.window.deiconify()

    def button(self, text, command, background, colour):
        b = tk.Button(self.window, text=text, command=command, bg=background, fg=colour, state="disabled",
                      font=("Segoe UI", 11, "bold"), relief="flat", padx=14, pady=7, cursor="hand2")
        b.pack(fill="x", pady=3)
        return b

    def start(self):
        """Runs in the background, so the window stays responsive while the model loads."""
        try:
            start_ollama()
            import app                      # loads the search index and the PDF
            app.bot.ask("What is a unit?")  # loads the model into memory
            app.start_server("127.0.0.1", LAPTOP_PORT)
            self.app = app
        except (Exception, SystemExit) as error:
            self.error = f"Could not start: {error}"

    def check_started(self):
        """Only the main thread may change the window, so it checks on the background thread twice a second."""
        if self.error:
            self.status.config(text=self.error, fg="#8a4b08")
        elif self.app:
            self.ready()
        else:
            self.window.after(500, self.check_started)

    def ready(self):
        self.status.config(text="Ready. It runs on this laptop.")
        self.open_button.config(state="normal")
        self.phone_button.config(state="normal")
        webbrowser.open(URL)

    def toggle_phone(self):
        if self.phone_server:
            self.phone_server.shutdown()
            self.phone_server.server_close()
            self.phone_server = None
            self.phone_button.config(text="Use on a phone")
            self.phone_text.config(text="")
            return
        address = self.app.wifi_address()
        if not address:
            self.phone_text.config(text="Connect this laptop to Wi-Fi first.")
            return
        self.phone_server = self.app.start_server("0.0.0.0", PHONE_PORT)
        self.phone_button.config(text="Stop phone access")
        self.phone_text.config(text=f"On a phone on the same Wi-Fi, open:\nhttp://{address}:{PHONE_PORT}\n"
                                    "Anyone on this Wi-Fi can use it until you stop it.")


if __name__ == "__main__":
    if is_running(URL):
        webbrowser.open(URL)                # already running, so just show it
    else:
        os.chdir(HERE)
        Launcher().window.mainloop()
