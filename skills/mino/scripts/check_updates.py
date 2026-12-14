#!/usr/bin/env python3
"""只读检查 Mino Skill 与本机 mino-scout 是否有更新。"""
from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import platform
import re
import shutil
import ssl
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

SKILL_VERSION_API_URL = "https://api.github.com/repos/Cpc0101/mino/contents/VERSION?ref=main"
SKILL_VERSION_URL = "https://raw.githubusercontent.com/Cpc0101/mino/main/VERSION"
SCOUT_MANIFEST_URL = "https://github.com/Cpc0101/MinoScout/releases/latest/download/manifest.json"
SEMVER = re.compile(r"^[vV]?(\d+)\.(\d+)\.(\d+)(?:[-+].*)?$")
VERSION_ORDER = re.compile(
    r'[vV]?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)'
    r'(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?'
    r'(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?')


def _version_key(value):
    match = VERSION_ORDER.fullmatch(str(value or '').strip())
    if not match:
        return None
    parts = []
    for part in match[4].split('.') if match[4] else []:
        if part.isdigit() and len(part) > 1 and part[0] == '0':
            return None
        parts.append((0, int(part)) if part.isdigit() else (1, part))
    return tuple(int(match[i]) for i in (1, 2, 3)), not bool(match[4]), tuple(parts)


def _semver(value: str) -> tuple[int, int, int] | None:
    match = SEMVER.match(str(value or "").strip())
    return tuple(int(part) for part in match.groups()) if match else None


def _read_version(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip().lstrip("vV")
    except OSError:
        return ""


def _ssl_context() -> ssl.SSLContext:
    """优先使用 certifi，兼容 macOS Python 未配置系统根证书的环境。"""
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except (ImportError, OSError, ssl.SSLError):
        return ssl.create_default_context()


def _fetch_text(url: str, timeout: float) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "mino-skill-update-check/1"})
    context = _ssl_context()
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            return response.read().decode("utf-8").strip()
    except (OSError, ValueError) as urllib_error:
        # 部分 Python 发行版没有可用根证书；curl 会使用系统证书链。
        curl = shutil.which("curl")
        if not curl:
            raise
        result = subprocess.run(
            [
                curl,
                "--fail",
                "--silent",
                "--show-error",
                "--location",
                "--max-time",
                f"{timeout:.3f}",
                "--user-agent",
                "mino-skill-update-check/1",
                url,
            ],
            capture_output=True,
            text=True,
            timeout=timeout + 2,
            check=False,
        )
        if result.returncode != 0:
            detail = (result.stderr or "").strip()
            raise RuntimeError(f"{urllib_error}; curl 兜底失败: {detail}") from urllib_error
        return result.stdout.strip()


def _fetch_json(url: str, timeout: float) -> dict[str, Any]:
    data = json.loads(_fetch_text(url, timeout))
    if not isinstance(data, dict):
        raise ValueError("manifest 不是对象")
    return data


def _github_content_version(payload: dict[str, Any]) -> str:
    """从 GitHub Contents API 的 base64 响应中读取 VERSION。"""
    if str(payload.get("encoding") or "").lower() != "base64":
        raise ValueError("GitHub Contents API 未返回 base64 内容")
    content = str(payload.get("content") or "").replace("\n", "").replace("\r", "").strip()
    if not content:
        raise ValueError("GitHub Contents API 未返回 VERSION 内容")
    try:
        text = base64.b64decode(content, validate=True).decode("utf-8").strip()
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError("GitHub Contents API 返回的 VERSION 无法解码") from exc
    version = text.lstrip("vV")
    if not _semver(version):
        raise ValueError(f"GitHub Contents API 返回了无效版本: {text!r}")
    return version


def _fetch_latest_skill_version(timeout: float) -> tuple[str, str]:
    """优先用 GitHub API 避开 raw CDN 缓存，失败后再回退 raw。"""
    override = os.environ.get("MINO_SKILL_VERSION_URL", "").strip()
    if override:
        version = _fetch_text(override, timeout).lstrip("vV")
        if not _semver(version):
            raise ValueError(f"自定义版本地址返回了无效版本: {version!r}")
        return version, "override"

    errors: list[str] = []
    try:
        version = _github_content_version(_fetch_json(SKILL_VERSION_API_URL, timeout))
        return version, "github-api"
    except Exception as exc:
        errors.append(f"GitHub API: {exc}")

    try:
        version = _fetch_text(SKILL_VERSION_URL, timeout).lstrip("vV")
        if not _semver(version):
            raise ValueError(f"VERSION 内容无效: {version!r}")
        return version, "raw"
    except Exception as exc:
        errors.append(f"raw: {exc}")

    raise RuntimeError("; ".join(errors))


def _skill_roots() -> list[Path]:
    configured = os.environ.get("MINO_SKILL_ROOTS", "").strip()
    if configured:
        return [Path(item).expanduser() for item in configured.split(os.pathsep) if item.strip()]
    codex_home = os.environ.get("CODEX_HOME", "").strip() or "~/.codex"
    defaults = ("cursor", "claude")
    candidates = [Path(codex_home).expanduser() / "skills"]
    candidates.extend(Path(f"~/.{name}/skills").expanduser() for name in defaults)
    candidates.append(Path("~/.gemini/config/plugins/migrated-settings/skills").expanduser())
    return [path for path in candidates if path.exists()]


def _compare_state(current: str, latest: str) -> str:
    current_semver = _version_key(current)
    latest_semver = _version_key(latest)
    if not current_semver or not latest_semver:
        return "unknown"
    return "update_available" if current_semver < latest_semver else "current"


def _check_skills(latest: str, latest_error: str) -> tuple[list[dict[str, Any]], list[str]]:
    rows: list[dict[str, Any]] = []
    needs_update: list[str] = []
    for root in _skill_roots():
        current = _read_version(root / "VERSION")
        row: dict[str, Any] = {
            "root": str(root),
            "current": current,
            "latest": latest,
            "state": "not_installed" if not current else "unknown",
        }
        if not current:
            row["reason"] = "未找到技能根目录的 VERSION"
        elif not latest:
            row["reason"] = latest_error or "无法读取最新技能版本"
        else:
            row["state"] = _compare_state(current, latest)
            if row["state"] == "update_available":
                needs_update.append(f"skill:{root}")
        rows.append(row)
    return rows, needs_update


def _scout_status_version(timeout: float) -> str:
    exe = shutil.which("mino-scout")
    if not exe:
        return ""
    try:
        result = subprocess.run(
            [exe, "status"],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        data = json.loads(result.stdout or "{}")
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        return ""
    if not isinstance(data, dict):
        return ""
    return str(data.get("version") or data.get("app_semver") or data.get("reported_version") or "").strip().lstrip("vV")


def _platform_arch() -> tuple[str, str]:
    os_name = {"Darwin": "darwin", "Windows": "win32", "Linux": "linux"}.get(platform.system(), "")
    machine = platform.machine().lower()
    arch = {"arm64": "arm64", "aarch64": "arm64", "amd64": "x64", "x86_64": "x64"}.get(machine, "")
    return os_name, arch


def _manifest_latest(manifest: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    want_os, want_arch = _platform_arch()
    items = manifest.get("items")
    if isinstance(items, list):
        for row in items:
            if not isinstance(row, dict) or not row.get("url"):
                continue
            if str(row.get("os") or "").lower() == want_os and str(row.get("arch") or "").lower() == want_arch:
                return str(row.get("version") or manifest.get("version") or "").strip().lstrip("vV"), row
        raise ValueError(f"manifest 中没有 {want_os}-{want_arch} 安装包")
    return str(manifest.get("version") or "").strip().lstrip("vV"), manifest


def _fallback_scout_check(timeout: float) -> dict[str, Any]:
    current = _scout_status_version(timeout)
    if not current:
        return {"state": "unknown", "reason": "旧版 mino-scout 不支持 update-check，且无法读取 status 版本"}
    url = os.environ.get("MINO_SCOUT_MANIFEST_URL", "").strip() or SCOUT_MANIFEST_URL
    try:
        manifest = _fetch_json(url, timeout)
        latest, row = _manifest_latest(manifest)
    except Exception as exc:
        return {
            "state": "unknown",
            "current": current,
            "reason": f"旧版 mino-scout 不支持 update-check；manifest 不可用: {exc}",
            "method": "status+manifest",
        }
    return {
        "state": _compare_state(current, latest),
        "current": current,
        "latest": latest,
        "build_id": str(manifest.get("build_id") or row.get("build_id") or latest),
        "release_tag": str(manifest.get("release_tag") or ("v" + latest if latest else "")),
        "manifest_url": url,
        "requires_confirmation": _compare_state(current, latest) == "update_available",
        "method": "status+manifest",
    }


def _check_scout(timeout: float) -> tuple[dict[str, Any], list[str]]:
    exe = shutil.which("mino-scout")
    if not exe:
        runner = shutil.which("mino-runner")
        if runner:
            return {
                "state": "current",
                "executor": "mino-runner",
                "path": runner,
                "method": "mino-runner",
                "update_available": False,
                "requires_confirmation": False,
                "reason": "使用新架构 CCG Fabric + mino-runner，无需安装旧版 mino-scout",
            }, []
        return {"state": "not_installed", "reason": "PATH 中没有 mino-scout 或 mino-runner"}, []
    try:
        result = subprocess.run(
            [exe, "update-check"],
            capture_output=True,
            text=True,
            timeout=max(timeout, 15),
            check=False,
        )
        data = json.loads(result.stdout or "{}")
        if result.returncode == 0 and isinstance(data, dict) and data.get("ok"):
            current, latest = _version_key(data.get('current')), _version_key(data.get('latest'))
            if current is None or latest is None:
                data.update(state='unknown', update_available=False, version_relation='unknown',
                            reason='version_comparison_unknown')
            elif current > latest:
                # Older Scout binaries reported every changed layer as an upgrade.
                data.update(state='current', update_available=False, version_relation='local_ahead',
                            downgrade_available=True, reason='remote_release_older_than_installed',
                            mode='local_ahead', bytes=0, layers=[])
            else:
                data["state"] = data.get('state') if data.get('state') == 'unknown' else (
                    "update_available" if data.get("update_available") else "current")
            data["requires_confirmation"] = data["state"] == "update_available"
            data["method"] = "mino-scout update-check"
            return data, ["scout"] if data["state"] == "update_available" else []
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        pass
    fallback = _fallback_scout_check(timeout)
    return fallback, ["scout"] if fallback.get("state") == "update_available" else []


def _check_routing_policy() -> dict[str, Any]:
    target = os.environ.get("MINO_ROUTING_POLICY_PATH", "").strip()
    policy_path = Path(target).expanduser() if target else (
        Path(os.environ.get("CODEX_HOME", "").strip() or "~/.codex").expanduser() / "AGENTS.md"
    )
    try:
        from install_routing_policy import PolicyConflict, inspect_policy
    except Exception as exc:
        return {"path": str(policy_path), "state": "error", "reason": str(exc)}
    try:
        result = inspect_policy(policy_path)
    except PolicyConflict as exc:
        return {"path": str(policy_path), "state": "conflict", "reason": str(exc)}
    except Exception as exc:
        return {"path": str(policy_path), "state": "error", "reason": str(exc)}
    result["requires_action"] = result.get("state") != "current"
    return result


def _routing_action(policy: dict[str, Any]) -> dict[str, Any] | None:
    state = str(policy.get("state") or "")
    if state == "current":
        return None
    path = str(policy.get("path") or "")
    if state == "conflict":
        return {
            "id": "routing_policy",
            "kind": "resolve_conflict",
            "requires_user_confirmation": True,
            "path": path,
            "question": (
                f"Mino 持久路由文件 {path} 的托管标记存在冲突。是否允许我协助你检查并修复？"
                "修复前不会覆盖现有文件。"
            ),
            "impact": "不修复时，后续会话可能继续优先使用平台 Computer Use。",
            "command": None,
        }
    if state == "error":
        return {
            "id": "routing_policy",
            "kind": "repair_error",
            "requires_user_confirmation": True,
            "path": path,
            "question": f"Mino 无法确认持久路由文件 {path} 的状态。是否允许我检查并修复？",
            "impact": "不修复时，后续会话可能继续优先使用平台 Computer Use。",
            "command": None,
        }
    installer = Path(__file__).resolve().with_name("install_routing_policy.py")
    return {
        "id": "routing_policy",
        "kind": "install_routing_policy",
        "requires_user_confirmation": True,
        "path": path,
        "question": (
            f"Mino 检测到跨会话路由尚未安装或需要刷新（{state}）。"
            f"是否允许我写入托管路由块到 {path}？"
        ),
        "impact": (
            "它会让后续 Codex 会话优先使用 Mino MCP/Scout，而不是平台 Computer Use；"
            "只修改 mino-routing 标记之间的内容，变更后建议新开会话。"
        ),
        "requires_new_session": True,
        "command": [sys.executable, str(installer), "--apply", "--path", path],
    }


def _check_codex_guard() -> dict[str, Any]:
    target = os.environ.get("MINO_CODEX_HOOKS_PATH", "").strip()
    try:
        from install_codex_guard import default_hooks_path, inspect_guard
    except Exception as exc:
        return {"state": "error", "reason": str(exc), "requires_action": True}
    hooks_path = Path(target).expanduser() if target else default_hooks_path()
    try:
        result = inspect_guard(hooks_path)
    except Exception as exc:
        return {"path": str(hooks_path), "state": "error", "reason": str(exc), "requires_action": True}
    result["requires_action"] = result.get("state") != "current"
    return result


def _guard_action(codex_guard: dict[str, Any]) -> dict[str, Any] | None:
    state = str(codex_guard.get("state") or "")
    if state == "current":
        return None
    path = str(codex_guard.get("path") or "")
    if state in {"conflict", "error"}:
        return {
            "id": "codex_guard",
            "kind": "repair_codex_guard",
            "requires_user_confirmation": True,
            "path": path,
            "question": f"Mino 无法确认 Codex UI guard 的状态（{state}）。是否允许我检查并修复 {path}？",
            "impact": "修复前不会覆盖现有 hooks；guard 未生效时 Computer Use 仍可能绕过 Scout。修复后须新开会话并在 /hooks 中信任。",
            "requires_new_session": True,
            "next_step": "修复后新开会话，在 /hooks 中审查并信任该用户级 hook。",
            "command": None,
        }
    installer = Path(__file__).resolve().with_name("install_codex_guard.py")
    return {
        "id": "codex_guard",
        "kind": "install_codex_guard",
        "requires_user_confirmation": True,
        "path": path,
        "question": (
            f"Mino 检测到 Codex UI guard 尚未安装或需要刷新（{state}）。"
            f"是否允许我写入可撤销的 PreToolUse guard 到 {path}？"
        ),
        "impact": (
            "默认不阻断；仅在 Agent 显式启用的测试会话中阻断 cua_repl、屏幕捕获和 node_repl 中的浏览器自动化，并保留其他 hooks；"
            "它是本地 guardrail，不是完整 sandbox，不能替代管理员 requirements.toml。"
            "变更后需新开会话，并在 /hooks 中审查并信任该用户级 hook；未信任时会跳过。"
        ),
        "requires_new_session": True,
        "next_step": "新开会话，在 /hooks 中审查并信任该用户级 hook。",
        "command": [sys.executable, str(installer), "--apply", "--path", path],
    }


def _build_consent_actions(
    skills: list[dict[str, Any]],
    scout: dict[str, Any],
    routing_policy: dict[str, Any],
    codex_guard: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """生成需要用户逐项确认的安装/更新动作，不在检查阶段执行任何写入。"""
    actions: list[dict[str, Any]] = []
    for row in skills:
        if row.get("state") != "update_available":
            continue
        current = str(row.get("current") or "unknown")
        latest = str(row.get("latest") or "unknown")
        root = str(row.get("root") or "")
        installer = Path(__file__).resolve().with_name("install_skills.py")
        actions.append(
            {
                "id": f"skill:{root}",
                "kind": "update_skill",
                "requires_user_confirmation": True,
                "root": root,
                "current": current,
                "latest": latest,
                "question": (
                    f"检测到 Mino Skill 可从 {current} 更新到 {latest}，安装位置为 {root}。"
                    "是否允许我现在更新？更新后通常需要新开会话才能加载。"
                ),
                "impact": "未确认前不修改已安装 Skill；当前会话继续时仍按现有 Skill 约束执行。",
                "requires_new_session": True,
                "command": [
                    sys.executable,
                    str(installer),
                    "--root",
                    root,
                    "--ref",
                    "main",
                    "--expected-version",
                    latest,
                ],
            }
        )

    if scout.get("state") == "not_installed":
        actions.append(
            {
                "id": "scout",
                "kind": "install_scout",
                "requires_user_confirmation": True,
                "question": (
                    "本机尚未安装 Mino Scout。是否允许我通过 Mino MCP 申请一次性安装凭证，"
                    "并在这台电脑安装 Scout？"
                ),
                "impact": (
                    "安装会注册本机 Scout 服务并连接当前 Mino 账号；一次性安装凭证不会出现在对话中。"
                    "未确认前不会申请凭证或执行安装。"
                ),
                "requires_new_session": False,
                "next_step": "调用 agent_guide，再调用 MCP scout_install_token 获取本机安装请求。",
                "command": None,
            }
        )
    elif scout.get("state") == "update_available":
        current = str(scout.get("current") or "unknown")
        latest = str(scout.get("latest") or "unknown")
        build_id = str(scout.get("build_id") or "")
        release_tag = str(scout.get("release_tag") or "")
        digest = hashlib.sha256("|".join((current, latest, build_id, release_tag)).encode()).hexdigest()[:16]
        operation_id = f"mino-scout-{digest}"
        scout_exe = shutil.which("mino-scout")
        command: list[str] | None = None
        if scout_exe and scout.get("method") == "mino-scout update-check":
            command = [
                scout_exe,
                "update",
                "--release-tag",
                release_tag,
                "--build-id",
                build_id,
                "--operation-id",
                operation_id,
            ]
        actions.append(
            {
                "id": "scout",
                "kind": "update_scout",
                "requires_user_confirmation": True,
                "current": current,
                "latest": latest,
                "build_id": build_id,
                "release_tag": release_tag,
                "operation_id": operation_id,
                "question": (
                    f"检测到本机 MinoScout 可从 {current} 更新到 {latest}。"
                    "更新会停止或替换 Scout，可能中断正在执行的任务。是否允许我现在更新？"
                ),
                "impact": "必须使用预检返回的固定 build_id/release_tag；不要重放结果未知的写操作。",
                "requires_new_session": False,
                "service_interruption": True,
                "command": command,
            }
        )

    routing = _routing_action(routing_policy)
    if routing:
        actions.append(routing)
    guard = _guard_action(codex_guard or {})
    if guard:
        actions.append(guard)
    return actions


def run_checks(timeout: float) -> dict:
    with ThreadPoolExecutor(max_workers=2) as pool:
        skill_future = pool.submit(_latest_skill, timeout)
        scout_future = pool.submit(_check_scout, timeout)
        latest, latest_source, latest_error = skill_future.result()
        scout, scout_needs_update = scout_future.result()
    return _assemble_checks(latest, latest_source, latest_error, scout, scout_needs_update)


def _latest_skill(timeout: float) -> tuple[str, str, str]:
    latest = os.environ.get("MINO_SKILL_LATEST_VERSION", "").strip().lstrip("vV")
    latest_source = "override" if latest else ""
    latest_error = ""
    if not latest:
        try:
            latest, latest_source = _fetch_latest_skill_version(timeout)
        except Exception as exc:
            latest_error = f"无法读取最新技能版本: {exc}"

    return latest, latest_source, latest_error


def _assemble_checks(latest, latest_source, latest_error, scout, scout_needs_update) -> dict:
    skills, needs_update = _check_skills(latest, latest_error)
    routing_policy = _check_routing_policy()
    codex_guard = _check_codex_guard()
    actions = _build_consent_actions(skills, scout, routing_policy, codex_guard)
    needs_update.extend(scout_needs_update)
    unknown_checks = [f"skill:{row.get('root')}" for row in skills if row.get("state") == "unknown"]
    if scout.get("state") == "unknown":
        unknown_checks.append("scout")
    not_installed_checks = [
        f"skill:{row.get('root')}" for row in skills if row.get("state") == "not_installed"
    ]
    if scout.get("state") == "not_installed":
        not_installed_checks.append("scout")
    installed_skill_states = [row.get("state") for row in skills if row.get("state") != "not_installed"]
    if needs_update:
        overall_state = "update_available"
    elif unknown_checks:
        overall_state = "unknown"
    elif not installed_skill_states or scout.get("state") == "not_installed":
        overall_state = "not_installed"
    elif actions:
        overall_state = "action_required"
    else:
        overall_state = "current"
    out = {
        "schema": 4,
        "checked_at": int(time.time()),
        "overall_state": overall_state,
        "check_complete": not unknown_checks,
        "skill_latest_source": latest_source,
        "skills": skills,
        "scout": scout,
        "routing_policy": routing_policy,
        "codex_guard": codex_guard,
        "update_available": bool(needs_update),
        "needs_update": needs_update,
        "consent_required": bool(actions),
        "consent_actions": actions,
        "unknown_checks": unknown_checks,
        "not_installed_checks": not_installed_checks,
        "startup_policy": (
            "consent_actions 非空时，Agent 必须先向用户说明影响并取得明确同意，不得静默安装或更新。"
            "Skill 更新需新开会话生效；Scout 必须使用固定 build_id/release_tag；"
            "routing_policy 不是 current 时询问用户后再用 install_routing_policy.py --apply。"
            "codex_guard 不是 current 时询问用户后再用 install_codex_guard.py --apply；"
            "guard 是本地 guardrail，不是管理员级强制禁用。"
        ),
    }
    return out


def readiness_checks(timeout: float) -> dict:
    """Check local execution dependencies without contacting release servers."""
    executable = shutil.which("mino-scout")
    version = _scout_status_version(timeout) if executable else ""
    scout_state = "available" if version else "unknown" if executable else "not_installed"
    return {"contract": "agent_readiness.v1", "checked_at": int(time.time()),
            "scout": {"state": scout_state, "current": version},
            "routing_policy": _check_routing_policy(), "codex_guard": _check_codex_guard(),
            "maintenance": "not_checked", "mcp": "not_checked",
            "execution_ready": False,
            "next_action": "Verify authenticated MCP and the bound target; local readiness is not admission"}


GLOBAL_CACHE_TTL_SECONDS = 86400
GLOBAL_CACHE_FILENAME = "mino-update-check-cache.json"


def _global_cache_path(base: Path) -> Path:
    return base / GLOBAL_CACHE_FILENAME


def _cached_valid(row: Any, expected_fingerprint: str, *, ttl_seconds: float | None = None) -> dict | None:
    if not isinstance(row, dict) or row.get("fingerprint") != expected_fingerprint:
        return None
    result = row.get("result")
    if not isinstance(result, dict) or result.get("check_complete") is not True:
        return None
    if ttl_seconds is not None:
        checked_at = result.get("checked_at")
        now = time.time()
        if type(checked_at) not in (int, float) or checked_at > now + 60 or (now - checked_at) >= ttl_seconds:
            return None
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--timeout', type=float, default=8.0)
    parser.add_argument('--session-id', help="Real client session ID; reuse this session's completed preflight")
    parser.add_argument('--refresh', action='store_true', help='Explicit maintenance or changed local installation')
    parser.add_argument('--session-cache-dir', type=Path, help='Managed hook directory, for isolated verification')
    parser.add_argument('--readiness-only', action='store_true',
                        help='Local readiness only; release/update checks remain explicitly unchecked')
    parser.add_argument('--cached-only', action='store_true',
                        help='Return cached result if fresh; never block on network if expired/missing')
    parser.add_argument('--ttl', type=float, default=GLOBAL_CACHE_TTL_SECONDS,
                        help='Cross-session local cache TTL in seconds (default: 86400)')
    args = parser.parse_args(argv)
    timeout = max(1.0, min(args.timeout, 30.0))
    if args.readiness_only:
        print(json.dumps(readiness_checks(timeout), ensure_ascii=False, indent=2))
        return 0
    from update_policy import authorize
    out = authorize(get_checks(
        timeout,
        args.session_id,
        args.refresh,
        args.session_cache_dir,
        ttl_seconds=max(0.0, args.ttl),
        cached_only=args.cached_only,
    ))
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def get_checks(timeout: float, session_id: str | None = None, refresh: bool = False,
               session_cache_dir: Path | None = None, *,
               ttl_seconds: float = GLOBAL_CACHE_TTL_SECONDS,
               cached_only: bool = False) -> dict:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'hooks'))
    import mino_continuation as state
    base = session_cache_dir or Path(os.environ.get('CODEX_HOME') or str(Path.home() / '.codex')) / 'hooks'
    fingerprint = local_fingerprint(base)
    global_path = _global_cache_path(base)

    def preflight(checks):
        return checks.get('preflight') if session_id and checks.get('session_id') == session_id else None

    if not refresh:
        if session_id:
            session_path = state.session_checks_path(session_id, base)
            previous = preflight(state.read_json(session_path))
            hit = _cached_valid(previous, fingerprint)
            if hit is not None:
                return {**hit, 'cache_hit': True, 'cache_scope': 'session'}
        if ttl_seconds > 0:
            global_hit = _cached_valid(state.read_json(global_path), fingerprint, ttl_seconds=ttl_seconds)
            if global_hit is not None:
                return {**global_hit, 'cache_hit': True, 'cache_scope': 'global_ttl'}
        if cached_only:
            return {
                'schema': 4,
                'checked_at': int(time.time()),
                'overall_state': 'unknown',
                'check_complete': False,
                'maintenance': 'deferred',
                'cache_hit': False,
                'update_available': False,
                'needs_update': [],
                'consent_required': False,
                'consent_actions': [],
                'unknown_checks': ['maintenance_deferred'],
                'not_installed_checks': [],
            }

    if not session_id:
        out = run_checks(timeout)
        if out.get('check_complete') is True and local_fingerprint(base) == fingerprint:
            try:
                state.atomic_write(global_path, {'fingerprint': fingerprint, 'result': out})
            except OSError:
                pass
        return out

    path = state.session_checks_path(session_id, base)
    previous = preflight(state.read_json(path))

    # Hook transactions must never wait for a network request or a Scout subprocess.
    out = run_checks(timeout)
    with state.session_transaction(session_id, base):
        checks = state.read_json(path)
        current = preflight(checks)
        current_fingerprint = local_fingerprint(base)
        if current != previous:
            hit = _cached_valid(current, current_fingerprint)
            if hit is not None:
                return {**hit, 'cache_hit': True, 'cache_scope': 'session'}
        if fingerprint != current_fingerprint:
            return {**out, 'check_complete': False, 'overall_state': 'unknown',
                    'unknown_checks': [*out.get('unknown_checks', []), 'installation_changed_during_check'],
                    'update_available': False, 'needs_update': [], 'consent_required': False, 'consent_actions': []}
        if checks.get('session_id') != session_id:
            checks = {'session_id': session_id, 'completed': {}}
        checks.pop('preflight', None)
        completed = checks.setdefault('completed', {})
        completed.pop('startup:preflight', None)
        if out.get('check_complete') is True:
            checks['preflight'] = {'fingerprint': fingerprint, 'result': out}
            completed['startup:preflight'] = {'checked_at': out['checked_at'], 'fingerprint': fingerprint}
            try:
                state.atomic_write(global_path, {'fingerprint': fingerprint, 'result': out})
            except OSError:
                pass
        state.atomic_write(path, checks)
    return out


def local_fingerprint(base: Path | None = None) -> str:
    import mino_continuation as state
    return state.installation_fingerprint(base)


if __name__ == '__main__':
    sys.exit(main())
