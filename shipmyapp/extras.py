import html
import json
import urllib.request
from pathlib import Path

from .config import slug
from .github import GitHubError


def page_url(repo):
    owner, name = repo.split("/")
    return f"https://{owner.lower()}.github.io/{name}/"


def write_page(folder, config):
    import qrcode

    docs = Path(folder) / "docs"
    docs.mkdir(exist_ok=True)
    name = html.escape(config["name"])
    link = f"https://github.com/{config['repo']}/releases/latest/download/{slug(config['name'])}-setup.exe"
    qrcode.make(page_url(config["repo"])).save(docs / "qr.png")
    (docs / ".nojekyll").write_text("", encoding="utf-8")
    (docs / "index.html").write_text(f"""<!doctype html>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{name}</title>
<style>
body {{ font-family: system-ui, sans-serif; text-align: center; padding: 60px 20px; background: #111; color: #eee }}
a.get {{ display: inline-block; background: #4f46e5; color: #fff; padding: 16px 32px; border-radius: 12px; text-decoration: none; font-size: 20px }}
a {{ color: #a5b4fc }}
img {{ width: 140px; margin-top: 40px; border-radius: 8px }}
</style>
<h1>{name}</h1>
<p><a class="get" href="{link}">download for windows</a></p>
<p>version {html.escape(config['version'])} &middot; <a href="https://github.com/{config['repo']}">source code</a></p>
<img src="qr.png" alt="qr code for this page">
""", encoding="utf-8")


def enable_pages(gh, repo, branch, say):
    try:
        gh.call("POST", f"/repos/{repo}/pages", {"source": {"branch": branch, "path": "/docs"}})
    except GitHubError as error:
        if error.status != 409:
            say("note: turn on the page yourself: repo settings, pages, branch and /docs")
    return page_url(repo)


def winget_name(text):
    return "".join(c for c in text if c.isalnum() or c in "-_") or "App"


def write_winget(folder, config, release):
    setup = f"{slug(config['name'])}-setup.exe"
    asset = next((a for a in release["assets"] if a["name"] == setup), None)
    if not asset:
        return
    digest = (asset.get("digest") or "").removeprefix("sha256:")
    if not digest:
        import hashlib

        with urllib.request.urlopen(asset["browser_download_url"], timeout=120) as reply:
            digest = hashlib.sha256(reply.read()).hexdigest()

    owner = config["publisher"] or config["repo"].split("/")[0]
    ident = f"{winget_name(owner)}.{winget_name(config['name'])}"
    target = Path(folder) / "winget"
    target.mkdir(exist_ok=True)
    head = f"PackageIdentifier: {ident}\nPackageVersion: {config['version']}\n"
    end = "ManifestVersion: 1.6.0\n"
    quoted = json.dumps
    (target / f"{ident}.yaml").write_text(head + f"DefaultLocale: en-US\nManifestType: version\n{end}", encoding="utf-8")
    (target / f"{ident}.installer.yaml").write_text(
        head + "InstallerType: inno\nScope: user\nInstallers:\n"
        f"- Architecture: x64\n  InstallerUrl: {asset['browser_download_url']}\n"
        f"  InstallerSha256: {digest.upper()}\nManifestType: installer\n{end}", encoding="utf-8")
    (target / f"{ident}.locale.en-US.yaml").write_text(
        head + f"PackageLocale: en-US\nPublisher: {quoted(owner)}\nPackageName: {quoted(config['name'])}\n"
        f"License: See LICENSE\nShortDescription: {quoted(config['name'])}\nManifestType: defaultLocale\n{end}",
        encoding="utf-8")


def announce(webhook, text, say):
    request = urllib.request.Request(webhook, json.dumps({"content": text}).encode(),
                                     {"Content-Type": "application/json", "User-Agent": "shipmyapp"})
    try:
        urllib.request.urlopen(request, timeout=15).close()
        say("told your discord")
    except (OSError, ValueError) as error:
        say(f"note: couldn't post to discord: {error}")


def downloads(gh, repo):
    releases = gh.call("GET", f"/repos/{repo}/releases?per_page=100")
    return [(r["tag_name"], sum(a["download_count"] for a in r["assets"])) for r in releases]


def unship(gh, repo, tag):
    release = gh.call("GET", f"/repos/{repo}/releases/tags/{tag}", missing=True)
    if release:
        gh.call("DELETE", f"/repos/{repo}/releases/{release['id']}")
    ref = gh.call("DELETE", f"/repos/{repo}/git/refs/tags/{tag}", missing=True)
    if not release and ref is None:
        raise ValueError(f"there's no {tag} on github")
