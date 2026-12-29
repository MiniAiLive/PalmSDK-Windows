#!/usr/bin/env python3
"""MiniAiLive Palm — Flask HTTP API over sdk.py.

Routes (default port: Linux 9731 / Windows 9732):
  GET  /api/health
  GET  /api/machine_code
  GET  /api/license_status
  POST /api/activate
  POST /api/enroll            (multipart image[, hand]  -> template)
  POST /api/match             (multipart image, template[, high_sec])
  GET  /                      demo web UI

Every /api route answers {"status", "code", "message", "data"}.
"""

from __future__ import annotations

import os
from pathlib import Path

from flask import Flask, Response, send_from_directory
import json

import http_body
import license_ux
import sdk

ROOT = Path(__file__).resolve().parent
PORT = int(os.environ.get("PORT", "9732" if os.name == "nt" else "9731"))
HOST = os.environ.get("HOST", "0.0.0.0")

app = Flask(__name__)


def reply(ok: bool, code: int, message: str, data=None, status: int = 200) -> Response:
    body = {"status": "ok" if ok else "error", "code": code, "message": message, "data": data or {}}
    return Response(json.dumps(body), status=status, mimetype="application/json")


@app.after_request
def cors(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return resp


@app.route("/api/<path:_unused>", methods=["OPTIONS"])
def options(_unused):
    return reply(True, 0, "OK")


@app.get("/")
def home():
    return send_from_directory(str(ROOT / "web"), "index.html")


@app.get("/api/health")
def health():
    return reply(True, 0, "OK", {"ok": True, "version": sdk.version()})


@app.get("/api/machine_code")
def machine_code():
    return reply(True, 0, "OK", {"machine_code": sdk.get_machine_code()})


@app.get("/api/license_status")
def license_status():
    license_ux.reload_if_changed(ROOT, sdk.activate)
    st = sdk.get_license_status()
    st["version"] = sdk.version()
    return reply(True, 0, "OK", st)


@app.post("/api/activate")
def activate():
    raw = http_body.activate_license_bytes()
    if not raw:
        return reply(False, -1, "No license provided", {"activated": False}, status=400)
    path = license_ux.save_license(ROOT, raw)
    res = sdk.activate(str(path))
    mc = sdk.get_machine_code()
    if res != 0:
        return reply(False, res, "Activation failed (code %d)" % res,
                     {"activated": False, "machine_code": mc}, status=200)
    license_ux.remember_loaded(ROOT)
    return reply(True, 0, "Activated",
                 {"activated": True, "machine_code": mc, "license": sdk.get_license_status()})


def _require_license():
    license_ux.reload_if_changed(ROOT, sdk.activate)
    return sdk.get_license_status()["licensed"]


@app.post("/api/enroll")
def enroll():
    if not _require_license():
        return reply(False, -1, "License not active", {"license": False}, status=503)
    data = http_body.parse_body()
    image = data.get("image")
    if not image:
        return reply(False, -1, "Missing image", status=400)
    r = sdk.enroll_image(image, str(data.get("hand", "")))
    if not r.get("ok"):
        return reply(False, -1, r.get("error", "enroll failed"), r, status=422)
    return reply(True, 0, "OK", r)


@app.post("/api/match")
def match():
    if not _require_license():
        return reply(False, -1, "License not active", {"license": False}, status=503)
    data = http_body.parse_body()
    image = data.get("image")
    template = data.get("template")
    if not image or not template:
        return reply(False, -1, "Missing image or template", status=400)
    r = sdk.match_image(image, template, int(data.get("high_sec", 0) or 0))
    if not r.get("ok"):
        return reply(False, -1, r.get("error", "match failed"), r, status=422)
    return reply(True, 0, "OK", r)


def main():
    print("MiniAiLive Palm server %s" % sdk.version(), flush=True)
    license_ux.bootstrap(
        ROOT,
        get_machine_code=sdk.get_machine_code,
        activate=sdk.activate,
        init_sdk=sdk.init_sdk,
    )
    print("listening on http://%s:%d/  (open the UI in a browser)" % (HOST, PORT), flush=True)
    app.run(host=HOST, port=PORT, threaded=True)


if __name__ == "__main__":
    main()
