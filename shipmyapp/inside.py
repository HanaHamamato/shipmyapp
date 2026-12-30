import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
from pathlib import Path

held = []


def path(name):
    base = getattr(sys, "_MEIPASS", None) or Path(sys.argv[0] or ".").resolve().parent
    return str(Path(base) / name)


def data_folder(app):
    base = os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share"
    folder = Path(base) / app
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def popup(title, text, ask=False):
    try:
        import tkinter
        from tkinter import messagebox

        root = tkinter.Tk()
        root.withdraw()
        answer = messagebox.askyesno(title, text) if ask else messagebox.showerror(title, text)
        root.destroy()
        return answer is True
    except Exception:
        if sys.stderr:
            print(f"{title}: {text}", file=sys.stderr)
        return False


def crash_popup(app):
    def handle(kind, error, trace):
        if issubclass(kind, KeyboardInterrupt):
            return
        log = data_folder(app) / "crash.log"
        with open(log, "a", encoding="utf-8") as file:
            file.write(f"\n{time.ctime()}\n")
            file.write("".join(traceback.format_exception(kind, error, trace)))
        popup(app, f"something broke: {error}\n\nthe details are in {log}")

    sys.excepthook = handle
    threading.excepthook = lambda info: handle(info.exc_type, info.exc_value, info.exc_traceback)


def only_one(app):
    if sys.platform == "win32":
        import ctypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel.CreateMutexW(None, False, f"Local\\shipmyapp-{app}")
        first = ctypes.get_last_error() != 183
        held.append(handle)
        return first

    import fcntl

    file = open(Path(tempfile.gettempdir()) / f"{app}.lock", "w")
    try:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        file.close()
        return False
    held.append(file)
    return True


def numbers(version):
    parts = version.lstrip("v").split("-")[0].split(".")
    return tuple(int(p) if p.isdigit() else 0 for p in (parts + ["0", "0"])[:3])


def latest_release(repo):
    request = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/latest",
                                     headers={"User-Agent": "shipmyapp"})
    with urllib.request.urlopen(request, timeout=10) as reply:
        return json.load(reply)


def update(version, repo, ask=True):
    try:
        release = latest_release(repo)
        if numbers(release["tag_name"]) <= numbers(version):
            return False
        setup = next(a for a in release["assets"] if a["name"].endswith("-setup.exe"))
        if sys.platform != "win32":
            return False
        if ask and not popup("update", f"version {release['tag_name']} is out. get it now?", ask=True):
            return False
        target = Path(tempfile.mkdtemp()) / setup["name"]
        urllib.request.urlretrieve(setup["browser_download_url"], target)
        subprocess.Popen([str(target), "/SILENT", "/CLOSEAPPLICATIONS"])
    except Exception:
        return False
    sys.exit(0)


def autostart(app, on=True):
    if sys.platform != "win32":
        return False
    import winreg

    key = r"Software\Microsoft\Windows\CurrentVersion\Run"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as handle:
        if on:
            command = f'"{sys.executable}"'
            if not getattr(sys, "frozen", False):
                command += f' "{Path(sys.argv[0]).resolve()}"'
            winreg.SetValueEx(handle, app, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(handle, app)
            except FileNotFoundError:
                pass
    return True
