"""Manage one W3C session, optionally owning its local Appium server."""

from contextlib import contextmanager
from http.client import HTTPException
import json
import os
import socket
import subprocess
import time
from urllib.parse import quote
from urllib.request import Request, urlopen

from .cache import stop_group


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def request(method, url, timeout, data=None):
    body = json.dumps(data).encode() if data is not None else None
    req = Request(url, body, {"Content-Type": "application/json"}, method=method)
    with urlopen(req, timeout=timeout) as response:
        if method != "DELETE":
            return json.load(response)["value"]


def wait_ready(base, proc, control):
    until = time.monotonic() + 30
    while time.monotonic() < until:
        if proc.poll() is not None:
            raise RuntimeError(f"Appium exited during startup ({proc.returncode})")
        try:
            if request("GET", base + "/status", min(1, control.remaining())).get("ready"):
                return
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(0.1)
    raise RuntimeError("Appium was not ready after 30 seconds")


@contextmanager
def appium_session(platform, device_sn, bundle_id, control):
    ios = platform == "ios"
    caps = {"platformName": "iOS" if ios else "Android",
            "appium:automationName": "XCUITest" if ios else "UiAutomator2"}
    if device_sn:
        caps["appium:udid"] = device_sn
    if bundle_id:
        caps["appium:bundleId" if ios else "appium:appPackage"] = bundle_id
    base = os.getenv("APPIUM_URL", "").rstrip("/")
    proc = session = None
    try:
        if not base:
            port = free_port()
            base = f"http://127.0.0.1:{port}"
            proc = subprocess.Popen(["appium", "--port", str(port)], start_new_session=True,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            wait_ready(base, proc, control)
        value = request("POST", base + "/session", min(90, control.remaining()),
                        {"capabilities": {"alwaysMatch": caps}})
        sid = value.get("sessionId")
        if not isinstance(sid, str) or not sid:
            raise RuntimeError("Appium returned no sessionId")
        session = base + "/session/" + quote(sid, safe="")
        control.remaining()
        yield {"APPIUM_SESSION_URL": session, **({"APP_BUNDLE_ID": bundle_id} if bundle_id else {})}
    finally:
        try:
            if session:
                try:
                    request("DELETE", session, 5)
                except (OSError, HTTPException, ValueError):
                    pass
        finally:
            if proc:
                stop_group(proc)
