"""Local development smoke: real Git/Chromium/SQLite; simulated node catalog and wire."""

import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

base = Path(__file__).resolve().parents[3]
repo = base / "zhw_qa_hi3d"
sha = "13c89c1221fbdba3b6cdef84ba36b3365e745eba"
os.environ.update(MINO_PW_HOME=str(repo / "native"), MINO_PW_REVISION=sha)


def scout(path):
    sys.path.insert(0, str(base / "MinoScout"))
    from multiprocessing import get_context

    from mino_scout.runtime.records import RecordStore
    from mino_scout.runtime.worker_stop import WorkerTree
    from mino_scout.runtime.worker_stop import stopped as tree_stopped
    from mino_scout.server_comm import protocol as p
    from mino_scout.server_comm.script_records import _worker_bound

    raw = json.loads(path.read_text())
    payload = p.load_script_run(raw)
    store = RecordStore(path.parent / "records")
    ids = payload.task_id, payload.attempt_id
    store.create(*ids, dict(raw, node_id="fixturescout"), sha)
    ctx = get_context("spawn")
    r, w = ctx.Pipe()
    launch = ctx.Event()
    connected = ctx.Event()
    connected.set()
    req = dict(
        run_id=payload.run_id, sn=payload.sn, step_idx=-1, capability_id="script.submit", platform="web"
    )
    args = (store.root, raw, req, w, ctx.Event(), connected, ctx.Event(), ctx.Event(), launch)
    worker = ctx.Process(target=_worker_bound, args=args)
    worker.start()
    tree = WorkerTree(worker.pid)
    launch.set()
    while not r.poll(0.1):
        tree.capture()
        assert worker.is_alive()
    message = r.recv()
    if message["kind"] == "call":
        assert message["request"]["capability_id"] == "script.lease"
        path.with_suffix(".request").write_text(json.dumps(message["request"]))
        for _ in range(80):
            if path.with_suffix(".response").exists():
                break
            time.sleep(0.05)
        reply = json.loads(path.with_suffix(".response").read_text())
        r.send(dict(callback_request_id=message["callback_request_id"], reply=reply))
        while not r.poll(0.1):
            tree.capture()
            if not worker.is_alive():
                raise RuntimeError("worker stopped")
        message = r.recv()
    result = message["outcome"]
    worker.join(5)
    proof = tree.terminate(worker)
    result["execution_stopped"] = tree_stopped(proof)
    print("Worker", result.get("summary"), result.get("execution_stopped"), flush=True)
    path.write_text(json.dumps(store.finish(*ids, result), ensure_ascii=False))


def serve(folder):
    import uvicorn

    sys.path.insert(0, str(base / "MinoNexus"))
    os.environ.update(
        MINO_NEXUS_DATA_DIR=folder,
        MINO_NEXUS_DEV_DATA_DIR=folder,
        MINO_SCOUT_HOME=folder,
        MINO_SCOUT_DEV_HOME=folder,
    )
    from mino_nexus.app import app
    from mino_nexus.casework import run_store
    from mino_nexus.core import protocol as p
    from mino_nexus.core.database import session_scope
    from mino_nexus.loop import scout_record_tasks as jobs
    from mino_nexus.models.auth import User
    from mino_nexus.models.project import App, Project
    from mino_nexus.platform.auth_store import _hash_password
    from mino_nexus.platform.identity import execution_user
    from mino_nexus.resources import scout_record_store as records

    owner, pid, aid, sn = "fixtureowner", "hi3d", "overseas", "webfixture"
    url = "http://hitem3d-test.mathmagical.cn"
    preset = dict(
        app_id=aid,
        project_id=pid,
        env_surface="shop",
        sn=sn,
        repo_url=str(repo),
        base_url=url,
        case_id="SM-05",
        revision=sha,
        lock_sha256="1966e36e2d0e50d2e9b032b78cd9ec28c5ebd57b549523b42bdaaaa5bb56ff04",
        source_id="custom-trade-phase-3",
        source_sha256="1eee6941d0ab29d65ce2f7ab8c20911aaddf5ea2d3231566f86b26e18b02bae1",
    )
    os.environ["MINO_NATIVE_WEB_JSON"] = json.dumps(preset)
    with session_scope() as db:
        db.add_all(
            [
                User(
                    user_id=owner,
                    username=owner,
                    password_hash=_hash_password(os.environ["FIXTURE_PASSWORD"]),
                ),
                Project(id=pid, name=pid, created_by=owner),
                App(id=aid, project_id=pid, name=aid, platforms="web"),
            ]
        )
    node = NS(
        node_id="fixturescout",
        record_api_version=1,
        device_workload=[],
        owner_user_id=owner,
        devices={sn: NS(platform="web", channels={}, device_kind="virtual", sn=sn, model="Chromium")},
        runtime_capabilities=[
            dict(
                id="web.capabilities",
                executor="playwright",
                platform="web",
                contract_version=1,
                features=list(p.WEB_CAPABILITIES),
            ),
            dict(id="case.execution", contract_version=1, features=["native_playwright_ts_v1"]),
        ],
    )

    def mock(name, **args):
        patch("mino_nexus." + name, **args).start()

    mock(
        "resources.node_registry.get_registry",
        return_value=NS(resolve=lambda _: (node, ""), get_node=lambda _: node),
    )
    mock("resources.access_scope.require_owned_device")
    mock("api.native_web.require_owned_device")
    mock("resources.app_automation.get_automation_config", return_value={"env_profile": "test"})
    mock("resources.repo_apps.has_app", return_value=True)
    mock("resources.project_store.project_env", return_value={"environments": [{"key": "test"}]})
    mock(
        "resources.device_targets.select",
        return_value=(
            [sn],
            {sn: dict(platform="web", target_platform="web", target_surface="shop", target_package=url)},
        ),
    )
    mock("resources.device_targets.bind_targets", side_effect=lambda app, targets, **kw: targets)
    mock("casework.script_workspace.get_repo", return_value=dict(url=str(repo)))

    def wait(row):
        path = Path(folder) / (row["task_id"] + ".json")
        path.write_text(json.dumps(row["payload"]))
        from dataclasses import asdict

        from mino_nexus.loop.script_callback import handle

        proc = subprocess.Popen([os.environ["SPY"], __file__, "scout", str(path)])
        for _ in range(200):
            if path.with_suffix(".request").exists() or proc.poll() is not None:
                break
            time.sleep(0.05)
        request = p.Execute(**json.loads(path.with_suffix(".request").read_text()))
        result = handle(node.node_id, request)
        print("lease", result.status, result.error, result.summary, flush=True)
        path.with_suffix(".response").write_text(json.dumps(asdict(result)))
        if proc.wait(timeout=135):
            raise RuntimeError("Scout worker failed")
        receipt = json.loads(path.read_text())
        saved = records.receive(node.node_id, receipt)
        return jobs._attempt_result(saved)

    mock("loop.scout_record_tasks.wait_attempt", side_effect=wait)

    async def chunks(record, cap, params, **kw):
        assert cap == "record.artifact"
        import asyncio

        raw = await asyncio.to_thread(
            subprocess.check_output,
            [
                os.environ["SPY"],
                __file__,
                "read",
                folder,
                record["task_id"],
                record["attempt_id"],
                json.dumps(params),
            ],
        )
        return json.loads(raw)

    mock("loop.scout_record_proxy._request_async", side_effect=chunks)
    seen = set()

    def tick():
        with execution_user(owner):
            while True:
                time.sleep(0.4)
                try:
                    for doc in run_store.list_runs(app_id=aid, limit=5):
                        rid = doc["run_id"]
                        if rid in seen:
                            continue
                        seen.add(rid)
                        doc = run_store.get(rid)
                        print("dispatch", rid, flush=True)
                        from mino_nexus.loop.run_reconciler import reconcile_now

                        for _ in range(4):
                            reconcile_now(rid)
                            doc = run_store.get(rid)
                            if not run_store.task_is_live(doc):
                                break
                            time.sleep(0.5)
                        print("end", doc["status"], doc.get("error"), doc["cases"][0].get("summary"))
                except Exception:
                    traceback.print_exc()

    threading.Thread(target=tick, daemon=True).start()
    print("fixture", folder, flush=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, lifespan="off", log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        if not server.started:
            raise RuntimeError("isolated Nexus failed to start")
        try:
            review(folder, sock.getsockname()[1])
        finally:
            server.should_exit = True
            thread.join(timeout=10)


def review(folder, port):
    cc = base / "cc-mobile"
    binary = Path(folder) / "review"
    # Go internal imports require the build source under the CCG module.
    with tempfile.TemporaryDirectory(dir=cc, prefix="sm05-review-") as temp:
        entry = Path(temp) / "review.go"
        entry.write_text(GATEWAY)
        subprocess.run(["go", "build", "-mod=vendor", "-o", binary, entry], cwd=cc, check=True)
    env = dict(os.environ, MINO_NEXUS_URL=f"http://127.0.0.1:{port}")
    with subprocess.Popen([binary], env=env, stdout=subprocess.PIPE, text=True) as gateway:
        try:
            origin = gateway.stdout.readline().strip()
            if not origin.startswith("http://127.0.0.1:"):
                raise RuntimeError("isolated CCG failed to start")
            output = Path(tempfile.mkdtemp(prefix="ccg-sm05-evidence-"))
            print("Evidence:", output, flush=True)
            subprocess.run(
                ["node", Path(__file__).with_name("review.cjs"), origin], cwd=output, check=True, timeout=200
            )
        finally:
            gateway.terminate()


GATEWAY = """
package main
import ("cc-mobile/internal/minoadapter";"cc-mobile/web";"net/http";"fmt";"net")
func main(){
 mux:=http.NewServeMux()
 minoadapter.Register(mux)
 mux.Handle("/",web.Handler())
 l,err:=net.Listen("tcp","127.0.0.1:0")
 if err!=nil { panic(err) }
 fmt.Println("http://"+l.Addr().String())
 panic(http.Serve(l,mux))
}
"""

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "read":
        sys.path.insert(0, str(base / "MinoScout"))
        from mino_scout.runtime.records import RecordStore

        print(
            json.dumps(
                RecordStore(Path(sys.argv[2]) / "records").read_artifact(
                    sys.argv[3], sys.argv[4], **json.loads(sys.argv[5])
                )
            )
        )
    elif len(sys.argv) > 1:
        scout(Path(sys.argv[2]))
    else:
        os.environ["FIXTURE_PASSWORD"] = secrets.token_hex(16)
        os.environ.setdefault("SPY", str(base / "MinoScout/.venv/bin/python"))
        with tempfile.TemporaryDirectory() as folder:
            serve(folder)
