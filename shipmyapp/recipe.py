import tomllib
from pathlib import Path

from .config import imports, slug

workflow_name = "shipmyapp.yml"
helper = "git+https://github.com/HanaHamamato/shipmyapp"


def python_steps():
    return ["      - uses: actions/checkout@v7",
            "      - uses: actions/setup-python@v7",
            "        with:",
            '          python-version: "3.12"']


def run_step(name, lines, shell=None, condition=None):
    out = [f"      - name: {name}"]
    if condition:
        out.append(f"        if: {condition}")
    if shell:
        out.append(f"        shell: {shell}")
    out.append("        run: |")
    return out + [f"          {line}" for line in lines]


def install_lines(folder, config):
    lines = ["python -m pip install pyinstaller"]
    if (folder / "requirements.txt").exists():
        lines.append("python -m pip install -r requirements.txt")
    elif (folder / "pyproject.toml").exists():
        info = tomllib.loads((folder / "pyproject.toml").read_text(encoding="utf-8")).get("project", {})
        if info.get("dependencies"):
            lines.append("python -m pip install " + " ".join("'" + d.replace("'", '"') + "'" for d in info["dependencies"]))
    if config["packages"]:
        lines.append("python -m pip install " + " ".join(f'"{p}"' for p in config["packages"]))
    if "shipmyapp" in imports(folder):
        lines.append(f'python -m pip install "{helper}"')
    return lines


def build_command(config, windows):
    parts = ["pyinstaller --onefile --noconfirm", f'--name "{slug(config["name"])}"']
    if windows and config["window"]:
        parts.append("--noconsole")
    if windows and config["icon"]:
        parts.append(f'--icon "{config["icon"]}"')
    parts += [f'--add-data "{d}:{d}"' for d in config["data"]]
    parts += [f'--hidden-import "{h}"' for h in config["hidden"]]
    parts.append(f'"{config["script"]}"')
    return " ".join(parts)


def sign_step(name, target):
    lines = ['[IO.File]::WriteAllBytes("cert.pfx", [Convert]::FromBase64String($env:CERT))',
             '$tool = (Get-ChildItem "C:\\Program Files (x86)\\Windows Kits\\10\\bin\\*\\x64\\signtool.exe" | Select-Object -Last 1).FullName',
             f'& $tool sign /f cert.pfx /p $env:CERT_PASSWORD /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 "{target}"',
             'if ($LASTEXITCODE) { throw "signing failed" }']
    return run_step(name, lines, "pwsh", "env.CERT != ''")


def has_tests(folder):
    return any("unittest" in file.read_text(encoding="utf-8", errors="ignore") and "def test" in file.read_text(encoding="utf-8", errors="ignore")
               for file in (folder / "tests").glob("test*.py"))


def windows_job(folder, config):
    app = slug(config["name"])
    out = ["  windows:", "    runs-on: windows-latest", "    env:",
           "      CERT: ${{ secrets.CERT_BASE64 }}",
           "      CERT_PASSWORD: ${{ secrets.CERT_PASSWORD }}",
           "    steps:"] + python_steps()
    out += run_step("install", install_lines(folder, config))
    if has_tests(folder):
        out += run_step("tests", ["python -m unittest discover tests"])
    out += run_step("build the app", [build_command(config, True)])
    out += sign_step("sign the app", f"dist\\{app}.exe")
    out += run_step("portable zip", [f'Compress-Archive -Path "dist\\{app}.exe" -DestinationPath "dist\\{app}-portable.zip"'], "pwsh")
    out += run_step("make the setup", ['& "C:\\Program Files (x86)\\Inno Setup 6\\ISCC.exe" shipmyapp.iss'], "pwsh")
    out += sign_step("sign the setup", f"dist\\{app}-setup.exe")
    test = [f'$setup = Start-Process "dist\\{app}-setup.exe" -ArgumentList "/VERYSILENT","/SUPPRESSMSGBOXES","/DIR=C:\\app-test" -Wait -PassThru',
            'if ($setup.ExitCode -ne 0) { throw "setup failed" }',
            f'if (-not (Test-Path "C:\\app-test\\{app}.exe")) {{ throw "setup did not copy the app" }}']
    if config["start_test"]:
        test += [f'$app = Start-Process "C:\\app-test\\{app}.exe" -PassThru',
                 "Start-Sleep 10",
                 'if ($app.HasExited -and $app.ExitCode -ne 0) { throw "the app crashed right after starting" }',
                 f'taskkill /T /F /IM "{app}.exe" 2>$null']
    out += run_step("test the setup", test + ["exit 0"], "pwsh")
    out += ["      - uses: actions/upload-artifact@v7", "        with:", "          name: windows", "          path: |",
            f"            dist/{app}.exe", f"            dist/{app}-setup.exe", f"            dist/{app}-portable.zip"]
    return out


def other_job(folder, config, job, runner):
    app = slug(config["name"])
    out = [f"  {job}:", f"    runs-on: {runner}", "    steps:"] + python_steps()
    out += run_step("install", install_lines(folder, config))
    out += run_step("build the app", [build_command(config, False), f'mv "dist/{app}" "dist/{app}-{job}"'])
    out += ["      - uses: actions/upload-artifact@v7", "        with:", f"          name: {job}",
            f"          path: dist/{app}-{job}"]
    return out


def release_job(needs):
    return ["  release:", f"    needs: [{', '.join(needs)}]", "    if: startsWith(github.ref, 'refs/tags/')",
            "    runs-on: ubuntu-latest", "    permissions:", "      contents: write", "    steps:",
            "      - uses: actions/download-artifact@v8", "        with:", "          path: out",
            "          merge-multiple: true",
            "      - name: release",
            "        env:", "          GH_TOKEN: ${{ github.token }}", "          TAG: ${{ github.ref_name }}",
            "          REPO: ${{ github.repository }}",
            "        run: |",
            "          (cd out && sha256sum * > SHA256SUMS.txt)",
            '          gh release view "$TAG" --repo "$REPO" || gh release create "$TAG" --repo "$REPO" --title "$TAG" --generate-notes',
            '          gh release upload "$TAG" out/* --repo "$REPO" --clobber']


def pypi_job():
    return ["  pypi:", "    needs: [windows]", "    if: startsWith(github.ref, 'refs/tags/')",
            "    runs-on: ubuntu-latest", "    environment: pypi", "    permissions:", "      id-token: write",
            "      contents: read", "    steps:"] + python_steps() + run_step(
                "build the package", ["python -m pip install build", "python -m build"]) + [
                    "      - uses: pypa/gh-action-pypi-publish@release/v1"]


def workflow(folder, config):
    folder = Path(folder)
    out = ["name: shipmyapp", "", "on:", "  push:", '    tags: ["v*"]', "  workflow_dispatch:", "",
           "permissions:", "  contents: read", "", "jobs:"] + windows_job(folder, config)
    needs = ["windows"]
    for job, runner in (("mac", "macos-latest"), ("linux", "ubuntu-latest")):
        if config[job]:
            out += other_job(folder, config, job, runner)
            needs.append(job)
    if config["pypi"]:
        out += pypi_job()
    return "\n".join(out + release_job(needs)) + "\n"


def inno(text):
    return str(text).replace("{", "{{")


def setup_script(config):
    app = slug(config["name"])
    name = inno(config["name"])
    exe = f"{{app}}\\{app}.exe"
    opened = f'"""{exe}"" ""%1"""'
    owner = config["publisher"] or config["repo"].split("/")[0]
    out = ["[Setup]", f"AppId={app}", f"AppName={name}", f"AppVersion={config['version']}",
           f"AppPublisher={inno(owner)}", f"DefaultDirName={{autopf}}\\{app}", "PrivilegesRequired=lowest",
           "DisableProgramGroupPage=yes", "OutputDir=dist", f"OutputBaseFilename={app}-setup",
           f"UninstallDisplayIcon={exe}", "ArchitecturesInstallIn64BitMode=x64compatible",
           "SolidCompression=yes", "WizardStyle=modern"]
    if config["icon"]:
        out.append(f"SetupIconFile={config['icon']}")
    if config["file_type"]:
        out.append("ChangesAssociations=yes")
    if config["desktop_shortcut"]:
        out += ["", "[Tasks]", 'Name: "desktopicon"; Description: "Make a desktop shortcut"']
    out += ["", "[Files]", f'Source: "dist\\{app}.exe"; DestDir: "{{app}}"; Flags: ignoreversion', "",
            "[Icons]", f'Name: "{{autoprograms}}\\{app}"; Filename: "{exe}"']
    if config["desktop_shortcut"]:
        out.append(f'Name: "{{autodesktop}}\\{app}"; Filename: "{exe}"; Tasks: desktopicon')

    registry = []

    def key(sub, value, value_name="", flags="uninsdeletekey"):
        extra = f' ValueName: "{value_name}";' if value_name else ""
        registry.append(f'Root: HKA; Subkey: "{sub}"; ValueType: string;{extra} ValueData: {value}; Flags: {flags}')

    if config["right_click"]:
        label = config["right_click"].replace('"', '""')
        key(f"Software\\Classes\\*\\shell\\{app}", f'"{inno(label)}"')
        key(f"Software\\Classes\\*\\shell\\{app}\\command", opened)
    if config["file_type"]:
        kind = f"{app}.file"
        key(f"Software\\Classes\\{config['file_type']}", f'"{kind}"')
        key(f"Software\\Classes\\{kind}", f'"{name} file"')
        key(f"Software\\Classes\\{kind}\\shell\\open\\command", opened)
    if config["start_with_windows"]:
        key("Software\\Microsoft\\Windows\\CurrentVersion\\Run", f'"""{exe}"""', app, "uninsdeletevalue")
    if registry:
        out += ["", "[Registry]"] + registry
    out += ["", "[Run]", f'Filename: "{exe}"; Description: "Open it now"; Flags: nowait postinstall skipifsilent']
    return "\n".join(out) + "\n"


def write_recipe(folder, config):
    folder = Path(folder)
    target = folder / ".github" / "workflows" / workflow_name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(workflow(folder, config), encoding="utf-8")
    (folder / "shipmyapp.iss").write_text(setup_script(config), encoding="utf-8-sig")
