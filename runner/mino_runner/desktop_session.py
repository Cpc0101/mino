"""Desktop automation driver probing, session management, and screenshot capture."""

import asyncio
from contextlib import ExitStack, contextmanager
from dataclasses import asdict, is_dataclass
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib
import importlib.metadata
import importlib.util
import inspect
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import quote

from .appium_session import free_port, normalize_device_sn, request
from .cache import DeadlineExceeded, RunControl, stop_group

DESKTOP_DRIVERS = ("auto", "cua", "electron", "mac2", "windows", "none")

_BUNDLE_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9-]*(?:\.[A-Za-z0-9-]+){2,}$")
_NON_BUNDLE_EXTS = (".app", ".exe", ".msi", ".dmg", ".js", ".cjs", ".mjs", ".ts", ".json", ".asar", ".sh", ".py")


def detect_desktop_os(platform_name: str | None = None) -> str:
    """Map sys.platform to a normalized desktop OS identifier."""
    plat = sys.platform if platform_name is None else platform_name
    if plat == "darwin":
        return "macos"
    if plat == "win32":
        return "windows"
    return "linux"


def _appium_home() -> Path:
    return Path(os.getenv("APPIUM_HOME") or "~/.appium").expanduser()


def _has_appium_driver(packages: tuple[str, ...]) -> bool:
    home = _appium_home()
    node_modules = home / "node_modules"
    for pkg in packages:
        if (node_modules / pkg).is_dir():
            return True
    extensions_file = node_modules / ".cache" / "appium" / "extensions.yaml"
    if extensions_file.is_file():
        try:
            text = extensions_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return False
        return any(pkg in text for pkg in packages)
    return False


def _detect_screenshot_tool(host_os: str) -> str | None:
    if host_os == "macos":
        return "screencapture" if shutil.which("screencapture") else None
    if host_os == "windows":
        if shutil.which("powershell"):
            return "powershell"
        if shutil.which("pwsh"):
            return "pwsh"
        return None
    for tool in ("scrot", "import", "gnome-screenshot"):
        if shutil.which(tool):
            return tool
    return None


def _detect_cua_version() -> str | None:
    try:
        return importlib.metadata.version("cua-driver")
    except importlib.metadata.PackageNotFoundError:
        pass
    try:
        spec = importlib.util.find_spec("cua_driver")
    except (ImportError, ValueError):
        return None
    return "installed" if spec is not None else None


def probe_desktop() -> dict:
    """Inspect host OS, desktop drivers, screenshot tooling, and GUI availability."""
    host_os = detect_desktop_os()
    appium_available = bool(shutil.which("appium"))
    electron_available = bool(shutil.which("node") or shutil.which("playwright"))
    cua_version = _detect_cua_version() if host_os in ("macos", "windows") else None
    cua_available = bool(cua_version)
    mac2_available = host_os == "macos" and appium_available and _has_appium_driver(("appium-mac2-driver",))
    windows_available = host_os == "windows" and appium_available and _has_appium_driver(
        ("appium-windows-driver", "appium-novawindows-driver")
    )
    drivers = {
        "cua": cua_available,
        "electron": electron_available,
        "mac2": mac2_available,
        "windows": windows_available,
        "none": True,
    }
    gui_ready = host_os in ("macos", "windows") or bool(
        os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")
    )
    return {
        "os": host_os,
        "ready": gui_ready,
        "appium": appium_available,
        "cua_version": cua_version,
        "drivers": drivers,
        "available_drivers": [name for name, ok in drivers.items() if ok],
        "screenshot_tool": _detect_screenshot_tool(host_os),
    }


def is_macos_bundle_id(value: str | None) -> bool:
    """Return True if value looks like a macOS reverse-DNS bundle identifier."""
    if not value:
        return False
    text = value.strip()
    if not text or "/" in text or "\\" in text:
        return False
    lower = text.lower()
    if lower.endswith(_NON_BUNDLE_EXTS):
        return False
    return bool(_BUNDLE_ID_RE.fullmatch(text))


def _looks_like_macos_native_app(app_path: str | None) -> bool:
    if not app_path:
        return False
    stripped = app_path.strip().rstrip("/")
    if not stripped:
        return False
    if is_macos_bundle_id(stripped):
        return True
    if not stripped.lower().endswith(".app"):
        return False
    name_lower = Path(stripped).name.lower()
    if "electron" in name_lower or "/node_modules/" in stripped.lower():
        return False
    candidate = Path(stripped)
    if candidate.is_dir() and (candidate / "Contents" / "Frameworks" / "Electron Framework.framework").exists():
        return False
    return True


def resolve_desktop_driver(requested: str, app_path: str | None, probe: dict | None = None) -> str:
    """Resolve desktop driver from explicit selection or auto-detection."""
    choice = (requested or "auto").strip().lower()
    if choice not in DESKTOP_DRIVERS:
        raise ValueError(f"Unsupported desktop driver: {requested!r} (expected one of {', '.join(DESKTOP_DRIVERS)})")
    info = probe_desktop() if probe is None else probe
    host_os = info.get("os") or detect_desktop_os()
    drivers = info.get("drivers") or {}

    if choice in ("electron", "none"):
        return choice

    if choice == "cua":
        if host_os not in ("macos", "windows"):
            raise RuntimeError(f"Desktop driver 'cua' requires macOS or Windows (current OS: {host_os})")
        if not drivers.get("cua"):
            raise RuntimeError("Desktop driver 'cua' requires the optional 'cua-driver' package in the runner Python environment")
        return "cua"

    if choice == "mac2":
        if host_os != "macos":
            raise RuntimeError(f"Desktop driver 'mac2' requires macOS (current OS: {host_os})")
        has_appium = bool(os.getenv("APPIUM_URL")) or (
            bool(info["appium"]) if "appium" in info else bool(drivers.get("mac2"))
        )
        if not has_appium:
            raise RuntimeError("Desktop driver 'mac2' requires Appium (not found on PATH and APPIUM_URL is unset)")
        return "mac2"

    if choice == "windows":
        if host_os != "windows":
            raise RuntimeError(f"Desktop driver 'windows' requires Windows (current OS: {host_os})")
        has_appium = bool(os.getenv("APPIUM_URL")) or (
            bool(info["appium"]) if "appium" in info else bool(drivers.get("windows"))
        )
        if not has_appium:
            raise RuntimeError("Desktop driver 'windows' requires Appium (not found on PATH and APPIUM_URL is unset)")
        return "windows"

    # choice == "auto": prefer Cua on macOS/Windows when installed (unless explicitly targeting an Electron binary)
    looks_electron = bool(app_path) and (
        "electron" in Path(app_path.strip().rstrip("/")).name.lower()
        or "/node_modules/" in app_path.lower()
    )
    if host_os in ("macos", "windows") and drivers.get("cua") and not looks_electron:
        return "cua"
    if host_os == "macos" and drivers.get("mac2") and _looks_like_macos_native_app(app_path):
        return "mac2"
    if host_os == "windows" and drivers.get("windows") and app_path and app_path.strip():
        return "windows"
    return "electron"


def desktop_env(
    app_path: str | None,
    bundle_id: str | None,
    driver: str,
    device_sn: str | None = None,
) -> dict[str, str]:
    """Build normalized desktop environment variables for Playwright/Appium child processes."""
    env = {
        "MINO_PLATFORM": "desktop",
        "MINO_DESKTOP_OS": detect_desktop_os(),
        "MINO_DESKTOP_DRIVER": driver,
    }
    target_app = app_path or bundle_id
    if target_app:
        env["MINO_DESKTOP_APP"] = target_app
    if app_path:
        env["MINO_APP_PATH"] = app_path
    if bundle_id:
        env["MINO_BUNDLE_ID"] = bundle_id
    normalized_sn = normalize_device_sn(device_sn)
    if normalized_sn:
        env["MINO_DEVICE_SN"] = normalized_sn
    return env


def _wait_ready(base: str, proc, control: RunControl) -> None:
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


def _stop_process(proc) -> None:
    if os.name == "nt":
        try:
            proc.terminate()
            proc.wait(timeout=2)
        except Exception:
            try:
                proc.kill()
                proc.wait(timeout=2)
            except Exception:
                pass
    else:
        stop_group(proc)


def _json_safe(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if is_dataclass(value):
        return _json_safe(asdict(value))
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if hasattr(value, "model_dump"):
        return _json_safe(value.model_dump())
    if hasattr(value, "__dict__"):
        return _json_safe(vars(value))
    return str(value)


def _serialize_tool_result(result) -> dict:
    if isinstance(result, dict):
        return _json_safe(result)
    if hasattr(result, "raw_json") or hasattr(result, "structured_json"):
        structured = None
        raw_struct = getattr(result, "structured_json", None)
        if isinstance(raw_struct, str) and raw_struct.strip():
            try:
                structured = json.loads(raw_struct)
            except ValueError:
                structured = raw_struct
        return _json_safe({
            "is_error": bool(getattr(result, "is_error", False)),
            "error_code": getattr(result, "error_code", None),
            "degraded": bool(getattr(result, "degraded", False)),
            "text": getattr(result, "text", None),
            "structured": structured,
            "images": getattr(result, "images", None),
        })
    return {"result": _json_safe(result)}


@contextmanager
def _cua_bridge_session(base_env: dict[str, str]):
    """Start a local authenticated HTTP JSON bridge wrapping cua_driver.CuaDriver."""
    try:
        sdk = importlib.import_module("cua_driver")
    except ImportError as exc:
        raise RuntimeError("Desktop driver 'cua' requires the 'cua-driver' package") from exc

    driver = sdk.CuaDriver.create()
    token = secrets.token_urlsafe(24)
    version = _detect_cua_version() or "unknown"
    loop = asyncio.new_event_loop()
    loop_thread = threading.Thread(target=loop.run_forever, daemon=True)
    loop_thread.start()

    def _call(fn, *args, **kwargs):
        result = fn(*args, **kwargs)
        if inspect.isawaitable(result):
            return asyncio.run_coroutine_threadsafe(result, loop).result(timeout=30)
        return result

    def _call_tool(name: str, arguments: dict | None = None) -> dict:
        args_json = json.dumps(arguments or {}, ensure_ascii=False)
        res = _call(driver.call_tool, name, args_json)
        return _serialize_tool_result(res)

    socket_path = ""
    if hasattr(driver, "socket_path"):
        try:
            sp = _call(driver.socket_path) if callable(driver.socket_path) else driver.socket_path
            socket_path = str(sp or "")
        except Exception:
            socket_path = ""

    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            return

        def _reply(self, code: int, body: dict):
            raw = json.dumps(_json_safe(body), ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _authorized(self) -> bool:
            auth = (self.headers.get("Authorization") or "").strip()
            return secrets.compare_digest(auth, f"Bearer {token}")

        def do_GET(self):
            if not self._authorized():
                self._reply(401, {"error": "unauthorized"})
                return
            try:
                if self.path == "/health":
                    avail = _call(driver.is_available) if hasattr(driver, "is_available") else True
                    self._reply(200, {"ok": True, "available": bool(avail), "version": version})
                elif self.path == "/tools":
                    raw_tools = _call(driver.list_tools_json)
                    parsed = json.loads(raw_tools) if isinstance(raw_tools, str) else raw_tools
                    self._reply(200, parsed if isinstance(parsed, dict) else {"tools": parsed})
                elif self.path == "/apps":
                    self._reply(200, _call_tool("list_apps", {}))
                elif self.path == "/windows":
                    self._reply(200, _call_tool("list_windows", {}))
                else:
                    self._reply(404, {"error": "not_found"})
            except Exception as exc:
                self._reply(500, {"error": str(exc)})

        def do_POST(self):
            if not self._authorized():
                self._reply(401, {"error": "unauthorized"})
                return
            try:
                length = int(self.headers.get("Content-Length") or "0")
                raw = self.rfile.read(min(max(length, 0), 4 << 20)) if length > 0 else b"{}"
                payload = json.loads(raw.decode("utf-8")) if raw else {}
                if self.path == "/tool":
                    name = str(payload.get("name") or "").strip()
                    arguments = payload.get("arguments") or {}
                    if not name:
                        self._reply(400, {"error": "name is required"})
                        return
                    self._reply(200, _call_tool(name, arguments))
                elif self.path == "/state":
                    if payload.get("window_id") is not None:
                        self._reply(200, _call_tool("get_window_state", payload))
                    else:
                        self._reply(200, _call_tool("get_desktop_state", payload))
                else:
                    self._reply(404, {"error": "not_found"})
            except Exception as exc:
                self._reply(500, {"error": str(exc)})

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    env = {
        **base_env,
        "MINO_CUA_URL": f"http://127.0.0.1:{port}",
        "MINO_CUA_TOKEN": token,
        "MINO_CUA_VERSION": version,
    }
    if socket_path:
        env["MINO_CUA_SOCKET_PATH"] = socket_path
    try:
        yield env
    finally:
        server.shutdown()
        server.server_close()
        if hasattr(driver, "shutdown"):
            try:
                _call(driver.shutdown)
            except Exception:
                pass
        loop.call_soon_threadsafe(loop.stop)
        loop_thread.join(timeout=3)
        loop.close()


@contextmanager
def desktop_session(
    driver: str,
    app_path: str | None,
    bundle_id: str | None,
    *,
    device_sn: str | None = None,
    control: RunControl | None = None,
):
    """Manage a desktop automation session (cua bridge, zero-overhead electron/none, or isolated Appium)."""
    resolved = resolve_desktop_driver(driver, app_path or bundle_id)
    base_env = desktop_env(app_path, bundle_id, resolved, device_sn=device_sn)
    if resolved in ("electron", "none"):
        yield dict(base_env)
        return
    if resolved == "cua":
        with _cua_bridge_session(base_env) as cua_env:
            yield cua_env
        return

    ctrl = control if control is not None else RunControl(600)
    if resolved == "mac2":
        caps: dict[str, object] = {
            "platformName": "Mac",
            "appium:automationName": "Mac2",
        }
        if app_path:
            if is_macos_bundle_id(app_path):
                caps["appium:bundleId"] = app_path
            else:
                caps["appium:appPath"] = app_path
        if bundle_id and "appium:bundleId" not in caps:
            caps["appium:bundleId"] = bundle_id
    else:
        caps = {
            "platformName": "Windows",
            "appium:automationName": "Windows",
        }
        target = app_path or bundle_id
        if target:
            caps["appium:app"] = target

    base = os.getenv("APPIUM_URL", "").rstrip("/")
    with ExitStack() as resources:
        if not base:
            port = free_port()
            base = f"http://127.0.0.1:{port}"
            stderr = resources.enter_context(tempfile.TemporaryFile())
            popen_kwargs = {"start_new_session": True} if os.name != "nt" else {}
            proc = subprocess.Popen(
                ["appium", "--port", str(port)],
                stdout=subprocess.DEVNULL,
                stderr=stderr,
                **popen_kwargs,
            )
            resources.callback(_stop_process, proc)
            try:
                _wait_ready(base, proc, ctrl)
            except (RuntimeError, DeadlineExceeded) as exc:
                size = stderr.seek(0, os.SEEK_END)
                stderr.seek(max(0, size - 500))
                tail = stderr.read(500).decode(errors="replace").strip()
                raise RuntimeError(f"{exc}: {tail}" if tail else str(exc)) from exc

        value = request(
            "POST",
            base + "/session",
            min(90, ctrl.remaining()),
            {"capabilities": {"alwaysMatch": caps}},
        )
        sid = value.get("sessionId")
        if not isinstance(sid, str) or not sid:
            raise RuntimeError("Appium returned no sessionId")
        session_url = base + "/session/" + quote(sid, safe="")
        try:
            ctrl.remaining()
            yield {**base_env, "APPIUM_SESSION_URL": session_url}
        finally:
            try:
                request("DELETE", session_url, 5)
            except (OSError, HTTPException, ValueError):
                pass


def capture_desktop_screenshot(dest: Path) -> Path | None:
    """Capture a best-effort native OS desktop screenshot to dest (5s timeout)."""
    target = Path(dest)
    host_os = detect_desktop_os()
    cmd: list[str] | None = None
    if host_os == "macos":
        tool = shutil.which("screencapture")
        if tool:
            cmd = [tool, "-x", str(target)]
    elif host_os == "windows":
        tool = shutil.which("powershell") or shutil.which("pwsh")
        if tool:
            escaped = str(target).replace("'", "''")
            script = (
                "Add-Type -AssemblyName System.Windows.Forms,System.Drawing;"
                "$b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds;"
                "$bmp=New-Object System.Drawing.Bitmap($b.Width,$b.Height);"
                "$g=[System.Drawing.Graphics]::FromImage($bmp);"
                "$g.CopyFromScreen($b.Location,[System.Drawing.Point]::Empty,$b.Size);"
                f"$bmp.Save('{escaped}',[System.Drawing.Imaging.ImageFormat]::Png);"
                "$g.Dispose();$bmp.Dispose()"
            )
            cmd = [tool, "-NoProfile", "-NonInteractive", "-Command", script]
    else:
        scrot = shutil.which("scrot")
        if scrot:
            cmd = [scrot, str(target)]
        else:
            magick_import = shutil.which("import")
            if magick_import:
                cmd = [magick_import, "-window", "root", str(target)]
            else:
                gnome_shot = shutil.which("gnome-screenshot")
                if gnome_shot:
                    cmd = [gnome_shot, "-f", str(target)]

    if not cmd:
        return None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
        )
        if proc.returncode == 0 and target.is_file() and target.stat().st_size > 0:
            return target
    except (OSError, subprocess.TimeoutExpired):
        return None
    return None
