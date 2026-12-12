#!/usr/bin/env python3
"""Scout ↔ Nexus slot receipt and restart contract; run with MinoNexus/.venv/bin/python."""
import asyncio
from dataclasses import replace
import json
import os
from pathlib import Path
import sys
import sysconfig
import tempfile
import threading
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4


async def check(directory):
    repos = Path(__file__).resolve().parents[2]
    sys.path[:0] = [str(repos / "MinoNexus"), str(repos / "MinoScout")]
    # CI installs both wheels together. Local siblings keep separate Python environments.
    scout_env = repos / "MinoScout" / ".venv"
    if scout_env.is_dir():
        sys.path.append(sysconfig.get_path("platlib", vars={"base": str(scout_env), "platbase": str(scout_env)}))
    import mino_nexus.startup  # registers the disposable database bootstrap
    from pydantic import ValidationError
    from mino_nexus.api.rCaseRunner import RunRequest
    from mino_nexus.api.rForward import forward_resolve, RouterBody
    from mino_nexus.resources import node_forward
    from mino_nexus.api.ws.node import NodeConnection
    from mino_nexus.core import protocol as N
    from mino_nexus.core.database import DB_PATH
    from mino_nexus.platform.identity import execution_user
    from mino_nexus.resources.device_targets import select
    from mino_nexus.resources.ui_devices import ui_devices
    from mino_nexus.resources.node_registry import NodeRegistry, get_registry
    from mino_nexus.resources.scout_transport_owner import is_physical_record
    from mino_scout import service
    from mino_scout.runtime import slot
    from mino_scout.runtime.records import RecordStore
    from mino_scout.server_comm import protocol as S
    from mino_scout.server_comm.transport.node import NodeTransport

    assert DB_PATH.parent == directory / "nexus"
    assert slot.slot_status_file().is_relative_to(directory / "scout")
    node_id, sn = slot.slot_node_id(), "android-slot-fixture"

    class Socket:
        def __init__(self):
            self.frames = asyncio.Queue()

        async def send_text(self, raw):
            await self.frames.put(raw)

    sock = Socket()
    conn = NodeConnection(sock)
    conn.node_id = node_id
    reg = get_registry()
    registration = N.Register(node_id=node_id, token="fixture", platform="", host={"os": "linux"},
        platform_contract_version=1, runtime_capabilities=[], scout_version="fixture", slot_managed=True,
        slot_generation=1, host_instance_id="vm-a", scout_process_generation="p", node_state="online",
        devices=[N.DeviceManifest(sn=sn, platform="android", device_kind="virtual_slot",
                                 channels={"adb": "connected"}, pool_tags=["virtual", "android"]),
                 N.DeviceManifest(sn="z-idle-slot", platform="android", device_kind="virtual_slot",
                                 channels={"adb": "connected"}, pool_tags=["virtual", "android"]),
                 N.DeviceManifest(sn="0-physical-phone", platform="android",
                                 channels={"adb": "connected"}, pool_tags=["android"])])
    owner = "owner1"
    live, _ = reg.register_connection(registration, conn.request, owner_user_id=owner)
    assert not reg.resolve_pool(["virtual"], owner_user_id=owner)
    assert reg.resolve(sn)[0] is None and reg.resolve_inflight(sn)[0] is live
    def lookup():
        return node_forward.resolve_sync(sn=sn, user_id=owner)
    assert lookup()["blocking_code"] == "slot_state_unconfirmed"
    assert not (await forward_resolve(RouterBody(sn=sn), {"user_id": owner}))["data"]["dispatch_ready"]
    assert not reg.resolve_pool(["virtual"], owner_user_id="owner2")
    assert not is_physical_record({"sn": sn, "platform": "android"}, live)
    assert not is_physical_record({"sn": sn, "platform": "android"})
    assert is_physical_record({"sn": "0-physical-phone", "platform": "android"}, live)
    with execution_user("owner2"):
        assert [device["sn"] for device in ui_devices()] == ["0-physical-phone"]

    service.write_pid()
    transport = object.__new__(NodeTransport)
    transport._slot_state_seq, transport._slot_state_ack = 0, None
    records = RecordStore(directory / "shards")
    transport.core = SimpleNamespace(node_id=node_id, binding_guard=SimpleNamespace(process_generation="p",
        connection_generation=live.node_connection_generation),
        _script_records=SimpleNamespace(lock=threading.RLock(), _admitting={}, _entering_submissions=0,
                                       jobs={}, store=records), _lock=threading.RLock(),
        _update_busy_detail=lambda _: None, _update_io=0, _update_busy=False)
    captured = []

    async def wire(kind, request, *, timeout):
        frame = S.Envelope(type=kind, msg_id=uuid4().hex, ts="", payload=request)
        captured.append(request)
        await conn.on_text(json.dumps(S.dumps(frame)))
        reply = S.loads(json.loads(await asyncio.wait_for(sock.frames.get(), timeout)))
        assert reply.reply_to == frame.msg_id and reply.type == S.MsgType.RESULT
        return reply

    transport._request = wire

    def heartbeat(state, session=live):
        return N.Heartbeat(node_id=node_id, uptime_sec=1, slot_generation=session.slot_generation,
            slot_managed=True, host_instance_id=session.host_instance_id, executors=[], executor_snapshot_version=1,
            platform_contract_version=1, runtime_capabilities=[], node_state=state,
            node_connection_generation=session.node_connection_generation)

    async def beat(state):
        await transport._confirmed_slot_status(heartbeat(state), [])
        assert slot.read_slot_status()["registered"]

    reg.heartbeat(heartbeat("online"), send=conn.request)
    assert not lookup()["dispatch_ready"]  # A heartbeat is not the slot receipt.
    await beat("online")
    assert reg.resolve_pool(["virtual"], owner_user_id=owner)[0]["sn"] == sn
    assert lookup()["dispatch_ready"]
    live.device_workload = [N.DeviceWorkload(sn=sn, run_id="busy")]
    with execution_user(owner):
        assert select(None, [], pool_tags=["android"])[0] == ["z-idle-slot"]
    slot.request_drain(drain_request_id="request-a")
    await beat("draining")
    drain = captured[-1]
    assert slot.wait_for_drain(timeout_sec=0, drain_request_id="request-a")["drained"]
    reg.heartbeat(heartbeat("online"), send=conn.request)  # delayed heartbeat before drain
    assert reg.resolve(sn)[0] is None and reg.resolve_inflight(sn)[0] is live
    from mino_nexus.runtime.run_context import build_run_context
    assert build_run_context(sn, inflight=True).node_id == node_id
    assert lookup()["blocking_code"] == "node_draining"
    try:
        node_forward.resolve_target("", node_id)
    except node_forward.ForwardError as error:
        assert error.status == 409
    else:
        raise AssertionError("node-id-only call permitted new work on a draining slot")
    assert node_forward.resolve_target("", node_id, allow_draining=True)[0] is live
    unrelated = replace(drain, params={**drain.params, "drain_request_id": "wrong", "node_state": "online",
                                        "state_seq": drain.params["state_seq"] + 1})
    rejected = (await wire(S.MsgType.EXECUTE, unrelated, timeout=2)).payload
    assert rejected.error == "slot_drain_request_mismatch" and live.draining
    # A delayed duplicate receipt cannot undo a later resume.
    pending = asyncio.create_task(asyncio.to_thread(slot.resume_slot, drain_request_id="request-a", timeout_sec=4))
    async with asyncio.timeout(2):
        while slot.is_draining():
            await asyncio.sleep(.01)
    await beat("online")
    assert (await pending)["resumed"] and reg.resolve(sn)[0] is live
    stale = (await wire(S.MsgType.EXECUTE, drain, timeout=2)).payload
    assert stale.status == S.EventStatus.FAIL and stale.error == "slot_state_stale" and not live.draining
    original = live.devices[sn]
    reg.heartbeat(replace(heartbeat("online"), device_delta=[replace(original, channels={"adb":"disconnected"})]),
                  send=conn.request)
    assert reg.resolve(sn)[0] is None and lookup()["blocking_code"] == "channel_offline"
    reg.heartbeat(replace(heartbeat("online"), device_delta=[original]), send=conn.request)
    assert lookup()["dispatch_ready"]
    service.clear_pid()

    next_reg = replace(registration, host_instance_id="vm-b", slot_generation=2)
    with patch("mino_nexus.resources.device_app_session_store.mark_sessions_stale_for_sns", side_effect=OSError):
        new, _ = reg.register_connection(next_reg, lambda *a: None, owner_user_id=owner)
    assert not conn._scope_matches(conn._binding(live))
    assert sn in new.pending_stale_sns and reg.resolve(sn)[0] is None
    restarted = NodeRegistry()
    def refused(candidate, reason):
        try:
            restarted.register_connection(candidate, conn.request, owner_user_id=owner)
        except PermissionError as error:
            assert str(error) == reason, error
        else:
            raise AssertionError("stale registration accepted")

    refused(registration, "slot_generation_stale")
    refused(replace(next_reg, host_instance_id="vm-c"), "slot_instance_conflict")
    refused(replace(next_reg, slot_generation=0, slot_managed=False), "slot_managed_required")
    try:
        live.persist_snapshot()
    except PermissionError as error:
        assert str(error) == "slot_generation_stale"
    else:
        raise AssertionError("a delayed snapshot lowered the durable generation")
    recovered, _ = restarted.register_connection(next_reg, conn.request, owner_user_id=owner)
    assert not recovered.pending_stale_sns and restarted.resolve(sn)[0] is None
    assert restarted.resolve_inflight(sn)[0] is recovered  # new socket requires a new readiness ACK
    for args in ({"sn": sn}, {"sns": [sn]}):
        try:
            RunRequest(pool_tags=["android"], **args)
        except ValidationError as error:
            assert "互斥" in str(error)
        else:
            raise AssertionError("mixed pool and pinned target accepted")
    assert RunRequest(pool_tags=["android"]).sn == ""
    print("PASS: Scout/Nexus wire receipts, drain/resume ordering, virtual Android ownership,"
          " fail-closed invalidation, disk-backed generation fence and pool input contract")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="mino-slot-contract-") as tmp:
        root = Path(tmp).resolve()
        os.environ.update(HOME=tmp, MINO_NEXUS_DATA_DIR=str(root/"nexus"), MINO_NEXUS_DEV_DATA_DIR=str(root/"nexus"),
            MINO_SCOUT_HOME=str(root/"scout"), MINO_SCOUT_DEV_HOME=str(root/"scout"), MINO_NEXUS_MDNS="0",
            MINO_SLOT_NODE_ID="abcd000000000001", MINO_HOST_INSTANCE_ID="vm-a", MINO_SLOT_GENERATION="1",
            MINO_SLOT_ROLE="active")
        asyncio.run(check(root))
