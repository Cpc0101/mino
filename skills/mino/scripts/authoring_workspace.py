#!/usr/bin/env python3
"""Manage isolated local Mino authoring workspaces (base bare repo + per-task git worktrees).

One machine can author scripts for multiple Mino projects and concurrent tasks without
creating ad-hoc projects or polluting business source repositories.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import urlsplit, urlunsplit

_GIT_ENV = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}
_SCP_URL = re.compile(r"^(?:[^@/\s]+@)?([^:/\s]+):(.+)$")
_SAFE_SLUG = re.compile(r"[^A-Za-z0-9._-]+")
_SAFE_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/\-]{0,120}$")


class WorkspaceError(RuntimeError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


def strip_repo_credentials(url: str) -> str:
    text = str(url or "").strip()
    if not text or "://" not in text:
        return text
    parts = urlsplit(text)
    if parts.username is None and parts.password is None:
        return text
    host = parts.hostname or ""
    if parts.port:
        host = f"{host}:{parts.port}"
    return urlunsplit((parts.scheme, host, parts.path, "", ""))


def normalize_repo_url(url: str) -> str:
    text = str(url or "").strip()
    if not text:
        return ""
    if "://" in text:
        parts = urlsplit(text)
        host = (parts.hostname or "").lower()
        if parts.port and not (
            (parts.scheme == "https" and parts.port == 443)
            or (parts.scheme == "http" and parts.port == 80)
            or (parts.scheme == "ssh" and parts.port == 22)
        ):
            host = f"{host}:{parts.port}"
        path = parts.path.strip("/")
    else:
        matched = _SCP_URL.match(text)
        if not matched:
            p = Path(text).expanduser()
            if p.exists():
                return str(p.resolve())
            return text.rstrip("/").lower()
        host = matched.group(1).lower()
        path = matched.group(2).strip("/")
    if path.lower().endswith(".git"):
        path = path[:-4]
    path = path.strip("/")
    if not host or not path:
        return ""
    return f"{host}/{path}".lower()


def _slug(value: str, fallback: str = "default", max_len: int = 48) -> str:
    cleaned = _SAFE_SLUG.sub("-", str(value or "").strip()).strip(".-")
    if not cleaned or cleaned in {".", ".."}:
        cleaned = fallback
    return cleaned[:max_len]


def _repo_key(repo_url: str, project_id: str = "") -> str:
    norm = normalize_repo_url(repo_url)
    if not norm:
        raise WorkspaceError("repo_url_invalid", "脚本仓库地址无效")
    tail = norm.rstrip("/").rsplit("/", 1)[-1]
    prefix = _slug(project_id or tail, fallback="repo", max_len=28)
    digest = hashlib.sha1(norm.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}-{digest}"


def authoring_root(*, dev: bool = False, override: str = "") -> Path:
    explicit = str(override or os.environ.get("MINO_AUTHORING_HOME") or "").strip()
    if explicit:
        root = Path(explicit).expanduser().resolve()
    else:
        is_dev = bool(dev or str(os.environ.get("MINO_DEV") or "").strip() in {"1", "true", "yes"})
        root = (Path.home() / (".mino-dev" if is_dev else ".mino") / "authoring").resolve()
    home = Path.home().resolve()
    forbidden = (home / ".mino" / "scout", home / ".mino-dev" / "scout")
    for other in forbidden:
        if root == other or root in other.parents or other in root.parents:
            raise WorkspaceError("authoring_root_overlaps_scout", f"托管编写目录不能与 Scout 目录重叠: {root}")
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    return root


def _run_git(cwd: Path, *args: str, check: bool = True, timeout: int = 180) -> subprocess.CompletedProcess:
    try:
        proc = subprocess.run(
            ["git", "--literal-pathspecs", *args],
            cwd=cwd,
            capture_output=True,
            timeout=timeout,
            env=_GIT_ENV,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise WorkspaceError("git_unavailable_or_timed_out", f"git 执行失败或超时: {exc}") from exc
    if check and proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", errors="replace").strip() or proc.stdout.decode("utf-8", errors="replace").strip()
        raise WorkspaceError(f"git_{args[0]}_failed", detail or f"git {args[0]} 失败")
    return proc


@contextmanager
def _repo_lock(root: Path, key: str):
    lock_dir = root / "locks"
    lock_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock_file = lock_dir / f"{key}.lock"
    with lock_file.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt
            if os.fstat(handle.fileno()).st_size == 0:
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _index_path(root: Path) -> Path:
    return root / "workspaces.json"


def _load_index(root: Path) -> dict:
    path = _index_path(root)
    if not path.is_file():
        return {"version": 1, "repos": {}, "worktrees": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("version", 1)
            data.setdefault("repos", {})
            data.setdefault("worktrees", {})
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return {"version": 1, "repos": {}, "worktrees": {}}


def _save_index(root: Path, data: dict) -> None:
    path = _index_path(root)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(path)


def _ensure_base_repo(root: Path, key: str, repo_url: str, *, fetch: bool) -> Path:
    repos_dir = root / "repos"
    repos_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    base = repos_dir / f"{key}.git"
    if not (base / "HEAD").is_file():
        if base.exists():
            raise WorkspaceError("base_repo_corrupted", f"托管基仓目录异常，非有效裸仓: {base}")
        _run_git(repos_dir, "clone", "--bare", repo_url, str(base))
        _run_git(base, "config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
        _run_git(base, "fetch", "origin", "--prune")
    else:
        existing_url = _run_git(base, "remote", "get-url", "origin", check=False).stdout.decode("utf-8").strip()
        if normalize_repo_url(existing_url) != normalize_repo_url(repo_url):
            raise WorkspaceError("base_repo_url_mismatch", f"托管基仓 origin 与目标地址不一致: {strip_repo_credentials(existing_url)}")
        if existing_url != repo_url:
            _run_git(base, "remote", "set-url", "origin", repo_url)
        _run_git(base, "config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
        if fetch:
            _run_git(base, "fetch", "origin", "--prune")
    return base


def _resolve_base_branch(base: Path, requested: str) -> str:
    branch = str(requested or "").strip()
    if branch:
        if not _SAFE_REF.fullmatch(branch) or branch.startswith("-"):
            raise WorkspaceError("branch_invalid", f"基础分支名不合法: {branch}")
        hit = _run_git(base, "show-ref", "--verify", "--quiet", f"refs/remotes/origin/{branch}", check=False)
        if hit.returncode != 0:
            raise WorkspaceError("base_branch_missing", f"远端不存在分支 origin/{branch}")
        return branch
    head_ref = _run_git(base, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD", check=False).stdout.decode("utf-8").strip()
    if head_ref.startswith("refs/remotes/origin/"):
        return head_ref.removeprefix("refs/remotes/origin/")
    for candidate in ("main", "master"):
        if _run_git(base, "show-ref", "--verify", "--quiet", f"refs/remotes/origin/{candidate}", check=False).returncode == 0:
            return candidate
    refs = _run_git(base, "for-each-ref", "--format=%(refname:short)", "refs/remotes/origin", check=False).stdout.decode("utf-8").splitlines()
    for ref in refs:
        if ref.startswith("origin/") and ref != "origin/HEAD":
            return ref.removeprefix("origin/")
    raise WorkspaceError("empty_remote_repository", "远端脚本仓库还没有任何提交或分支，请先初始化主分支")


def _registered_worktrees(base: Path) -> dict[Path, dict[str, str]]:
    out = _run_git(base, "worktree", "list", "--porcelain").stdout.decode("utf-8", errors="replace")
    entries: dict[Path, dict[str, str]] = {}
    current: dict[str, str] = {}
    for line in out.splitlines() + [""]:
        if not line.strip():
            if "worktree" in current:
                entries[Path(current["worktree"]).resolve()] = current
            current = {}
            continue
        k, _, v = line.partition(" ")
        current[k] = v.strip()
    return entries


def _worktree_facts(wt: Path, *, base_branch: str = "") -> dict:
    head = _run_git(wt, "rev-parse", "HEAD").stdout.decode("utf-8").strip()
    branch = _run_git(wt, "symbolic-ref", "--quiet", "--short", "HEAD", check=False).stdout.decode("utf-8").strip()
    status_lines = [
        line for line in _run_git(wt, "status", "--porcelain=v1").stdout.decode("utf-8", errors="replace").splitlines()
        if line.strip()
    ]
    ahead_remote = behind_remote = None
    if branch and _run_git(wt, "show-ref", "--verify", "--quiet", f"refs/remotes/origin/{branch}", check=False).returncode == 0:
        counts = _run_git(wt, "rev-list", "--left-right", "--count", f"HEAD...origin/{branch}", check=False).stdout.decode("utf-8").strip().split()
        if len(counts) == 2:
            ahead_remote, behind_remote = int(counts[0]), int(counts[1])
    ahead_base = behind_base = None
    if base_branch and _run_git(wt, "show-ref", "--verify", "--quiet", f"refs/remotes/origin/{base_branch}", check=False).returncode == 0:
        counts = _run_git(wt, "rev-list", "--left-right", "--count", f"HEAD...origin/{base_branch}", check=False).stdout.decode("utf-8").strip().split()
        if len(counts) == 2:
            ahead_base, behind_base = int(counts[0]), int(counts[1])
    return {
        "workspace": str(wt.resolve()),
        "branch": branch,
        "head": head,
        "dirty": bool(status_lines),
        "dirty_count": len(status_lines),
        "has_config_yaml": (wt / "config.yaml").is_file(),
        "ahead_origin_branch": ahead_remote,
        "behind_origin_branch": behind_remote,
        "ahead_base_branch": ahead_base,
        "behind_base_branch": behind_base,
    }


def _try_reuse_cwd(cwd: str, repo_url: str, *, expected_branch: str = "") -> dict | None:
    if not cwd:
        return None
    candidate = Path(cwd).expanduser().resolve()
    if not candidate.is_dir():
        return None
    top_proc = _run_git(candidate, "rev-parse", "--show-toplevel", check=False)
    if top_proc.returncode != 0:
        return None
    top = Path(top_proc.stdout.decode("utf-8").strip()).resolve()
    origin_url = _run_git(top, "remote", "get-url", "origin", check=False).stdout.decode("utf-8").strip()
    if normalize_repo_url(origin_url) != normalize_repo_url(repo_url):
        return None
    facts = _worktree_facts(top)
    if expected_branch and facts["branch"] != expected_branch:
        return None
    return facts


def ensure_workspace(
    *,
    repo_url: str,
    branch: str = "",
    project_id: str = "",
    task: str = "",
    worktree_branch: str = "",
    track_base_branch: bool = False,
    cwd: str = "",
    reuse_cwd: bool = False,
    fetch: bool = True,
    dev: bool = False,
    home_override: str = "",
) -> dict:
    url = str(repo_url or "").strip()
    if not url or url.startswith("-"):
        raise WorkspaceError("repo_url_required", "必须提供有效的脚本仓库地址")
    task_slug = _slug(task, fallback="default", max_len=48)
    target_branch = str(worktree_branch or "").strip()
    if target_branch and (not _SAFE_REF.fullmatch(target_branch) or target_branch.startswith("-")):
        raise WorkspaceError("worktree_branch_invalid", f"目标工作分支名不合法: {target_branch}")

    if reuse_cwd and cwd:
        reused_cwd = _try_reuse_cwd(cwd, url, expected_branch=target_branch)
        if reused_cwd is not None:
            return {
                "ok": True,
                "managed": False,
                "reused": True,
                "reused_cwd": True,
                "project_id": str(project_id or "").strip(),
                "repo_url": strip_repo_credentials(url),
                "base_branch": str(branch or reused_cwd["branch"] or ""),
                "task": task_slug,
                **reused_cwd,
            }

    root = authoring_root(dev=dev, override=home_override)
    key = _repo_key(url, project_id=project_id)
    with _repo_lock(root, key):
        base = _ensure_base_repo(root, key, url, fetch=fetch)
        base_branch = _resolve_base_branch(base, branch)
        if not target_branch:
            target_branch = base_branch if track_base_branch else f"mino/{task_slug}"
        wt_dir = (root / "worktrees" / key / task_slug).resolve()
        wt_dir.parent.mkdir(parents=True, exist_ok=True, mode=0o700)

        _run_git(base, "worktree", "prune", check=False)
        existing_wts = _registered_worktrees(base)
        reused = False
        if wt_dir in existing_wts and wt_dir.is_dir():
            reused = True
        else:
            if wt_dir.exists():
                raise WorkspaceError("worktree_path_occupied", f"目标工作区路径已被非 worktree 文件占用: {wt_dir}")
            # Prevent branch collision if another worktree already checks out target_branch.
            for other_path, meta in existing_wts.items():
                if meta.get("branch") == f"refs/heads/{target_branch}" and other_path != wt_dir:
                    raise WorkspaceError(
                        "branch_checked_out_elsewhere",
                        f"分支 {target_branch} 已在另一个工作区检出: {other_path}",
                    )
            local_exists = _run_git(base, "show-ref", "--verify", "--quiet", f"refs/heads/{target_branch}", check=False).returncode == 0
            remote_exists = _run_git(base, "show-ref", "--verify", "--quiet", f"refs/remotes/origin/{target_branch}", check=False).returncode == 0
            if local_exists:
                _run_git(base, "worktree", "add", str(wt_dir), target_branch)
            elif remote_exists:
                _run_git(base, "worktree", "add", "--track", "-b", target_branch, str(wt_dir), f"origin/{target_branch}")
            else:
                _run_git(base, "worktree", "add", "--no-track", "-b", target_branch, str(wt_dir), f"origin/{base_branch}")

        facts = _worktree_facts(wt_dir, base_branch=base_branch)
        index = _load_index(root)
        now = int(time.time())
        public_url = strip_repo_credentials(url)
        index["repos"][key] = {
            "repo_key": key,
            "project_id": str(project_id or "").strip(),
            "repo_url": public_url,
            "normalized_url": normalize_repo_url(url),
            "base_repo": str(base.resolve()),
            "base_branch": base_branch,
            "updated_at": now,
        }
        index["worktrees"][facts["workspace"]] = {
            "repo_key": key,
            "project_id": str(project_id or "").strip(),
            "repo_url": public_url,
            "task": task_slug,
            "base_branch": base_branch,
            "branch": facts["branch"],
            "created_or_used_at": now,
        }
        _save_index(root, index)
        return {
            "ok": True,
            "managed": True,
            "reused": reused,
            "reused_cwd": False,
            "project_id": str(project_id or "").strip(),
            "repo_key": key,
            "repo_url": public_url,
            "base_repo": str(base.resolve()),
            "base_branch": base_branch,
            "task": task_slug,
            **facts,
        }


def status_workspaces(
    *,
    project_id: str = "",
    repo_url: str = "",
    workspace: str = "",
    dev: bool = False,
    home_override: str = "",
) -> dict:
    root = authoring_root(dev=dev, override=home_override)
    index = _load_index(root)
    norm_filter = normalize_repo_url(repo_url) if repo_url else ""
    ws_filter = str(Path(workspace).expanduser().resolve()) if workspace else ""
    items = []
    for path_str, meta in sorted(index.get("worktrees", {}).items()):
        if project_id and meta.get("project_id") != project_id:
            continue
        if norm_filter and normalize_repo_url(meta.get("repo_url", "")) != norm_filter:
            continue
        if ws_filter and path_str != ws_filter:
            continue
        wt = Path(path_str)
        exists = wt.is_dir() and _run_git(wt, "rev-parse", "--is-inside-work-tree", check=False).returncode == 0
        row = {**meta, "workspace": path_str, "exists": exists}
        if exists:
            row.update(_worktree_facts(wt, base_branch=str(meta.get("base_branch") or "")))
        items.append(row)
    return {"ok": True, "authoring_root": str(root), "worktrees": items}


def sync_workspace(
    *,
    workspace: str,
    base_branch: str = "",
    dev: bool = False,
    home_override: str = "",
) -> dict:
    root = authoring_root(dev=dev, override=home_override)
    wt = Path(workspace).expanduser().resolve()
    if not wt.is_dir():
        raise WorkspaceError("workspace_missing", f"工作区不存在: {wt}")
    index = _load_index(root)
    meta = index.get("worktrees", {}).get(str(wt)) or {}
    key = str(meta.get("repo_key") or _slug(wt.name))
    with _repo_lock(root, key):
        before = _worktree_facts(wt, base_branch=base_branch or str(meta.get("base_branch") or ""))
        if before["dirty"]:
            raise WorkspaceError("workspace_dirty", "工作区有未提交改动，拒绝自动快进同步")
        _run_git(wt, "fetch", "origin", "--prune")
        branch = before["branch"]
        target_ref = ""
        if branch and _run_git(wt, "show-ref", "--verify", "--quiet", f"refs/remotes/origin/{branch}", check=False).returncode == 0:
            target_ref = f"origin/{branch}"
        else:
            fallback_base = base_branch or str(meta.get("base_branch") or "")
            if fallback_base and _run_git(wt, "show-ref", "--verify", "--quiet", f"refs/remotes/origin/{fallback_base}", check=False).returncode == 0:
                target_ref = f"origin/{fallback_base}"
        if not target_ref:
            raise WorkspaceError("remote_target_missing", "找不到可快进对齐的远端分支")
        ff = _run_git(wt, "merge", "--ff-only", target_ref, check=False)
        if ff.returncode != 0:
            detail = ff.stderr.decode("utf-8", errors="replace").strip()
            raise WorkspaceError("fast_forward_failed", detail or f"无法无损快进到 {target_ref}（本地分支已分叉）")
        after = _worktree_facts(wt, base_branch=base_branch or str(meta.get("base_branch") or ""))
        return {
            "ok": True,
            "synced_ref": target_ref,
            "previous_head": before["head"],
            **after,
        }


def cleanup_workspace(
    *,
    workspace: str,
    allow_unpushed: bool = False,
    delete_branch: bool = False,
    dev: bool = False,
    home_override: str = "",
) -> dict:
    root = authoring_root(dev=dev, override=home_override)
    wt = Path(workspace).expanduser().resolve()
    worktrees_root = (root / "worktrees").resolve()
    if worktrees_root not in wt.parents:
        raise WorkspaceError("unmanaged_workspace", f"只能清理托管工作区目录下的 worktree: {wt}")
    index = _load_index(root)
    meta = index.get("worktrees", {}).get(str(wt)) or {}
    key = str(meta.get("repo_key") or wt.parent.name)
    with _repo_lock(root, key):
        if not wt.exists():
            index.get("worktrees", {}).pop(str(wt), None)
            _save_index(root, index)
            return {"ok": True, "removed": False, "workspace": str(wt), "reason": "already_absent"}
        base_branch = str(meta.get("base_branch") or "")
        facts = _worktree_facts(wt, base_branch=base_branch)
        if facts["dirty"]:
            raise WorkspaceError("workspace_dirty", "工作区存在未提交改动，拒绝清理")
        if not allow_unpushed:
            pushed = facts["ahead_origin_branch"] == 0
            merged_base = facts["ahead_base_branch"] == 0
            if not (pushed or merged_base):
                raise WorkspaceError(
                    "unpushed_commits_preserved",
                    "当前工作区存在尚未推送到远端或未合入基础分支的提交，拒绝清理（如确认放弃请传 --allow-unpushed）",
                )
        common_dir = (wt / _run_git(wt, "rev-parse", "--git-common-dir").stdout.decode("utf-8").strip()).resolve()
        branch = facts["branch"]
        _run_git(common_dir, "worktree", "remove", str(wt))
        _run_git(common_dir, "worktree", "prune", check=False)
        branch_deleted = False
        if delete_branch and branch and branch != base_branch:
            flag = "-D" if allow_unpushed else "-d"
            if _run_git(common_dir, "branch", flag, branch, check=False).returncode == 0:
                branch_deleted = True
        index.get("worktrees", {}).pop(str(wt), None)
        _save_index(root, index)
        return {
            "ok": True,
            "removed": True,
            "workspace": str(wt),
            "branch": branch,
            "branch_deleted": branch_deleted,
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dev", action="store_true", help="使用 ~/.mino-dev/authoring 开发隔离目录")
    parser.add_argument("--authoring-home", default="", help="显式指定托管根目录（或通过 MINO_AUTHORING_HOME 设置）")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ensure = sub.add_parser("ensure", help="确保项目脚本仓基仓存在并创建/复用任务级 worktree")
    p_ensure.add_argument("--repo-url", required=True)
    p_ensure.add_argument("--branch", default="", help="远端基础分支（如 main）")
    p_ensure.add_argument("--project-id", default="")
    p_ensure.add_argument("--task", default="", help="任务/工作流/需求标识，用于隔离 worktree 与分支")
    p_ensure.add_argument("--worktree-branch", default="", help="可选：显式指定工作分支名（默认 mino/<task>）")
    p_ensure.add_argument("--track-base-branch", action="store_true", help="直接检出远端基础分支而非新建任务分支")
    p_ensure.add_argument("--cwd", default="", help="调用方当前目录（配合 --reuse-cwd 使用）")
    p_ensure.add_argument("--reuse-cwd", action="store_true", help="仅当 cwd 已是同一脚本仓且分支匹配时复用")
    p_ensure.add_argument("--no-fetch", action="store_true", help="离线复用已有本地基仓，不执行 git fetch")

    p_status = sub.add_parser("status", help="查看本机已托管的脚本工作区状态")
    p_status.add_argument("--project-id", default="")
    p_status.add_argument("--repo-url", default="")
    p_status.add_argument("--workspace", default="")

    p_sync = sub.add_parser("sync", help="在工作区干净时快进同步远端分支")
    p_sync.add_argument("--workspace", required=True)
    p_sync.add_argument("--base-branch", default="")

    p_clean = sub.add_parser("cleanup", help="安全清理已完成且无未推送提交的托管 worktree")
    p_clean.add_argument("--workspace", required=True)
    p_clean.add_argument("--allow-unpushed", action="store_true")
    p_clean.add_argument("--delete-branch", action="store_true")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "ensure":
            result = ensure_workspace(
                repo_url=args.repo_url,
                branch=args.branch,
                project_id=args.project_id,
                task=args.task,
                worktree_branch=args.worktree_branch,
                track_base_branch=args.track_base_branch,
                cwd=args.cwd,
                reuse_cwd=args.reuse_cwd,
                fetch=not args.no_fetch,
                dev=args.dev,
                home_override=args.authoring_home,
            )
        elif args.cmd == "status":
            result = status_workspaces(
                project_id=args.project_id,
                repo_url=args.repo_url,
                workspace=args.workspace,
                dev=args.dev,
                home_override=args.authoring_home,
            )
        elif args.cmd == "sync":
            result = sync_workspace(
                workspace=args.workspace,
                base_branch=args.base_branch,
                dev=args.dev,
                home_override=args.authoring_home,
            )
        else:
            result = cleanup_workspace(
                workspace=args.workspace,
                allow_unpushed=args.allow_unpushed,
                delete_branch=args.delete_branch,
                dev=args.dev,
                home_override=args.authoring_home,
            )
    except (WorkspaceError, ValueError, OSError) as exc:
        code = exc.code if isinstance(exc, WorkspaceError) else "workspace_error"
        payload = {"ok": False, "reason_code": code, "message": str(exc)}
        print(json.dumps(payload, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
