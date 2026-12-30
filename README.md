# shipmyapp

you made a python app. this turns it into something other people can actually install.

press one button and you get an `.exe`, a real `setup.exe`, a portable zip, a github release, a download page and more.

## install

```
pip install git+https://github.com/HanaHamamato/shipmyapp
```
Or:
```
pip install shipmyapp
```

needs python 3.11 or newer.

## the easy way

on windows, download this repo and double click `open.bat`. or run:

```
shipmyapp window
```

pick your project folder, check the boxes you want and press **ship it**. the first time it asks for a github token and opens the page where you make one. keep `repo` and `workflow` ticked.

## with commands

run these inside your project folder:

```
shipmyapp login
shipmyapp init
shipmyapp check
shipmyapp files
shipmyapp practice
shipmyapp ship --bump patch --notes "fixed stuff"
shipmyapp downloads
shipmyapp unship v1.0.1
```

`practice` builds on github without releasing anything. `files` shows exactly what gets uploaded.

## what you get

- finds your main file, packages and if it needs a console
- `setup.exe` with shortcuts, uninstaller, and if you want right click, your own file type and start with windows
- a letter icon if you don't have one, or your picture turned into an icon
- installs your setup on a real windows machine before releasing it
- tells you why a build went red, and fixes a missing package by itself
- mac and linux builds, pypi, a download page with a qr code, winget files, discord message
- signs your app if you add `CERT_BASE64` and `CERT_PASSWORD` as repo secrets

## inside your app

```python
import shipmyapp

shipmyapp.crash_popup("MyApp")
if not shipmyapp.only_one("MyApp"):
    raise SystemExit

icon = shipmyapp.path("icon.ico")
shipmyapp.autostart("MyApp", True)
shipmyapp.update("1.0.0", "you/myapp")
```

`update` asks the user before getting a new version. it only works if your repo is public.

## good to know

- your code goes to a public repo, even with `practice`
- files that look private like `.env` are never uploaded, and it stops if it finds a token in your code
- windows may warn people about unsigned apps. they click more info, then run anyway
- for pypi add a pending publisher first, with workflow `shipmyapp.yml` and environment `pypi`
- for winget you still send the files in the `winget` folder to microsoft yourself
- mac and linux builds are plain files and don't get tested

## tests

```
python -m unittest discover tests
```

## license

MIT
