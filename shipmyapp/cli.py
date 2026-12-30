import argparse
import getpass
import sys
from pathlib import Path

from . import config as settings
from . import extras, keys
from .checks import check
from .files import upload_list
from .github import GitHub, GitHubError
from .ship import ShipError, prepare, ship

token_page = "https://github.com/settings/tokens/new?scopes=repo,workflow&description=shipmyapp"


def client():
    token = keys.fetch("token")
    if not token:
        raise ValueError(f"log in first. make a token at {token_page} then run: shipmyapp login")
    return GitHub(token)


def make_config(folder, repo=""):
    config = settings.guess(folder)
    if not repo:
        token = keys.fetch("token")
        if token:
            repo = f"{GitHub(token).call('GET', '/user')['login']}/{settings.slug(config['name'])}"
    config["repo"] = repo
    config["publisher"] = repo.split("/")[0]
    settings.save(folder, config)
    return config


def parser():
    main_parser = argparse.ArgumentParser(prog="shipmyapp", description="turn your python project into an app people can install")
    main_parser.add_argument("-C", "--folder", default=".", help="your project folder")
    commands = main_parser.add_subparsers(dest="command")
    init = commands.add_parser("init", help="look at your project and write shipmyapp.toml")
    init.add_argument("--repo")
    commands.add_parser("login", help="save your github token")
    commands.add_parser("discord", help="save a discord webhook for announcements")
    commands.add_parser("check", help="find problems before shipping")
    commands.add_parser("files", help="see exactly what will be uploaded")
    commands.add_parser("recipe", help="only write the build files")
    commands.add_parser("practice", help="build on github without publishing")
    shipping = commands.add_parser("ship", help="upload, build and release")
    shipping.add_argument("--bump", choices=["patch", "minor", "major"])
    shipping.add_argument("--notes", default="")
    commands.add_parser("downloads", help="how many people downloaded it")
    pull = commands.add_parser("unship", help="take back a release")
    pull.add_argument("tag")
    commands.add_parser("window", help="do it all with buttons")
    return main_parser


def run(args):
    folder = Path(args.folder).resolve()
    command = args.command
    if command == "login":
        print(f"make a token here (keep repo and workflow ticked):\n{token_page}")
        keys.store("token", getpass.getpass("paste it: "))
        print(f"logged in as {client().call('GET', '/user')['login']}")
    elif command == "discord":
        keys.store("discord", getpass.getpass("paste the webhook link: "))
        print("saved. set discord = true in shipmyapp.toml")
    elif command == "init":
        config = make_config(folder, args.repo or "")
        print(f"wrote shipmyapp.toml for {config['name']} ({config['script']}), repo {config['repo'] or 'picked from your login when you ship'}")
        print("look it over, then run: shipmyapp check")
    elif command == "check":
        bad, warn = check(folder, settings.load(folder))
        for line in bad:
            print(f"fix: {line}")
        for line in warn:
            print(f"note: {line}")
        print("not ready yet" if bad else "ready to ship")
        return 1 if bad else 0
    elif command == "files":
        keep, left = upload_list(folder)
        for name in keep:
            print(f"  up    {name}")
        for name, why in left:
            print(f"  stay  {name}  ({why})")
    elif command == "recipe":
        prepare(folder, practice=True)
        print("wrote .github/workflows/shipmyapp.yml and shipmyapp.iss")
    elif command == "practice":
        print(ship(folder, client(), practice=True))
    elif command == "ship":
        ship(folder, client(), args.notes, args.bump, webhook=keys.fetch("discord"))
    elif command == "downloads":
        for tag, count in extras.downloads(client(), settings.load(folder)["repo"]):
            print(f"{tag:10} {count}")
    elif command == "unship":
        if input(f"delete release {args.tag} for good? type yes: ").strip() != "yes":
            return 1
        extras.unship(client(), settings.load(folder)["repo"], args.tag)
        print("gone")
    else:
        from .window import open_window

        open_window(folder)
    return 0


def main(args=None):
    args = parser().parse_args(args)
    try:
        return run(args)
    except (ShipError, GitHubError, ValueError, OSError) as error:
        print(f"shipmyapp: {error}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        return 130
