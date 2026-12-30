import base64
import hashlib
import time
from pathlib import Path

from . import config as settings
from . import extras
from .checks import check
from .doctor import explain
from .files import upload_list
from .github import GitHubError
from .icon import make_icon
from .recipe import workflow_name, write_recipe

pause = 15


class ShipError(Exception):
    pass


def blob_id(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def find_repo(gh, repo, say):
    info = gh.call("GET", f"/repos/{repo}", missing=True)
    if info:
        return info
    say(f"making the repo {repo}")
    gh.call("POST", "/user/repos", {"name": repo.split("/")[1], "auto_init": True, "private": False})
    time.sleep(min(pause, 3))
    return gh.call("GET", f"/repos/{repo}")


def push(gh, repo, folder, names, message, say):
    info = find_repo(gh, repo, say)
    branch = info["default_branch"]
    base = f"/repos/{repo}"
    try:
        parent = gh.call("GET", f"{base}/git/ref/heads/{branch}")["object"]["sha"]
    except GitHubError as error:
        if error.status not in (404, 409):
            raise
        start = {"message": "start", "content": base64.b64encode(b"\n").decode()}
        gh.call("PUT", f"{base}/contents/.gitkeep", start)
        parent = gh.call("GET", f"{base}/git/ref/heads/{branch}")["object"]["sha"]

    tree = gh.call("GET", f"{base}/git/commits/{parent}")["tree"]["sha"]
    there = {item["path"]: item["sha"] for item in gh.call("GET", f"{base}/git/trees/{tree}?recursive=1")["tree"]}
    changed = []
    for name in names:
        data = (folder / name).read_bytes()
        if there.get(name) == blob_id(data):
            continue
        blob = gh.call("POST", f"{base}/git/blobs", {"content": base64.b64encode(data).decode(), "encoding": "base64"})
        changed.append({"path": name, "mode": "100644", "type": "blob", "sha": blob["sha"]})

    say(f"uploading {len(changed)} changed files")
    if not changed:
        return parent, branch
    new_tree = gh.call("POST", f"{base}/git/trees", {"base_tree": tree, "tree": changed})["sha"]
    commit = gh.call("POST", f"{base}/git/commits", {"message": message, "tree": new_tree, "parents": [parent]})["sha"]
    gh.call("PATCH", f"{base}/git/refs/heads/{branch}", {"sha": commit})
    return commit, branch


def start_practice(gh, repo, branch):
    for attempt in range(6):
        try:
            gh.call("POST", f"/repos/{repo}/actions/workflows/{workflow_name}/dispatches", {"ref": branch})
            return
        except GitHubError as error:
            if attempt == 5 or error.status not in (403, 404, 422):
                raise
            time.sleep(min(pause, 5))


def wait_for_run(gh, repo, sha, event, ref, seen, say, tries=160):
    last = ""
    for _ in range(tries):
        runs = gh.call("GET", f"/repos/{repo}/actions/runs?head_sha={sha}&event={event}")["workflow_runs"]
        runs = [r for r in runs if r["id"] not in seen and r.get("head_branch") == ref]
        status = runs[0]["status"] if runs else "waiting"
        if status != last:
            say(f"github build: {status.replace('_', ' ')}")
            last = status
        if status == "completed":
            return runs[0]
        time.sleep(pause)
    raise ShipError("the build is taking too long, look at the actions tab on github")


def failed_log(gh, repo, run):
    jobs = gh.call("GET", f"/repos/{repo}/actions/runs/{run['id']}/jobs")["jobs"]
    logs = [gh.call("GET", f"/repos/{repo}/actions/jobs/{job['id']}/logs", raw=True)
            for job in jobs if job["conclusion"] == "failure"]
    return "\n".join(logs)


def tag_exists(gh, repo, tag):
    return bool(gh.call("GET", f"/repos/{repo}/git/ref/tags/{tag}", missing=True))


def prepare(folder, bump=None, practice=False, gh=None, say=print):
    folder = Path(folder).resolve()
    config = settings.load(folder)
    if not config["repo"] and gh:
        owner = gh.call("GET", "/user")["login"]
        config["repo"] = f"{owner}/{settings.slug(config['name'])}"
        config["publisher"] = config["publisher"] or owner
        settings.save(folder, config)
        say(f"your repo will be {config['repo']}")
    if not practice:
        version = settings.bump(config["version"], bump) if bump else config["version"]
        while gh and config["repo"].count("/") == 1 and tag_exists(gh, config["repo"], f"v{version}"):
            version = settings.bump(version, "patch")
        if version != config["version"]:
            settings.set_version(folder, config, version)
            say(f"version is now {version}")

    config["icon"] = make_icon(folder, config)
    bad, warn = check(folder, config)
    for line in warn:
        say(f"note: {line}")
    if bad:
        raise ShipError("fix these first:\n" + "\n".join(f"- {line}" for line in bad))
    if config["page"]:
        extras.write_page(folder, config)
    write_recipe(folder, config)
    return folder, config


def ship(folder, gh, notes="", bump=None, practice=False, say=print, webhook=None):
    folder, config = prepare(folder, bump, practice, gh, say)
    repo, version = config["repo"], config["version"]
    names, _ = upload_list(folder)
    message = "practice build" if practice else f"version {version}"
    sha, branch = push(gh, repo, folder, names, message, say)

    event, ref = ("workflow_dispatch", branch) if practice else ("push", f"v{version}")
    runs = gh.call("GET", f"/repos/{repo}/actions/runs?head_sha={sha}&event={event}", missing=True)
    seen = {r["id"] for r in (runs or {}).get("workflow_runs", [])}
    if practice:
        start_practice(gh, repo, branch)
    else:
        gh.call("POST", f"/repos/{repo}/git/refs", {"ref": f"refs/tags/{ref}", "sha": sha})

    run = wait_for_run(gh, repo, sha, event, ref, seen, say)
    if run["conclusion"] != "success":
        advice = explain(failed_log(gh, repo, run), config)
        settings.save(folder, config)
        raise ShipError(f"the build went red. {advice}\n{run['html_url']}")

    if practice:
        say("practice build passed, nothing was published")
        return run["html_url"]

    release = gh.call("GET", f"/repos/{repo}/releases/tags/{ref}")
    if notes:
        gh.call("PATCH", f"/repos/{repo}/releases/{release['id']}", {"body": notes})
    link = release["html_url"]
    if config["page"]:
        page = extras.enable_pages(gh, repo, branch, say)
        say(f"download page: {page}")
    if config["winget"]:
        extras.write_winget(folder, config, release)
        say("winget files are in the winget folder")
    if config["discord"] and webhook:
        extras.announce(webhook, f"{config['name']} {version} is out: {link}", say)
    say(f"done! {link}")
    return link
