import base64
import tempfile
import tomllib
import unittest
from pathlib import Path

from shipmyapp import config as settings
from shipmyapp import doctor, extras, inside, recipe, ship
from shipmyapp.checks import check
from shipmyapp.cli import make_config
from shipmyapp.files import upload_list
from shipmyapp.icon import make_icon

ship.pause = 0


class FakeGitHub:
    def __init__(self, conclusion="success", log=""):
        self.conclusion, self.log = conclusion, log
        self.files, self.tags, self.calls, self.runs = {}, set(), [], []
        self.repo = False

    def call(self, method, path, data=None, missing=False, raw=False):
        self.calls.append((method, path))
        end = path.split("/repos/me/demo")[-1].split("?")[0]
        if path == "/user/repos":
            self.repo = True
            return {}
        if end == "" and method == "GET":
            return {"default_branch": "main"} if self.repo else None
        if end.startswith("/git/ref/heads"):
            return {"object": {"sha": "old"}}
        if end.startswith("/git/ref/tags"):
            return {"ok": 1} if end.rsplit("/", 1)[-1] in self.tags else None
        if end.startswith("/git/commits/"):
            return {"tree": {"sha": "tree"}}
        if end.startswith("/git/trees/"):
            return {"tree": [{"path": p, "sha": ship.blob_id(d)} for p, d in self.files.items()]}
        if end == "/git/blobs":
            data = base64.b64decode(data["content"])
            self.last = data
            return {"sha": ship.blob_id(data)}
        if end == "/git/trees":
            self.pending = [t["path"] for t in data["tree"]]
            return {"sha": "new-tree"}
        if end == "/git/commits":
            return {"sha": f"commit{len(self.calls)}"}
        if end == "/git/refs":
            tag = data["ref"].rsplit("/", 1)[-1]
            self.tags.add(tag)
            self.runs.append(self.run(tag))
            return {}
        if end.endswith("/dispatches"):
            self.runs.append(self.run("main"))
            return {}
        if end == "/actions/runs":
            return {"workflow_runs": self.runs[-1:]}
        if end.endswith("/jobs"):
            return {"jobs": [{"id": 5, "conclusion": "failure"}]}
        if end.endswith("/logs"):
            return self.log
        if end.startswith("/releases/tags/"):
            tag = end.rsplit("/", 1)[-1]
            asset = {"name": "demo-setup.exe", "browser_download_url": "https://x/demo-setup.exe",
                     "digest": "sha256:ab12", "download_count": 3}
            return {"id": 9, "html_url": f"https://github.com/me/demo/releases/tag/{tag}", "assets": [asset]}
        return {}

    def run(self, ref):
        return {"id": len(self.runs) + 1, "head_branch": ref, "status": "completed",
                "conclusion": self.conclusion, "html_url": "https://github.com/me/demo/actions/runs/1"}


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve() / "demo"
        self.folder.mkdir()
        self.write("main.py", "import tkinter\nimport requests\nprint('hi')\n")
        self.said = []

    def write(self, name, text):
        (self.folder / name).parent.mkdir(parents=True, exist_ok=True)
        (self.folder / name).write_text(text, encoding="utf-8")

    def config(self, **changes):
        config = make_config(self.folder, "me/demo")
        config.update(changes)
        settings.save(self.folder, config)
        return config


class ProjectTest(Base):
    def test_guess(self):
        config = self.config()
        self.assertEqual(config["script"], "main.py")
        self.assertTrue(config["window"])
        self.assertEqual(config["packages"], ["requests"])

    def test_bump(self):
        self.assertEqual(settings.bump("1.2.3", "patch"), "1.2.4")
        self.assertEqual(settings.bump("1.2.3", "minor"), "1.3.0")
        self.assertEqual(settings.bump("1.2.3", "major"), "2.0.0")

    def test_private_files_stay(self):
        self.write(".env", "TOKEN=1")
        self.write(".env.example", "TOKEN=")
        self.write("notes.log", "x")
        self.write(".gitignore", "*.log\n")
        keep, _ = upload_list(self.folder)
        self.assertEqual(keep, [".env.example", ".gitignore", "main.py"])

    def test_token_in_code_stops_it(self):
        self.write("main.py", "key = 'ghp_" + "a" * 36 + "'\n")
        bad, _ = check(self.folder, self.config())
        self.assertIn("main.py seems to have a github token in it", bad)

    def test_setup_script(self):
        text = recipe.setup_script(self.config(right_click="Open with Demo", file_type=".demo",
                                               start_with_windows=True))
        for part in ("Open with Demo", "Software\\Classes\\.demo", "CurrentVersion\\Run", "demo-setup"):
            self.assertIn(part, text)

    def test_icon_keeps_yours(self):
        config = self.config()
        self.assertEqual(make_icon(self.folder, config), "icon.ico")
        before = (self.folder / "icon.ico").read_bytes()
        make_icon(self.folder, dict(config, name="something else"))
        self.assertEqual((self.folder / "icon.ico").read_bytes(), before)


class ShipTest(Base):
    def test_ship(self):
        self.config()
        gh = FakeGitHub()
        link = ship.ship(self.folder, gh, "first one", say=self.said.append)
        self.assertEqual(link, "https://github.com/me/demo/releases/tag/v1.0.0")
        self.assertIn("v1.0.0", gh.tags)
        self.assertIn(".github/workflows/shipmyapp.yml", gh.pending)
        self.assertIn(("PATCH", "/repos/me/demo/releases/9"), gh.calls)
        self.assertTrue((self.folder / "docs" / "qr.png").exists())
        self.assertIn("AB12", (self.folder / "winget" / "me.demo.installer.yaml").read_text())

    def test_taken_version_moves_up(self):
        self.config()
        gh = FakeGitHub()
        gh.tags.add("v1.0.0")
        ship.ship(self.folder, gh, say=self.said.append)
        self.assertIn("v1.0.1", gh.tags)
        self.assertEqual(settings.load(self.folder)["version"], "1.0.1")

    def test_repo_comes_from_login(self):
        self.config(repo="")
        gh = FakeGitHub()
        real = gh.call
        gh.call = lambda method, path, *a, **k: {"login": "me"} if path == "/user" else real(method, path, *a, **k)
        ship.ship(self.folder, gh, say=self.said.append)
        self.assertEqual(settings.load(self.folder)["repo"], "me/demo")

    def test_practice_publishes_nothing(self):
        self.config()
        gh = FakeGitHub()
        ship.ship(self.folder, gh, practice=True, say=self.said.append)
        self.assertEqual(gh.tags, set())

    def test_red_build_gets_fixed(self):
        self.config()
        gh = FakeGitHub("failure", "ModuleNotFoundError: No module named 'PIL'")
        with self.assertRaises(ship.ShipError) as caught:
            ship.ship(self.folder, gh, say=self.said.append)
        self.assertIn("couldn't find 'PIL'", str(caught.exception))
        self.assertIn("pillow", settings.load(self.folder)["packages"])

    def test_problems_stop_before_upload(self):
        self.config(script="missing.py")
        gh = FakeGitHub()
        with self.assertRaises(ship.ShipError):
            ship.ship(self.folder, gh, say=self.said.append)
        self.assertEqual([c for c in gh.calls if c[0] != "GET"], [])

    def test_unship_and_counts(self):
        gh = FakeGitHub()
        extras.unship(gh, "me/demo", "v1.0.0")
        self.assertIn(("DELETE", "/repos/me/demo/releases/9"), gh.calls)


class AppTest(unittest.TestCase):
    def test_versions(self):
        self.assertGreater(inside.numbers("v1.10.0"), inside.numbers("1.9.3"))

    def test_only_one(self):
        self.assertTrue(inside.only_one("shipmyapp-test"))
        self.assertFalse(inside.only_one("shipmyapp-test"))

    def test_doctor_unknown(self):
        self.assertIn("boom error", doctor.explain("ok\nboom error\n", {}))


if __name__ == "__main__":
    unittest.main()
