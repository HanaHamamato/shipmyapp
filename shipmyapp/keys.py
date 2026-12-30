import os
import sys
from pathlib import Path


def folder():
    base = os.environ.get("APPDATA") or Path.home() / ".config"
    target = Path(base) / "shipmyapp"
    target.mkdir(parents=True, exist_ok=True)
    return target


def windows_crypt(data, unlock=False):
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.c_void_p)]

    buffer = ctypes.create_string_buffer(data, len(data))
    source = Blob(len(data), ctypes.cast(buffer, ctypes.c_void_p))
    result = Blob()
    crypt = ctypes.windll.crypt32
    work = crypt.CryptUnprotectData if unlock else crypt.CryptProtectData
    if not work(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(result)):
        raise OSError("windows couldn't protect the token")
    output = ctypes.string_at(result.data, result.size)
    free = ctypes.windll.kernel32.LocalFree
    free.argtypes = [ctypes.c_void_p]
    free(result.data)
    return output


def store(name, value):
    data = value.strip().encode()
    if sys.platform == "win32":
        data = windows_crypt(data)
    target = folder() / name
    target.touch(mode=0o600)
    target.chmod(0o600)
    target.write_bytes(data)


def fetch(name):
    outside = os.environ.get(f"SHIPMYAPP_{name.upper()}")
    if outside:
        return outside
    target = folder() / name
    if not target.exists():
        return ""
    data = target.read_bytes()
    if sys.platform == "win32":
        data = windows_crypt(data, unlock=True)
    return data.decode()
