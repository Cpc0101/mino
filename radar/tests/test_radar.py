from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from urllib.parse import urlsplit

from mino_radar import cli
from mino_radar.config import LlmConfig, load_config, parse_config_dict
from mino_radar.daemon import RadarEngine
from mino_radar.lark_stream import parse_feishu_event
from mino_radar.nexus_client import NexusClient
from mino_radar.store import RadarStore
from mino_radar.triage import classify_message, deterministic_prefilter, rule_based_triage

SAMPLE_SHA = "0123456789abcdef0123456789abcdef01234567"
SECOND_SHA = "fedcba9876543210fedcba9876543210fedcba98"


class _MockNexusState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.requests: list[dict] = []
        self.requirements: list[dict] = []
        self.events: list[dict] = []
        self.stage_updates: list[dict] = []
        self.bugs: list[dict] = []
        self.fabric_runs: list[dict] = []
        self._seq = 0

    def next_id(self, prefix: str) -> str:
        self._seq += 1
        return f"{prefix}_{self._seq:04d}"

    def reset_requests(self) -> None:
        with self.lock:
            self.requests.clear()


def _start_mock_nexus() -> tuple[ThreadingHTTPServer, str, _MockNexusState]:
    state = _MockNexusState()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:
            return

        def _send_json(self, code: int, payload: dict) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8")) if raw else {}

        def _record(self, method: str, path: str, body: dict | None = None) -> None:
            with state.lock:
                state.requests.append(
                    {
                        "method": method,
                        "path": path,
                        "auth": self.headers.get("Authorization", ""),
                        "body": body,
                    }
                )

        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            self._record("GET", path)
            if path == "/health":
                self._send_json(200, {"ok": True, "nexus_version": "0.9.9-test", "fabric_enabled": True})
                return
            parts = [p for p in path.split("/") if p]
            if len(parts) == 3 and parts[0] == "delivery-board" and parts[1] == "projects":
                pid = parts[2]
                with state.lock:
                    items = [dict(r) for r in state.requirements if r["project_id"] == pid]
                self._send_json(
                    200,
                    {"ok": True, "data": {"project_id": pid, "items": items, "summary": {"total": len(items)}}},
                )
                return
            self._send_json(404, {"ok": False, "detail": "not_found"})

        def do_POST(self) -> None:
            path = urlsplit(self.path).path
            body = self._read_json()
            self._record("POST", path, body)
            parts = [p for p in path.split("/") if p]

            # POST /delivery-board/projects/{pid}/requirements
            if len(parts) == 4 and parts[0] == "delivery-board" and parts[1] == "projects" and parts[3] == "requirements":
                pid = parts[2]
                with state.lock:
                    uid = state.next_id("rq")
                    rid = body.get("requirement_id") or state.next_id("REQ")
                    item = {
                        "uid": uid,
                        "requirement_uid": uid,
                        "id": rid,
                        "requirement_id": rid,
                        "project_id": pid,
                        "title": body["title"],
                        "source_url": body.get("source_url", ""),
                        "cases_url": body.get("cases_url", ""),
                        "owner": body.get("owner", ""),
                        "current_stage": "kickoff",
                        "completed": False,
                    }
                    state.requirements.append(item)
                self._send_json(200, {"ok": True, "data": {"requirement": item, "item": item}})
                return

            # POST /delivery-board/projects/{pid}/requirements/{uid}/events
            if len(parts) == 6 and parts[0] == "delivery-board" and parts[3] == "requirements" and parts[5] == "events":
                with state.lock:
                    ev_id = state.next_id("rev")
                    rec = {"id": ev_id, "project_id": parts[2], "requirement_uid": parts[4], **body}
                    state.events.append(rec)
                self._send_json(200, {"ok": True, "data": {"event": rec}})
                return

            # POST /delivery-board/projects/{pid}/requirements/{uid}/bugs
            if len(parts) == 6 and parts[0] == "delivery-board" and parts[3] == "requirements" and parts[5] == "bugs":
                with state.lock:
                    bug_id = state.next_id("rbg")
                    rec = {"id": bug_id, "project_id": parts[2], "requirement_uid": parts[4], **body}
                    state.bugs.append(rec)
                self._send_json(200, {"ok": True, "data": {"bug": rec}})
                return

            # POST /fabric/runs
            if path == "/fabric/runs":
                with state.lock:
                    run_id = state.next_id("frun")
                    rec = {"run_id": run_id, "status": "queued", **body}
                    state.fabric_runs.append(rec)
                self._send_json(200, {"ok": True, "data": {"run": rec}})
                return

            # Optional mock OpenAI /v1/chat/completions endpoint for LLM tests
            if path == "/v1/chat/completions":
                self._send_json(
                    200,
                    {
                        "choices": [
                            {
                                "message": {
                                    "content": json.dumps(
                                        {
                                            "intent": "stage_signal",
                                            "stage_key": "tech_review",
                                            "stage_status": "passed",
                                            "reject_handover": False,
                                            "release_env": "",
                                            "confidence": 0.91,
                                            "requirement_uid": "",
                                            "suggested_title": "",
                                            "summary": "LLM确认技术方案评审通过",
                                            "bug_title": "",
                                            "bug_severity": "P2",
                                            "should_create_requirement": False,
                                            "should_trigger_run": False,
                                            "reason": "llm_mock",
                                        }
                                    )
                                }
                            }
                        ]
                    },
                )
                return

            if path == "/v1-fail/chat/completions":
                self._send_json(500, {"error": "upstream_llm_down"})
                return

            self._send_json(404, {"ok": False, "detail": "not_found"})

        def do_PUT(self) -> None:
            path = urlsplit(self.path).path
            body = self._read_json()
            self._record("PUT", path, body)
            parts = [p for p in path.split("/") if p]
            # PUT /delivery-board/projects/{pid}/requirements/{uid}/stages/{stage_key}
            if len(parts) == 7 and parts[0] == "delivery-board" and parts[3] == "requirements" and parts[5] == "stages":
                with state.lock:
                    rec = {
                        "project_id": parts[2],
                        "requirement_uid": parts[4],
                        "stage_key": parts[6],
                        **body,
                    }
                    state.stage_updates.append(rec)
                self._send_json(200, {"ok": True, "data": {"stage": rec}})
                return
            self._send_json(404, {"ok": False, "detail": "not_found"})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}", state


def _make_fake_lark_cli(folder: Path, events: list[dict]) -> Path:
    script = folder / "fake-lark-cli"
    events_file = folder / "fake-events.ndjson"
    events_file.write_text(
        "\n".join(json.dumps(ev, ensure_ascii=False) for ev in events) + "\n",
        encoding="utf-8",
    )
    script.write_text(
        f"""#!{sys.executable}
import sys
from pathlib import Path

args = sys.argv[1:]
if args == ["--version"]:
    print("lark-cli 0.9.0-mock")
    sys.exit(0)

if len(args) >= 3 and args[0] == "event" and args[1] == "consume":
    event_key = args[2]
    max_events = 0
    if "--max-events" in args:
        idx = args.index("--max-events")
        max_events = int(args[idx + 1])
    print(f"[event] ready event_key={{event_key}}", file=sys.stderr, flush=True)
    lines = Path({str(events_file)!r}).read_text(encoding="utf-8").splitlines()
    emitted = 0
    for line in lines:
        if not line.strip():
            continue
        print(line, flush=True)
        emitted += 1
        if max_events > 0 and emitted >= max_events:
            break
    print(f"[event] exited — received {{emitted}} event(s) in 0.01s (reason: limit)", file=sys.stderr, flush=True)
    sys.exit(0)

print(f"unexpected args: {{args}}", file=sys.stderr)
sys.exit(2)
""",
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return script


class RadarTestSuite(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmpdir.name)
        self.server, self.nexus_url, self.nexus_state = _start_mock_nexus()
        self.db_path = self.root / "radar.db"
        self.config_path = self.root / "radar.json"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmpdir.cleanup()

    def _write_config(
        self,
        *,
        mode: str = "confirm",
        lark_command: str = "lark-cli",
        llm_base_url: str = "",
        llm_api_key: str = "",
    ) -> Path:
        cfg = {
            "nexus": {
                "url": self.nexus_url,
                "token": "tok_test_secret",
                "token_env": "MINO_NEXUS_TOKEN",
            },
            "llm": {
                "base_url": llm_base_url,
                "api_key": llm_api_key,
                "api_key_env": "OPENAI_API_KEY",
                "model": "gpt-4o-mini",
                "timeout_sec": 5,
            },
            "lark_cli": {
                "command": lark_command,
                "reply_in_thread": False,
            },
            "watch_rules": [
                {
                    "id": "rule-pay",
                    "project_id": "proj_pay",
                    "chat_id": "oc_pay_group",
                    "chat_name": "支付研发群",
                    "mode": mode,
                    "enabled": True,
                    "speaker_roles": {
                        "ou_pm_alice": "PM",
                        "ou_rd_bob": "RD",
                        "ou_qa_carol": "QA",
                    },
                    "release_bot_ids": ["ou_release_bot"],
                    "auto_run_keywords": ["@Mino 跑", "已发预发", "已发布线上"],
                    "run_defaults": {
                        "repo_url": "https://github.com/example/pay-tests.git",
                        "revision": SAMPLE_SHA,
                        "platform": "web",
                        "device_id": "local:web-auto",
                        "app_id": "app_pay_web",
                        "env_name": "test",
                        "cases": ["PAY-01", "PAY-02"],
                    },
                }
            ],
        }
        self.config_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        return self.config_path

    def _run_cli(self, argv: list[str], *, stdin_text: str | None = None) -> tuple[int, str, str]:
        env = dict(os.environ)
        radar_dir = str(Path(__file__).resolve().parents[1])
        env["PYTHONPATH"] = radar_dir + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
        proc = subprocess.run(
            [sys.executable, "-m", "mino_radar", *argv],
            input=stdin_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            timeout=20,
        )
        return proc.returncode, proc.stdout, proc.stderr

    def test_init_and_check_json(self) -> None:
        fake_lark = _make_fake_lark_cli(self.root, [])
        cfg_file = self.root / "init-radar.json"
        rc, out, err = self._run_cli(
            [
                "init",
                "--config",
                str(cfg_file),
                "--nexus-url",
                self.nexus_url,
                "--project-id",
                "proj_init",
                "--chat-id",
                "oc_init",
                "--lark-command",
                str(fake_lark),
                "--json",
            ]
        )
        self.assertEqual(rc, 0, err)
        init_res = json.loads(out)
        self.assertTrue(init_res["ok"])
        self.assertTrue(cfg_file.is_file())

        # Second init without --force refuses overwrite
        rc2, _, _ = self._run_cli(["init", "--config", str(cfg_file)])
        self.assertNotEqual(rc2, 0)

        # check --json verifies lark-cli, config, sqlite, nexus health, llm
        rc, out, err = self._run_cli(["check", "--config", str(cfg_file), "--db", str(self.db_path), "--json"])
        self.assertEqual(rc, 0, err)
        report = json.loads(out)
        self.assertTrue(report["ready"])
        self.assertTrue(report["lark_cli"]["available"])
        self.assertIn("0.9.0-mock", report["lark_cli"]["version"])
        self.assertTrue(report["config"]["valid"])
        self.assertEqual(report["config"]["enabled_rules"], 1)
        self.assertTrue(report["sqlite"]["writable"])
        self.assertTrue(report["nexus"]["reachable"])
        self.assertEqual(report["nexus"]["nexus_version"], "0.9.9-test")
        self.assertEqual(report["llm"]["mode"], "rule_only")

    def test_layer1_noise_drop_makes_zero_nexus_http_calls(self) -> None:
        self._write_config()
        cfg = load_config(self.config_path)
        with RadarStore(self.db_path) as store:
            client = NexusClient(cfg.nexus.url, cfg.nexus.resolved_token())
            engine = RadarEngine(cfg, store, client)

            noisy_messages = [
                {"event_id": "ev_n1", "message_id": "om_n1", "chat_id": "oc_pay_group", "sender_id": "ou_1", "sender_type": "user", "content": "收到"},
                {"event_id": "ev_n2", "message_id": "om_n2", "chat_id": "oc_pay_group", "sender_id": "ou_2", "sender_type": "user", "content": "OK!"},
                {"event_id": "ev_n3", "message_id": "om_n3", "chat_id": "oc_pay_group", "sender_id": "ou_3", "sender_type": "user", "content": "+1"},
                {"event_id": "ev_n4", "message_id": "om_n4", "chat_id": "oc_pay_group", "sender_id": "ou_4", "sender_type": "user", "content": "👍👍👌"},
                {"event_id": "ev_n5", "message_id": "om_n5", "chat_id": "oc_pay_group", "sender_id": "ou_5", "sender_type": "user", "content": "@Bob 好的 辛苦了"},
                {"event_id": "ev_n6", "message_id": "om_n6", "chat_id": "oc_pay_group", "sender_id": "ou_mino_bot", "sender_type": "bot", "content": "已提测，请测试"},
                {"event_id": "ev_n7", "message_id": "om_n7", "chat_id": "oc_other_chat", "sender_id": "ou_pm_alice", "sender_type": "user", "content": "新需求：其他群消息"},
            ]
            for ev in noisy_messages:
                res = engine.handle_raw_event(ev)
                if ev["chat_id"] == "oc_other_chat":
                    self.assertEqual(res["status"], "skipped")
                else:
                    self.assertEqual(res["action_status"], "ignored")

            # CRITICAL: Zero HTTP calls to Nexus!
            self.assertEqual(len(self.nexus_state.requests), 0)
            self.assertEqual(store.count_inbox(), 6)

    def test_idempotent_deduplication(self) -> None:
        self._write_config()
        cfg = load_config(self.config_path)
        with RadarStore(self.db_path) as store:
            client = NexusClient(cfg.nexus.url, cfg.nexus.resolved_token())
            engine = RadarEngine(cfg, store, client)

            ev = {
                "event_id": "ev_dup_1",
                "message_id": "om_dup_1",
                "chat_id": "oc_pay_group",
                "sender_id": "ou_pm_alice",
                "sender_name": "Alice",
                "sender_type": "user",
                "content": "【需求宣讲】支付风控升级，PRD文档 https://feishu.cn/docx/prd001",
            }
            first = engine.handle_raw_event(ev)
            self.assertEqual(first["status"], "processed")
            self.assertEqual(first["action_status"], "recorded")
            req_count_after_first = len(self.nexus_state.requests)

            # Same event_id + message_id
            dup1 = engine.handle_raw_event(ev)
            self.assertEqual(dup1["status"], "duplicate")
            self.assertEqual(dup1["inbox_id"], first["inbox_id"])

            # Different event_id, same message_id
            dup2 = engine.handle_raw_event({**ev, "event_id": "ev_dup_2"})
            self.assertEqual(dup2["status"], "duplicate")

            # Same event_id, different message_id
            dup3 = engine.handle_raw_event({**ev, "message_id": "om_dup_2"})
            self.assertEqual(dup3["status"], "duplicate")

            self.assertEqual(len(self.nexus_state.requests), req_count_after_first)
            self.assertEqual(len(self.nexus_state.requirements), 1)
            self.assertEqual(store.count_inbox(), 1)

    def test_multi_role_lifecycle_kickoff_handover_bug_release_bot(self) -> None:
        self._write_config(mode="confirm")
        cfg = load_config(self.config_path)
        with RadarStore(self.db_path) as store:
            client = NexusClient(cfg.nexus.url, cfg.nexus.resolved_token())
            engine = RadarEngine(cfg, store, client)

            # 1. PM PRD kickoff -> auto-creates requirement on Nexus Delivery Board
            pm_res = engine.handle_raw_event(
                {
                    "event_id": "ev_pm_1",
                    "message_id": "om_pm_1",
                    "chat_id": "oc_pay_group",
                    "sender_id": "ou_pm_alice",
                    "sender_name": "Alice",
                    "sender_type": "user",
                    "content": "【需求宣讲】支付风控升级 v2.0，PRD见 https://feishu.cn/docx/risk_v2 请评审",
                }
            )
            self.assertEqual(pm_res["action_status"], "recorded")
            self.assertEqual(pm_res["triage"]["stage_key"], "kickoff")
            req_uid = pm_res["linked_requirement_uid"]
            self.assertTrue(req_uid.startswith("rq_"))
            self.assertEqual(len(self.nexus_state.requirements), 1)
            self.assertEqual(self.nexus_state.requirements[0]["title"], "支付风控升级 v2.0")
            self.assertEqual(self.nexus_state.requirements[0]["source_url"], "https://feishu.cn/docx/risk_v2")

            # 2. RD handover (mode=confirm) -> pending_confirm -> approve --run dispatches POST /fabric/runs
            rd_res = engine.handle_raw_event(
                {
                    "event_id": "ev_rd_1",
                    "message_id": "om_rd_1",
                    "chat_id": "oc_pay_group",
                    "sender_id": "ou_rd_bob",
                    "sender_name": "Bob",
                    "sender_type": "user",
                    "content": f"支付风控升级已提测，commit {SECOND_SHA}，请测试",
                }
            )
            self.assertEqual(rd_res["action_status"], "pending_confirm")
            self.assertEqual(rd_res["triage"]["intent"], "test_request")
            self.assertEqual(rd_res["triage"]["stage_key"], "handover")
            self.assertEqual(rd_res["triage"]["stage_tag"], "testing")
            self.assertEqual(rd_res["linked_requirement_uid"], req_uid)
            self.assertEqual(len(self.nexus_state.fabric_runs), 0)

            approve_res = engine.approve(rd_res["inbox_id"], run=True)
            self.assertEqual(approve_res["action_status"], "dispatched")
            self.assertEqual(approve_res["linked_requirement_uid"], req_uid)
            self.assertTrue(approve_res["linked_run_id"].startswith("frun_"))
            self.assertEqual(len(self.nexus_state.fabric_runs), 1)
            run1 = self.nexus_state.fabric_runs[0]
            self.assertEqual(run1["client_request_id"], "radar-om_rd_1")
            self.assertEqual(run1["requirement_uid"], req_uid)
            self.assertEqual(run1["stage_tag"], "testing")
            self.assertEqual(run1["revision"], SECOND_SHA)
            self.assertEqual(run1["cases"], ["PAY-01", "PAY-02"])
            self.assertTrue(
                any(
                    u["stage_key"] == "handover" and u["status"] == "passed"
                    for u in self.nexus_state.stage_updates
                )
            )

            # 3. QA bug report -> POST /bugs
            qa_res = engine.handle_raw_event(
                {
                    "event_id": "ev_qa_1",
                    "message_id": "om_qa_1",
                    "chat_id": "oc_pay_group",
                    "sender_id": "ou_qa_carol",
                    "sender_name": "Carol",
                    "sender_type": "user",
                    "content": "发现 P1 bug：支付风控升级在弱网下回调报错500 https://meegle.example/bug/99",
                }
            )
            self.assertEqual(qa_res["action_status"], "recorded")
            self.assertEqual(qa_res["triage"]["intent"], "bug_report")
            self.assertEqual(len(self.nexus_state.bugs), 1)
            bug = self.nexus_state.bugs[0]
            self.assertEqual(bug["requirement_uid"], req_uid)
            self.assertEqual(bug["severity"], "P1")
            self.assertEqual(bug["source_message_id"], "om_qa_1")
            self.assertEqual(bug["external_url"], "https://meegle.example/bug/99")

            # 4. ReleaseBot prod publish (even in confirm mode, release_bot_ids triggers auto_run!)
            bot_res = engine.handle_raw_event(
                {
                    "event_id": "ev_rel_1",
                    "message_id": "om_rel_1",
                    "chat_id": "oc_pay_group",
                    "sender_id": "ou_release_bot",
                    "sender_name": "ReleaseBot",
                    "sender_type": "app",
                    "content": "【发布通知】支付风控升级 v2.0.1 已发布线上生产环境，开始线上验证",
                }
            )
            self.assertEqual(bot_res["action_status"], "dispatched")
            self.assertEqual(len(self.nexus_state.fabric_runs), 2)
            run2 = self.nexus_state.fabric_runs[1]
            self.assertEqual(run2["client_request_id"], "radar-om_rel_1")
            self.assertEqual(run2["requirement_uid"], req_uid)
            self.assertEqual(run2["stage_tag"], "prod")
            self.assertEqual(run2["env_name"], "prod")

    def test_watch_source_lark_cli_subprocess_both_envelope_formats(self) -> None:
        # Mix flat lark-cli output AND raw Feishu v2 envelope
        raw_v2_event = {
            "schema": "2.0",
            "header": {"event_id": "ev_v2_1", "event_type": "im.message.receive_v1"},
            "event": {
                "sender": {"sender_id": {"open_id": "ou_pm_alice"}, "sender_type": "user"},
                "message": {
                    "message_id": "om_v2_1",
                    "chat_id": "oc_pay_group",
                    "chat_type": "group",
                    "message_type": "text",
                    "content": json.dumps({"text": "@_user_1 新需求：会员积分兑换，PRD见 https://feishu.cn/docx/pts1"}),
                    "mentions": [{"key": "@_user_1", "name": "所有人"}],
                },
            },
        }
        flat_lark_event = {
            "event_id": "ev_flat_2",
            "message_id": "om_flat_2",
            "chat_id": "oc_pay_group",
            "chat_type": "group",
            "sender_id": "ou_rd_bob",
            "sender_type": "user",
            "message_type": "text",
            "content": "会员积分兑换已提测，请测试",
        }
        fake_lark = _make_fake_lark_cli(self.root, [raw_v2_event, flat_lark_event])
        self._write_config(mode="confirm", lark_command=str(fake_lark))

        rc, out, err = self._run_cli(
            [
                "watch",
                "--config",
                str(self.config_path),
                "--db",
                str(self.db_path),
                "--source",
                "lark-cli",
                "--max-events",
                "2",
                "--json",
            ]
        )
        self.assertEqual(rc, 0, err)
        lines = [json.loads(line) for line in out.strip().splitlines() if line.strip()]
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0]["action_status"], "recorded")
        self.assertEqual(lines[0]["triage"]["stage_key"], "kickoff")
        self.assertEqual(lines[1]["action_status"], "pending_confirm")
        self.assertEqual(lines[1]["triage"]["stage_key"], "handover")
        self.assertEqual(lines[1]["linked_requirement_uid"], lines[0]["linked_requirement_uid"])

    def test_watch_stdin_inbox_approve_and_dismiss_cli_flows(self) -> None:
        self._write_config(mode="confirm")
        stdin_events = [
            {
                "event_id": "ev_st_1",
                "message_id": "om_st_1",
                "chat_id": "oc_pay_group",
                "sender_id": "ou_pm_alice",
                "sender_type": "user",
                "content": "新需求：优惠券核销，PRD https://feishu.cn/docx/coupon",
            },
            {
                "event_id": "ev_st_2",
                "message_id": "om_st_2",
                "chat_id": "oc_pay_group",
                "sender_id": "ou_rd_bob",
                "sender_type": "user",
                "content": "优惠券核销已提测，请测试",
            },
            {
                "event_id": "ev_st_3",
                "message_id": "om_st_3",
                "chat_id": "oc_pay_group",
                "sender_id": "ou_rd_bob",
                "sender_type": "user",
                "content": "优惠券核销修复完成，请复测",
            },
        ]
        ndjson = "\n".join(json.dumps(e, ensure_ascii=False) for e in stdin_events) + "\n"
        rc, out, err = self._run_cli(
            [
                "watch",
                "--config",
                str(self.config_path),
                "--db",
                str(self.db_path),
                "--source",
                "stdin",
            ],
            stdin_text=ndjson,
        )
        self.assertEqual(rc, 0, err)
        self.assertIn("mino-radar approve", out)

        # Inspect pending_confirm via `inbox --json`
        rc, out, err = self._run_cli(
            ["inbox", "--db", str(self.db_path), "--status", "pending_confirm", "--json"]
        )
        self.assertEqual(rc, 0, err)
        inbox = json.loads(out)
        self.assertEqual(inbox["count"], 2)
        pending_ids = sorted(item["id"] for item in inbox["items"])

        # Approve first pending with --run
        rc, out, err = self._run_cli(
            [
                "approve",
                str(pending_ids[0]),
                "--run",
                "--config",
                str(self.config_path),
                "--db",
                str(self.db_path),
                "--json",
            ]
        )
        self.assertEqual(rc, 0, err)
        approved = json.loads(out)
        self.assertTrue(approved["ok"])
        self.assertEqual(approved["action_status"], "dispatched")
        self.assertTrue(approved["linked_run_id"].startswith("frun_"))

        # Dismiss second pending (0 extra Nexus calls)
        before_dismiss = len(self.nexus_state.requests)
        rc, out, err = self._run_cli(
            ["dismiss", str(pending_ids[1]), "--db", str(self.db_path), "--json"]
        )
        self.assertEqual(rc, 0, err)
        dismissed = json.loads(out)
        self.assertEqual(dismissed["action_status"], "dismissed")
        self.assertEqual(len(self.nexus_state.requests), before_dismiss)

    def test_all_10_stages_and_llm_fallback(self) -> None:
        active_reqs = [{"uid": "rq_0001", "id": "REQ-1", "title": "支付风控升级", "completed": False}]
        cases = [
            ("支付风控升级技术评审已通过", "stage_signal", "tech_review", "passed"),
            ("支付风控升级测试用例已生成并评审通过", "stage_signal", "case_ready", "passed"),
            ("支付风控升级冒烟不通过，提测打回，登录接口500", "stage_signal", "handover", "blocked"),
            ("请跑一下支付风控升级的核心回归用例", "test_request", "testing", ""),
            ("支付风控升级首轮测试结果已同步，全部通过", "stage_signal", "result_review", "passed"),
            ("所有缺陷验证通过，bug已清零", "stage_signal", "bug_verify", "passed"),
            ("回调问题已修复，请复测补测", "test_request", "retest", ""),
            ("支付风控升级测试报告已出，0个阻塞bug，建议发布", "stage_signal", "report", "passed"),
            ("支付风控升级已发预发环境，请做预发回归", "test_request", "release_verify", ""),
            ("今天下午茶喝什么奶茶好呢", "noise", "", ""),
        ]
        for text, expected_intent, expected_stage, expected_status in cases:
            with self.subTest(text=text):
                tri = rule_based_triage(text, active_requirements=active_reqs)
                self.assertEqual(tri["intent"], expected_intent)
                self.assertEqual(tri["stage_key"], expected_stage)
                if expected_status:
                    self.assertEqual(tri["stage_status"], expected_status)

        # Verify interactive card text extraction in parse_feishu_event
        card_event = {
            "event_id": "ev_card_1",
            "message_id": "om_card_1",
            "chat_id": "oc_pay_group",
            "sender_id": "ou_release_bot",
            "sender_type": "app",
            "message_type": "interactive",
            "content": json.dumps(
                {
                    "header": {"title": {"tag": "plain_text", "content": "发布成功通知"}},
                    "elements": [{"tag": "div", "text": {"tag": "lark_md", "content": "支付风控升级 已发布线上 v2.1.0"}}],
                },
                ensure_ascii=False,
            ),
        }
        parsed = parse_feishu_event(card_event)
        assert parsed is not None
        self.assertIn("发布成功通知", parsed["raw_text"])
        self.assertIn("已发布线上", parsed["raw_text"])

        # Verify LLM mode calls local OpenAI-compatible server
        cfg_ok = LlmConfig(base_url=f"{self.nexus_url}/v1", api_key="sk-local", model="gpt-4o-mini", timeout_sec=5)
        prefilter = deterministic_prefilter(
            {"sender_id": "ou_rd", "sender_type": "user", "raw_text": "大家看下方案，我觉得可以定稿了"},
            parse_config_dict({"watch_rules": [{"id": "r1", "project_id": "p1", "chat_id": "c1"}]}).watch_rules[0],
        )
        tri_llm = classify_message(
            "大家看下方案，我觉得可以定稿了",
            prefilter=prefilter,
            active_requirements=active_reqs,
            llm_config=cfg_ok,
        )
        self.assertEqual(tri_llm["source"], "llm")
        self.assertEqual(tri_llm["stage_key"], "tech_review")

        # Verify LLM error falls back seamlessly to deterministic rule classifier
        cfg_fail = LlmConfig(base_url=f"{self.nexus_url}/v1-fail", api_key="sk-local", model="gpt-4o-mini", timeout_sec=5)
        tri_fb = classify_message(
            "支付风控升级已提测，请测试",
            prefilter=prefilter,
            active_requirements=active_reqs,
            llm_config=cfg_fail,
        )
        self.assertEqual(tri_fb["source"], "rule")
        self.assertEqual(tri_fb["stage_key"], "handover")

    def test_auto_run_mode_board_cache_and_lark_reconnect(self) -> None:
        # 1. Board cache (60s TTL) avoids redundant GET /delivery-board calls
        self._write_config(mode="auto_run")
        cfg = load_config(self.config_path)
        client = NexusClient(cfg.nexus.url, cfg.nexus.resolved_token(), board_cache_ttl=60.0)
        client.get_delivery_board("proj_pay")
        client.get_delivery_board("proj_pay")
        get_board_calls = [
            r for r in self.nexus_state.requests
            if r["method"] == "GET" and r["path"] == "/delivery-board/projects/proj_pay"
        ]
        self.assertEqual(len(get_board_calls), 1)

        # 2. auto_run mode automatically dispatches POST /fabric/runs on handover without manual approve
        with RadarStore(self.db_path) as store:
            engine = RadarEngine(cfg, store, client)
            pm = engine.handle_raw_event(
                {
                    "event_id": "ev_ar_1",
                    "message_id": "om_ar_1",
                    "chat_id": "oc_pay_group",
                    "sender_id": "ou_pm_alice",
                    "sender_type": "user",
                    "content": "新需求：清结算对账，PRD https://feishu.cn/docx/settle",
                }
            )
            req_uid = pm["linked_requirement_uid"]
            rd = engine.handle_raw_event(
                {
                    "event_id": "ev_ar_2",
                    "message_id": "om_ar_2",
                    "chat_id": "oc_pay_group",
                    "sender_id": "ou_rd_bob",
                    "sender_type": "user",
                    "content": "清结算对账已提测，请测试",
                }
            )
            self.assertEqual(rd["action_status"], "dispatched")
            self.assertEqual(rd["linked_requirement_uid"], req_uid)
            self.assertTrue(rd["linked_run_id"].startswith("frun_"))
            self.assertEqual(self.nexus_state.fabric_runs[-1]["stage_tag"], "testing")

        # 3. iter_lark_cli_events reconnects after transient failure (rc=4) and delivers next event
        counter_file = self.root / "flaky_count.txt"
        flaky_script = self.root / "flaky-lark-cli"
        flaky_script.write_text(
            f"""#!{sys.executable}
import json, sys
from pathlib import Path

counter = Path({str(counter_file)!r})
n = int(counter.read_text()) if counter.exists() else 0
n += 1
counter.write_text(str(n))

print("[event] ready event_key=im.message.receive_v1", file=sys.stderr, flush=True)
if n == 1:
    print('{{"ok":false,"error":{{"type":"network","message":"transient drop"}}}}', file=sys.stderr, flush=True)
    sys.exit(4)
print(json.dumps({{
    "event_id": "ev_reconn_1",
    "message_id": "om_reconn_1",
    "chat_id": "oc_pay_group",
    "sender_id": "ou_pm_alice",
    "sender_type": "user",
    "content": "重连后消息收到测试"
}}), flush=True)
print("[event] exited — received 1 event(s) in 0.01s (reason: limit)", file=sys.stderr, flush=True)
sys.exit(0)
""",
            encoding="utf-8",
        )
        flaky_script.chmod(flaky_script.stat().st_mode | stat.S_IXUSR)

        from mino_radar.lark_stream import iter_lark_cli_events

        statuses: list[str] = []
        evts = list(
            iter_lark_cli_events(
                str(flaky_script),
                max_events=1,
                reconnect_backoff=(0.05,),
                on_status=statuses.append,
            )
        )
        self.assertEqual(len(evts), 1)
        self.assertEqual(evts[0]["message_id"], "om_reconn_1")
        self.assertTrue(any("reconnecting" in s for s in statuses))


if __name__ == "__main__":
    unittest.main()
