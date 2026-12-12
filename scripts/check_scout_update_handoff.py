#!/usr/bin/env python3
"""Cross-repository fixed-update handoff; real codecs, handlers and stores, no socket or installer."""
import asyncio
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch


NODE, OWNER, OP = "fixture", "fixture-owner", "fixed-handoff-before-send"
PARAMS = dict(build_id="fixture-target", action="update", release_tag="fixed-tag", rollback_of="",
              wait_seconds=60, reason="contract")
CRASH_EXIT = 75


async def crash_during_submit(root, generation):
    import mino_nexus.startup
    from mino_nexus.core.database import DB_PATH
    from mino_nexus.resources import node_registry, scout_updates as updates

    assert DB_PATH.parent.resolve() == (root / "nexus").resolve()
    registry = node_registry.NodeRegistry()
    live = SimpleNamespace(node_id=NODE, owner_user_id=OWNER, alive=True, draining=False,
        scout_process_generation=generation, node_connection_generation="before-redeploy",
        runtime_capabilities=[{"id": "node.update", "contract_version": 1}])
    registry._nodes[NODE] = live

    async def cut_before_send(target, action, opid, params):
        assert target is live and (action, opid, params) == ("submit", OP, PARAMS)
        os._exit(CRASH_EXIT)  # No finally blocks, DB disposal, or outbound install.

    with patch.object(node_registry, "get_registry", return_value=registry), \
         patch.object(updates, "_send", new=cut_before_send):
        updates.request(NODE, OWNER, OP, PARAMS)
        await updates.tick(OP)
    raise AssertionError("writer did not reach the post-commit, pre-send boundary")


async def check(root):
    import mino_nexus.startup
    from mino_nexus.core import protocol as nexus
    from mino_nexus.core.database import DB_PATH, session_scope
    from mino_nexus.models.scout_update import ScoutUpdate
    from mino_nexus.resources import node_registry, scout_updates as updates
    from mino_scout.config import config_dir
    from mino_scout.core import ScoutCore
    from mino_scout.runtime.input_contract import runtime_input_capabilities
    from mino_scout.server_comm import protocol as scout
    from mino_scout.server_comm.transport.node import NodeTransport, _result_from_event
    from mino_scout.tools.update import fixed_update

    assert root.resolve() in DB_PATH.resolve().parents and root.resolve() in config_dir().resolve().parents
    node, owner, op, params = NODE, OWNER, OP, PARAMS
    baseline = dict(build_id="fixture-baseline", source_commit="1" * 40, dirty=False)
    with patch.object(fixed_update, "loaded_build", return_value=baseline):
        core = ScoutCore({}, node_id=node)
    core.binding_guard.set_connection("fixture-connection")
    actions = []
    transport = object.__new__(NodeTransport)
    transport.core, transport._build_identity, transport._ws = core, baseline, object()
    results = []

    async def reply(kind, payload, *, reply_to):
        env = scout.Envelope(kind, "reply", "", payload, reply_to=reply_to)
        results.append(nexus.loads(scout.dumps(env)).payload)

    transport._send = reply

    async def send(kind, payload, **_):
        actions.append(payload.params["action"])
        env = scout.loads(nexus.dumps(nexus.Envelope(kind, "request", "", payload)))
        event = core.execute(env.payload)
        await transport._reply_result(env, _result_from_event(env.payload, event))
        return results.pop()

    registry = node_registry.NodeRegistry()
    live = SimpleNamespace(node_id=node, owner_user_id=owner, alive=True, draining=False, send=send,
        scout_process_generation=core.binding_guard.process_generation, node_connection_generation="fixture-connection",
        runtime_capabilities=runtime_input_capabilities())
    registry._nodes[node] = live
    with patch.object(node_registry, "get_registry", return_value=registry), \
         patch.object(fixed_update, "submit", side_effect=AssertionError("installation was replayed")) as install:
        writer = subprocess.run([sys.executable, "-B", __file__, "--crash-writer", str(root),
                                 live.scout_process_generation], timeout=20, check=False)
        assert writer.returncode == CRASH_EXIT, writer.returncode
        handoff = updates.get(node, op, owner=owner)
        assert handoff["state"] == "installing" and handoff["dispatched_at"] and handoff["update_hold"]
        assert not fixed_update.read(op)
        await updates.tick(op)
        pending = updates.get(node, op, owner=owner)
        assert pending["can_reconcile_unstarted"] and pending["update_hold"] and not fixed_update.read(op)

        # A pre-upgrade needs_operator row has no structured missing-receipt reason.
        with session_scope(immediate=True) as db:
            row = db.get(ScoutUpdate, op)
            row.result = {k: v for k, v in row.result.items() if k != "reason_code"}
        assert not updates.get(node, op, owner=owner)["can_reconcile_unstarted"]
        await updates.reconcile_operator_receipt(node, op, owner)
        assert updates.get(node, op, owner=owner)["can_reconcile_unstarted"] and not fixed_update.read(op)

        # Force a connection replacement after Scout signed the fence but before
        # the Nexus writer committed it. The stale result must not release a slot.
        persist = updates._persist_reply
        successor = SimpleNamespace(**{**vars(live), "node_connection_generation": "next-connection"})

        def replace_before_commit(*args):
            registry._nodes[node] = successor
            persist(*args)

        with patch.object(updates, "_persist_reply", side_effect=replace_before_commit):
            pending = await updates.reconcile_unstarted(node, op, owner)
            assert pending["state"] == "needs_operator" and pending["update_hold"]
        core.binding_guard.set_connection(successor.node_connection_generation)
        await updates.reconcile_operator_receipt(node, op, owner)
        final = updates.get(node, op, owner=owner)
        assert actions == ["status", "status", "fence_unstarted", "status"]
        assert final["state"] == "failed" and not final["update_hold"] and not final["running_version_verified"]
        assert final["result"]["phase"] == "unstarted_fenced" and final["result"]["execution_started"] == "no"
        assert fixed_update.read(op)["params"] == {k: params[k] for k in ("build_id", "action", "rollback_of", "release_tag")}
        late = await updates._exchange(successor, "submit", op, params)
        assert late["state"] == "failed" and late["phase"] == "unstarted_fenced"
        assert not results
        install.assert_not_called()
    print("PASS: abrupt Nexus writer exit after commit, successor recovery, legacy receipt refresh, retired socket rejection, wire-verified durable fence, late submit veto; zero installations")


if __name__ == "__main__":
    parent = Path(__file__).resolve().parents[2]
    sys.path[:0] = [str(parent / name) for name in ("MinoNexus", "MinoScout")]
    if len(sys.argv) == 4 and sys.argv[1] == "--crash-writer":
        asyncio.run(crash_during_submit(Path(sys.argv[2]), sys.argv[3]))
        raise SystemExit(1)
    with TemporaryDirectory(prefix="mino-update-contract-") as folder:
        root = Path(folder)
        os.environ.update(HOME=folder, MINO_NEXUS_DATA_DIR=str(root / "nexus"),
                          MINO_NEXUS_DEV_DATA_DIR=str(root / "nexus"), MINO_SCOUT_HOME=str(root / "scout"),
                          MINO_SCOUT_DEV_HOME=str(root / "scout"), MINO_NEXUS_MDNS="0")
        asyncio.run(check(root))
