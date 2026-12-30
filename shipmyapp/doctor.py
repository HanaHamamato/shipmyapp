import re

from .config import other_names


def missing_module(config, match):
    module = match.group(1).split(".")[0]
    package = other_names.get(module, module)
    changed = False
    if package not in config["packages"]:
        config["packages"].append(package)
        changed = True
    if module not in config["hidden"]:
        config["hidden"].append(module)
        changed = True
    text = f"the build couldn't find '{module}'."
    return text + (" i added it to shipmyapp.toml, just ship again." if changed else " check its name in packages.")


def app_crashed(config, match):
    return ("your app closed with an error right after starting. open the exe yourself to see why. "
            "if it needs a token or a file first, set start_test = false in shipmyapp.toml")


def publisher(config, match):
    owner, repo = config["repo"].split("/")
    return (f"pypi doesn't trust this repo yet. add a pending publisher at pypi.org/manage/account/publishing with "
            f"project {config['name']}, owner {owner}, repo {repo}, workflow shipmyapp.yml, environment pypi")


def fixed(text):
    return lambda config, match: text


rules = [
    (r"No module named '([\w.]+)'", missing_module),
    (r"the app crashed right after starting", app_crashed),
    (r"invalid-publisher|not a trusted publisher", publisher),
    (r"File already exists", fixed("pypi already has this version. ship again with a bigger version number.")),
    (r"FAILED \((failures|errors)=", fixed("your own tests failed. run them on your pc to see which one.")),
    (r"signing failed", fixed("signing failed. check the CERT_BASE64 and CERT_PASSWORD secrets on github.")),
    (r"Could not find a version that satisfies the requirement (\S+)",
     lambda config, match: f"pip can't find a package called {match.group(1)}. fix its name."),
    (r"Resource not accessible by integration",
     fixed("github blocked the release. in repo settings, actions, general, allow read and write permissions.")),
]


def explain(log, config):
    for rule, advise in rules:
        match = re.search(rule, log)
        if match:
            return advise(config, match)
    lines = [re.sub(r"^\S+Z ", "", line) for line in log.splitlines()]
    errors = [line for line in lines if re.search(r"(?i)\berror\b|exception|failed", line)]
    shown = "\n".join((errors or lines)[-6:])
    return f"i don't know this one yet. the important lines:\n{shown}"
