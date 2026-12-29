"""MiniAiLive Palm SDK — ctypes bindings to the palm engine in lib/cpu/.

Windows loads palmid.dll; Linux loads libpalmid.so. Used by app.py (Flask).
The engine does decode + detect + crop + match internally; this is a thin wrapper.
"""

from __future__ import annotations

import base64
import ctypes
import os
import sys
from ctypes import c_char_p, c_int, c_uint, c_float, POINTER, byref, create_string_buffer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LIB = ROOT / "lib" / "cpu"
PACK = str(LIB / "models.palmpack")

os.chdir(ROOT)

if os.name == "nt":
    LIBRARY = LIB / "palmid.dll"
    os.environ["PATH"] = str(LIB) + os.pathsep + os.environ.get("PATH", "")
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(str(LIB))
else:
    LIBRARY = LIB / "libpalmid.so"
    # the dynamic linker reads LD_LIBRARY_PATH at start, so restart once with lib/cpu on it
    _old = os.environ.get("LD_LIBRARY_PATH", "")
    if os.environ.get("PALMID_LIBPATH_READY") != "1" and str(LIB) not in _old.split(":"):
        os.environ["LD_LIBRARY_PATH"] = str(LIB) + ((":" + _old) if _old else "")
        os.environ["PALMID_LIBPATH_READY"] = "1"
        os.execv(sys.executable, [sys.executable, *sys.argv])

if not LIBRARY.is_file():
    raise FileNotFoundError(f"missing {LIBRARY} — put the palm engine into lib/cpu/")

_lib = ctypes.WinDLL(str(LIBRARY)) if os.name == "nt" else ctypes.cdll.LoadLibrary(str(LIBRARY))

_lib.px_fingerprint.restype = c_int;        _lib.px_fingerprint.argtypes = [c_char_p, c_int]
_lib.px_start.restype = c_int;              _lib.px_start.argtypes = [c_char_p, c_char_p, c_int]
_lib.px_info.restype = c_int;               _lib.px_info.argtypes = [POINTER(c_int), POINTER(c_uint), POINTER(c_int)]
_lib.px_enroll_image.restype = c_int;       _lib.px_enroll_image.argtypes = [c_char_p, c_int, c_char_p, c_char_p, c_int, POINTER(c_float)]
_lib.px_match_image.restype = c_int;        _lib.px_match_image.argtypes = [c_char_p, c_int, c_char_p, c_int, c_int, POINTER(c_float), POINTER(c_float)]
_lib.px_version.restype = c_char_p;         _lib.px_version.argtypes = []


def version() -> str:
    return _lib.px_version().decode("ascii", "replace")


def get_machine_code() -> str:
    """MiniAI machine code (MAIMC.…). Send it to MiniAiLive for a license key."""
    buf = create_string_buffer(512)
    n = _lib.px_fingerprint(buf, 512)
    return buf.value.decode("ascii", "replace") if n > 0 else ""


def activate(license_or_path: str) -> int:
    """Activate with a MAI1.… key, or a path to license.txt. 0 = OK (engine ready)."""
    lic = license_or_path or ""
    try:
        p = Path(license_or_path)
        if len(license_or_path) < 400 and p.is_file():
            lic = p.read_text(encoding="utf-8", errors="replace").strip()
    except Exception:
        pass
    # keep only the first non-comment line
    for line in lic.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            lic = line
            break
    return int(_lib.px_start(lic.encode("utf-8"), PACK.encode("utf-8"), 0))


def init_sdk() -> int:
    """Engine init happens inside activate() for palm; 0 if licensed, else -1."""
    return 0 if get_license_status()["licensed"] else -1


def get_license_status() -> dict:
    ds, fe, lv = c_int(0), c_uint(0), c_int(0)
    rc = _lib.px_info(byref(ds), byref(fe), byref(lv))
    licensed = (rc == 0)
    return {
        "licensed": licensed,
        "features": fe.value if licensed else 0,
        "detectorSide": ds.value if licensed else 0,
        "liveness": bool(lv.value) if licensed else False,
        "label": "Licensed" if licensed else "Not licensed",
    }


def _img_bytes(image) -> bytes:
    if isinstance(image, (bytes, bytearray)):
        return bytes(image)
    s = str(image).strip()
    if s.startswith("data:"):
        s = s.split(",", 1)[-1]
    return base64.b64decode(s)


def enroll_image(image, hand: str = "") -> dict:
    img = _img_bytes(image)
    conf = c_float(0)
    out = create_string_buffer(8192)
    n = _lib.px_enroll_image(img, len(img), (hand or "").encode(), out, 8192, byref(conf))
    if n == -2:
        return {"ok": False, "error": "no palm detected", "conf": conf.value}
    if n < 0:
        out = create_string_buffer(-n)
        n = _lib.px_enroll_image(img, len(img), (hand or "").encode(), out, -n, byref(conf))
    if n <= 0:
        return {"ok": False, "error": "enroll failed"}
    return {"ok": True, "template": base64.b64encode(out.raw[:n]).decode(), "hand": hand, "conf": conf.value}


def match_image(image, template_b64: str, high_sec: int = 0) -> dict:
    img = _img_bytes(image)
    t = base64.b64decode(template_b64)
    arr = (c_float * 5)()
    conf = c_float(0)
    rc = _lib.px_match_image(img, len(img), t, len(t), int(high_sec), arr, byref(conf))
    if rc == -2:
        return {"ok": False, "error": "no palm detected", "conf": conf.value}
    if rc != 0:
        return {"ok": False, "error": "match failed"}
    return {"ok": True, "fused": arr[0], "deep": arr[1], "code": arr[2],
            "threshold": arr[3], "match": arr[4] >= 0.5, "conf": conf.value}
