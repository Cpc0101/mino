"""Feishu/Lark event stream parser, lark-cli subprocess consumer, and thread reply helper."""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Iterable, Iterator, TextIO

DEFAULT_EVENT_KEY = "im.message.receive_v1"
DEFAULT_RECONNECT_BACKOFF = (1.0, 2.0, 5.0, 10.0, 30.0)


class LarkStreamError(RuntimeError):
    """Raised on non-retryable lark-cli stream failures (validation/auth/binary missing)."""

    def __init__(self, message: str, *, exit_code: int | None = None, stderr: str = "") -> None:
        super().__init__(message)
        self.exit_code = exit_code
        self.stderr = stderr


def _replace_mentions(text: str, mentions: list[Any]) -> str:
    out = text
    for item in mentions:
        if not isinstance(item, dict):
            continue
        key = str(item.get("key") or "").strip()
        name = str(item.get("name") or "").strip()
        if key and name and key in out:
            out = out.replace(key, f"@{name}")
    return out


def _flatten_post_content(node: Any) -> list[str]:
    parts: list[str] = []
    if isinstance(node, dict):
        title = str(node.get("title") or "").strip()
        if title:
            parts.append(title)
        tag = str(node.get("tag") or "").strip().lower()
        if tag in {"text", "md", "markdown"}:
            txt = str(node.get("text") or "").strip()
            if txt:
                parts.append(txt)
        elif tag == "a":
            txt = str(node.get("text") or "").strip()
            href = str(node.get("href") or "").strip()
            if txt and href and href not in txt:
                parts.append(f"{txt} {href}")
            elif href or txt:
                parts.append(href or txt)
        elif tag == "at":
            user_name = str(node.get("user_name") or node.get("name") or "").strip()
            if user_name:
                parts.append(f"@{user_name}")
        for locale_key in ("zh_cn", "en_us", "ja_jp"):
            if isinstance(node.get(locale_key), dict):
                parts.extend(_flatten_post_content(node[locale_key]))
        if isinstance(node.get("content"), list):
            parts.extend(_flatten_post_content(node["content"]))
    elif isinstance(node, list):
        for item in node:
            parts.extend(_flatten_post_content(item))
    return parts


def _flatten_card_content(card: Any) -> list[str]:
    parts: list[str] = []
    if isinstance(card, dict):
        header = card.get("header")
        if isinstance(header, dict):
            title = header.get("title")
            if isinstance(title, dict):
                txt = str(title.get("content") or title.get("text") or "").strip()
                if txt:
                    parts.append(txt)
            elif isinstance(title, str) and title.strip():
                parts.append(title.strip())
        for key in ("card", "body"):
            if isinstance(card.get(key), dict):
                parts.extend(_flatten_card_content(card[key]))
        elements = card.get("elements")
        if isinstance(elements, list):
            for el in elements:
                parts.extend(_flatten_card_content(el))
        text_obj = card.get("text")
        if isinstance(text_obj, dict):
            txt = str(text_obj.get("content") or text_obj.get("text") or "").strip()
            if txt:
                parts.append(txt)
        elif isinstance(text_obj, str) and text_obj.strip():
            parts.append(text_obj.strip())
        content = card.get("content")
        if isinstance(content, str) and content.strip():
            parts.append(content.strip())
        fields = card.get("fields")
        if isinstance(fields, list):
            for f in fields:
                parts.extend(_flatten_card_content(f))
    elif isinstance(card, list):
        for item in card:
            parts.extend(_flatten_card_content(item))
    return parts


def extract_message_text(content: Any, message_type: str = "text", mentions: list[Any] | None = None) -> str:
    """Extract readable plain text from either lark-cli pre-rendered text or raw Feishu JSON."""
    mention_list = mentions if isinstance(mentions, list) else []
    if content is None:
        return ""
    if isinstance(content, dict):
        parsed: Any = content
    elif isinstance(content, str):
        stripped = content.strip()
        if not stripped:
            return ""
        if stripped.startswith("{") and stripped.endswith("}"):
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError:
                return _replace_mentions(stripped, mention_list)
        else:
            return _replace_mentions(stripped, mention_list)
    else:
        return str(content).strip()

    if not isinstance(parsed, dict):
        return str(content).strip()

    mtype = str(message_type or "text").strip().lower()
    if mtype == "interactive" or ("header" in parsed and ("elements" in parsed or "body" in parsed)) or "card" in parsed:
        parts = _flatten_card_content(parsed)
        joined = "\n".join(p for p in parts if p)
        return _replace_mentions(joined, mention_list).strip()

    if isinstance(parsed.get("text"), str):
        return _replace_mentions(parsed["text"], mention_list).strip()

    if any(k in parsed for k in ("zh_cn", "en_us", "ja_jp", "content")):
        parts = _flatten_post_content(parsed)
        joined = " ".join(p for p in parts if p)
        if joined:
            return _replace_mentions(joined, mention_list).strip()

    return _replace_mentions(str(content), mention_list).strip()


def _extract_sender_id(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        for key in ("open_id", "user_id", "union_id", "id"):
            val = str(value.get(key) or "").strip()
            if val:
                return val
    return ""


def parse_feishu_event(raw: dict[str, Any] | str) -> dict[str, Any] | None:
    """Normalize a raw Feishu v2 envelope OR flat lark-cli NDJSON event into IncomingMessage."""
    if isinstance(raw, str):
        line = raw.strip()
        if not line or not line.startswith("{"):
            return None
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            return None
    elif isinstance(raw, dict):
        obj = raw
    else:
        return None

    if not isinstance(obj, dict):
        return None

    # Already normalized shape?
    if "raw_text" in obj and ("chat_id" in obj or "message_id" in obj):
        event_id = str(obj.get("event_id") or "").strip()
        message_id = str(obj.get("message_id") or "").strip()
        return {
            "event_id": event_id or (f"msg:{message_id}" if message_id else ""),
            "message_id": message_id or (f"evt:{event_id}" if event_id else ""),
            "chat_id": str(obj.get("chat_id") or "").strip(),
            "chat_type": str(obj.get("chat_type") or "").strip(),
            "thread_id": str(obj.get("thread_id") or "").strip(),
            "sender_id": _extract_sender_id(obj.get("sender_id")),
            "sender_name": str(obj.get("sender_name") or "").strip(),
            "sender_type": str(obj.get("sender_type") or "").strip().lower(),
            "message_type": str(obj.get("message_type") or "text").strip().lower(),
            "raw_text": str(obj.get("raw_text") or "").strip(),
            "mentions": list(obj.get("mentions") or []),
            "create_time": str(obj.get("create_time") or "").strip(),
        }

    # Raw Feishu v2 envelope: {"schema": "2.0", "header": {...}, "event": {"sender": ..., "message": ...}}
    if isinstance(obj.get("event"), dict) and isinstance(obj["event"].get("message"), dict):
        header = obj.get("header") if isinstance(obj.get("header"), dict) else {}
        event = obj["event"]
        sender = event.get("sender") if isinstance(event.get("sender"), dict) else {}
        message = event["message"]

        event_id = str(header.get("event_id") or obj.get("event_id") or "").strip()
        message_id = str(message.get("message_id") or "").strip()
        chat_id = str(message.get("chat_id") or "").strip()
        chat_type = str(message.get("chat_type") or "").strip().lower()
        thread_id = str(
            message.get("thread_id") or message.get("root_id") or message.get("parent_id") or ""
        ).strip()
        sender_id = _extract_sender_id(sender.get("sender_id") or sender)
        sender_type = str(sender.get("sender_type") or "").strip().lower()
        sender_name = str(sender.get("sender_name") or sender.get("name") or "").strip()
        message_type = str(message.get("message_type") or message.get("msg_type") or "text").strip().lower()
        mentions = message.get("mentions") if isinstance(message.get("mentions"), list) else []
        raw_text = extract_message_text(message.get("content"), message_type, mentions)
        create_time = str(message.get("create_time") or header.get("create_time") or "").strip()
    else:
        # Flat lark-cli event consume im.message.receive_v1 output
        sender_obj = obj.get("sender") if isinstance(obj.get("sender"), dict) else {}
        event_id = str(obj.get("event_id") or obj.get("id") or "").strip()
        message_id = str(obj.get("message_id") or "").strip()
        chat_id = str(obj.get("chat_id") or "").strip()
        chat_type = str(obj.get("chat_type") or "").strip().lower()
        thread_id = str(obj.get("thread_id") or obj.get("root_id") or obj.get("parent_id") or "").strip()
        sender_id = _extract_sender_id(obj.get("sender_id") or sender_obj.get("sender_id") or sender_obj)
        sender_type = str(obj.get("sender_type") or sender_obj.get("sender_type") or "").strip().lower()
        sender_name = str(obj.get("sender_name") or sender_obj.get("sender_name") or sender_obj.get("name") or "").strip()
        message_type = str(obj.get("message_type") or obj.get("msg_type") or "text").strip().lower()
        mentions = obj.get("mentions") if isinstance(obj.get("mentions"), list) else []
        content = obj.get("content") if "content" in obj else obj.get("text", "")
        raw_text = extract_message_text(content, message_type, mentions)
        create_time = str(obj.get("create_time") or "").strip()

    if not chat_id and not message_id and not raw_text:
        return None

    return {
        "event_id": event_id or (f"msg:{message_id}" if message_id else ""),
        "message_id": message_id or (f"evt:{event_id}" if event_id else ""),
        "chat_id": chat_id,
        "chat_type": chat_type,
        "thread_id": thread_id,
        "sender_id": sender_id,
        "sender_name": sender_name,
        "sender_type": sender_type,
        "message_type": message_type,
        "raw_text": raw_text,
        "mentions": mentions,
        "create_time": create_time,
    }


def _graceful_stop(proc: subprocess.Popen[str]) -> None:
    """Shut down lark-cli gracefully (close stdin + SIGTERM; never lead with kill -9)."""
    try:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
    except OSError:
        pass
    if proc.poll() is None:
        try:
            proc.terminate()
        except OSError:
            return
        try:
            proc.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            try:
                proc.kill()
                proc.wait(timeout=2.0)
            except OSError:
                pass


def iter_lark_cli_events(
    command: str = "lark-cli",
    *,
    event_key: str = DEFAULT_EVENT_KEY,
    identity: str = "bot",
    stop_event: threading.Event | None = None,
    max_events: int | None = None,
    timeout: str | None = None,
    ready_timeout: float = 15.0,
    reconnect_backoff: Iterable[float] = DEFAULT_RECONNECT_BACKOFF,
    on_status: Callable[[str], None] | None = None,
) -> Iterator[dict[str, Any]]:
    """Spawn `lark-cli event consume <event_key>`, honor ready-marker, and reconnect on drops."""
    base_cmd = shlex.split(str(command or "lark-cli").strip() or "lark-cli")
    if not base_cmd:
        raise LarkStreamError("lark-cli command is empty")

    stop = stop_event or threading.Event()
    backoff_seq = list(reconnect_backoff) or [1.0, 2.0, 5.0]
    attempt = 0
    emitted = 0
    bounded_max = int(max_events) if max_events and int(max_events) > 0 else 0

    while not stop.is_set():
        remaining = bounded_max - emitted if bounded_max > 0 else 0
        if bounded_max > 0 and remaining <= 0:
            return

        cmd = [*base_cmd, "event", "consume", event_key]
        if identity:
            cmd.extend(["--as", identity])
        if remaining > 0:
            cmd.extend(["--max-events", str(remaining)])
        if timeout:
            cmd.extend(["--timeout", str(timeout)])

        try:
            # Keep stdin=PIPE open so unbounded `lark-cli event consume` does not exit on stdin EOF.
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
        except OSError as exc:
            raise LarkStreamError(f"Failed to start lark-cli ({cmd[0]}): {exc}") from exc

        ready_event = threading.Event()
        stderr_lines: list[str] = []
        exited_reason = {"value": ""}

        def _read_stderr() -> None:
            assert proc.stderr is not None
            try:
                for line in proc.stderr:
                    stripped = line.rstrip("\r\n")
                    if not stripped:
                        continue
                    stderr_lines.append(stripped)
                    if len(stderr_lines) > 100:
                        del stderr_lines[:50]
                    if "[event] ready" in stripped:
                        ready_event.set()
                        if on_status:
                            on_status(stripped)
                    elif "[event] exited" in stripped:
                        exited_reason["value"] = stripped
                        if on_status:
                            on_status(stripped)
            finally:
                ready_event.set()

        stderr_thread = threading.Thread(target=_read_stderr, daemon=True)
        stderr_thread.start()

        # Wait for ready marker (or subprocess exit / stop signal)
        deadline = time.monotonic() + max(0.2, float(ready_timeout))
        while not ready_event.is_set() and not stop.is_set():
            if proc.poll() is not None:
                break
            if time.monotonic() >= deadline:
                break
            ready_event.wait(timeout=0.1)

        if stop.is_set():
            _graceful_stop(proc)
            stderr_thread.join(timeout=1.0)
            return

        received_this_session = 0
        try:
            assert proc.stdout is not None
            for raw_line in proc.stdout:
                if stop.is_set():
                    break
                parsed = parse_feishu_event(raw_line)
                if parsed is None:
                    continue
                emitted += 1
                received_this_session += 1
                attempt = 0
                yield parsed
                if bounded_max > 0 and emitted >= bounded_max:
                    break
        finally:
            if stop.is_set() or (bounded_max > 0 and emitted >= bounded_max):
                _graceful_stop(proc)
            else:
                try:
                    proc.wait(timeout=3.0)
                except subprocess.TimeoutExpired:
                    _graceful_stop(proc)
            stderr_thread.join(timeout=1.0)
            for pipe in (proc.stdin, proc.stdout, proc.stderr):
                if pipe is not None and not pipe.closed:
                    try:
                        pipe.close()
                    except OSError:
                        pass

        if stop.is_set() or (bounded_max > 0 and emitted >= bounded_max):
            return

        rc = proc.returncode
        stderr_summary = "\n".join(stderr_lines[-5:])

        # Clean bounded completion
        if rc == 0 and (
            timeout
            or "reason: limit" in exited_reason["value"]
            or "reason: timeout" in exited_reason["value"]
            or (bounded_max > 0 and emitted >= bounded_max)
        ):
            return

        # Non-retryable validation (2) or auth (3) failure per lark-cli contract
        if rc in (2, 3):
            raise LarkStreamError(
                f"lark-cli exited with code {rc}: {stderr_summary or 'validation/auth error'}",
                exit_code=rc,
                stderr=stderr_summary,
            )

        delay = backoff_seq[min(attempt, len(backoff_seq) - 1)]
        attempt += 1
        if on_status:
            on_status(
                f"lark-cli stream ended (rc={rc}, received={received_this_session}); "
                f"reconnecting in {delay:.1f}s..."
            )
        if stop.wait(timeout=delay):
            return


def iter_stdin_events(
    stream: TextIO | None = None,
    *,
    max_events: int | None = None,
) -> Iterator[dict[str, Any]]:
    """Read NDJSON Feishu events from stdin or any text stream."""
    src = sys.stdin if stream is None else stream
    bounded_max = int(max_events) if max_events and int(max_events) > 0 else 0
    emitted = 0
    for line in src:
        parsed = parse_feishu_event(line)
        if parsed is None:
            continue
        emitted += 1
        yield parsed
        if bounded_max > 0 and emitted >= bounded_max:
            return


def reply_in_thread(
    command: str,
    message_id: str,
    text: str,
    *,
    identity: str = "bot",
    timeout: float = 10.0,
) -> tuple[bool, str]:
    """Best-effort local thread reply via official `lark-cli im +messages-reply`."""
    mid = str(message_id or "").strip()
    body = str(text or "").strip()
    if not mid or not body:
        return False, "missing_message_id_or_text"
    base_cmd = shlex.split(str(command or "lark-cli").strip() or "lark-cli")
    cmd = [*base_cmd, "im", "+messages-reply", "--message-id", mid, "--text", body, "--reply-in-thread"]
    if identity:
        cmd.extend(["--as", identity])
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=max(1.0, float(timeout)),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    if res.returncode != 0:
        return False, (res.stderr or res.stdout or f"exit {res.returncode}").strip()[:300]
    return True, (res.stdout or "").strip()[:300]
