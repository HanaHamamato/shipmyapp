import re
from fnmatch import fnmatch
from pathlib import Path

never = {".git", "__pycache__", "venv", ".venv", "env", "node_modules", "dist", "build", ".idea", ".vscode"}
secret_names = [".env", ".env.*", "*.pem", "*.key", "*.pfx", "*.p12", "id_rsa*", "token.txt", "*.sqlite", "*.db"]
secrets = {
    "a github token": r"gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,}",
    "a discord bot token": r"[MNO][A-Za-z\d_-]{23,27}\.[\w-]{6}\.[\w-]{27,}",
    "a discord webhook": r"discord(app)?\.com/api/webhooks/\d+/[\w-]{40,}",
    "an api key": r"\b(sk|gsk)[-_][A-Za-z0-9_-]{30,}",
    "a pypi token": r"pypi-AgE[\w-]{40,}",
    "a private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
}
limit = 50 * 1024 * 1024


def ignored_patterns(folder):
    file = Path(folder) / ".gitignore"
    if not file.exists():
        return []
    lines = file.read_text(encoding="utf-8", errors="ignore").splitlines()
    return [line.strip().strip("/") for line in lines if line.strip() and line[0] not in "#!"]


def is_secret(name):
    return name != ".env.example" and any(fnmatch(name, p) for p in secret_names)


def upload_list(folder):
    folder = Path(folder)
    patterns = ignored_patterns(folder)
    keep, left = [], []
    for file in sorted(folder.rglob("*")):
        parts = file.relative_to(folder).parts
        if not file.is_file() or never & set(parts) or any(p.endswith(".egg-info") for p in parts):
            continue
        name = file.relative_to(folder).as_posix()
        if is_secret(file.name):
            left.append((name, "looks private"))
        elif any(fnmatch(name, p) or any(fnmatch(part, p) for part in parts) for p in patterns):
            left.append((name, "in .gitignore"))
        elif file.stat().st_size > limit:
            left.append((name, "bigger than 50 MB"))
        else:
            keep.append(name)
    return keep, left


def find_secrets(folder, names):
    found = []
    for name in names:
        file = Path(folder) / name
        if file.stat().st_size > 2_000_000:
            continue
        text = file.read_text(encoding="utf-8", errors="ignore")
        found += [f"{name} seems to have {what} in it" for what, rule in secrets.items() if re.search(rule, text)]
    return found
