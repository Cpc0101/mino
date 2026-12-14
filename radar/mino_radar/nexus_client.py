"""Zero-dependency HTTPS client for MinoNexus Delivery Board and Fabric Run APIs."""

from __future__ import annotations

from http.client import HTTPException
import json
import os
import ssl
import threading
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener


class NexusError(RuntimeError):
    """Raised when a MinoNexus API call fails or returns an error envelope."""

    def __init__(self, message: str, *, status_code: int | None = None, detail: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.detail = detail


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: Any) -> None:
        return None


def ssl_context() -> ssl.SSLContext:
    """Create a default TLS context with macOS/Linux system CA bundle fallback."""
    ctx = ssl.create_default_context()
    if not os.environ.get("SSL_CERT_FILE") and not ctx.cert_store_stats().get("x509_ca"):
        for candidate in ("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt"):
            if os.path.isfile(candidate):
                ctx.load_verify_locations(cafile=candidate)
                break
    return ctx


_http_opener = build_opener(_NoRedirect, HTTPSHandler(context=ssl_context()))


class NexusClient:
    """Thin stdlib HTTP(S) client talking exclusively to Nexus business endpoints."""

    def __init__(
        self,
        base_url: str,
        token: str = "",
        *,
        timeout_sec: float = 15.0,
        board_cache_ttl: float = 60.0,
    ) -> None:
        self.base_url = str(base_url or "").strip().rstrip("/")
        self.token = str(token or "").strip()
        self.timeout_sec = max(1.0, float(timeout_sec or 15.0))
        self.board_cache_ttl = max(0.0, float(board_cache_ttl))
        self._cache_lock = threading.Lock()
        self._board_cache: dict[str, tuple[float, dict[str, Any]]] = {}

    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        *,
        require_auth: bool = True,
        unwrap_data: bool = True,
    ) -> dict[str, Any]:
        if not self.base_url:
            raise NexusError("Nexus URL is not configured")
        url = f"{self.base_url}{path}"
        headers = {"Accept": "application/json"}
        body: bytes | None = None
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        if require_auth and self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        req = Request(url, data=body, headers=headers, method=method.upper())
        try:
            with _http_opener.open(req, timeout=self.timeout_sec) as resp:
                raw_bytes = resp.read()
                status = resp.status
        except HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")
            except Exception:
                pass
            finally:
                exc.close()
            detail: Any = err_body
            try:
                parsed = json.loads(err_body)
                if isinstance(parsed, dict):
                    detail = parsed.get("detail") or parsed.get("error") or parsed
            except json.JSONDecodeError:
                pass
            raise NexusError(
                f"Nexus {method.upper()} {path} failed with HTTP {exc.code}: {detail}",
                status_code=exc.code,
                detail=detail,
            ) from exc
        except (URLError, HTTPException, TimeoutError, OSError) as exc:
            raise NexusError(f"Nexus {method.upper()} {path} network error: {exc}") from exc

        try:
            parsed = json.loads(raw_bytes.decode("utf-8")) if raw_bytes else {}
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise NexusError(
                f"Nexus {method.upper()} {path} returned invalid JSON (HTTP {status})",
                status_code=status,
            ) from exc

        if not isinstance(parsed, dict):
            raise NexusError(f"Nexus {method.upper()} {path} returned unexpected payload", status_code=status)

        if parsed.get("ok") is False:
            err = parsed.get("error") or parsed.get("detail") or "request rejected"
            raise NexusError(f"Nexus {method.upper()} {path} rejected: {err}", status_code=status, detail=err)

        if unwrap_data and "data" in parsed and isinstance(parsed["data"], dict):
            return parsed["data"]
        return parsed

    def health(self) -> dict[str, Any]:
        return self._request("GET", "/health", require_auth=False, unwrap_data=False)

    def invalidate_cache(self, project_id: str | None = None) -> None:
        with self._cache_lock:
            if project_id is None:
                self._board_cache.clear()
            else:
                self._board_cache.pop(str(project_id).strip(), None)

    def get_delivery_board(self, project_id: str, *, force_refresh: bool = False) -> dict[str, Any]:
        pid = str(project_id or "").strip()
        if not pid:
            raise NexusError("project_id is required")
        now = time.monotonic()
        if not force_refresh and self.board_cache_ttl > 0:
            with self._cache_lock:
                cached = self._board_cache.get(pid)
                if cached is not None and (now - cached[0]) < self.board_cache_ttl:
                    return cached[1]
        data = self._request("GET", f"/delivery-board/projects/{quote(pid, safe='')}")
        with self._cache_lock:
            self._board_cache[pid] = (time.monotonic(), data)
        return data

    def create_requirement(
        self,
        project_id: str,
        *,
        title: str,
        requirement_id: str = "",
        app_ids: list[str] | None = None,
        source_url: str = "",
        cases_url: str = "",
        owner: str = "",
    ) -> dict[str, Any]:
        pid = str(project_id or "").strip()
        payload = {
            "title": str(title or "").strip()[:200],
            "requirement_id": str(requirement_id or "").strip()[:64],
            "app_ids": list(app_ids or []),
            "source_url": str(source_url or "").strip()[:2000],
            "cases_url": str(cases_url or "").strip()[:2000],
            "owner": str(owner or "").strip()[:120],
        }
        data = self._request("POST", f"/delivery-board/projects/{quote(pid, safe='')}/requirements", payload)
        self.invalidate_cache(pid)
        return data

    def append_event(
        self,
        project_id: str,
        requirement_uid: str,
        *,
        summary: str,
        event_type: str = "feishu_msg",
        stage_key: str = "",
        actor_name: str = "",
        actor_role: str = "",
        source_ref: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        pid = str(project_id or "").strip()
        uid = str(requirement_uid or "").strip()
        payload = {
            "event_type": str(event_type or "feishu_msg").strip(),
            "summary": str(summary or "").strip()[:4000],
            "stage_key": str(stage_key or "").strip(),
            "actor_name": str(actor_name or "").strip()[:120],
            "actor_role": str(actor_role or "").strip()[:64],
            "source_ref": dict(source_ref or {}),
        }
        return self._request(
            "POST",
            f"/delivery-board/projects/{quote(pid, safe='')}/requirements/{quote(uid, safe='')}/events",
            payload,
        )

    def update_stage(
        self,
        project_id: str,
        requirement_uid: str,
        stage_key: str,
        *,
        status: str | None = None,
        owner: str | None = None,
        note: str | None = None,
        verification_mode: str | None = None,
        sub_state: dict[str, Any] | None = None,
        evidence_run_id: str | None = None,
        reject_handover: bool = False,
    ) -> dict[str, Any]:
        pid = str(project_id or "").strip()
        uid = str(requirement_uid or "").strip()
        sk = str(stage_key or "").strip()
        payload: dict[str, Any] = {"reject_handover": bool(reject_handover)}
        if status is not None:
            payload["status"] = status
        if owner is not None:
            payload["owner"] = owner
        if note is not None:
            payload["note"] = str(note)[:4000]
        if verification_mode is not None:
            payload["verification_mode"] = verification_mode
        if sub_state is not None:
            payload["sub_state"] = sub_state
        if evidence_run_id is not None:
            payload["evidence_run_id"] = evidence_run_id
        data = self._request(
            "PUT",
            f"/delivery-board/projects/{quote(pid, safe='')}/requirements/{quote(uid, safe='')}/stages/{quote(sk, safe='')}",
            payload,
        )
        self.invalidate_cache(pid)
        return data

    def create_bug(
        self,
        project_id: str,
        requirement_uid: str,
        *,
        title: str,
        severity: str = "P2",
        status: str = "open",
        external_url: str = "",
        source_message_id: str = "",
        verify_run_id: str = "",
        assignee: str = "",
        note: str = "",
    ) -> dict[str, Any]:
        pid = str(project_id or "").strip()
        uid = str(requirement_uid or "").strip()
        payload = {
            "title": str(title or "").strip()[:300],
            "severity": str(severity or "P2").strip().upper(),
            "status": str(status or "open").strip().lower(),
            "external_url": str(external_url or "").strip()[:2000],
            "source_message_id": str(source_message_id or "").strip()[:200],
            "verify_run_id": str(verify_run_id or "").strip()[:128],
            "assignee": str(assignee or "").strip()[:120],
            "note": str(note or "").strip()[:4000],
        }
        data = self._request(
            "POST",
            f"/delivery-board/projects/{quote(pid, safe='')}/requirements/{quote(uid, safe='')}/bugs",
            payload,
        )
        self.invalidate_cache(pid)
        return data

    def start_fabric_run(self, payload: dict[str, Any]) -> dict[str, Any]:
        data = self._request("POST", "/fabric/runs", dict(payload))
        pid = str(payload.get("project_id") or "").strip()
        if pid:
            self.invalidate_cache(pid)
        return data
