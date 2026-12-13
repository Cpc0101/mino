"""Manage one W3C session, optionally owning its local Appium server."""

from contextlib import ExitStack, contextmanager
from http.client import HTTPException
import ipaddress
import json
import os
import re
import socket
import subprocess
import tempfile
import time
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

from .cache import DeadlineExceeded, stop_group

_NODE_PREFIX_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_MAC_RE = re.compile(r"^(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}$")


def normalize_device_sn(device_sn):
    """Strip a Fabric '<node_id>:' prefix while preserving raw UDIDs and host:port ADB serials."""
    if not device_sn:
        return None
    value = str(device_sn).strip()
    if not value:
        return None
    if ":" not in value or value.startswith("[") or _MAC_RE.fullmatch(value):
        return value
    try:
        ipaddress.ip_address(value)
        return value
    except ValueError:
        pass
    prefix, rest = value.split(":", 1)
    if not prefix or not rest:
        return value
    if rest.isdigit() and 1 <= int(rest) <= 65535:
        return value
    try:
        ipaddress.ip_address(prefix)
        return value
    except ValueError:
        pass
    if _NODE_PREFIX_RE.fullmatch(prefix):
        return rest
    return value


def mobile_device_env(platform, device_sn):
    """Build normalized device environment variables for Playwright/Appium child processes."""
    udid = normalize_device_sn(device_sn)
    if not udid:
        return {}
    env = {
        "DEVICE_SN": udid,
        "MINO_DEVICE_SN": udid,
    }
    if platform == "ios":
        env["APPIUM_UDID"] = udid
        env["IOS_UDID"] = udid
        env["SIMULATOR_UDID"] = udid
    elif platform == "android":
        env["APPIUM_UDID"] = udid
        env["ANDROID_SERIAL"] = udid
    return env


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
        except (OSError, HTTPException, ValueError, KeyError):
            pass
        time.sleep(0.1)
    raise RuntimeError("Appium was not ready after 30 seconds")


@contextmanager
def appium_session(platform, device_sn, bundle_id, control):
    ios = platform == "ios"
    udid = normalize_device_sn(device_sn)
    caps = {"platformName": "iOS" if ios else "Android",
            "appium:automationName": "XCUITest" if ios else "UiAutomator2"}
    if udid:
        caps["appium:udid"] = udid
    if bundle_id:
        caps["appium:bundleId" if ios else "appium:appPackage"] = bundle_id
    base = os.getenv("APPIUM_URL", "").rstrip("/")
    port = urlsplit(base).port if base else free_port()
    wda_port = free_port()
    while wda_port == port:
        control.remaining()
        wda_port = free_port()
    with ExitStack() as resources:
        if ios:
            caps["appium:wdaLocalPort"] = wda_port
            caps["appium:derivedDataPath"] = resources.enter_context(
                tempfile.TemporaryDirectory(prefix="mino-derived-"))
        else:
            caps["appium:systemPort"] = wda_port
        if not base:
            base = f"http://127.0.0.1:{port}"
            stderr = resources.enter_context(tempfile.TemporaryFile())
            proc = subprocess.Popen(["appium", "--port", str(port)], start_new_session=True,
                                    stdout=subprocess.DEVNULL, stderr=stderr)
            resources.callback(stop_group, proc)
            try:
                wait_ready(base, proc, control)
            except (RuntimeError, DeadlineExceeded) as exc:
                size = stderr.seek(0, os.SEEK_END)
                stderr.seek(max(0, size - 500))
                tail = stderr.read(500).decode(errors="replace").strip()
                raise RuntimeError(f"{exc}: {tail}" if tail else str(exc)) from exc
        value = request("POST", base + "/session", min(90, control.remaining()),
                        {"capabilities": {"alwaysMatch": caps}})
        sid = value.get("sessionId")
        if not isinstance(sid, str) or not sid:
            raise RuntimeError("Appium returned no sessionId")
        session = base + "/session/" + quote(sid, safe="")
        try:
            control.remaining()
            extra = {"APPIUM_SESSION_URL": session, **mobile_device_env(platform, udid)}
            if bundle_id:
                extra["APP_BUNDLE_ID"] = bundle_id
            yield extra
        finally:
            try:
                request("DELETE", session, 5)
            except (OSError, HTTPException, ValueError):
                pass
