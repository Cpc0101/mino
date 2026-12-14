"""Configuration loading, validation, and template generation for mino-radar."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlsplit

DEFAULT_CONFIG_PATH = "~/.config/mino/radar.json"
DEFAULT_DB_PATH = "~/.local/share/mino/radar.db"
DEFAULT_NEXUS_URL = "https://nexus.minocc.top"
ALLOWED_MODES = frozenset({"record", "confirm", "auto_run"})
ALLOWED_PLATFORMS = frozenset({"web", "ios", "android", "desktop"})
ALLOWED_LARK_IDENTITIES = frozenset({"bot", "user", "auto", ""})


class ConfigError(ValueError):
    """Raised when the mino-radar configuration file is missing or invalid."""


def resolve_config_path(explicit: str | Path | None = None) -> Path:
    raw = str(explicit or "").strip() or os.environ.get("MINO_RADAR_CONFIG", "").strip() or DEFAULT_CONFIG_PATH
    return Path(raw).expanduser()


def resolve_db_path(explicit: str | Path | None = None) -> Path:
    raw = str(explicit or "").strip() or os.environ.get("MINO_RADAR_DB", "").strip() or DEFAULT_DB_PATH
    return Path(raw).expanduser()


def _resolve_secret(direct: str, env_name: str, env: Mapping[str, str] | None = None) -> str:
    direct_clean = str(direct or "").strip()
    if direct_clean:
        return direct_clean
    key = str(env_name or "").strip()
    if not key:
        return ""
    source = os.environ if env is None else env
    return str(source.get(key, "") or "").strip()


def _clean_str_list(raw: Any, field_name: str) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ConfigError(f"{field_name} must be a list of strings")
    out: list[str] = []
    for item in raw:
        val = str(item or "").strip()
        if val and val not in out:
            out.append(val)
    return out


def _clean_str_dict(raw: Any, field_name: str) -> dict[str, str]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ConfigError(f"{field_name} must be an object mapping strings to strings")
    out: dict[str, str] = {}
    for k, v in raw.items():
        ks = str(k or "").strip()
        vs = str(v or "").strip()
        if ks and vs:
            out[ks] = vs
    return out


def _validate_http_url(value: str, field_name: str, *, allow_empty: bool = False) -> str:
    cleaned = str(value or "").strip().rstrip("/")
    if not cleaned:
        if allow_empty:
            return ""
        raise ConfigError(f"{field_name} is required")
    parsed = urlsplit(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ConfigError(f"{field_name} must be a valid http(s) URL: {cleaned!r}")
    return cleaned


@dataclass(frozen=True)
class NexusConfig:
    url: str = DEFAULT_NEXUS_URL
    token: str = ""
    token_env: str = "MINO_NEXUS_TOKEN"
    timeout_sec: float = 15.0

    def resolved_token(self, env: Mapping[str, str] | None = None) -> str:
        return _resolve_secret(self.token, self.token_env, env)


@dataclass(frozen=True)
class LlmConfig:
    base_url: str = ""
    api_key: str = ""
    api_key_env: str = "OPENAI_API_KEY"
    model: str = "gpt-4o-mini"
    timeout_sec: float = 15.0

    def resolved_api_key(self, env: Mapping[str, str] | None = None) -> str:
        return _resolve_secret(self.api_key, self.api_key_env, env)

    def is_configured(self, env: Mapping[str, str] | None = None) -> bool:
        if not self.base_url.strip() or not self.model.strip():
            return False
        if self.resolved_api_key(env):
            return True
        host = (urlsplit(self.base_url).hostname or "").lower()
        return host in {"localhost", "127.0.0.1", "::1"}


@dataclass(frozen=True)
class LarkCliConfig:
    command: str = "lark-cli"
    identity: str = "bot"
    reply_in_thread: bool = False
    bot_open_ids: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RunDefaults:
    repo_url: str = ""
    revision: str = ""
    platform: str = "web"
    device_id: str = "local:web-auto"
    app_id: str = ""
    env_name: str = "test"
    cases: list[str] = field(default_factory=list)
    base_url: str = ""
    bundle_id: str = ""
    app_path: str = ""
    desktop_driver: str = ""
    timeout_seconds: int = 3600
    notify_lark: bool = True


@dataclass(frozen=True)
class WatchRule:
    id: str
    project_id: str
    chat_id: str
    chat_name: str = ""
    mode: str = "confirm"
    enabled: bool = True
    speaker_roles: dict[str, str] = field(default_factory=dict)
    release_bot_ids: list[str] = field(default_factory=list)
    auto_run_keywords: list[str] = field(default_factory=lambda: ["@Mino 跑", "已发预发", "已发布线上"])
    run_defaults: RunDefaults = field(default_factory=RunDefaults)


@dataclass(frozen=True)
class RadarConfig:
    nexus: NexusConfig
    llm: LlmConfig
    lark_cli: LarkCliConfig
    watch_rules: list[WatchRule]
    config_path: str = ""

    def rules_for_chat(self, chat_id: str) -> list[WatchRule]:
        cid = str(chat_id or "").strip()
        if not cid:
            return []
        return [
            rule
            for rule in self.watch_rules
            if rule.enabled and (rule.chat_id == cid or rule.chat_id == "*")
        ]

    def get_rule(self, rule_id: str) -> WatchRule | None:
        rid = str(rule_id or "").strip()
        for rule in self.watch_rules:
            if rule.id == rid:
                return rule
        return None


def generate_template_config(
    *,
    nexus_url: str = DEFAULT_NEXUS_URL,
    project_id: str = "proj_xxx",
    chat_id: str = "oc_xxx",
    chat_name: str = "项目研发群",
    mode: str = "confirm",
    lark_command: str = "lark-cli",
) -> dict[str, Any]:
    clean_url = _validate_http_url(nexus_url or DEFAULT_NEXUS_URL, "nexus.url")
    clean_mode = str(mode or "confirm").strip().lower()
    if clean_mode not in ALLOWED_MODES:
        raise ConfigError(f"mode must be one of {sorted(ALLOWED_MODES)}, got {mode!r}")
    return {
        "nexus": {
            "url": clean_url,
            "token": "",
            "token_env": "MINO_NEXUS_TOKEN",
        },
        "llm": {
            "base_url": "",
            "api_key": "",
            "api_key_env": "OPENAI_API_KEY",
            "model": "gpt-4o-mini",
            "timeout_sec": 15,
        },
        "lark_cli": {
            "command": str(lark_command or "lark-cli").strip() or "lark-cli",
            "reply_in_thread": False,
        },
        "watch_rules": [
            {
                "id": "rule-default",
                "project_id": str(project_id or "proj_xxx").strip() or "proj_xxx",
                "chat_id": str(chat_id or "oc_xxx").strip() or "oc_xxx",
                "chat_name": str(chat_name or "项目研发群").strip(),
                "mode": clean_mode,
                "enabled": True,
                "speaker_roles": {},
                "release_bot_ids": [],
                "auto_run_keywords": ["@Mino 跑", "已发预发", "已发布线上"],
                "run_defaults": {
                    "repo_url": "",
                    "revision": "",
                    "platform": "web",
                    "device_id": "local:web-auto",
                    "app_id": "",
                    "env_name": "test",
                    "cases": [],
                },
            }
        ],
    }


def write_template_config(
    path: str | Path | None = None,
    *,
    force: bool = False,
    nexus_url: str = DEFAULT_NEXUS_URL,
    project_id: str = "proj_xxx",
    chat_id: str = "oc_xxx",
    chat_name: str = "项目研发群",
    mode: str = "confirm",
    lark_command: str = "lark-cli",
) -> Path:
    target = resolve_config_path(path)
    if target.exists() and not force:
        raise FileExistsError(f"Config already exists: {target} (use --force to overwrite)")
    payload = generate_template_config(
        nexus_url=nexus_url,
        project_id=project_id,
        chat_id=chat_id,
        chat_name=chat_name,
        mode=mode,
        lark_command=lark_command,
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    target.write_text(text, encoding="utf-8")
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass
    return target


def _parse_float(value: Any, default: float, field_name: str) -> float:
    if value is None or value == "":
        return default
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{field_name} must be a positive number") from exc
    if num <= 0:
        raise ConfigError(f"{field_name} must be > 0")
    return num


def _parse_int(value: Any, default: int, field_name: str) -> int:
    if value is None or value == "":
        return default
    try:
        num = int(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{field_name} must be a positive integer") from exc
    if num <= 0:
        raise ConfigError(f"{field_name} must be > 0")
    return num


def parse_config_dict(raw: Any, *, config_path: str = "") -> RadarConfig:
    if not isinstance(raw, dict):
        raise ConfigError("Config root must be a JSON object")

    nexus_raw = raw.get("nexus")
    if nexus_raw is None:
        nexus_raw = {}
    if not isinstance(nexus_raw, dict):
        raise ConfigError("nexus section must be a JSON object")
    nexus = NexusConfig(
        url=_validate_http_url(nexus_raw.get("url") or DEFAULT_NEXUS_URL, "nexus.url"),
        token=str(nexus_raw.get("token") or "").strip(),
        token_env=str(nexus_raw.get("token_env") if "token_env" in nexus_raw else "MINO_NEXUS_TOKEN").strip(),
        timeout_sec=_parse_float(nexus_raw.get("timeout_sec"), 15.0, "nexus.timeout_sec"),
    )

    llm_raw = raw.get("llm")
    if llm_raw is None:
        llm_raw = {}
    if not isinstance(llm_raw, dict):
        raise ConfigError("llm section must be a JSON object")
    llm = LlmConfig(
        base_url=_validate_http_url(llm_raw.get("base_url") or "", "llm.base_url", allow_empty=True),
        api_key=str(llm_raw.get("api_key") or "").strip(),
        api_key_env=str(llm_raw.get("api_key_env") if "api_key_env" in llm_raw else "OPENAI_API_KEY").strip(),
        model=str(llm_raw.get("model") or "gpt-4o-mini").strip() or "gpt-4o-mini",
        timeout_sec=_parse_float(llm_raw.get("timeout_sec"), 15.0, "llm.timeout_sec"),
    )

    lark_raw = raw.get("lark_cli")
    if lark_raw is None:
        lark_raw = {}
    if not isinstance(lark_raw, dict):
        raise ConfigError("lark_cli section must be a JSON object")
    identity = str(lark_raw.get("identity") if "identity" in lark_raw else "bot").strip().lower()
    if identity not in ALLOWED_LARK_IDENTITIES:
        raise ConfigError(f"lark_cli.identity must be one of bot, user, auto; got {identity!r}")
    lark_cli = LarkCliConfig(
        command=str(lark_raw.get("command") or "lark-cli").strip() or "lark-cli",
        identity=identity,
        reply_in_thread=bool(lark_raw.get("reply_in_thread", False)),
        bot_open_ids=_clean_str_list(lark_raw.get("bot_open_ids"), "lark_cli.bot_open_ids"),
    )

    rules_raw = raw.get("watch_rules")
    if rules_raw is None:
        rules_raw = []
    if not isinstance(rules_raw, list):
        raise ConfigError("watch_rules must be a list")

    rules: list[WatchRule] = []
    seen_ids: set[str] = set()
    for idx, item in enumerate(rules_raw):
        prefix = f"watch_rules[{idx}]"
        if not isinstance(item, dict):
            raise ConfigError(f"{prefix} must be an object")
        rule_id = str(item.get("id") or f"rule-{idx + 1}").strip()
        if rule_id in seen_ids:
            raise ConfigError(f"Duplicate watch_rule id: {rule_id!r}")
        seen_ids.add(rule_id)

        project_id = str(item.get("project_id") or "").strip()
        chat_id = str(item.get("chat_id") or "").strip()
        if not project_id:
            raise ConfigError(f"{prefix}.project_id is required")
        if not chat_id:
            raise ConfigError(f"{prefix}.chat_id is required")

        mode = str(item.get("mode") or "confirm").strip().lower()
        if mode not in ALLOWED_MODES:
            raise ConfigError(f"{prefix}.mode must be one of {sorted(ALLOWED_MODES)}, got {mode!r}")

        rd_raw = item.get("run_defaults")
        if rd_raw is None:
            rd_raw = {}
        if not isinstance(rd_raw, dict):
            raise ConfigError(f"{prefix}.run_defaults must be an object")
        platform = str(rd_raw.get("platform") or "web").strip().lower()
        if platform not in ALLOWED_PLATFORMS:
            raise ConfigError(f"{prefix}.run_defaults.platform must be one of {sorted(ALLOWED_PLATFORMS)}")
        run_defaults = RunDefaults(
            repo_url=str(rd_raw.get("repo_url") or "").strip(),
            revision=str(rd_raw.get("revision") or "").strip(),
            platform=platform,
            device_id=str(rd_raw.get("device_id") or "local:web-auto").strip() or "local:web-auto",
            app_id=str(rd_raw.get("app_id") or "").strip(),
            env_name=str(rd_raw.get("env_name") or "test").strip() or "test",
            cases=_clean_str_list(rd_raw.get("cases"), f"{prefix}.run_defaults.cases"),
            base_url=str(rd_raw.get("base_url") or "").strip(),
            bundle_id=str(rd_raw.get("bundle_id") or "").strip(),
            app_path=str(rd_raw.get("app_path") or "").strip(),
            desktop_driver=str(rd_raw.get("desktop_driver") or "").strip(),
            timeout_seconds=_parse_int(rd_raw.get("timeout_seconds"), 3600, f"{prefix}.run_defaults.timeout_seconds"),
            notify_lark=bool(rd_raw.get("notify_lark", True)),
        )

        rules.append(
            WatchRule(
                id=rule_id,
                project_id=project_id,
                chat_id=chat_id,
                chat_name=str(item.get("chat_name") or "").strip(),
                mode=mode,
                enabled=bool(item.get("enabled", True)),
                speaker_roles=_clean_str_dict(item.get("speaker_roles"), f"{prefix}.speaker_roles"),
                release_bot_ids=_clean_str_list(item.get("release_bot_ids"), f"{prefix}.release_bot_ids"),
                auto_run_keywords=_clean_str_list(
                    item.get("auto_run_keywords")
                    if "auto_run_keywords" in item
                    else ["@Mino 跑", "已发预发", "已发布线上"],
                    f"{prefix}.auto_run_keywords",
                ),
                run_defaults=run_defaults,
            )
        )

    return RadarConfig(
        nexus=nexus,
        llm=llm,
        lark_cli=lark_cli,
        watch_rules=rules,
        config_path=config_path,
    )


def load_config(path: str | Path | None = None) -> RadarConfig:
    target = resolve_config_path(path)
    if not target.is_file():
        raise ConfigError(f"Config file not found: {target} (run `mino-radar init` first)")
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigError(f"Failed to read config {target}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Invalid JSON in config {target}: {exc}") from exc
    return parse_config_dict(raw, config_path=str(target))
