"""Core mino-radar orchestration engine: local triage, SQLite ledger, and Nexus sync."""

from __future__ import annotations

import json
import re
import sys
from typing import Any, Iterable, TextIO

from .config import RadarConfig, WatchRule
from .lark_stream import parse_feishu_event, reply_in_thread
from .nexus_client import NexusClient, NexusError
from .store import RadarStore
from .triage import (
    DELIVERY_STAGES,
    NON_AUTOMATED_STAGES,
    classify_message,
    deterministic_prefilter,
)

_SHA40_RE = re.compile(r"^[0-9a-fA-F]{40}$")
_VALID_STAGE_TAGS = frozenset({"testing", "retest", "pre", "prod", "release_verify"})


def _extract_requirement_uid(resp: dict[str, Any]) -> str:
    if not isinstance(resp, dict):
        return ""
    for container_key in ("requirement", "item"):
        sub = resp.get(container_key)
        if isinstance(sub, dict):
            uid = str(sub.get("uid") or sub.get("requirement_uid") or "").strip()
            if uid:
                return uid
    return str(resp.get("uid") or resp.get("requirement_uid") or "").strip()


def _extract_run_id(resp: dict[str, Any]) -> str:
    if not isinstance(resp, dict):
        return ""
    run = resp.get("run")
    if isinstance(run, dict):
        rid = str(run.get("run_id") or run.get("id") or "").strip()
        if rid:
            return rid
    return str(resp.get("run_id") or resp.get("id") or "").strip()


def _resolve_stage_tag(triage: dict[str, Any], override_stage_key: str = "") -> str:
    override = str(override_stage_key or "").strip().lower()
    release_env = str(triage.get("release_env") or "").strip().lower()
    if override:
        if override in {"pre", "prod", "testing", "retest"}:
            return override
        if override == "release_verify":
            return release_env if release_env in {"pre", "prod"} else "release_verify"
        if override == "handover":
            return "testing"

    tag = str(triage.get("stage_tag") or "").strip().lower()
    if tag in _VALID_STAGE_TAGS:
        return tag
    if release_env in {"pre", "prod"}:
        return release_env
    if str(triage.get("stage_key") or "").strip().lower() == "retest":
        return "retest"
    return "testing"


class RadarEngine:
    """Processes incoming Feishu events locally and pushes only distilled actions to Nexus."""

    def __init__(
        self,
        config: RadarConfig,
        store: RadarStore,
        nexus_client: NexusClient,
    ) -> None:
        self.config = config
        self.store = store
        self.nexus = nexus_client

    def _active_requirements(self, project_id: str) -> list[dict[str, Any]]:
        try:
            board = self.nexus.get_delivery_board(project_id)
        except NexusError:
            return []
        items = board.get("items") if isinstance(board, dict) else None
        return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []

    def _find_rule_for_row(self, row: dict[str, Any]) -> WatchRule:
        rule = self.config.get_rule(str(row.get("rule_id") or ""))
        if rule is not None:
            return rule
        matches = self.config.rules_for_chat(str(row.get("chat_id") or ""))
        if matches:
            return matches[0]
        project_id = str(row.get("project_id") or "").strip()
        for candidate in self.config.watch_rules:
            if candidate.project_id == project_id:
                return candidate
        raise LookupError(
            f"No watch_rule found for inbox #{row.get('id')} (rule_id={row.get('rule_id')!r}, chat_id={row.get('chat_id')!r})"
        )

    def _sync_to_nexus_board(
        self,
        rule: WatchRule,
        row: dict[str, Any],
        triage: dict[str, Any],
        *,
        override_requirement_uid: str = "",
        override_stage_key: str = "",
    ) -> tuple[str, list[str]]:
        actions: list[str] = []
        stage_key = str(override_stage_key or triage.get("stage_key") or "").strip()
        if stage_key and stage_key not in DELIVERY_STAGES:
            stage_key = str(triage.get("stage_key") or "").strip()

        req_uid = (
            str(override_requirement_uid or "").strip()
            or str(row.get("linked_requirement_uid") or "").strip()
            or str(triage.get("requirement_uid") or "").strip()
        )
        urls = list(row.get("urls") or triage.get("urls") or [])
        actor_name = str(row.get("sender_name") or row.get("sender_id") or "feishu-user").strip()
        actor_role = str(row.get("sender_role") or "").strip()
        summary = str(triage.get("summary") or row.get("raw_text") or "").strip()[:280]

        if not req_uid and (triage.get("should_create_requirement") or stage_key == "kickoff"):
            title = str(triage.get("suggested_title") or summary[:60] or "飞书群新需求").strip()
            created = self.nexus.create_requirement(
                rule.project_id,
                title=title,
                requirement_id=str(triage.get("requirement_id") or "").strip(),
                source_url=urls[0] if urls else "",
                owner=actor_name,
            )
            req_uid = _extract_requirement_uid(created)
            if not req_uid:
                raise NexusError("Nexus create_requirement returned no requirement uid")
            actions.append(f"create_requirement:{req_uid}")

        if not req_uid:
            raise ValueError("no_matched_requirement")

        # 1. Record concise distilled Feishu signal summary
        self.nexus.append_event(
            rule.project_id,
            req_uid,
            summary=summary or "飞书群消息信号",
            event_type="feishu_msg",
            stage_key=stage_key,
            actor_name=actor_name,
            actor_role=actor_role,
            source_ref={
                "via": "mino-radar",
                "chat_id": row.get("chat_id", ""),
                "message_id": row.get("message_id", ""),
                "thread_id": row.get("thread_id", ""),
                "event_id": row.get("event_id", ""),
                "intent": triage.get("intent", ""),
                "urls": urls,
            },
        )
        actions.append(f"append_event:{req_uid}")

        # 2. Advance non-automated milestones (automated stages testing/retest/release_verify are settled by fabric_run)
        if stage_key in NON_AUTOMATED_STAGES:
            reject_handover = bool(triage.get("reject_handover")) and stage_key == "handover"
            stage_status = str(triage.get("stage_status") or "").strip().lower()
            if reject_handover:
                self.nexus.update_stage(
                    rule.project_id,
                    req_uid,
                    stage_key,
                    status="blocked",
                    note=summary,
                    reject_handover=True,
                )
                actions.append(f"update_stage:{stage_key}=blocked(reject)")
            elif stage_status in {"active", "passed", "blocked"}:
                self.nexus.update_stage(
                    rule.project_id,
                    req_uid,
                    stage_key,
                    status=stage_status,
                    note=summary,
                )
                actions.append(f"update_stage:{stage_key}={stage_status}")

        # 3. Record lightweight bug on bug_report
        if triage.get("intent") == "bug_report":
            bug_title = str(triage.get("bug_title") or summary or "群聊缺陷反馈").strip()
            severity = str(triage.get("bug_severity") or "P2").strip().upper()
            self.nexus.create_bug(
                rule.project_id,
                req_uid,
                title=bug_title,
                severity=severity,
                status="open",
                external_url=urls[0] if urls else "",
                source_message_id=str(row.get("message_id") or ""),
                note=str(row.get("raw_text") or "")[:500],
            )
            actions.append(f"create_bug:{severity}")

        return req_uid, actions

    def _dispatch_fabric_run(
        self,
        rule: WatchRule,
        row: dict[str, Any],
        triage: dict[str, Any],
        requirement_uid: str,
        *,
        override_stage_key: str = "",
    ) -> dict[str, Any]:
        rd = rule.run_defaults
        revision = str(triage.get("revision") or rd.revision or "").strip().lower()
        if not _SHA40_RE.fullmatch(revision):
            raise ValueError(
                "missing_or_invalid_revision: set a 40-char Git SHA in message or watch_rule.run_defaults.revision"
            )
        cases = list(rd.cases)
        if not cases:
            raise ValueError("missing_cases: configure watch_rule.run_defaults.cases before dispatching fabric_run")

        stage_tag = _resolve_stage_tag(triage, override_stage_key=override_stage_key)
        release_env = str(triage.get("release_env") or "").strip().lower()
        env_name = release_env if release_env in {"test", "pre", "prod"} else (rd.env_name or "test")

        message_id = str(row.get("message_id") or row.get("event_id") or row.get("id")).strip()
        payload: dict[str, Any] = {
            "client_request_id": f"radar-{message_id}",
            "project_id": rule.project_id,
            "env_name": env_name,
            "repo_url": rd.repo_url,
            "revision": revision,
            "platform": rd.platform or "web",
            "device_id": rd.device_id or "local:web-auto",
            "cases": cases,
            "requirement_uid": requirement_uid or None,
            "stage_tag": stage_tag,
            "timeout_seconds": rd.timeout_seconds,
            "notify_lark": rd.notify_lark,
        }
        if rd.app_id:
            payload["app_id"] = rd.app_id
        if rd.base_url:
            payload["base_url"] = rd.base_url
        if rd.bundle_id:
            payload["bundle_id"] = rd.bundle_id
        if rd.app_path:
            payload["app_path"] = rd.app_path
        if rd.desktop_driver:
            payload["desktop_driver"] = rd.desktop_driver

        resp = self.nexus.start_fabric_run(payload)
        run_id = _extract_run_id(resp)
        return {"run_id": run_id, "stage_tag": stage_tag, "env_name": env_name, "response": resp}

    def _maybe_reply(self, message_id: str, text: str) -> None:
        if not self.config.lark_cli.reply_in_thread:
            return
        if not message_id or not text:
            return
        reply_in_thread(
            self.config.lark_cli.command,
            message_id,
            text,
            identity=self.config.lark_cli.identity,
        )

    def handle_raw_event(self, event_dict: dict[str, Any]) -> dict[str, Any]:
        """Process one incoming Feishu event through local Layer 1 -> 2 -> 3 & optional Nexus sync."""
        msg = parse_feishu_event(event_dict)
        if msg is None:
            return {"status": "skipped", "reason": "unparseable_event"}

        rules = self.config.rules_for_chat(msg["chat_id"])
        if not rules:
            return {"status": "skipped", "reason": "unwatched_chat", "chat_id": msg["chat_id"]}
        rule = rules[0]

        # Idempotent local dedupe before any classification or network call
        existing = self.store.get_by_event_or_message(msg["event_id"], msg["message_id"])
        if existing is not None:
            return {
                "status": "duplicate",
                "inbox_id": existing["id"],
                "action_status": existing["action_status"],
                "event_id": existing["event_id"],
                "message_id": existing["message_id"],
                "linked_requirement_uid": existing["linked_requirement_uid"],
                "linked_run_id": existing["linked_run_id"],
            }

        # Layer 1: Deterministic prefilter (zero Nexus/LLM calls when dropped!)
        prefilter = deterministic_prefilter(
            msg,
            rule,
            bot_open_ids=self.config.lark_cli.bot_open_ids,
        )
        if prefilter["should_drop"]:
            triage = {
                "source": "prefilter",
                "intent": "noise",
                "stage_key": "",
                "confidence": 0.0,
                "reason": prefilter["drop_reason"],
            }
            row, _ = self.store.insert_event_idempotent(
                event_id=msg["event_id"],
                message_id=msg["message_id"],
                rule_id=rule.id,
                project_id=rule.project_id,
                chat_id=msg["chat_id"],
                thread_id=msg["thread_id"],
                sender_id=msg["sender_id"],
                sender_name=msg["sender_name"],
                sender_role=prefilter["sender_role"],
                sender_type=msg["sender_type"],
                raw_text=msg["raw_text"],
                urls=prefilter["urls"],
                triage=triage,
                action_status="ignored",
            )
            return {
                "status": "processed",
                "inbox_id": row["id"],
                "action_status": "ignored",
                "rule_id": rule.id,
                "triage": triage,
                "actions": [],
            }

        # Fetch cached active requirements (60s TTL) & recent local chat context
        active_reqs = self._active_requirements(rule.project_id)
        recent_ctx = self.store.recent_chat_context(msg["chat_id"], limit=5)

        # Layer 2 (+ optional Layer 3 local LLM)
        triage = classify_message(
            msg["raw_text"],
            prefilter=prefilter,
            active_requirements=active_reqs,
            recent_context=recent_ctx,
            llm_config=self.config.llm,
        )

        row, inserted = self.store.insert_event_idempotent(
            event_id=msg["event_id"],
            message_id=msg["message_id"],
            rule_id=rule.id,
            project_id=rule.project_id,
            chat_id=msg["chat_id"],
            thread_id=msg["thread_id"],
            sender_id=msg["sender_id"],
            sender_name=msg["sender_name"],
            sender_role=prefilter["sender_role"],
            sender_type=msg["sender_type"],
            raw_text=msg["raw_text"],
            urls=prefilter["urls"],
            triage=triage,
            action_status="pending_confirm",
            linked_requirement_uid=str(triage.get("requirement_uid") or ""),
        )
        if not inserted:
            return {
                "status": "duplicate",
                "inbox_id": row["id"],
                "action_status": row["action_status"],
                "event_id": row["event_id"],
                "message_id": row["message_id"],
                "linked_requirement_uid": row["linked_requirement_uid"],
                "linked_run_id": row["linked_run_id"],
            }

        inbox_id = int(row["id"])
        intent = str(triage.get("intent") or "noise")
        confidence = float(triage.get("confidence") or 0.0)

        # Drop low-confidence / noise with 0 Nexus writes
        if intent == "noise" or confidence < 0.55:
            self.store.update_event(inbox_id, action_status="ignored")
            return {
                "status": "processed",
                "inbox_id": inbox_id,
                "action_status": "ignored",
                "rule_id": rule.id,
                "triage": triage,
                "actions": [],
            }

        is_test_request = intent == "test_request" or bool(triage.get("should_trigger_run"))
        should_auto_run = is_test_request and (
            rule.mode == "auto_run"
            or bool(prefilter["is_release_bot"])
            or bool(prefilter["matched_auto_run_keyword"])
        )
        should_auto_record = (not should_auto_run) and (
            rule.mode == "record"
            or (
                not is_test_request
                and intent in {"stage_signal", "bug_report", "record_only"}
                and confidence >= 0.85
            )
        )

        actions: list[str] = []
        linked_req_uid = str(triage.get("requirement_uid") or "")
        linked_run_id = ""
        action_status = "pending_confirm"
        error_message = ""

        if should_auto_run:
            try:
                linked_req_uid, sync_actions = self._sync_to_nexus_board(rule, row, triage)
                actions.extend(sync_actions)
            except (NexusError, ValueError) as exc:
                error_message = str(exc)

            try:
                run_info = self._dispatch_fabric_run(rule, row, triage, linked_req_uid)
                linked_run_id = str(run_info.get("run_id") or "")
                actions.append(f"fabric_run:{linked_run_id}:{run_info.get('stage_tag')}")
                action_status = "dispatched"
                error_message = ""
                self._maybe_reply(
                    msg["message_id"],
                    f"[Mino Radar] 已触发自动化验证 ({run_info.get('stage_tag')})，Run: {linked_run_id}",
                )
            except (NexusError, ValueError) as exc:
                error_message = str(exc) if not error_message else f"{error_message}; {exc}"
                action_status = "pending_confirm"

            self.store.update_event(
                inbox_id,
                action_status=action_status,
                linked_requirement_uid=linked_req_uid,
                linked_run_id=linked_run_id,
                error_message=error_message,
            )

        elif should_auto_record:
            try:
                linked_req_uid, sync_actions = self._sync_to_nexus_board(rule, row, triage)
                actions.extend(sync_actions)
                action_status = "recorded"
                self._maybe_reply(
                    msg["message_id"],
                    f"[Mino Radar] 已同步需求进度 ({triage.get('stage_key') or intent}) -> {linked_req_uid}",
                )
            except (NexusError, ValueError) as exc:
                error_message = str(exc)
                action_status = "pending_confirm"

            self.store.update_event(
                inbox_id,
                action_status=action_status,
                linked_requirement_uid=linked_req_uid,
                error_message=error_message,
            )

        else:
            action_status = "pending_confirm"
            self.store.update_event(
                inbox_id,
                action_status=action_status,
                linked_requirement_uid=linked_req_uid,
            )

        out: dict[str, Any] = {
            "status": "processed",
            "inbox_id": inbox_id,
            "action_status": action_status,
            "rule_id": rule.id,
            "project_id": rule.project_id,
            "chat_id": msg["chat_id"],
            "sender_role": prefilter["sender_role"],
            "linked_requirement_uid": linked_req_uid,
            "linked_run_id": linked_run_id,
            "triage": triage,
            "actions": actions,
            "error_message": error_message,
        }
        if action_status == "pending_confirm":
            out["hints"] = {
                "approve_run": f"mino-radar approve {inbox_id} --run",
                "approve": f"mino-radar approve {inbox_id}",
                "dismiss": f"mino-radar dismiss {inbox_id}",
            }
        return out

    def approve(
        self,
        inbox_id: int,
        *,
        run: bool = False,
        requirement_uid: str = "",
        stage_key: str = "",
    ) -> dict[str, Any]:
        """Execute user approval for a local inbox entry (sync to Nexus + optional fabric_run)."""
        row = self.store.get_event(inbox_id)
        if row is None:
            raise LookupError(f"Inbox item #{inbox_id} not found")
        rule = self._find_rule_for_row(row)
        triage = dict(row.get("triage") or {})

        actions: list[str] = []
        linked_req_uid, sync_actions = self._sync_to_nexus_board(
            rule,
            row,
            triage,
            override_requirement_uid=requirement_uid,
            override_stage_key=stage_key,
        )
        actions.extend(sync_actions)

        linked_run_id = str(row.get("linked_run_id") or "")
        action_status = "recorded"

        if run:
            run_info = self._dispatch_fabric_run(
                rule,
                row,
                triage,
                linked_req_uid,
                override_stage_key=stage_key,
            )
            linked_run_id = str(run_info.get("run_id") or "")
            actions.append(f"fabric_run:{linked_run_id}:{run_info.get('stage_tag')}")
            action_status = "dispatched"
            self._maybe_reply(
                str(row.get("message_id") or ""),
                f"[Mino Radar] 已确认并触发测试 ({run_info.get('stage_tag')})，Run: {linked_run_id}",
            )
        else:
            self._maybe_reply(
                str(row.get("message_id") or ""),
                f"[Mino Radar] 已确认并记录至需求看板 ({linked_req_uid})",
            )

        updated = self.store.update_event(
            inbox_id,
            action_status=action_status,
            linked_requirement_uid=linked_req_uid,
            linked_run_id=linked_run_id,
            error_message="",
        )
        return {
            "ok": True,
            "inbox_id": inbox_id,
            "action_status": action_status,
            "linked_requirement_uid": linked_req_uid,
            "linked_run_id": linked_run_id,
            "actions": actions,
            "item": updated,
        }

    def dismiss(self, inbox_id: int) -> dict[str, Any]:
        """Mark a local inbox entry as dismissed without contacting Nexus."""
        row = self.store.get_event(inbox_id)
        if row is None:
            raise LookupError(f"Inbox item #{inbox_id} not found")
        updated = self.store.update_event(inbox_id, action_status="dismissed", error_message="")
        return {
            "ok": True,
            "inbox_id": inbox_id,
            "action_status": "dismissed",
            "item": updated,
        }

    def watch_stream(
        self,
        events: Iterable[dict[str, Any]],
        *,
        json_output: bool = False,
        out: TextIO | None = None,
    ) -> list[dict[str, Any]]:
        """Process an iterable of raw Feishu events and emit compact status lines."""
        stream = sys.stdout if out is None else out
        results: list[dict[str, Any]] = []
        for raw_event in events:
            result = self.handle_raw_event(raw_event)
            results.append(result)
            if json_output:
                stream.write(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n")
                stream.flush()
            else:
                line = format_event_result(result)
                if line:
                    stream.write(line + "\n")
                    stream.flush()
        return results


def format_event_result(result: dict[str, Any]) -> str:
    status = str(result.get("status") or "")
    if status == "skipped":
        return f"[skip] {result.get('reason')} chat={result.get('chat_id', '')}"
    if status == "duplicate":
        return f"[dup] #{result.get('inbox_id')} status={result.get('action_status')} msg={result.get('message_id')}"

    inbox_id = result.get("inbox_id")
    action_status = result.get("action_status")
    triage = result.get("triage") if isinstance(result.get("triage"), dict) else {}
    intent = triage.get("intent", "")
    stage = triage.get("stage_key", "")
    conf = float(triage.get("confidence") or 0.0)
    summary = str(triage.get("summary") or triage.get("reason") or "")[:90]
    req_uid = result.get("linked_requirement_uid") or ""
    run_id = result.get("linked_run_id") or ""
    err = result.get("error_message") or ""

    parts = [f"[{action_status}] #{inbox_id} intent={intent}"]
    if stage:
        parts.append(f"stage={stage}")
    parts.append(f"conf={conf:.2f}")
    if req_uid:
        parts.append(f"req={req_uid}")
    if run_id:
        parts.append(f"run={run_id}")
    if summary:
        parts.append(f"| {summary}")
    if err:
        parts.append(f"(err: {err})")

    line = " ".join(parts)
    if action_status == "pending_confirm":
        line += (
            f"\n  -> mino-radar approve {inbox_id} --run"
            f" | mino-radar approve {inbox_id}"
            f" | mino-radar dismiss {inbox_id}"
        )
    return line
