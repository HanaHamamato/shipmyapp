import queue
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, simpledialog, ttk

from . import config as settings
from . import extras, keys
from .checks import check
from .cli import make_config, token_page
from .files import upload_list
from .github import GitHub
from .ship import ship

texts = [("name", "app name"), ("script", "main file"), ("repo", "github repo"),
         ("right_click", "right click label"), ("file_type", "file type to open")]
flags = [("window", "no black console window"), ("desktop_shortcut", "desktop shortcut"),
         ("start_with_windows", "start with windows"), ("page", "download page"), ("pypi", "also put on pypi"),
         ("mac", "mac build"), ("linux", "linux build"), ("discord", "tell my discord"),
         ("start_test", "test that it opens")]


class Window:
    def __init__(self, folder):
        self.root = tk.Tk()
        self.root.title("shipmyapp")
        self.lines = queue.Queue()
        self.busy = False
        self.folder = tk.StringVar(value=str(folder))
        self.values = {key: tk.StringVar() for key, _ in texts}
        self.checks = {key: tk.BooleanVar() for key, _ in flags}
        self.bump = tk.StringVar(value="same version")
        self.build()
        self.load()
        self.poll()

    def build(self):
        frame = ttk.Frame(self.root, padding=12)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)

        ttk.Label(frame, text="project folder").grid(row=0, column=0, sticky="w")
        ttk.Entry(frame, textvariable=self.folder, width=48).grid(row=0, column=1, sticky="ew")
        ttk.Button(frame, text="browse", command=self.browse).grid(row=0, column=2, padx=(6, 0))
        for row, (key, label) in enumerate(texts, 1):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=2)
            ttk.Entry(frame, textvariable=self.values[key]).grid(row=row, column=1, sticky="ew", pady=2)

        boxes = ttk.Frame(frame)
        boxes.grid(row=6, column=0, columnspan=3, sticky="w", pady=6)
        for number, (key, label) in enumerate(flags):
            ttk.Checkbutton(boxes, text=label, variable=self.checks[key]).grid(
                row=number // 3, column=number % 3, sticky="w", padx=(0, 14))

        ttk.Label(frame, text="what's new").grid(row=7, column=0, sticky="nw")
        self.notes = tk.Text(frame, height=3, width=48)
        self.notes.grid(row=7, column=1, columnspan=2, sticky="ew")
        ttk.Combobox(frame, textvariable=self.bump, state="readonly",
                     values=["same version", "patch", "minor", "major"]).grid(row=8, column=1, sticky="w", pady=6)

        buttons = ttk.Frame(frame)
        buttons.grid(row=9, column=0, columnspan=3, sticky="w")
        for label, action in (("ship it", self.ship), ("practice", self.practice), ("check", self.check),
                              ("files", self.files), ("downloads", self.downloads), ("unship", self.unship),
                              ("github login", self.login)):
            ttk.Button(buttons, text=label, command=action).pack(side="left", padx=(0, 4))

        self.log = scrolledtext.ScrolledText(frame, height=10, width=70, state="disabled", wrap="word")
        self.log.grid(row=10, column=0, columnspan=3, sticky="nsew", pady=(8, 0))
        self.log.tag_config("link", foreground="blue", underline=True)
        self.log.tag_bind("link", "<Button-1>", self.open_link)

    def say(self, text):
        self.lines.put(str(text))

    def poll(self):
        while not self.lines.empty():
            line = self.lines.get()
            self.log.config(state="normal")
            for word in line.split(" "):
                link = word.startswith("https://")
                self.log.insert("end", word + " ", "link" if link else "")
            self.log.insert("end", "\n")
            self.log.config(state="disabled")
            self.log.see("end")
        self.root.after(150, self.poll)

    def open_link(self, event):
        spot = self.log.index(f"@{event.x},{event.y}")
        start, end = self.log.tag_prevrange("link", f"{spot}+1c")
        webbrowser.open(self.log.get(start, end).strip())

    def browse(self):
        chosen = filedialog.askdirectory(initialdir=self.folder.get())
        if chosen:
            self.folder.set(chosen)
            self.load()

    def load(self):
        folder = Path(self.folder.get())
        try:
            fresh = not (folder / settings.file_name).exists()
            if fresh and not list(folder.glob("*.py")):
                self.say("pick your project folder with browse")
                return
            config = make_config(folder) if fresh else settings.load(folder)
        except Exception as error:
            self.say(error)
            return
        for key, var in self.values.items():
            var.set(config[key])
        for key, var in self.checks.items():
            var.set(config[key])
        self.say(f"loaded {config['name']}")

    def keep(self):
        folder = Path(self.folder.get())
        config = settings.load(folder)
        config.update({key: var.get().strip() for key, var in self.values.items()})
        config.update({key: var.get() for key, var in self.checks.items()})
        config["publisher"] = config["publisher"] or config["repo"].split("/")[0]
        settings.save(folder, config)
        return folder, config

    def login(self):
        webbrowser.open(token_page)
        token = simpledialog.askstring("github", "paste your token:", show="*", parent=self.root)
        if token:
            keys.store("token", token)
            self.say("saved your token")
        return token

    def github(self):
        token = keys.fetch("token") or self.login()
        return GitHub(token) if token else None

    def work(self, job):
        if self.busy:
            self.say("still busy with the last thing")
            return
        self.busy = True

        def run():
            try:
                job()
            except Exception as error:
                self.say(error)
            finally:
                self.busy = False

        threading.Thread(target=run, daemon=True).start()

    def start(self, practice):
        try:
            folder, config = self.keep()
        except Exception as error:
            self.say(error)
            return
        gh = self.github()
        if not gh:
            return
        notes = self.notes.get("1.0", "end").strip()
        bump = None if self.bump.get() == "same version" else self.bump.get()
        webhook = keys.fetch("discord")
        if config["discord"] and not webhook:
            webhook = simpledialog.askstring("discord", "paste your discord webhook link:", parent=self.root)
            if webhook:
                keys.store("discord", webhook)
        self.work(lambda: ship(folder, gh, notes, bump, practice, self.say, webhook))

    def ship(self):
        self.start(practice=False)

    def practice(self):
        self.start(practice=True)

    def check(self):
        def job():
            folder, config = self.keep()
            bad, warn = check(folder, config)
            for line in bad:
                self.say(f"fix: {line}")
            for line in warn:
                self.say(f"note: {line}")
            self.say("not ready yet" if bad else "ready to ship")

        self.work(job)

    def files(self):
        keep, left = upload_list(self.folder.get())
        self.say(f"{len(keep)} files will be uploaded:")
        for name in keep:
            self.say(f"  {name}")
        for name, why in left:
            self.say(f"  left out: {name} ({why})")

    def downloads(self):
        gh = self.github()
        if not gh:
            return

        def job():
            for tag, count in extras.downloads(gh, self.values["repo"].get()):
                self.say(f"{tag}: {count} downloads")

        self.work(job)

    def unship(self):
        tag = simpledialog.askstring("unship", "which release? like v1.0.1", parent=self.root)
        if not tag or not messagebox.askyesno("unship", f"delete {tag} for good?"):
            return
        gh = self.github()
        if gh:
            self.work(lambda: (extras.unship(gh, self.values["repo"].get(), tag), self.say(f"{tag} is gone")))


def open_window(folder="."):
    Window(Path(folder).resolve()).root.mainloop()
