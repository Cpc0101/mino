"""Three-layer local message triage funnel for mino-radar.

Layer 1: Deterministic prefilter (bot guard, pure-noise drop, URL/SHA/version extraction).
Layer 2: Deterministic CN/EN rule classifier covering all 5 intents and 10 delivery stages.
Layer 3: Optional local user-configured OpenAI-compatible LLM classifier with safe fallback.
"""

from __future__ import annotations

from http.client import HTTPException
import json
import re
from typing import Any, Iterable
from urllib.error import HTTPError, URLError
from urllib.request import HTTPSHandler, Request, build_opener

from .config import LlmConfig, WatchRule
from .nexus_client import ssl_context

INTENTS = ("stage_signal", "test_request", "bug_report", "record_only", "noise")
DELIVERY_STAGES = (
    "kickoff",
    "tech_review",
    "case_ready",
    "handover",
    "testing",
    "result_review",
    "bug_verify",
    "retest",
    "report",
    "release_verify",
)
NON_AUTOMATED_STAGES = frozenset({
    "kickoff",
    "tech_review",
    "case_ready",
    "handover",
    "result_review",
    "bug_verify",
    "report",
})
AUTOMATED_STAGES = frozenset({"testing", "retest", "release_verify"})
RELEASE_ENVS = ("test", "pre", "prod")
BUG_SEVERITIES = frozenset({"P0", "P1", "P2", "P3"})

_URL_RE = re.compile(r"https?://[^\s<>'\"`]+", re.IGNORECASE)
_URL_TRAILING_PUNCT = ".,;:!?)]}>'\"。，；：！？）】》」』"
_FULL_SHA_RE = re.compile(r"\b([0-9a-fA-F]{40})\b")
_SHORT_SHA_RE = re.compile(r"(?:commit|sha|rev|revision|提交|版本)\s*[:：#=@]?\s*([0-9a-fA-F]{7,12})\b", re.IGNORECASE)
_VERSION_RE = re.compile(r"(?:^|[\s:：(\[【])(v\d+\.\d+(?:\.\d+)?(?:-[0-9A-Za-z._-]+)?|\d+\.\d+\.\d+(?:-[0-9A-Za-z._-]+)?)\b", re.IGNORECASE)
_REQ_ID_RE = re.compile(r"\b((?:REQ|STORY|FEAT|EPIC|TASK|JIRA|PRD|XQ)[-_]?\d{1,8})\b", re.IGNORECASE)
_MENTION_RE = re.compile(r"@[^\s@，。！？,.:：;；()（）\[\]【】]+")
_PUNCT_SPACE_RE = re.compile(r"[\s`~!@#$%^&*()_+\-=\[\]{};:'\",.<>/?\\|，。！？、；：‘’“”（）【】《》「」『』·…—～]+")
_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0000FE00-\U0000FE0F"
    "\U0000200D"
    "]+",
    flags=re.UNICODE,
)
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
_ASCII_WORD_RE = re.compile(r"[a-z0-9][a-z0-9_.-]{1,}", re.IGNORECASE)

_NOISE_TOKENS = frozenset({
    # Chinese acknowledgments / filler
    "收到", "好的", "好滴", "好哒", "好嘞", "好", "嗯", "嗯嗯", "哦", "哦哦", "行", "可以",
    "了解", "明白", "知道了", "知道", "辛苦", "辛苦了", "谢谢", "感谢", "多谢", "收到谢谢",
    "没问题", "ok的", "已阅", "点赞", "赞", "棒", "666", "牛", "牛逼", "哈哈", "哈哈哈",
    "哈哈哈哈", "呵呵", "嘿嘿", "加油", "早", "早安", "晚安", "拜拜", "回见", "路过",
    "围观", "顶", "冲", "蹲", "插眼", "打卡", "签到", "来了", "在的", "收到啦", "好呀",
    "好的收到", "收到好的", "谢谢大佬", "辛苦啦", "多谢大佬",
    # English acknowledgments / filler
    "ok", "okay", "k", "kk", "got it", "gotit", "roger", "ack", "noted", "thanks", "thx",
    "ty", "thank you", "thankyou", "lgtm", "+1", "1", "sure", "yes", "yep", "yup", "nope",
    "np", "cool", "nice", "great", "awesome", "hi", "hello", "hey", "morning", "bye",
    "good", "fine", "copy", "copied", "understood", "sgtm", "tyvm",
})

_SHORT_SIGNAL_CHARS = frozenset("测跑发过挂崩修改提验报")

# Classification regexes
_RE_HANDOVER_REJECT = re.compile(
    r"(提测打回|打回提测|打回重改|冒烟不通过|冒烟失败|准入不通过|拒绝提测|不予提测|handover\s*reject|smoke\s*(?:test\s*)?fail)",
    re.IGNORECASE,
)
_RE_PROD_ENV = re.compile(
    r"(线上|生产环境|生产服|正式环境|正式服|全量发布|已上线|发线上|上线完成|上线了|生产已发|(?<![a-z])prod(?:uction)?(?![a-z])|live\s*release)",
    re.IGNORECASE,
)
_RE_PRE_ENV = re.compile(
    r"(预发|灰度|仿真环境|预生产|(?<![a-z])pre[-_]?prod(?![a-z])|(?<![a-z])staging(?![a-z])|(?<![a-z])pre(?=\s|环境|回归|验证|发布|$)|canary)",
    re.IGNORECASE,
)
_RE_TEST_ENV = re.compile(
    r"(测试环境|联调环境|提测环境|(?<![a-z])(?:fat|uat|sit|qa|test)\s*env(?![a-z])|(?<![a-z])(?:fat|uat|sit)(?![a-z]))",
    re.IGNORECASE,
)
_RE_RELEASE_ACTION = re.compile(
    r"(已发预发|发预发|预发已部署|预发好了|预发部署|预发回归|预发验证|灰度发布|已发线上|已发布线上|已上线|上线完成|上线了|生产已发|线上回归|线上验证|线上冒烟|发布完成|发布成功|部署完成|deployed\s+to\s+(?:pre|staging|prod|production)|released\s+to\s+(?:pre|staging|prod|production)|prod\s*(?:verify|verification|regression)|pre[- ]?release\s*verify)",
    re.IGNORECASE,
)
_RE_RELEASE_DONE = re.compile(
    r"(预发验证通过|预发回归通过|线上回归通过|线上验证通过|线上验证ok|预发验证ok|release\s*verify\s*pass)",
    re.IGNORECASE,
)
_RE_RETEST = re.compile(
    r"(补测|复测|重测|回归验证|回归一下|再跑一遍|重新跑|(?<![a-z])retest(?![a-z])|re-?run|verify\s+fix|(?:已修复|修好了|修复完成|改好了|fixed|resolved).{0,24}(?:测|验|回归|跑|check|verify))",
    re.IGNORECASE,
)
_RE_BUG_VERIFIED = re.compile(
    r"(缺陷已清零|缺陷清零|bug已清零|bug清零|缺陷验证通过|bug验证通过|bug已关闭|问题已验证通过|all\s*bugs?\s*(?:closed|verified|resolved)|bugs?\s*verified)",
    re.IGNORECASE,
)
_RE_REPORT = re.compile(
    r"(测试报告|准出报告|质量报告|发布结论|建议发布|暂缓发布|有条件发布|具备上线条件|可以发布|允许上线|test\s*report|sign[- ]?off|go/no-go|release\s*verdict)",
    re.IGNORECASE,
)
_RE_BUG_ZERO_OR_NEG = re.compile(
    r"(?:0\s*个?\s*(?:阻塞|严重|未关闭|遗留)?\s*(?:bug|缺陷)|无\s*(?:阻塞|严重|新增)?\s*(?:bug|缺陷)|没有\s*(?:新)?(?:bug|缺陷)|no\s+(?:open\s+|blocker\s+)?bugs?)",
    re.IGNORECASE,
)
_RE_BUG_REPORT = re.compile(
    r"(提了个?\s*bug|提\s*bug|发现\s*(?:一个|1个|新)?\s*(?:P[0-3]\s*)?bug|有个\s*bug|新\s*bug|线上\s*bug|缺陷单|发现缺陷|提缺陷|(?:\[|【)\s*bug\s*(?:\]|】)|bug\s*[:：]|报错|异常|崩溃|闪退|白屏|卡死|阻塞问题|严重问题|(?<!\d)(?:500|502|503|504)(?!\d)|nullpointer|(?<![a-z])npe(?![a-z])|crash|exception|traceback|(?<![a-z])P[0123]\s*(?:bug|缺陷|问题))",
    re.IGNORECASE,
)
_RE_HANDOVER = re.compile(
    r"(已提测|提测了|提测完成|提交测试|转测|交付测试|可以开始测|可以测试|请测试|麻烦测试|提测通知|提测单|ready\s*for\s*(?:qa|test|testing)|handed\s*over|(?<![a-z])handover(?![a-z]))",
    re.IGNORECASE,
)
_RE_TEST_REQUEST = re.compile(
    r"(跑一下|跑下用例|跑自动化|执行测试|开始测试|跑冒烟|跑回归|触发测试|帮忙跑|请跑|run\s+(?:tests?|e2e|smoke|regression)|trigger\s+(?:test|run)|start\s+testing)",
    re.IGNORECASE,
)
_RE_RESULT_REVIEW = re.compile(
    r"(测试结果|结果评审|结果同步|验收结果|首轮测试|本轮测试|全部通过|测试通过|用例全部通过|用例通过|test\s*results?|result\s*review|qa\s*pass|testing\s*passed)",
    re.IGNORECASE,
)
_RE_CASE_READY = re.compile(
    r"(测试用例|用例已写|用例已生成|用例评审|用例就绪|用例完成|用例文档|测试方案|test\s*cases?|test\s*plan|cases?\s*ready|case\s*review)",
    re.IGNORECASE,
)
_RE_TECH_REVIEW = re.compile(
    r"(技术评审|技评|方案评审|架构评审|接口评审|排期确认|技术方案|设计文档|tech\s*review|design\s*review|architecture\s*review|(?<![a-z])rfc(?![a-z]))",
    re.IGNORECASE,
)
_RE_KICKOFF = re.compile(
    r"(需求宣讲|需求评审|新需求|需求文档|需求启动|需求立项|立项评审|(?<![a-z])prd(?![a-z])|kick[- ]?off|feature\s*spec|product\s*spec)",
    re.IGNORECASE,
)
_RE_PASS_CUES = re.compile(
    r"(通过|完成|已出|已生成|已写完|已就绪|已定稿|定稿|结束|ok|passed|done|ready|approved|go\b|建议发布)",
    re.IGNORECASE,
)
_RE_BLOCK_CUES = re.compile(
    r"(阻塞|打回|暂缓|不通过|失败|不建议发布|no[- ]?go|blocked|rejected|failed)",
    re.IGNORECASE,
)

_llm_http_opener = build_opener(HTTPSHandler(context=ssl_context()))


def extract_urls(text: str) -> list[str]:
    urls: list[str] = []
    for match in _URL_RE.findall(str(text or "")):
        cleaned = match.rstrip(_URL_TRAILING_PUNCT)
        if cleaned and cleaned not in urls:
            urls.append(cleaned)
    return urls


def _normalize_noise_probe(text: str) -> str:
    no_mentions = _MENTION_RE.sub(" ", text)
    no_emoji = _EMOJI_RE.sub(" ", no_mentions)
    cleaned = _PUNCT_SPACE_RE.sub(" ", no_emoji).strip().lower()
    return cleaned


def deterministic_prefilter(
    msg: dict[str, Any],
    rule: WatchRule,
    *,
    bot_open_ids: Iterable[str] = (),
) -> dict[str, Any]:
    """Layer 1: Drop bots (except release_bot_ids) and pure noise locally with zero cloud calls."""
    raw_text = str(msg.get("raw_text") or "").strip()
    sender_id = str(msg.get("sender_id") or "").strip()
    sender_name = str(msg.get("sender_name") or "").strip()
    sender_type = str(msg.get("sender_type") or "").strip().lower()

    release_bots = set(rule.release_bot_ids)
    is_release_bot = bool(
        (sender_id and sender_id in release_bots)
        or (sender_name and sender_name in release_bots)
    )

    sender_role = ""
    if sender_id and sender_id in rule.speaker_roles:
        sender_role = rule.speaker_roles[sender_id]
    elif sender_name and sender_name in rule.speaker_roles:
        sender_role = rule.speaker_roles[sender_name]
    elif is_release_bot:
        sender_role = "RELEASE_BOT"

    urls = extract_urls(raw_text)
    full_sha_match = _FULL_SHA_RE.search(raw_text)
    full_sha = full_sha_match.group(1).lower() if full_sha_match else ""
    short_sha_match = _SHORT_SHA_RE.search(raw_text) if not full_sha else None
    short_sha = short_sha_match.group(1).lower() if short_sha_match else ""
    version_match = _VERSION_RE.search(raw_text)
    version = version_match.group(1) if version_match else ""
    requirement_ids = list(dict.fromkeys(m.upper() for m in _REQ_ID_RE.findall(raw_text)))

    lowered_raw = raw_text.lower()
    matched_auto_run_keyword = ""
    for kw in rule.auto_run_keywords:
        if kw and kw.lower() in lowered_raw:
            matched_auto_run_keyword = kw
            break

    base_out = {
        "should_drop": False,
        "drop_reason": "",
        "is_release_bot": is_release_bot,
        "sender_role": sender_role,
        "cleaned_text": re.sub(r"\s+", " ", raw_text).strip(),
        "urls": urls,
        "full_sha": full_sha,
        "short_sha": short_sha,
        "version": version,
        "requirement_ids": requirement_ids,
        "matched_auto_run_keyword": matched_auto_run_keyword,
    }

    if not raw_text:
        base_out["should_drop"] = True
        base_out["drop_reason"] = "empty_message"
        return base_out

    own_bots = set(bot_open_ids)
    if not is_release_bot and (sender_type in {"app", "bot"} or (sender_id and sender_id in own_bots)):
        base_out["should_drop"] = True
        base_out["drop_reason"] = "bot_message"
        return base_out

    if is_release_bot or matched_auto_run_keyword or urls or full_sha or requirement_ids:
        return base_out

    probe = _normalize_noise_probe(raw_text)
    if not probe:
        base_out["should_drop"] = True
        base_out["drop_reason"] = "pure_noise"
        return base_out

    if probe in _NOISE_TOKENS:
        base_out["should_drop"] = True
        base_out["drop_reason"] = "pure_noise"
        return base_out

    tokens = probe.split()
    if 1 <= len(tokens) <= 2 and all(tok in _NOISE_TOKENS for tok in tokens):
        base_out["should_drop"] = True
        base_out["drop_reason"] = "pure_noise"
        return base_out

    compact_probe = probe.replace(" ", "")
    if len(compact_probe) <= 2 and not any(ch in _SHORT_SIGNAL_CHARS for ch in compact_probe):
        base_out["should_drop"] = True
        base_out["drop_reason"] = "short_non_signal"
        return base_out

    return base_out


def _tokenize_for_matching(text: str) -> set[str]:
    low = str(text or "").lower()
    tokens: set[str] = set(_ASCII_WORD_RE.findall(low))
    for run in _CJK_RUN_RE.findall(low):
        if len(run) == 1:
            tokens.add(run)
        else:
            for i in range(len(run) - 1):
                tokens.add(run[i : i + 2])
    return tokens


def _match_active_requirement(
    raw_text: str,
    *,
    urls: list[str],
    requirement_ids: list[str],
    active_requirements: list[dict[str, Any]],
    recent_context: list[dict[str, Any]] | None = None,
    allow_fallback_link: bool = True,
) -> tuple[str, str]:
    """Return (requirement_uid, requirement_id) matched against active project requirements."""
    if not active_requirements:
        return "", (requirement_ids[0] if requirement_ids else "")

    low_text = raw_text.lower()
    req_id_set = {rid.lower() for rid in requirement_ids}
    url_set = set(urls)

    # 1. Exact uid, requirement_id, or source/cases URL match
    for item in active_requirements:
        uid = str(item.get("uid") or item.get("requirement_uid") or "").strip()
        rid = str(item.get("requirement_id") or item.get("id") or "").strip()
        if uid and uid.lower() in low_text:
            return uid, rid
        if rid and (rid.lower() in req_id_set or (len(rid) >= 3 and rid.lower() in low_text)):
            return uid, rid
        src_url = str(item.get("source_url") or "").strip()
        cases_url = str(item.get("cases_url") or "").strip()
        if (src_url and src_url in url_set) or (cases_url and cases_url in url_set):
            return uid, rid

    # 2. Direct title substring match (longest title first)
    title_candidates: list[tuple[int, str, str]] = []
    for item in active_requirements:
        uid = str(item.get("uid") or item.get("requirement_uid") or "").strip()
        rid = str(item.get("requirement_id") or item.get("id") or "").strip()
        title = str(item.get("title") or "").strip()
        if uid and len(title) >= 2 and title.lower() in low_text:
            title_candidates.append((len(title), uid, rid))
    if title_candidates:
        title_candidates.sort(reverse=True)
        _, uid, rid = title_candidates[0]
        return uid, rid

    # 3. Token / Chinese bigram overlap
    msg_tokens = _tokenize_for_matching(raw_text)
    best_score = 0.0
    best_pair: tuple[str, str] = ("", "")
    for item in active_requirements:
        uid = str(item.get("uid") or item.get("requirement_uid") or "").strip()
        rid = str(item.get("requirement_id") or item.get("id") or "").strip()
        title = str(item.get("title") or "").strip()
        if not uid or not title:
            continue
        title_tokens = _tokenize_for_matching(title)
        if not title_tokens:
            continue
        overlap = len(msg_tokens & title_tokens)
        ratio = overlap / max(1, len(title_tokens))
        if (ratio >= 0.45 or overlap >= 3) and ratio > best_score:
            best_score = ratio
            best_pair = (uid, rid)
    if best_pair[0]:
        return best_pair

    if not allow_fallback_link:
        return "", (requirement_ids[0] if requirement_ids else "")

    # 4. Recent chat context fallback (most recent linked requirement that is still active)
    by_uid = {
        str(item.get("uid") or item.get("requirement_uid") or "").strip(): item
        for item in active_requirements
    }
    if recent_context:
        for prev in reversed(recent_context):
            prev_uid = str(prev.get("linked_requirement_uid") or "").strip()
            if prev_uid and prev_uid in by_uid and not by_uid[prev_uid].get("completed"):
                item = by_uid[prev_uid]
                return prev_uid, str(item.get("requirement_id") or item.get("id") or "").strip()

    # 5. Sole open requirement fallback
    open_reqs = [item for item in active_requirements if not item.get("completed")]
    if len(open_reqs) == 1:
        sole = open_reqs[0]
        uid = str(sole.get("uid") or sole.get("requirement_uid") or "").strip()
        rid = str(sole.get("requirement_id") or sole.get("id") or "").strip()
        return uid, rid

    return "", (requirement_ids[0] if requirement_ids else "")


def _detect_release_env(text: str) -> str:
    if _RE_PROD_ENV.search(text):
        return "prod"
    if _RE_PRE_ENV.search(text):
        return "pre"
    if _RE_TEST_ENV.search(text):
        return "test"
    return ""


_GENERIC_BRACKET_TAG_RE = re.compile(
    r"^(?:新需求|需求宣讲|需求评审|需求立项|需求|宣讲|立项|PRD|Kickoff|Feature|公告|通知|同步|更新|提测|发版|Bug|缺陷)$",
    re.IGNORECASE,
)


def _extract_suggested_title(raw_text: str) -> str:
    cleaned = _URL_RE.sub("", raw_text)
    cleaned = _MENTION_RE.sub("", cleaned)
    quoted = re.search(r"[《「“\"]([^》」”\"]{2,60})[》」”\"]", cleaned)
    if quoted:
        return quoted.group(1).strip()

    # In Chinese Feishu groups, 【需求名】 often carries the requirement title itself,
    # unless the bracketed text is a generic stage/type tag like 【需求宣讲】 or [PRD].
    for bracket_match in re.finditer(r"(?:【([^】]{2,40})】|\[([^\]]{2,40})\])", cleaned):
        inner = (bracket_match.group(1) or bracket_match.group(2) or "").strip()
        if inner and not _GENERIC_BRACKET_TAG_RE.match(inner):
            return inner[:80]

    # Strip leading generic bracketed tags like 【需求宣讲】 or [PRD]
    cleaned = re.sub(r"^\s*(?:【[^】]{1,20}】|\[[^\]]{1,20}\])\s*", "", cleaned)
    cleaned = re.sub(
        r"^\s*(?:新需求|需求宣讲|需求评审|需求立项|需求|PRD|Kickoff|Feature)\s*[:：\-—]?\s*",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    # Take first meaningful clause before filler/punctuation
    first_clause = re.split(r"[，,。！？!?\n;；]", cleaned, maxsplit=1)[0].strip()
    first_clause = re.sub(
        r"(?:的?\s*(?:PRD|需求文档|文档链接|链接|方案|排期).*$)",
        "",
        first_clause,
        flags=re.IGNORECASE,
    ).strip(" -:：")
    title = first_clause or cleaned.strip()
    return title[:80].strip() or "飞书群新需求"


def _extract_bug_severity(text: str) -> str:
    if re.search(r"\bP0\b|\bS0\b|blocker|致命|阻塞|阻断", text, re.IGNORECASE):
        return "P0"
    if re.search(r"\bP1\b|\bS1\b|critical|严重|高优|崩溃|闪退|白屏|500|502|503|504", text, re.IGNORECASE):
        return "P1"
    if re.search(r"\bP3\b|\bS3\b|minor|低优|体验建议", text, re.IGNORECASE):
        return "P3"
    return "P2"


def _extract_bug_title(raw_text: str) -> str:
    cleaned = _URL_RE.sub("", raw_text)
    cleaned = _MENTION_RE.sub("", cleaned).strip()
    cleaned = re.sub(
        r"^\s*(?:【\s*bug\s*】|\[\s*bug\s*\]|发现\s*(?:一个|1个|新)?\s*(?:P[0-3]\s*)?(?:bug|缺陷)|提了个?\s*(?:P[0-3]\s*)?(?:bug|缺陷)|新\s*bug|bug|缺陷)\s*[:：\-—]?\s*",
        "",
        cleaned,
        flags=re.IGNORECASE,
    ).strip()
    first_line = cleaned.splitlines()[0].strip() if cleaned else ""
    return (first_line or raw_text.strip())[:160]


def _make_summary(raw_text: str, prefix: str = "") -> str:
    compact = re.sub(r"\s+", " ", raw_text).strip()
    if prefix:
        text = f"[{prefix}] {compact}"
    else:
        text = compact
    return text[:280]


def rule_based_triage(
    raw_text: str,
    *,
    sender_role: str = "",
    urls: list[str] | None = None,
    full_sha: str = "",
    active_requirements: list[dict[str, Any]] | None = None,
    is_release_bot: bool = False,
    matched_auto_run_keyword: str = "",
    recent_context: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Layer 2: Deterministic CN/EN classifier covering 5 intents & 10 delivery stages."""
    text = str(raw_text or "").strip()
    url_list = list(urls) if urls is not None else extract_urls(text)
    sha = str(full_sha or "").strip().lower()
    if not sha:
        m = _FULL_SHA_RE.search(text)
        sha = m.group(1).lower() if m else ""
    req_ids = list(dict.fromkeys(m.upper() for m in _REQ_ID_RE.findall(text)))
    role = str(sender_role or "").strip().upper()
    reqs = list(active_requirements or [])
    release_env = _detect_release_env(text)

    result: dict[str, Any] = {
        "source": "rule",
        "intent": "noise",
        "stage_key": "",
        "stage_status": "",
        "reject_handover": False,
        "release_env": release_env,
        "confidence": 0.25,
        "requirement_uid": "",
        "requirement_id": req_ids[0] if req_ids else "",
        "suggested_title": "",
        "summary": _make_summary(text),
        "bug_title": "",
        "bug_severity": "P2",
        "stage_tag": "",
        "revision": sha,
        "urls": url_list,
        "should_create_requirement": False,
        "should_trigger_run": False,
        "reason": "",
    }

    if not text:
        result["reason"] = "empty"
        return result

    # 1. ReleaseBot notification
    if is_release_bot:
        if release_env in {"pre", "prod"} or _RE_RELEASE_ACTION.search(text):
            env = release_env if release_env in {"pre", "prod"} else "prod"
            result.update(
                intent="test_request",
                stage_key="release_verify",
                release_env=env,
                stage_tag=env,
                confidence=0.95,
                should_trigger_run=True,
                summary=_make_summary(text, f"发布触发/{env}"),
                reason="release_bot_deploy",
            )
        elif release_env == "test" or _RE_HANDOVER.search(text) or _RE_TEST_REQUEST.search(text):
            result.update(
                intent="test_request",
                stage_key="testing",
                release_env="test",
                stage_tag="testing",
                confidence=0.92,
                should_trigger_run=True,
                summary=_make_summary(text, "发布触发/test"),
                reason="release_bot_test_deploy",
            )
        else:
            result.update(
                intent="record_only",
                confidence=0.80,
                summary=_make_summary(text, "发布通知"),
                reason="release_bot_notice",
            )

    # 2. Explicit configured auto-run keyword
    elif matched_auto_run_keyword:
        if release_env in {"pre", "prod"}:
            stage_key, stage_tag = "release_verify", release_env
        elif _RE_RETEST.search(text):
            stage_key, stage_tag = "retest", "retest"
        else:
            stage_key, stage_tag = "testing", "testing"
        result.update(
            intent="test_request",
            stage_key=stage_key,
            stage_tag=stage_tag,
            confidence=0.95,
            should_trigger_run=True,
            summary=_make_summary(text, f"自动触发/{stage_tag}"),
            reason=f"auto_run_keyword:{matched_auto_run_keyword}",
        )

    # 3. Handover rejection (must precede bug_report so "提测打回，登录500" maps to handover block)
    elif _RE_HANDOVER_REJECT.search(text):
        result.update(
            intent="stage_signal",
            stage_key="handover",
            stage_status="blocked",
            reject_handover=True,
            confidence=0.93,
            summary=_make_summary(text, "提测打回"),
            reason="handover_rejected",
        )

    # 4. Pre / Prod release verification
    elif _RE_RELEASE_DONE.search(text):
        env = release_env if release_env in {"pre", "prod"} else "prod"
        result.update(
            intent="stage_signal",
            stage_key="release_verify",
            stage_status="active",
            release_env=env,
            confidence=0.88,
            summary=_make_summary(text, f"发布验证/{env}"),
            reason="release_verify_signal",
        )
    elif _RE_RELEASE_ACTION.search(text) and (release_env in {"pre", "prod"} or re.search(r"(预发|灰度|线上|生产|prod|staging)", text, re.IGNORECASE)):
        env = release_env if release_env in {"pre", "prod"} else "prod"
        result.update(
            intent="test_request",
            stage_key="release_verify",
            release_env=env,
            stage_tag=env,
            confidence=0.91,
            should_trigger_run=True,
            summary=_make_summary(text, f"发布回归/{env}"),
            reason="release_deploy_trigger",
        )

    # 5. Retest / bug fix verification request
    elif _RE_RETEST.search(text):
        result.update(
            intent="test_request",
            stage_key="retest",
            stage_tag="retest",
            confidence=0.90,
            should_trigger_run=True,
            summary=_make_summary(text, "补测/复测"),
            reason="retest_request",
        )

    # 6. Bug verification cleared
    elif _RE_BUG_VERIFIED.search(text):
        result.update(
            intent="stage_signal",
            stage_key="bug_verify",
            stage_status="passed",
            confidence=0.89,
            summary=_make_summary(text, "缺陷验证通过"),
            reason="bug_verify_cleared",
        )

    # 7. Test report / release verdict (checked before bug_report so "测试报告: 0阻塞bug" stays report)
    elif _RE_REPORT.search(text) and not re.search(r"(提了个?\s*bug|发现\s*(?:新|P[0-3])?\s*bug)", text, re.IGNORECASE):
        verdict_probe = _RE_BUG_ZERO_OR_NEG.sub("", text)
        is_no_go = bool(
            re.search(r"(暂缓发布|不建议发布|暂不发布|no[- ]?go)", verdict_probe, re.IGNORECASE)
            or (_RE_BLOCK_CUES.search(verdict_probe) and not re.search(r"(建议发布|可以发布|允许上线|\bgo\b)", verdict_probe, re.IGNORECASE))
        )
        status = "blocked" if is_no_go else "passed"
        result.update(
            intent="stage_signal",
            stage_key="report",
            stage_status=status,
            confidence=0.91,
            summary=_make_summary(text, "测试报告"),
            reason="test_report_signal",
        )

    # 8. Bug report
    elif _RE_BUG_REPORT.search(text) and not _RE_BUG_ZERO_OR_NEG.search(text):
        severity = _extract_bug_severity(text)
        bug_title = _extract_bug_title(text)
        conf = 0.93 if (role == "QA" or severity in {"P0", "P1"}) else 0.89
        result.update(
            intent="bug_report",
            stage_key="bug_verify",
            stage_status="active",
            confidence=conf,
            bug_title=bug_title,
            bug_severity=severity,
            summary=_make_summary(f"[{severity}] {bug_title}", "缺陷"),
            reason="bug_report_detected",
        )

    # 9. RD Handover (both handover milestone + testing trigger)
    elif _RE_HANDOVER.search(text):
        conf = 0.94 if (role == "RD" or bool(sha)) else 0.90
        result.update(
            intent="test_request",
            stage_key="handover",
            stage_status="passed",
            release_env=release_env or "test",
            stage_tag="testing",
            confidence=conf,
            should_trigger_run=True,
            summary=_make_summary(text, "提测"),
            reason="handover_signal",
        )

    # 10. Direct test execution request
    elif _RE_TEST_REQUEST.search(text):
        stage_tag = release_env if release_env in {"pre", "prod"} else "testing"
        stage_key = "release_verify" if stage_tag in {"pre", "prod"} else "testing"
        result.update(
            intent="test_request",
            stage_key=stage_key,
            stage_tag=stage_tag,
            confidence=0.90,
            should_trigger_run=True,
            summary=_make_summary(text, "执行测试"),
            reason="explicit_test_request",
        )

    # 11. Test result review
    elif _RE_RESULT_REVIEW.search(text):
        status = "blocked" if _RE_BLOCK_CUES.search(text) else ("passed" if _RE_PASS_CUES.search(text) else "active")
        result.update(
            intent="stage_signal",
            stage_key="result_review",
            stage_status=status,
            confidence=0.88,
            summary=_make_summary(text, "测试结果"),
            reason="result_review_signal",
        )

    # 12. Test cases ready / review
    elif _RE_CASE_READY.search(text):
        status = "passed" if _RE_PASS_CUES.search(text) else "active"
        result.update(
            intent="stage_signal",
            stage_key="case_ready",
            stage_status=status,
            confidence=0.89,
            summary=_make_summary(text, "测试用例"),
            reason="case_ready_signal",
        )

    # 13. Tech review
    elif _RE_TECH_REVIEW.search(text):
        status = "passed" if _RE_PASS_CUES.search(text) else "active"
        result.update(
            intent="stage_signal",
            stage_key="tech_review",
            stage_status=status,
            confidence=0.89,
            summary=_make_summary(text, "技术评审"),
            reason="tech_review_signal",
        )

    # 14. PM PRD / Kickoff
    elif _RE_KICKOFF.search(text):
        status = "passed" if re.search(r"(宣讲完成|评审通过|已定稿|定稿|kickoff\s*done)", text, re.IGNORECASE) else "active"
        conf = 0.94 if (role == "PM" or bool(url_list)) else 0.90
        result.update(
            intent="stage_signal",
            stage_key="kickoff",
            stage_status=status,
            confidence=conf,
            suggested_title=_extract_suggested_title(text),
            summary=_make_summary(text, "需求宣讲"),
            reason="kickoff_prd_signal",
        )

    # Match against active requirements
    is_kickoff = result["stage_key"] == "kickoff"
    has_signal = result["intent"] != "noise"
    matched_uid, matched_rid = _match_active_requirement(
        text,
        urls=url_list,
        requirement_ids=req_ids,
        active_requirements=reqs,
        recent_context=recent_context,
        allow_fallback_link=has_signal and not is_kickoff,
    )
    if matched_uid:
        result["requirement_uid"] = matched_uid
    if matched_rid:
        result["requirement_id"] = matched_rid

    if is_kickoff and not matched_uid:
        result["should_create_requirement"] = True
        if not result["suggested_title"]:
            result["suggested_title"] = _extract_suggested_title(text)

    # 15. Fallback: record_only (requires explicit req match or artifact reference) vs noise
    if result["intent"] == "noise":
        if matched_uid and (url_list or sha or len(text) >= 10):
            result.update(
                intent="record_only",
                confidence=0.86 if (url_list or sha) else 0.72,
                summary=_make_summary(text, "需求动态"),
                reason="matched_requirement_update",
            )
        elif url_list or sha or req_ids:
            # Artifact reference (URL/SHA/REQ-ID) can fall back to recent/sole active requirement
            fb_uid, fb_rid = _match_active_requirement(
                text,
                urls=url_list,
                requirement_ids=req_ids,
                active_requirements=reqs,
                recent_context=recent_context,
                allow_fallback_link=True,
            )
            if fb_uid:
                result["requirement_uid"] = fb_uid
            if fb_rid:
                result["requirement_id"] = fb_rid
            result.update(
                intent="record_only",
                confidence=0.86 if (fb_uid and (url_list or sha)) else 0.70,
                summary=_make_summary(text, "群聊记录"),
                reason="contains_artifact_reference",
            )
        else:
            result["reason"] = "unclassified_chitchat"

    return result


def _build_llm_endpoint(base_url: str) -> str:
    clean = str(base_url or "").strip().rstrip("/")
    if clean.endswith("/chat/completions"):
        return clean
    return f"{clean}/chat/completions"


def _strip_json_fences(content: str) -> str:
    text = str(content or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def llm_triage(
    raw_text: str,
    *,
    llm_config: LlmConfig,
    sender_role: str = "",
    urls: list[str] | None = None,
    full_sha: str = "",
    active_requirements: list[dict[str, Any]] | None = None,
    is_release_bot: bool = False,
    matched_auto_run_keyword: str = "",
    recent_context: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Layer 3: Call user's local OpenAI-compatible LLM, falling back cleanly to rule_based_triage."""
    baseline = rule_based_triage(
        raw_text,
        sender_role=sender_role,
        urls=urls,
        full_sha=full_sha,
        active_requirements=active_requirements,
        is_release_bot=is_release_bot,
        matched_auto_run_keyword=matched_auto_run_keyword,
        recent_context=recent_context,
    )
    if not llm_config.is_configured():
        return baseline

    req_brief = [
        {
            "uid": str(item.get("uid") or item.get("requirement_uid") or ""),
            "id": str(item.get("requirement_id") or item.get("id") or ""),
            "title": str(item.get("title") or ""),
            "current_stage": str(item.get("current_stage") or ""),
        }
        for item in (active_requirements or [])[:20]
    ]
    ctx_brief = [
        {
            "sender_role": str(c.get("sender_role") or ""),
            "text": str(c.get("raw_text") or "")[:160],
            "requirement_uid": str(c.get("linked_requirement_uid") or ""),
        }
        for c in (recent_context or [])[-5:]
    ]

    system_prompt = (
        "You classify a software delivery Feishu group chat message into strict JSON.\n"
        f"Allowed intent: {list(INTENTS)}.\n"
        f"Allowed stage_key: '' or {list(DELIVERY_STAGES)}.\n"
        "Allowed stage_status: '' or 'active', 'passed', 'blocked'.\n"
        f"Allowed release_env: '' or {list(RELEASE_ENVS)}.\n"
        "Return ONLY a JSON object with keys: intent, stage_key, stage_status, reject_handover, "
        "release_env, confidence (0..1 float), requirement_uid, suggested_title, summary, "
        "bug_title, bug_severity (P0|P1|P2|P3), should_create_requirement, should_trigger_run, reason."
    )
    user_payload = {
        "message": raw_text[:1500],
        "sender_role": sender_role,
        "is_release_bot": is_release_bot,
        "urls": list(urls or []),
        "full_sha": full_sha,
        "active_requirements": req_brief,
        "recent_context": ctx_brief,
    }
    body = {
        "model": llm_config.model,
        "temperature": 0.0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
        ],
    }

    endpoint = _build_llm_endpoint(llm_config.base_url)
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    api_key = llm_config.resolved_api_key()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    try:
        req = Request(
            endpoint,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with _llm_http_opener.open(req, timeout=llm_config.timeout_sec) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices:
            return baseline
        content = ((choices[0] or {}).get("message") or {}).get("content")
        parsed = json.loads(_strip_json_fences(str(content or "")))
        if not isinstance(parsed, dict):
            return baseline
    except (HTTPError, URLError, HTTPException, TimeoutError, OSError, ValueError, TypeError, KeyError):
        return baseline

    intent = str(parsed.get("intent") or "").strip()
    if intent not in INTENTS:
        return baseline
    stage_key = str(parsed.get("stage_key") or "").strip()
    if stage_key and stage_key not in DELIVERY_STAGES:
        stage_key = baseline["stage_key"]
    stage_status = str(parsed.get("stage_status") or "").strip().lower()
    if stage_status not in {"", "active", "passed", "blocked"}:
        stage_status = baseline["stage_status"]
    release_env = str(parsed.get("release_env") or "").strip().lower()
    if release_env not in {"", "test", "pre", "prod"}:
        release_env = baseline["release_env"]
    try:
        confidence = max(0.0, min(1.0, float(parsed.get("confidence", baseline["confidence"]))))
    except (TypeError, ValueError):
        confidence = baseline["confidence"]

    valid_uids = {
        str(item.get("uid") or item.get("requirement_uid") or "").strip()
        for item in (active_requirements or [])
    }
    req_uid = str(parsed.get("requirement_uid") or "").strip()
    if req_uid and req_uid not in valid_uids:
        req_uid = baseline["requirement_uid"]
    if not req_uid:
        req_uid = baseline["requirement_uid"]

    severity = str(parsed.get("bug_severity") or baseline["bug_severity"] or "P2").strip().upper()
    if severity not in BUG_SEVERITIES:
        severity = "P2"

    stage_tag = baseline["stage_tag"]
    if intent == "test_request" or parsed.get("should_trigger_run"):
        if release_env in {"pre", "prod"}:
            stage_tag = release_env
        elif stage_key == "retest":
            stage_tag = "retest"
        elif not stage_tag:
            stage_tag = "testing"

    merged = dict(baseline)
    merged.update(
        source="llm",
        intent=intent,
        stage_key=stage_key,
        stage_status=stage_status,
        reject_handover=bool(parsed.get("reject_handover", baseline["reject_handover"])),
        release_env=release_env,
        confidence=confidence,
        requirement_uid=req_uid,
        suggested_title=str(parsed.get("suggested_title") or baseline["suggested_title"]).strip()[:80],
        summary=str(parsed.get("summary") or baseline["summary"]).strip()[:280],
        bug_title=str(parsed.get("bug_title") or baseline["bug_title"]).strip()[:160],
        bug_severity=severity,
        stage_tag=stage_tag,
        should_create_requirement=bool(parsed.get("should_create_requirement", baseline["should_create_requirement"])),
        should_trigger_run=bool(parsed.get("should_trigger_run", intent == "test_request")),
        reason=str(parsed.get("reason") or "llm_classified").strip()[:120],
    )
    # Preserve deterministic auto-run / release-bot guarantees
    if is_release_bot or matched_auto_run_keyword:
        merged["intent"] = baseline["intent"]
        merged["stage_tag"] = baseline["stage_tag"]
        merged["should_trigger_run"] = baseline["should_trigger_run"]
        merged["confidence"] = max(merged["confidence"], baseline["confidence"])
    return merged


def classify_message(
    raw_text: str,
    *,
    prefilter: dict[str, Any],
    active_requirements: list[dict[str, Any]] | None = None,
    recent_context: list[dict[str, Any]] | None = None,
    llm_config: LlmConfig | None = None,
) -> dict[str, Any]:
    """Run Layer 2 rule classification and optional Layer 3 local LLM triage."""
    kwargs = dict(
        sender_role=str(prefilter.get("sender_role") or ""),
        urls=list(prefilter.get("urls") or []),
        full_sha=str(prefilter.get("full_sha") or ""),
        active_requirements=list(active_requirements or []),
        is_release_bot=bool(prefilter.get("is_release_bot", False)),
        matched_auto_run_keyword=str(prefilter.get("matched_auto_run_keyword") or ""),
        recent_context=list(recent_context or []),
    )
    if llm_config is not None and llm_config.is_configured():
        return llm_triage(raw_text, llm_config=llm_config, **kwargs)
    return rule_based_triage(raw_text, **kwargs)
