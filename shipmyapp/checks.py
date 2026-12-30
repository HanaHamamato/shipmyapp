import ast
from pathlib import Path

from .config import slug
from .files import find_secrets, upload_list


def check(folder, config):
    folder = Path(folder)
    bad, warn = [], []
    names, _ = upload_list(folder)

    if not config["name"]:
        bad.append("the app needs a name")
    if not config["script"] or not (folder / config["script"]).exists():
        bad.append(f"can't find your main script: {config['script'] or 'none picked'}")
    elif config["script"] not in names:
        bad.append(f"{config['script']} would not be uploaded, check .gitignore")
    if config["repo"].count("/") != 1:
        bad.append("repo should look like yourname/yourapp")
    if config["icon"] and not (folder / config["icon"]).exists():
        bad.append(f"the icon {config['icon']} is missing")
    bad += [f"the folder {d} is missing" for d in config["data"] if not (folder / d).exists()]
    if config["file_type"] and not config["file_type"].startswith("."):
        bad.append("file_type should start with a dot, like .note")
    if config["pypi"] and not (folder / "pyproject.toml").exists():
        bad.append("pypi needs a pyproject.toml")
    bad += find_secrets(folder, names)

    for name in names:
        if name.endswith(".py"):
            try:
                ast.parse((folder / name).read_text(encoding="utf-8", errors="ignore"))
            except SyntaxError as error:
                bad.append(f"{name} line {error.lineno} has a typo: {error.msg}")

    readme = folder / "README.md"
    if not readme.exists():
        warn.append("there's no README.md, people won't know what it does")
    elif config["pypi"] and f"pip install {config['name']}" not in readme.read_text(encoding="utf-8", errors="ignore"):
        warn.append(f"the README doesn't say: pip install {config['name']}")
    if not (folder / "LICENSE").exists():
        warn.append("there's no LICENSE, others can't legally reuse your code")
    if not config["icon"]:
        warn.append(f"no icon, {slug(config['name'])} will get a letter icon")
    return bad, warn
