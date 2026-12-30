import ast
import json
import re
import sys
import tomllib
from pathlib import Path

file_name = "shipmyapp.toml"

defaults = {
    "name": "", "script": "", "version": "1.0.0", "publisher": "", "repo": "",
    "window": False, "icon": "", "data": [], "packages": [], "hidden": [],
    "desktop_shortcut": True, "right_click": "", "file_type": "", "start_with_windows": False,
    "mac": False, "linux": False, "pypi": False, "page": True, "winget": True, "discord": False,
    "start_test": True,
}

windowed = {"tkinter", "customtkinter", "PyQt5", "PyQt6", "PySide6", "pygame", "kivy", "flet", "webview"}
other_names = {"PIL": "pillow", "cv2": "opencv-python", "yaml": "pyyaml", "bs4": "beautifulsoup4",
               "sklearn": "scikit-learn", "discord": "discord.py", "dotenv": "python-dotenv",
               "webview": "pywebview", "serial": "pyserial", "win32api": "pywin32"}
skip_folders = {"tests", "venv", ".venv", "build", "dist", "examples", "docs", "node_modules", "__pycache__"}


def slug(name):
    return re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-._") or "app"


def sources(folder):
    for file in Path(folder).rglob("*.py"):
        if not skip_folders & set(file.relative_to(folder).parts[:-1]):
            yield file


def imports(folder):
    found = set()
    for file in sources(folder):
        try:
            tree = ast.parse(file.read_text(encoding="utf-8", errors="ignore"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                found.add(node.module.split(".")[0])
    return found


def guess_script(folder):
    for name in ("main.py", "app.py", "run.py", "gui.py", "bot.py"):
        if (folder / name).exists():
            return name
    starts = [f for f in sources(folder)
              if "__main__" in f.read_text(encoding="utf-8", errors="ignore") and f.name != "__main__.py"]
    top = sorted(folder.glob("*.py"))
    pick = sorted(starts, key=lambda f: len(f.parts)) or top
    return pick[0].relative_to(folder).as_posix() if pick else ""


def guess_packages(folder):
    local = {f.stem for f in folder.glob("*.py")} | {d.name for d in folder.iterdir() if d.is_dir()}
    wanted = imports(folder) - set(sys.stdlib_module_names) - local - {"shipmyapp", "__future__"}
    return sorted(other_names.get(name, name) for name in wanted)


def guess(folder):
    folder = Path(folder).resolve()
    config = dict(defaults, name=folder.name, script=guess_script(folder))
    project = folder / "pyproject.toml"
    if project.exists():
        info = tomllib.loads(project.read_text(encoding="utf-8")).get("project", {})
        config["name"] = info.get("name", config["name"])
        config["version"] = info.get("version", config["version"])
    if not (folder / "requirements.txt").exists() and not project.exists():
        config["packages"] = guess_packages(folder)
    config["window"] = bool(imports(folder) & windowed)
    for icon in ("icon.ico", "icon.png", "logo.png"):
        if (folder / icon).exists():
            config["icon"] = icon
            break
    config["data"] = [d for d in ("assets", "images", "static", "templates", "sounds", "fonts") if (folder / d).is_dir()]
    return config


def load(folder):
    file = Path(folder) / file_name
    if not file.exists():
        raise ValueError("no shipmyapp.toml here yet, run: shipmyapp init")
    return dict(defaults, **tomllib.loads(file.read_text(encoding="utf-8")))


def save(folder, config):
    lines = [f"{key} = {json.dumps(config[key], ensure_ascii=False)}" for key in defaults]
    (Path(folder) / file_name).write_text("\n".join(lines) + "\n", encoding="utf-8")


def bump(version, part):
    big, middle, small = (list(map(int, re.findall(r"\d+", version))) + [0, 0, 0])[:3]
    if part == "major":
        return f"{big + 1}.0.0"
    if part == "minor":
        return f"{big}.{middle + 1}.0"
    return f"{big}.{middle}.{small + 1}"


def set_version(folder, config, version):
    config["version"] = version
    save(folder, config)
    project = Path(folder) / "pyproject.toml"
    if project.exists():
        text = project.read_text(encoding="utf-8")
        text = re.sub(r'(?m)^version\s*=\s*"[^"]*"', f'version = "{version}"', text, count=1)
        project.write_text(text, encoding="utf-8")
