#!/usr/bin/env python3
"""
Minimal Agent competitor intelligence collector.

The script is intentionally dependency-light:
- JSON config
- optional DuckDuckGo HTML search for live candidates
- manual evidence seeds for verified high-signal sources
- rule-based relevance, capability tagging, and Markdown reporting

Later upgrades can replace `collect_live_search` and `analyze_items` with
Agent-Reach upstream CLIs, Playwright snapshots, or an LLM analyzer.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import re
import sys
import textwrap
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36"
)


@dataclass
class Evidence:
    target: str
    title: str
    source: str
    source_type: str
    language: str
    published_at: Optional[str]
    url: str
    summary: str
    title_zh: str = ""
    summary_zh: str = ""
    confidence: float = 0.5
    tags: List[str] = field(default_factory=list)
    media: List[Dict[str, Any]] = field(default_factory=list)
    relevance_score: float = 0.0
    in_window: bool = False
    raw_query: Optional[str] = None

    @property
    def identity(self) -> str:
        key = self.url or f"{self.target}:{self.title}:{self.summary}"
        return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


def load_config(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def parse_date(value: Optional[str]) -> Optional[dt.date]:
    if not value:
        return None
    value = value.strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%b %d, %Y", "%B %d, %Y"):
        try:
            return dt.datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    match = re.search(r"(20\d{2})[-/](\d{1,2})[-/](\d{1,2})", value)
    if match:
        y, m, d = map(int, match.groups())
        return dt.date(y, m, d)
    return None


def normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(value or "")).strip()


def clean_output(text: str) -> str:
    return "\n".join(line.rstrip() for line in text.splitlines()) + "\n"


def fetch_url(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read().decode(charset, errors="replace")


def duckduckgo_search(query: str, max_results: int = 4) -> List[Dict[str, str]]:
    """Return lightweight search results from DuckDuckGo's HTML endpoint."""
    params = urllib.parse.urlencode({"q": query})
    url = f"https://html.duckduckgo.com/html/?{params}"
    try:
        body = fetch_url(url, timeout=20)
    except Exception as exc:
        print(f"[warn] live search failed for {query!r}: {exc}", file=sys.stderr)
        return []

    results: List[Dict[str, str]] = []

    # DuckDuckGo result blocks are stable enough for this MVP. If the markup
    # changes, this simply degrades to zero live results instead of failing.
    blocks = re.split(r'<div class="result', body)
    for block in blocks[1:]:
        link_match = re.search(
            r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
            block,
            flags=re.S,
        )
        if not link_match:
            continue
        href = html.unescape(link_match.group(1))
        title = strip_tags(link_match.group(2))
        href = unwrap_ddg_url(href)

        snippet_match = re.search(
            r'<a[^>]+class="result__snippet"[^>]*>(.*?)</a>|'
            r'<div[^>]+class="result__snippet"[^>]*>(.*?)</div>',
            block,
            flags=re.S,
        )
        snippet_html = ""
        if snippet_match:
            snippet_html = snippet_match.group(1) or snippet_match.group(2) or ""
        snippet = strip_tags(snippet_html)
        if title and href:
            results.append({"title": title, "url": href, "snippet": snippet})
        if len(results) >= max_results:
            break

    return results


def unwrap_ddg_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    qs = urllib.parse.parse_qs(parsed.query)
    if "uddg" in qs and qs["uddg"]:
        return qs["uddg"][0]
    if url.startswith("//"):
        return "https:" + url
    return url


def strip_tags(markup: str) -> str:
    markup = re.sub(r"<script.*?</script>", " ", markup, flags=re.S | re.I)
    markup = re.sub(r"<style.*?</style>", " ", markup, flags=re.S | re.I)
    return normalize_text(re.sub(r"<[^>]+>", " ", markup))


def evidence_from_manual(config: Dict[str, Any]) -> List[Evidence]:
    items = []
    for raw in config.get("manual_evidence", []):
        items.append(
            Evidence(
                target=raw.get("target", "Unknown"),
                title=raw.get("title", "Untitled"),
                source=raw.get("source", "manual"),
                source_type=raw.get("source_type", "manual"),
                language=raw.get("language", "unknown"),
                published_at=raw.get("published_at"),
                url=raw.get("url", ""),
                summary=raw.get("summary", ""),
                title_zh=raw.get("title_zh", ""),
                summary_zh=raw.get("summary_zh", ""),
                confidence=float(raw.get("confidence", 0.6)),
                media=raw.get("media", []),
            )
        )
    return items


def evidence_from_live_search(config: Dict[str, Any]) -> List[Evidence]:
    if not config.get("live_search_enabled", True):
        return []

    max_results = int(config.get("max_live_results_per_query", 4))
    items: List[Evidence] = []
    for query in config.get("live_search_queries", []):
        for result in duckduckgo_search(query, max_results=max_results):
            target = infer_target(config, " ".join([query, result["title"], result["snippet"]]))
            items.append(
                Evidence(
                    target=target or "Unclassified",
                    title=result["title"],
                    source=urllib.parse.urlparse(result["url"]).netloc or "DuckDuckGo",
                    source_type="search_result",
                    language="unknown",
                    published_at=None,
                    url=result["url"],
                    summary=result["snippet"] or "Search result without snippet; inspect source manually.",
                    confidence=0.35,
                    raw_query=query,
                )
            )
    return items


def infer_target(config: Dict[str, Any], text: str) -> Optional[str]:
    haystack = text.lower()
    best: Tuple[int, Optional[str]] = (0, None)
    for target in config.get("targets", []):
        score = 0
        for alias in target.get("aliases", []):
            if alias.lower() in haystack:
                score += 4
        for kw in target.get("keywords", []):
            if kw.lower() in haystack:
                score += 1
        if score > best[0]:
            best = (score, target.get("name"))
    return best[1]


def analyze_items(
    config: Dict[str, Any],
    evidence: Iterable[Evidence],
    today: dt.date,
) -> List[Evidence]:
    start = today - dt.timedelta(days=int(config.get("window_days", 7)))
    taxonomy = config.get("capability_taxonomy", {})
    target_map = {t["name"]: t for t in config.get("targets", [])}

    analyzed: List[Evidence] = []
    seen: set[str] = set()
    for item in evidence:
        dedupe_key = f"{item.url}::{normalize_text(item.title).lower()}" if item.url else item.identity
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)

        if item.target == "Unclassified":
            inferred = infer_target(config, f"{item.title} {item.title_zh} {item.summary} {item.summary_zh}")
            if inferred:
                item.target = inferred

        full_text = f"{item.title} {item.title_zh} {item.summary} {item.summary_zh}".lower()
        target = target_map.get(item.target, {})

        relevance = item.confidence * 3.0
        for alias in target.get("aliases", []):
            if alias.lower() in full_text:
                relevance += 2.5
        for kw in target.get("keywords", []):
            if kw.lower() in full_text:
                relevance += 1.0

        item.tags = []
        for tag, words in taxonomy.items():
            if any(word.lower() in full_text for word in words):
                item.tags.append(tag)
                relevance += 0.8

        published = parse_date(item.published_at)
        item.in_window = bool(published and start <= published <= today)
        if item.in_window:
            relevance += 1.5
        elif item.published_at:
            relevance -= 0.8
        else:
            relevance -= 0.2

        item.relevance_score = round(max(relevance, 0.0), 2)
        analyzed.append(item)

    analyzed.sort(key=lambda x: (x.in_window, x.relevance_score, x.confidence), reverse=True)
    return analyzed


def source_type_weight(source_type: str) -> str:
    return {
        "official": "高",
        "manual": "中",
        "third_party": "中低",
        "search_result": "低",
    }.get(source_type, "中")


def display_title(item: Evidence) -> str:
    return item.title_zh or item.title


def display_summary(item: Evidence) -> str:
    return item.summary_zh or item.summary


def capability_label(config: Dict[str, Any], tag: str) -> str:
    return config.get("capability_labels", {}).get(tag, tag)


def source_type_label(source_type: str) -> str:
    return {
        "official": "官方",
        "manual": "人工录入",
        "third_party": "第三方",
        "search_result": "搜索候选",
        "social": "社媒",
        "community": "社区",
    }.get(source_type, source_type)


def design_implications(tags: Iterable[str]) -> List[str]:
    tags = set(tags)
    implications = []
    if "design_prototyping" in tags:
        implications.append("设计侧应重点研究“可点选/可框选/可语音补充”的 UI 批注范式，而不是只依赖长 prompt。")
    if "multi_agent" in tags:
        implications.append("多 Agent 正在从后台能力变成前台对象，适合设计任务看板、任务分派、并行状态和跨 Agent 上下文管理。")
    if "browser_computer_use" in tags:
        implications.append("浏览器/电脑操控需要显性权限、可见执行轨迹、随时接管和失败恢复，不能只做黑盒自动化。")
    if "tool_ecosystem" in tags:
        implications.append("插件、MCP、ACP、custom tools 会让 Agent 产品更像工作台，设计上要处理工具发现、授权和调用日志。")
    if "workflow_execution" in tags:
        implications.append("长任务应提供阶段计划、进度、证据、产物预览和中途纠偏入口，降低用户等待焦虑。")
    if "enterprise_control" in tags:
        implications.append("团队版 Agent 需要角色、权限、审计和敏感操作边界，设计团队要把治理体验前置考虑。")
    if "memory_context" in tags:
        implications.append("上下文不应隐藏在模型内部，需要可视化来源、占用、共享范围和清理机制。")
    return implications


def render_markdown(config: Dict[str, Any], items: List[Evidence], today: dt.date) -> str:
    window_days = int(config.get("window_days", 7))
    start = today - dt.timedelta(days=window_days)
    in_window = [i for i in items if i.in_window]
    baseline = [i for i in items if not i.in_window]
    all_tags = sorted({tag for item in in_window for tag in item.tags})

    def media_markdown(item: Evidence) -> List[str]:
        def report_media_url(url: str) -> str:
            if not url or re.match(r"^(https?:|data:|/|\.\./)", url):
                return url
            return f"../{url}"

        media_lines: List[str] = []
        for media in item.media[:2]:
            url = report_media_url(media.get("url", ""))
            if not url:
                continue
            title = media.get("title_zh") or media.get("title") or "视觉证据"
            caption = media.get("caption_zh") or media.get("caption") or "视觉证据，需结合原始来源理解。"
            source_url = media.get("source_url") or item.url
            media_lines.append(f"  - 视觉证据：![{title}]({url})")
            media_lines.append(f"    - 说明：{caption}")
            if source_url:
                media_lines.append(f"    - 来源：[{source_url}]({source_url})")
        return media_lines

    lines: List[str] = []
    lines.append(f"# {config.get('report_title', 'Agent Competitor Intelligence')}")
    lines.append("")
    lines.append(f"- 生成日期：{today.isoformat()}")
    lines.append(f"- 时间窗口：{start.isoformat()} 至 {today.isoformat()}（近 {window_days} 天）")
    lines.append("- 说明：本报告由 MVP 脚本自动生成；低置信来源需人工复核。")
    lines.append("")

    lines.append("## 今日重点结论")
    if in_window:
        top_targets = summarize_target_counts(in_window)
        lines.append(f"- 近七天抓到 {len(in_window)} 条窗口内证据，覆盖：{', '.join(top_targets)}。")
        if all_tags:
            lines.append(f"- 高频能力标签：{', '.join(capability_label(config, tag) for tag in all_tags)}。")
        for implication in design_implications(all_tags)[:5]:
            lines.append(f"- {implication}")
    else:
        lines.append("- 未抓到明确处于时间窗口内的高置信证据；建议扩大信源或补充人工种子。")
    lines.append("")

    lines.append("## 能力矩阵")
    taxonomy = list(config.get("capability_taxonomy", {}).keys())
    header = ["竞品"] + [capability_label(config, tag) for tag in taxonomy] + ["近七天证据数", "最高置信"]
    lines.append("| " + " | ".join(header) + " |")
    lines.append("| " + " | ".join(["---"] * len(header)) + " |")
    for target in [t["name"] for t in config.get("targets", [])]:
        target_items = [i for i in in_window if i.target == target]
        target_tags = {tag for i in target_items for tag in i.tags}
        max_conf = max([i.confidence for i in target_items], default=0)
        row = [target]
        row.extend(["✓" if tag in target_tags else "" for tag in taxonomy])
        row.extend([str(len(target_items)), f"{max_conf:.2f}" if max_conf else "-"])
        lines.append("| " + " | ".join(row) + " |")
    lines.append("")

    lines.append("## 竞品能力卡片")
    for target in [t["name"] for t in config.get("targets", [])]:
        target_window = [i for i in in_window if i.target == target]
        target_base = [i for i in baseline if i.target == target]
        lines.append(f"### {target}")
        if not target_window:
            lines.append("- 近七天未发现高置信新证据。")
        else:
            for item in target_window[:4]:
                lines.append(f"- **{display_title(item)}**（{item.source}，{item.published_at or '日期待确认'}，置信度 {source_type_weight(item.source_type)}）")
                lines.append(f"  - 信号：{display_summary(item)}")
                if item.tags:
                    lines.append(f"  - 标签：{', '.join(capability_label(config, tag) for tag in item.tags)}")
                lines.extend(media_markdown(item))
                lines.append(f"  - 证据：[{item.url}]({item.url})")
        if target_base:
            lines.append("- 历史基线/补充证据：")
            for item in target_base[:2]:
                date_note = item.published_at or "日期待确认"
                lines.append(f"  - {display_title(item)}（{date_note}）：[{item.url}]({item.url})")
        lines.append("")

    lines.append("## 可借鉴交互范式")
    implications = design_implications({tag for item in items for tag in item.tags})
    if implications:
        for idx, item in enumerate(implications, start=1):
            lines.append(f"{idx}. {item}")
    else:
        lines.append("- 暂无足够标签生成交互范式建议。")
    lines.append("")

    lines.append("## 值得继续跟进的问题")
    lines.extend(
        [
            "- Cursor 的 Design Mode 是否能迁移到我方设计/Agent 协同：框选元素、语音补充、视觉上下文如何落到具体任务？",
            "- Devin Desktop 的 Agent Command Center 是否意味着“管理多个 Agent”会成为下一代 IDE/工作台主界面？",
            "- Codex Sites/annotations 是否会把 Agent 从代码交付推进到可交互产品原型交付？",
            "- Manus 的 Wide Research/Browser Operator 需要更多一手验证，尤其是权限、可控性、失败恢复体验。",
        ]
    )
    lines.append("")

    lines.append("## 人工 Review 模板")
    lines.append("| 证据 | 人工分数(0-10) | 动作 | 判断理由 | 下一步 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for item in in_window[:10]:
        lines.append(f"| {item.target} / {display_title(item)} |  | keep / ignore / follow_up / knowledge_base / design_topic |  |  |")
    lines.append("")

    lines.append("## 原始证据列表")
    for item in items:
        marker = "窗口内" if item.in_window else "基线/待确认"
        lines.append(
            f"- [{marker}] {item.target}｜{display_title(item)}｜{source_type_label(item.source_type)}｜"
            f"{item.published_at or '日期待确认'}｜score={item.relevance_score}｜"
            f"[link]({item.url})"
        )

    return "\n".join(lines).rstrip() + "\n"


def render_html(config: Dict[str, Any], items: List[Evidence], today: dt.date) -> str:
    window_days = int(config.get("window_days", 7))
    start = today - dt.timedelta(days=window_days)
    in_window = [i for i in items if i.in_window]
    baseline = [i for i in items if not i.in_window]
    taxonomy = list(config.get("capability_taxonomy", {}).keys())
    all_tags = sorted({tag for item in in_window for tag in item.tags})
    target_names = [t["name"] for t in config.get("targets", [])]

    def frontpage_priority(item: Evidence) -> float:
        score = item.relevance_score
        tags = set(item.tags)
        if item.media:
            score += 4
        if "design_prototyping" in tags:
            score += 5
        if "browser_computer_use" in tags:
            score += 3
        if {"design_prototyping", "browser_computer_use"} <= tags:
            score += 6
        if item.source_type == "official":
            score += 1
        if "multi_agent" in tags:
            score += 2
        if item.source_type in {"third_party", "search_result"}:
            score -= 4
        if item.confidence < 0.65:
            score -= 6
        return score

    top_items = sorted(in_window, key=lambda x: (frontpage_priority(x), x.relevance_score, x.confidence), reverse=True)[:3]
    review_items = sorted(in_window, key=lambda x: (x.relevance_score, x.confidence), reverse=True)[:10]

    def h(value: Any) -> str:
        return html.escape(str(value or ""), quote=True)

    def link(url: str) -> str:
        safe = h(url)
        return f'<a href="{safe}" target="_blank" rel="noreferrer">{safe}</a>'

    def compact_link(url: str, label: str = "打开来源") -> str:
        safe = h(url)
        return f'<a href="{safe}" target="_blank" rel="noreferrer">{h(label)}</a>' if safe else '<span class="muted">无链接</span>'

    def chip(value: str) -> str:
        return f'<span class="chip">{h(value)}</span>'

    def tag_chip(tag: str) -> str:
        return chip(capability_label(config, tag))

    def media_label(media_type: str) -> str:
        return {
            "screenshot": "截图",
            "video_thumbnail": "视频缩略图",
            "gif": "GIF",
            "recording": "录屏",
            "official_cover": "官方封面",
        }.get(media_type, media_type or "媒体")

    def media_title(media: Dict[str, Any]) -> str:
        return media.get("title_zh") or media.get("title") or media_label(str(media.get("type", "")))

    def media_caption(media: Dict[str, Any]) -> str:
        return media.get("caption_zh") or media.get("caption") or "视觉证据，需结合原始来源理解。"

    def media_source_url(media: Dict[str, Any], fallback: str) -> str:
        return media.get("source_url") or fallback

    def report_media_url(url: str) -> str:
        if not url or re.match(r"^(https?:|data:|/|\.\./)", url):
            return url
        return f"../{url}"

    def media_strip(item: Evidence, limit: int = 2, compact: bool = False) -> str:
        selected = item.media[:limit]
        if not selected:
            return '<div class="media-empty">暂无截图/录屏，建议在 Review 时补一手截图。</div>' if not compact else ""
        cards = []
        for media in selected:
            url = h(report_media_url(media.get("url", "")))
            if not url:
                continue
            source_url = h(media_source_url(media, item.url))
            title = h(media_title(media))
            caption = h(media_caption(media))
            kind = h(media_label(str(media.get("type", ""))))
            cards.append(
                f"""
                <figure class="media-card">
                  <a href="{source_url}" target="_blank" rel="noreferrer">
                    <img src="{url}" alt="{title}" loading="lazy">
                  </a>
                  <figcaption>
                    <span>{kind}</span>
                    <strong>{title}</strong>
                    <em>{caption}</em>
                  </figcaption>
                </figure>
                """
            )
        classes = "media-strip compact" if compact else "media-strip"
        if len(cards) == 1:
            classes += " single"
        return f'<div class="{classes}">{"".join(cards)}</div>' if cards else ""

    def confidence_class(item: Evidence) -> str:
        if item.confidence >= 0.85:
            return "high"
        if item.confidence >= 0.65:
            return "medium"
        return "low"

    def confidence_label(item: Evidence) -> str:
        if item.confidence >= 0.85:
            return "高置信"
        if item.confidence >= 0.65:
            return "中置信"
        return "待复核"

    def recommended_action(item: Evidence) -> Tuple[str, str]:
        tags = set(item.tags)
        if item.confidence < 0.65 or item.source_type in {"third_party", "search_result"}:
            return ("继续核验", "先补官方来源或一手体验，再进入结论。")
        if "design_prototyping" in tags or "browser_computer_use" in tags:
            return ("转设计议题", "拆成可框选、可接管、可预览的交互方案。")
        if "multi_agent" in tags:
            return ("做方案发散", "讨论多 Agent 管理台、任务分派和并行状态。")
        if "tool_ecosystem" in tags or "memory_context" in tags:
            return ("持续追踪", "观察工具授权、上下文共享和调用日志如何产品化。")
        if "enterprise_control" in tags:
            return ("纳入治理清单", "补充角色、权限、审计和敏感操作边界。")
        return ("保留观察", "作为能力变化背景，等待更多信号。")

    def why_matters(item: Evidence) -> str:
        tags = set(item.tags)
        if "multi_agent" in tags:
            return "多 Agent 正在从后台调度能力变成前台工作台对象，会影响任务看板、状态可视化和上下文共享。"
        if "design_prototyping" in tags and "browser_computer_use" in tags:
            return "它把用户意图从长 prompt 拉回到可见界面对象，适合设计团队借鉴“指哪改哪”的交互。"
        if "design_prototyping" in tags:
            return "Agent 交付物正在从代码扩展到可交互原型，设计协同入口会前移。"
        if "tool_ecosystem" in tags:
            return "工具、协议和插件会让 Agent 产品更像工作台，授权、发现和调用日志会成为体验重点。"
        if "enterprise_control" in tags:
            return "企业级 Agent 的瓶颈不只是能力，而是治理、权限和组织内可控部署。"
        if "memory_context" in tags:
            return "上下文成为可管理资源后，用户需要看到来源、占用、共享范围和清理机制。"
        if "workflow_execution" in tags:
            return "长任务 Agent 需要阶段计划、证据链、进度和中途纠偏，不然用户只能等待黑盒结果。"
        return "这条信号能补充竞品能力边界，适合进入每日 Review。"

    def hero_judgement() -> str:
        tags = set(all_tags)
        if {"design_prototyping", "multi_agent"} <= tags:
            return "本周最值得讨论的是：通用 Agent 正在从对话/代码助手转向可视化工作台，多 Agent 管理和指向式批注会成为前台体验。"
        if "design_prototyping" in tags:
            return "本周最值得讨论的是：Agent 交互正在从长文本指令转向可见对象、可选区和可预览的设计协同。"
        if "multi_agent" in tags:
            return "本周最值得讨论的是：多 Agent 编排开始产品化，任务分派、状态追踪和上下文共享会进入主界面。"
        return "本周信号以能力补齐为主，建议先完成高价值证据 Review，再决定是否进入方案讨论。"

    def matrix_status(target: str, tag: str) -> Tuple[str, str]:
        current = [i for i in in_window if i.target == target and tag in i.tags]
        base = [i for i in baseline if i.target == target and tag in i.tags]
        if current:
            confirmed = [i for i in current if i.confidence >= 0.85 and i.source_type == "official"]
            if not confirmed:
                return ("待确认", "review")
            if base or len(current) > 1:
                return ("强化", "strengthened")
            return ("新增", "new")
        if base:
            return ("已有", "existing")
        return ("", "")

    def target_change_summary(target: str, target_items: List[Evidence]) -> Tuple[str, str]:
        tags = {tag for item in target_items for tag in item.tags}
        if not target_items:
            return ("近七天无新增", "本周没有进入窗口的高价值信号，维持基线观察。")
        if all(item.confidence < 0.65 or item.source_type in {"third_party", "search_result"} for item in target_items):
            return ("待核验能力线索", "当前主要来自第三方或低置信来源，需要补官方信息或一手体验后再进入结论。")
        if "multi_agent" in tags:
            return ("从助手转向 Agent 工作台", "重点看任务分派、并行状态、本地/云端 Agent 管理和共享上下文。")
        if "design_prototyping" in tags and "browser_computer_use" in tags:
            return ("强化可视化指令入口", "重点看框选元素、语音补充、视觉上下文和执行中纠偏。")
        if "design_prototyping" in tags:
            return ("从代码交付扩展到原型交付", "重点看 annotations、Sites、canvas 等可交互产物交付方式。")
        if "enterprise_control" in tags:
            return ("补齐企业治理体验", "重点看角色、权限、审计和敏感操作边界。")
        return ("能力信号更新", "作为竞品能力边界变化进入每日 Review。")

    def evidence_rank_for_tag(item: Evidence, tag: str) -> float:
        text = f"{item.title} {item.title_zh} {item.summary} {item.summary_zh}".lower()
        score = item.confidence * 5 + item.relevance_score
        if item.source_type == "official":
            score += 2
        if tag == "design_prototyping" and any(word in text for word in ["design mode", "select", "selection", "canvas", "annotation", "批注", "框选", "多选", "视觉"]):
            score += 5
        if tag == "browser_computer_use" and any(word in text for word in ["browser", "computer use", "operator", "click", "浏览器", "电脑", "接管"]):
            score += 4
        if tag == "multi_agent" and any(word in text for word in ["command center", "subagent", "subagents", "agent client", "多 agent", "管理台"]):
            score += 4
        if tag == "memory_context" and any(word in text for word in ["context", "memory", "上下文", "记忆"]):
            score += 4
        return score

    def dimension_scores(item: Evidence) -> Dict[str, int]:
        tags = set(item.tags)
        action, _ = recommended_action(item)
        relevance = min(10, max(1, round(item.relevance_score / 2)))
        novelty = 8 if item.in_window else 5
        if "design_prototyping" in tags or "multi_agent" in tags:
            novelty = min(10, novelty + 1)
        credibility = min(10, max(1, round(item.confidence * 10)))
        actionability = 8 if action in {"转设计议题", "做方案发散"} else 6
        if action == "继续核验":
            actionability = 5
        reuse_value = 8 if tags.intersection({"design_prototyping", "multi_agent", "workflow_execution", "memory_context"}) else 6
        return {
            "相关性": relevance,
            "新颖性": novelty,
            "可信度": credibility,
            "可行动性": actionability,
            "复用价值": reuse_value,
        }

    def quadrant_name(item: Evidence) -> str:
        high_value = item.relevance_score >= 12
        high_confidence = item.confidence >= 0.85 and item.source_type == "official"
        if high_value and high_confidence:
            return "高价值高可信"
        if high_value:
            return "高价值待核验"
        if high_confidence:
            return "背景跟踪"
        return "低优先级线索"

    insight_specs = {
        "design_prototyping": (
            "指向式设计批注",
            "竞品开始让 Agent 看见 UI 对象、选区、视觉关系和产物预览。",
            "我方应把输入从长 prompt 拆成“选择对象 + 补充意图 + 修改预览 + 可回退”。",
            "做一版选区批注/语音补充的交互小样。",
        ),
        "multi_agent": (
            "多 Agent 管理台",
            "Devin Desktop 这类产品把多个 Agent 变成可管理对象，而不是隐藏在后台。",
            "我方需要设计 Agent 队列、角色分工、运行状态、接管入口和跨 Agent 上下文。",
            "画一版多 Agent 任务看板和状态流转图。",
        ),
        "browser_computer_use": (
            "可见执行与接管",
            "浏览器/电脑操作能力越强，用户越需要知道 Agent 正在看什么、做什么、下一步是什么。",
            "执行轨迹、权限确认、失败恢复和人工接管不应是异常流程，而应成为主流程能力。",
            "定义一套浏览器操作的权限和接管组件。",
        ),
        "tool_ecosystem": (
            "工具生态产品化",
            "插件、MCP、ACP、custom tools 正在把 Agent 从单点能力推向工作台生态。",
            "工具发现、授权、调用日志、失败解释和推荐工具会成为核心体验资产。",
            "整理工具调用卡片和授权弹窗的设计规范。",
        ),
        "workflow_execution": (
            "长任务过程感",
            "Agent 任务越来越长，用户不能只等最终结果。",
            "需要阶段计划、证据链、产物预览、中途纠偏和完成后复盘。",
            "补一版长任务进度与纠偏机制。",
        ),
        "enterprise_control": (
            "团队治理前置",
            "企业级 Agent 正在补角色、权限、管理和审计能力。",
            "设计不能只服务个人效率，还要覆盖团队空间、权限边界和敏感操作确认。",
            "把治理能力加入团队版 Agent 的体验清单。",
        ),
        "memory_context": (
            "上下文可管理",
            "上下文和记忆不再只是模型内部状态，而是需要被用户理解和维护的资源。",
            "需要可视化来源、占用、共享范围、过期策略和清理动作。",
            "设计上下文使用报告和共享范围面板。",
        ),
    }

    target_counts_map = {target: len([i for i in in_window if i.target == target]) for target in target_names}
    max_target_count = max(target_counts_map.values() or [1])
    target_bar_items = []
    for target in target_names:
        count = target_counts_map.get(target, 0)
        width = int((count / max_target_count) * 100) if max_target_count else 0
        target_bar_items.append(
            f'<div class="bar-row"><span>{h(target)}</span><div class="bar-track"><div class="bar-fill" style="width:{width}%"></div></div><strong>{count}</strong></div>'
        )

    tag_counts_map = {tag: len([i for i in in_window if tag in i.tags]) for tag in taxonomy}
    max_tag_count = max(tag_counts_map.values() or [1])
    tag_bar_items = []
    for tag in taxonomy:
        count = tag_counts_map.get(tag, 0)
        width = int((count / max_tag_count) * 100) if max_tag_count else 0
        tag_bar_items.append(
            f'<div class="bar-row"><span>{h(capability_label(config, tag))}</span><div class="bar-track"><div class="bar-fill secondary" style="width:{width}%"></div></div><strong>{count}</strong></div>'
        )

    timeline_items = []
    for item in sorted(in_window, key=lambda x: (x.published_at or "", x.target)):
        timeline_items.append(
            f'<div class="timeline-item"><span>{h(item.published_at or "日期待确认")}</span><strong>{h(item.target)}</strong><em>{h(display_title(item))}</em></div>'
        )

    source_counts: Dict[str, int] = {}
    for item in in_window:
        label = source_type_label(item.source_type)
        source_counts[label] = source_counts.get(label, 0) + 1
    source_pills = "".join(
        f'<span class="source-pill"><strong>{h(name)}</strong>{count}</span>'
        for name, count in sorted(source_counts.items(), key=lambda x: x[1], reverse=True)
    ) or '<span class="muted">暂无窗口内来源</span>'

    top_signal_cards = []
    for index, item in enumerate(top_items, start=1):
        action, hint = recommended_action(item)
        tags = "".join(tag_chip(t) for t in item.tags)
        top_signal_cards.append(
            f"""
            <article class="signal-card priority-{index}">
              <div class="signal-rank">Top {index}</div>
              <div class="signal-body">
                <div class="evidence-meta">
                  <span class="badge {confidence_class(item)}">{confidence_label(item)}</span>
                  <span>{h(item.target)}</span>
                  <span>{h(source_type_label(item.source_type))}</span>
                  <span>{h(item.published_at or '日期待确认')}</span>
                </div>
                <h3>{h(display_title(item))}</h3>
                <p>{h(why_matters(item))}</p>
                {media_strip(item, limit=2, compact=True)}
                <div class="action-line"><strong>{h(action)}</strong><span>{h(hint)}</span></div>
                <div class="tags">{tags}</div>
                <p class="source-link">{compact_link(item.url)}</p>
              </div>
            </article>
            """
        )
    if not top_signal_cards:
        top_signal_cards.append('<p class="muted">暂无窗口内高价值信号，建议扩大信源或补充人工种子。</p>')

    insight_cards = []
    for tag in taxonomy:
        if tag not in all_tags or tag not in insight_specs:
            continue
        title, observation, design_take, next_action = insight_specs[tag]
        evidence_for_tag = sorted(
            [i for i in in_window if tag in i.tags],
            key=lambda item: evidence_rank_for_tag(item, tag),
            reverse=True,
        )[:2]
        evidence_links = "".join(
            f'<li><strong>{h(item.target)}</strong>：{compact_link(item.url, display_title(item))}</li>'
            for item in evidence_for_tag
        )
        insight_cards.append(
            f"""
            <article class="insight-card">
              <div class="insight-label">{h(capability_label(config, tag))}</div>
              <h3>{h(title)}</h3>
              <p><strong>观察：</strong>{h(observation)}</p>
              <p><strong>设计启发：</strong>{h(design_take)}</p>
              <p><strong>本周动作：</strong>{h(next_action)}</p>
              <ul class="evidence-links">{evidence_links}</ul>
            </article>
            """
        )
    insight_cards_html = "".join(insight_cards) or '<p class="muted">暂无足够标签生成设计启发。</p>'

    quadrant_buckets = {
        "高价值高可信": [],
        "高价值待核验": [],
        "背景跟踪": [],
        "低优先级线索": [],
    }
    for item in in_window:
        quadrant_buckets[quadrant_name(item)].append(item)
    quadrant_html = ""
    for name, bucket in quadrant_buckets.items():
        entries = "".join(f"<li>{h(display_title(item))}</li>" for item in bucket[:3]) or '<li class="muted">暂无</li>'
        quadrant_html += f'<div class="quadrant"><h3>{h(name)}</h3><ul>{entries}</ul></div>'

    rows = []
    for target in target_names:
        target_items = [i for i in in_window if i.target == target]
        max_conf = max([i.confidence for i in target_items], default=0)
        cells = [f"<th>{h(target)}</th>"]
        for tag in taxonomy:
            status, status_class = matrix_status(target, tag)
            cell = f'<span class="matrix-pill {status_class}">{h(status)}</span>' if status else ""
            cells.append(f"<td>{cell}</td>")
        cells.append(f"<td>{len(target_items)}</td>")
        cells.append(f"<td>{h(f'{max_conf:.2f}' if max_conf else '-')}</td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")

    cards = []
    for target in target_names:
        target_window = [i for i in in_window if i.target == target]
        target_base = [i for i in baseline if i.target == target]
        change_title, change_desc = target_change_summary(target, target_window)
        target_tags = sorted({tag for i in target_window for tag in i.tags})
        target_tag_chips = "".join(tag_chip(t) for t in target_tags) or '<span class="muted">暂无本周标签</span>'
        body = []
        if not target_window:
            body.append('<p class="muted">近七天未发现高置信新证据。</p>')
        for item in target_window[:4]:
            tags = "".join(tag_chip(t) for t in item.tags)
            original = ""
            if item.title_zh or item.summary_zh:
                original = (
                    f'<details class="original"><summary>英文原文 / Source text</summary>'
                    f'<p><strong>{h(item.title)}</strong></p><p>{h(item.summary)}</p></details>'
                )
            body.append(
                f"""
                <article class="mini-evidence">
                  <div class="evidence-meta">
                    <span class="badge {confidence_class(item)}">{confidence_label(item)}</span>
                    <span>{h(item.source)}</span>
                    <span>{h(item.published_at or '日期待确认')}</span>
                  </div>
                  <h4>{h(display_title(item))}</h4>
                  <p>{h(display_summary(item))}</p>
                  {media_strip(item, limit=2, compact=True)}
                  <div class="tags">{tags}</div>
                  {original}
                  <p class="source-link">{compact_link(item.url, '查看证据原文')}</p>
                </article>
                """
            )
        if target_base:
            base_items = "".join(
                f'<li>{h(display_title(item))} <span class="muted">({h(item.published_at or "日期待确认")})</span> {compact_link(item.url, "来源")}</li>'
                for item in target_base[:2]
            )
            body.append(f'<details class="baseline"><summary>历史基线/补充证据</summary><ul>{base_items}</ul></details>')
        cards.append(
            f"""
            <section class="target-card">
              <div class="target-head">
                <h3>{h(target)}</h3>
                <span class="target-count">{len(target_window)} 条本周信号</span>
              </div>
              <div class="target-change">
                <strong>{h(change_title)}</strong>
                <p>{h(change_desc)}</p>
              </div>
              <div class="tags">{target_tag_chips}</div>
              {"".join(body)}
            </section>
            """
        )

    evidence_rows = []
    for item in items:
        marker = "窗口内" if item.in_window else "基线/待确认"
        tags = ", ".join(capability_label(config, tag) for tag in item.tags) if item.tags else "-"
        evidence_rows.append(
            "<tr>"
            f"<td>{h(marker)}</td>"
            f"<td>{h(item.target)}</td>"
            f"<td>{h(display_title(item))}</td>"
            f"<td>{h(source_type_label(item.source_type))}</td>"
            f"<td>{h(item.published_at or '日期待确认')}</td>"
            f"<td>{h(tags)}</td>"
            f"<td>{len(item.media) if item.media else '-'}</td>"
            f"<td>{h(item.relevance_score)}</td>"
            f"<td>{compact_link(item.url, '打开')}</td>"
            "</tr>"
        )

    review_cards = []
    for item in review_items:
        action, hint = recommended_action(item)
        dims = dimension_scores(item)
        dim_html = "".join(
            f'<span class="dim"><strong>{h(name)}</strong>{score}</span>'
            for name, score in dims.items()
        )
        review_cards.append(
            f"""
            <article class="review-card" data-evidence-id="{h(item.identity)}">
              <div class="review-top">
                <span class="badge {confidence_class(item)}">{confidence_label(item)}</span>
                <span class="muted">{h(item.identity)}</span>
              </div>
              <h3>{h(display_title(item))}</h3>
              <p>{h(why_matters(item))}</p>
              {media_strip(item, limit=2, compact=True)}
              <div class="review-suggestion"><strong>推荐动作：{h(action)}</strong><span>{h(hint)}</span></div>
              <div class="dimensions">{dim_html}</div>
              <div class="review-controls">
                <label>人工分数 <input type="number" min="0" max="10" placeholder="0-10"></label>
                <div class="quick-actions">
                  <button type="button">保留</button>
                  <button type="button">忽略</button>
                  <button type="button">追踪</button>
                  <button type="button">入库</button>
                  <button type="button">设计议题</button>
                </div>
              </div>
              <label class="take-note">我的判断<textarea placeholder="我理解了什么、不同意什么、下一步要做什么"></textarea></label>
            </article>
            """
        )
    review_cards_html = "".join(review_cards) or '<p class="muted">暂无可 Review 的窗口内证据。</p>'

    media_wall_cards = []
    for item in [i for i in in_window if i.media][:6]:
        tags = "".join(tag_chip(t) for t in item.tags)
        media_wall_cards.append(
            f"""
            <article class="media-evidence-card">
              <div class="evidence-meta">
                <span class="badge {confidence_class(item)}">{confidence_label(item)}</span>
                <span>{h(item.target)}</span>
                <span>{h(item.published_at or '日期待确认')}</span>
              </div>
              <h3>{h(display_title(item))}</h3>
              {media_strip(item, limit=3)}
              <p>{h(display_summary(item))}</p>
              <div class="tags">{tags}</div>
              <p class="source-link">{compact_link(item.url, '查看原始来源')}</p>
            </article>
            """
        )
    media_wall_html = "".join(media_wall_cards) or '<p class="muted">暂无视觉证据。建议在人工 Review 时补截图、GIF 或录屏。</p>'

    tag_chips = "".join(tag_chip(t) for t in all_tags) or '<span class="muted">暂无标签</span>'
    target_counts = ", ".join(summarize_target_counts(in_window)) if in_window else "暂无窗口内证据"
    official_count = len([item for item in in_window if item.source_type == "official"])
    design_topic_count = len([item for item in in_window if recommended_action(item)[0] == "转设计议题"])
    review_needed_count = len([item for item in in_window if item.confidence < 0.65 or item.source_type in {"third_party", "search_result"}])
    primary_item = top_items[0] if top_items else None
    primary_action, primary_hint = recommended_action(primary_item) if primary_item else ("先补信源", "当前窗口内证据不足，建议先扩展官方来源和一手体验。")
    follow_up_item = next(
        (item for item in in_window if item.confidence < 0.65 or item.source_type in {"third_party", "search_result"}),
        None,
    )
    deposit_item = next((item for item in top_items if "multi_agent" in item.tags), primary_item)
    next_actions_html = f"""
      <div class="note-block"><strong>主动作</strong><p>{h(primary_action)}：{h(display_title(primary_item) if primary_item else '补充今日高价值信号')}</p><span>{h(primary_hint)}</span></div>
      <div class="note-block"><strong>复核动作</strong><p>{h(display_title(follow_up_item) if follow_up_item else '暂无必须复核的低置信线索')}</p><span>{'先补官方来源或一手体验。' if follow_up_item else '今天可以把精力放在方案讨论和沉淀。'}</span></div>
      <div class="note-block"><strong>沉淀动作</strong><p>{h(display_title(deposit_item) if deposit_item else '把今日判断沉淀进竞品库')}</p><span>转为能力卡片、设计议题或老板汇报素材。</span></div>
    """

    questions = [
        "Cursor 的 Design Mode 是否能迁移到我方设计/Agent 协同：框选元素、语音补充、视觉上下文如何落到具体任务？",
        "Devin Desktop 的 Agent Command Center 是否意味着“管理多个 Agent”会成为下一代 IDE/工作台主界面？",
        "Codex Sites/annotations 是否会把 Agent 从代码交付推进到可交互产品原型交付？",
        "Manus 的 Wide Research/Browser Operator 需要更多一手验证，尤其是权限、可控性、失败恢复体验。",
    ]
    question_items = "".join(f"<li>{h(q)}</li>" for q in questions)

    matrix_header = "".join(f"<th>{h(capability_label(config, tag))}</th>" for tag in taxonomy)

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{h(config.get('report_title', 'Agent Competitor Intelligence'))}</title>
  <style>
    :root {{
      --bg: #f5f7fb;
      --panel: #ffffff;
      --ink: #182033;
      --muted: #657084;
      --line: #dfe5ef;
      --accent: #2457d6;
      --accent-soft: #eaf0ff;
      --purple: #6f42c1;
      --purple-soft: #f0e9ff;
      --green: #0f8f63;
      --green-soft: #e8f7f0;
      --amber: #9a6500;
      --amber-soft: #fff4d8;
      --red: #b2333a;
      --red-soft: #ffe9ea;
      --teal: #087b85;
      --teal-soft: #e6f6f8;
      --shadow: 0 12px 28px rgba(24, 32, 51, 0.08);
    }}
    * {{ box-sizing: border-box; }}
    html {{ max-width: 100%; overflow-x: hidden; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--ink);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
      line-height: 1.6;
      overflow-x: hidden;
    }}
    h1, h2, h3, h4, p, li, span, strong {{ overflow-wrap: anywhere; }}
    a {{ color: var(--accent); text-decoration: none; overflow-wrap: anywhere; }}
    a:hover {{ text-decoration: underline; }}
    .page {{ width: 100%; max-width: 1180px; margin: 0 auto; padding: 32px 24px 56px; }}
    .hero {{
      background: #111827;
      color: #fff;
      border-radius: 8px;
      padding: 34px;
      box-shadow: var(--shadow);
      max-width: 100%;
    }}
    .hero h1 {{ margin: 0 0 12px; font-size: 34px; line-height: 1.2; letter-spacing: 0; }}
    .hero p {{ margin: 0; max-width: 860px; color: rgba(255,255,255,0.82); }}
    .meta-grid {{
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 14px;
      margin-top: 18px;
    }}
    .metric {{
      background: rgba(255,255,255,0.12);
      border: 1px solid rgba(255,255,255,0.18);
      border-radius: 8px;
      padding: 14px;
    }}
    .metric strong {{ display: block; font-size: 24px; }}
    .metric span {{ color: rgba(255,255,255,0.75); font-size: 13px; }}
    .hero-judgement {{
      margin-top: 22px;
      padding: 18px;
      border-radius: 8px;
      background: rgba(255,255,255,0.1);
      border: 1px solid rgba(255,255,255,0.16);
    }}
    .hero-judgement strong {{ display: block; margin-bottom: 6px; font-size: 14px; color: rgba(255,255,255,0.72); }}
    .hero-judgement p {{ max-width: none; color: #fff; font-size: 20px; line-height: 1.45; }}
    .quick-nav {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-top: 16px;
    }}
    .quick-nav a {{
      color: #fff;
      background: rgba(255,255,255,0.12);
      border: 1px solid rgba(255,255,255,0.18);
      border-radius: 999px;
      padding: 6px 12px;
      font-size: 13px;
    }}
    section {{ margin-top: 22px; }}
    .section-head {{
      display: flex;
      justify-content: space-between;
      gap: 18px;
      align-items: end;
      margin-bottom: 16px;
    }}
    .section-head h2 {{ margin-bottom: 4px; }}
    .section-head p {{ margin: 0; color: var(--muted); max-width: 620px; }}
    .workbench {{
      overflow: hidden;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--panel);
      box-shadow: var(--shadow);
    }}
    .workbench-topbar {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 14px;
      border-bottom: 1px solid var(--line);
      padding: 14px 16px;
      background: #fbfcff;
    }}
    .workbench-title {{
      display: flex;
      align-items: center;
      gap: 8px;
      font-weight: 850;
      font-size: 18px;
    }}
    .dot {{
      width: 10px;
      height: 10px;
      border-radius: 999px;
      background: var(--accent);
    }}
    .workbench-actions {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }}
    .button {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-height: 34px;
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 6px 12px;
      background: #fff;
      color: var(--ink);
      font-size: 13px;
      font-weight: 800;
      text-decoration: none;
    }}
    .button.primary {{
      border-color: var(--accent);
      background: var(--accent);
      color: #fff;
    }}
    .workbench-body {{
      display: grid;
      grid-template-columns: minmax(0, 1fr) 310px;
      gap: 14px;
      padding: 16px;
    }}
    .workspace {{
      display: grid;
      gap: 14px;
      min-width: 0;
    }}
    .screen-guidance {{
      display: grid;
      grid-template-columns: 1fr auto;
      gap: 12px;
      align-items: center;
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 14px;
      background: #f8fafc;
    }}
    .screen-guidance p {{
      margin: 0;
      color: #374151;
      font-size: 14px;
    }}
    .status-pill {{
      width: fit-content;
      border-radius: 999px;
      padding: 3px 10px;
      background: var(--accent-soft);
      color: var(--accent);
      font-size: 12px;
      font-weight: 850;
      white-space: nowrap;
    }}
    .task-path {{
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 10px;
    }}
    .task-step {{
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 12px;
      background: #fff;
    }}
    .task-step strong {{
      display: block;
      margin-bottom: 4px;
    }}
    .task-step span {{
      color: var(--muted);
      font-size: 12px;
    }}
    .daily-judgement {{
      border: 2px solid #111827;
      border-radius: 8px;
      padding: 18px;
      background: #fff;
    }}
    .daily-judgement .eyebrow {{
      margin: 0 0 8px;
      color: var(--accent);
      font-size: 13px;
      font-weight: 850;
    }}
    .daily-judgement h2 {{
      max-width: 840px;
      font-size: 25px;
      line-height: 1.38;
      margin-bottom: 12px;
    }}
    .kpis {{
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 10px;
    }}
    .kpi {{
      min-height: 86px;
      border: 1px dashed var(--line);
      border-radius: 8px;
      padding: 14px;
      background: #fff;
    }}
    .kpi strong {{
      display: block;
      font-size: 28px;
      line-height: 1;
      margin-bottom: 8px;
    }}
    .kpi span {{
      color: var(--muted);
      font-size: 13px;
    }}
    .drawer {{
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 14px;
      background: #fbfcff;
    }}
    .drawer h3 {{
      font-size: 16px;
      margin: 2px 0 8px;
    }}
    .drawer > p {{
      margin: 0 0 12px;
      color: var(--muted);
      font-size: 13px;
    }}
    .right-note {{
      display: grid;
      gap: 10px;
    }}
    .note-block {{
      border: 1px dashed var(--line);
      border-radius: 8px;
      padding: 12px;
      background: #fff;
    }}
    .note-block strong {{
      display: block;
      margin-bottom: 6px;
      font-size: 14px;
    }}
    .note-block p {{
      margin: 0 0 6px;
      font-weight: 700;
    }}
    .note-block span {{
      color: var(--muted);
      font-size: 12px;
    }}
    .drawer-tip {{
      margin-top: 12px;
      padding: 12px;
      border-left: 4px solid var(--accent);
      background: var(--accent-soft);
      color: #24468f;
      font-size: 13px;
      line-height: 1.55;
    }}
    .decision-grid {{
      display: grid;
      grid-template-columns: 0.95fr 1.45fr;
      gap: 18px;
      align-items: start;
    }}
    .decision-grid > *, .viz-grid > *, .targets > *, .insight-grid > *, .review-grid > * {{ min-width: 0; }}
    .decision-card {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 22px;
      box-shadow: var(--shadow);
    }}
    .decision-card h2 {{ margin-bottom: 10px; }}
    .decision-card .lead {{ font-size: 20px; line-height: 1.45; margin: 0 0 14px; }}
    .decision-actions {{
      display: grid;
      gap: 10px;
      margin-top: 16px;
    }}
    .decision-action {{
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 12px;
      background: #f8fafc;
    }}
    .decision-action strong {{ display: block; }}
    .signal-stack {{ display: grid; gap: 12px; }}
    .signal-card {{
      display: grid;
      grid-template-columns: 76px 1fr;
      gap: 14px;
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 18px;
      box-shadow: var(--shadow);
    }}
    .signal-rank {{
      width: 60px;
      height: 60px;
      border-radius: 8px;
      display: grid;
      place-items: center;
      color: #fff;
      background: var(--accent);
      font-weight: 800;
      font-size: 13px;
    }}
    .priority-1 .signal-rank {{ background: var(--red); }}
    .priority-2 .signal-rank {{ background: var(--purple); }}
    .priority-3 .signal-rank {{ background: var(--teal); }}
    .signal-card h3, .review-card h3, .insight-card h3 {{ margin: 8px 0 8px; }}
    .signal-card p, .review-card p, .insight-card p {{ margin: 0 0 10px; }}
    .media-strip {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
      margin: 14px 0;
    }}
    .media-strip.compact {{
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      margin: 12px 0 10px;
    }}
    .media-strip.single {{
      grid-template-columns: minmax(0, 1fr);
    }}
    .media-card {{
      margin: 0;
      overflow: hidden;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #f8fafc;
    }}
    .media-card a {{
      display: block;
      color: inherit;
      text-decoration: none;
    }}
    .media-card img {{
      display: block;
      width: 100%;
      aspect-ratio: 16 / 10;
      object-fit: cover;
      background: #edf1f7;
    }}
    .media-card figcaption {{
      display: grid;
      gap: 4px;
      padding: 10px 12px 12px;
      color: var(--muted);
      font-size: 12px;
      line-height: 1.45;
    }}
    .media-card figcaption span {{
      width: fit-content;
      border-radius: 999px;
      padding: 2px 8px;
      background: var(--accent-soft);
      color: var(--accent);
      font-weight: 800;
    }}
    .media-card figcaption strong {{
      color: var(--ink);
      font-size: 13px;
    }}
    .media-card figcaption em {{
      font-style: normal;
    }}
    .media-empty {{
      margin: 12px 0;
      border: 1px dashed var(--line);
      border-radius: 8px;
      padding: 12px;
      color: var(--muted);
      background: #f8fafc;
      font-size: 13px;
    }}
    .media-evidence-grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 18px;
    }}
    .media-evidence-card {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 18px;
      box-shadow: var(--shadow);
    }}
    .media-evidence-card h3 {{
      margin: 8px 0 12px;
    }}
    .media-evidence-card > p {{
      margin: 10px 0;
    }}
    .action-line, .review-suggestion {{
      display: grid;
      gap: 2px;
      margin: 12px 0;
      padding: 10px 12px;
      border-radius: 8px;
      background: var(--amber-soft);
      color: #513700;
    }}
    .viz-grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 18px;
      margin-top: 22px;
    }}
    .viz-card {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 18px;
      box-shadow: var(--shadow);
    }}
    .viz-card h2 {{ font-size: 18px; margin-bottom: 12px; }}
    .bar-row {{
      display: grid;
      grid-template-columns: 160px 1fr 36px;
      gap: 10px;
      align-items: center;
      min-height: 32px;
      font-size: 13px;
    }}
    .bar-row span {{ color: var(--ink); font-weight: 650; }}
    .bar-track {{
      height: 10px;
      border-radius: 999px;
      background: #edf1f7;
      overflow: hidden;
    }}
    .bar-fill {{
      height: 100%;
      min-width: 4px;
      border-radius: 999px;
      background: linear-gradient(90deg, var(--accent), #52a0ff);
    }}
    .bar-fill.secondary {{ background: linear-gradient(90deg, var(--green), #69d6a6); }}
    .timeline {{
      display: grid;
      gap: 10px;
      max-height: 260px;
      overflow: auto;
      padding-right: 4px;
    }}
    .timeline-item {{
      display: grid;
      grid-template-columns: 88px 140px 1fr;
      gap: 10px;
      align-items: start;
      padding: 10px;
      border-radius: 8px;
      background: #f8fafc;
      border: 1px solid var(--line);
      font-size: 13px;
    }}
    .timeline-item span {{ color: var(--muted); }}
    .timeline-item strong {{ color: var(--accent); }}
    .timeline-item em {{ font-style: normal; }}
    .source-pills {{ display: flex; flex-wrap: wrap; gap: 10px; }}
    .source-pill {{
      display: inline-flex;
      gap: 8px;
      align-items: center;
      border-radius: 999px;
      border: 1px solid var(--line);
      background: #f8fafc;
      padding: 8px 12px;
      font-size: 13px;
    }}
    .source-pill strong {{ color: var(--accent); }}
    .panel, .target-card {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 22px;
      box-shadow: var(--shadow);
    }}
    h2 {{ margin: 0 0 16px; font-size: 22px; }}
    h3 {{ margin: 0 0 14px; font-size: 19px; }}
    h4 {{ margin: 8px 0 8px; font-size: 16px; }}
    .summary-list {{ margin: 0; padding-left: 20px; }}
    .summary-list li + li {{ margin-top: 8px; }}
    .chips, .tags {{ display: flex; gap: 8px; flex-wrap: wrap; }}
    .chip {{
      display: inline-flex;
      align-items: center;
      min-height: 26px;
      padding: 3px 9px;
      border-radius: 999px;
      background: var(--accent-soft);
      color: #24468f;
      font-size: 12px;
      font-weight: 650;
    }}
    .table-wrap {{ overflow-x: auto; border: 1px solid var(--line); border-radius: 8px; }}
    table {{ width: 100%; border-collapse: collapse; min-width: 900px; background: #fff; }}
    th, td {{ padding: 11px 12px; border-bottom: 1px solid var(--line); text-align: left; vertical-align: top; font-size: 13px; }}
    th {{ background: #f0f3f9; font-weight: 700; }}
    tr:last-child td, tr:last-child th {{ border-bottom: 0; }}
    .matrix-pill {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-width: 42px;
      min-height: 24px;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 750;
    }}
    .matrix-pill.new {{
      color: #1447a4;
      background: var(--accent-soft);
    }}
    .matrix-pill.strengthened {{
      color: #07533a;
      background: var(--green-soft);
    }}
    .matrix-pill.existing {{
      color: #475569;
      background: #eef2f7;
    }}
    .matrix-pill.review {{
      color: var(--amber);
      background: var(--amber-soft);
    }}
    .targets {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; }}
    .target-card {{ margin-top: 0; }}
    .target-head {{
      display: flex;
      justify-content: space-between;
      align-items: start;
      gap: 12px;
    }}
    .target-count {{
      flex: none;
      font-size: 12px;
      color: var(--muted);
      background: #f1f5f9;
      border-radius: 999px;
      padding: 3px 9px;
    }}
    .target-change {{
      margin: 12px 0;
      padding: 12px;
      border-radius: 8px;
      background: #f8fafc;
      border: 1px solid var(--line);
    }}
    .target-change p {{ margin: 4px 0 0; color: var(--muted); }}
    .mini-evidence {{
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 16px;
      margin-top: 12px;
      background: #fbfcff;
    }}
    .evidence-meta {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; color: var(--muted); font-size: 12px; }}
    .badge {{
      display: inline-flex;
      align-items: center;
      min-height: 24px;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 700;
    }}
    .badge.high {{ color: var(--green); background: var(--green-soft); }}
    .badge.medium {{ color: var(--amber); background: var(--amber-soft); }}
    .badge.low {{ color: var(--red); background: var(--red-soft); }}
    .source-link {{ margin-bottom: 0; font-size: 13px; }}
    .original {{
      margin: 10px 0;
      padding: 10px 12px;
      border-radius: 8px;
      background: #f8fafc;
      border: 1px solid var(--line);
    }}
    .original summary, .raw-details > summary, .baseline summary {{
      cursor: pointer;
      font-weight: 700;
    }}
    .baseline {{
      margin-top: 14px;
      padding: 14px;
      background: #f8fafc;
      border: 1px dashed var(--line);
      border-radius: 8px;
    }}
    .insight-grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 18px;
    }}
    .insight-card {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 18px;
      box-shadow: var(--shadow);
    }}
    .insight-label {{
      display: inline-flex;
      border-radius: 999px;
      padding: 3px 9px;
      background: var(--teal-soft);
      color: var(--teal);
      font-size: 12px;
      font-weight: 750;
    }}
    .evidence-links {{ margin: 10px 0 0; padding-left: 18px; }}
    .quadrant-grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
    }}
    .quadrant {{
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 14px;
      background: #f8fafc;
    }}
    .quadrant h3 {{ font-size: 15px; margin-bottom: 8px; }}
    .quadrant ul {{ margin: 0; padding-left: 18px; }}
    .review-grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 18px;
    }}
    .review-card {{
      background: #fbfcff;
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 18px;
    }}
    .review-top {{
      display: flex;
      justify-content: space-between;
      gap: 12px;
      align-items: center;
    }}
    .dimensions {{
      display: grid;
      grid-template-columns: repeat(5, minmax(0, 1fr));
      gap: 8px;
      margin: 12px 0;
    }}
    .dim {{
      display: grid;
      place-items: center;
      min-height: 54px;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #fff;
      font-size: 12px;
      color: var(--accent);
      font-weight: 800;
    }}
    .dim strong {{
      color: var(--muted);
      font-weight: 650;
    }}
    .review-controls {{
      display: grid;
      gap: 10px;
      margin-top: 12px;
    }}
    input, textarea, button {{
      font: inherit;
    }}
    input[type="number"] {{
      width: 84px;
      padding: 6px 8px;
      border: 1px solid var(--line);
      border-radius: 8px;
      margin-left: 8px;
    }}
    .quick-actions {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }}
    .quick-actions button {{
      border: 1px solid var(--line);
      background: #fff;
      color: var(--ink);
      border-radius: 999px;
      padding: 6px 10px;
      cursor: pointer;
    }}
    .quick-actions button:hover {{
      border-color: var(--accent);
      color: var(--accent);
    }}
    .take-note {{
      display: grid;
      gap: 8px;
      margin-top: 12px;
      color: var(--muted);
      font-size: 13px;
    }}
    .take-note textarea {{
      width: 100%;
      min-height: 74px;
      resize: vertical;
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 10px;
      color: var(--ink);
      background: #fff;
    }}
    .raw-details > summary {{
      list-style: none;
    }}
    .raw-details > summary::-webkit-details-marker {{ display: none; }}
    .raw-summary {{
      display: flex;
      justify-content: space-between;
      gap: 16px;
      align-items: center;
    }}
    .raw-summary h2 {{ margin: 0; }}
    .raw-summary span {{
      color: var(--accent);
      font-size: 13px;
      font-weight: 750;
    }}
    .baseline ul, .plain-list {{ margin: 0; padding-left: 20px; }}
    .plain-list li + li, .baseline li + li {{ margin-top: 8px; }}
    .muted {{ color: var(--muted); }}
    .evidence-table td:nth-child(3) {{ min-width: 260px; }}
    .review-table td:nth-child(1) {{ min-width: 260px; }}
    .review-table td:nth-child(4), .review-table td:nth-child(5) {{ min-width: 220px; }}
    .score-cell {{ font-weight: 800; color: var(--accent); }}
    @media (max-width: 860px) {{
      .page {{ padding: 18px 14px 40px; }}
      .page, .hero, .panel, .decision-card, .signal-card, .target-card, .insight-card, .review-card {{ max-width: 100vw; }}
      .hero {{ padding: 24px 18px; overflow: hidden; }}
      .hero h1 {{ font-size: 26px; }}
      .meta-grid {{ grid-template-columns: 1fr; }}
      .metric strong {{ font-size: 22px; }}
      .hero-judgement p {{ font-size: 17px; }}
      .workbench-topbar {{ align-items: flex-start; flex-direction: column; }}
      .workbench-body {{ grid-template-columns: 1fr; }}
      .screen-guidance {{ grid-template-columns: 1fr; }}
      .task-path, .kpis {{ grid-template-columns: 1fr; }}
      .decision-grid {{ grid-template-columns: 1fr; }}
      .signal-card {{ grid-template-columns: 1fr; }}
      .media-strip, .media-evidence-grid {{ grid-template-columns: 1fr; }}
      .viz-grid {{ grid-template-columns: 1fr; }}
      .bar-row {{ grid-template-columns: 120px 1fr 30px; }}
      .timeline-item {{ grid-template-columns: 1fr; }}
      .targets {{ grid-template-columns: 1fr; }}
      .insight-grid {{ grid-template-columns: 1fr; }}
      .quadrant-grid {{ grid-template-columns: 1fr; }}
      .review-grid {{ grid-template-columns: 1fr; }}
      .dimensions {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
    }}
  </style>
</head>
<body>
  <main class="page">
    <header class="hero">
      <h1>{h(config.get('report_title', 'Agent Competitor Intelligence'))}</h1>
      <p>面向设计团队的通用 Agent 竞品情报报告。聚焦近七天能力信号、交互范式和可借鉴设计方向。</p>
      <div class="meta-grid">
        <div class="metric"><strong>{h(today.isoformat())}</strong><span>生成日期</span></div>
        <div class="metric"><strong>{h(start.isoformat())}</strong><span>窗口起点</span></div>
        <div class="metric"><strong>{len(in_window)}</strong><span>窗口内证据</span></div>
        <div class="metric"><strong>{len(config.get('targets', []))}</strong><span>监控竞品</span></div>
      </div>
      <div class="hero-judgement">
        <strong>今日一句话判断</strong>
        <p>{h(hero_judgement())}</p>
      </div>
      <nav class="quick-nav">
        <a href="#today">主路径</a>
        <a href="#visuals">视觉证据</a>
        <a href="#insights">设计启发</a>
        <a href="#competitors">竞品变化</a>
        <a href="#matrix">能力矩阵</a>
        <a href="#review">人工 Review</a>
      </nav>
    </header>

    <section class="workbench" id="today">
      <div class="workbench-topbar">
        <div class="workbench-title"><span class="dot"></span>日报首页 · 入口页</div>
        <div class="workbench-actions">
          <a class="button" href="#visuals">看视觉证据</a>
          <a class="button" href="#raw">展开原始证据</a>
          <a class="button primary" href="#review">进入 Review</a>
        </div>
      </div>
      <div class="workbench-body">
        <section class="workspace">
          <div class="screen-guidance">
            <p><strong>这个页面只做一件事：</strong>让设计团队先读懂今天最重要的判断，然后处理 Top 信号，最后进入 Review 或沉淀。</p>
            <span class="status-pill">主路径</span>
          </div>

          <div class="task-path">
            <div class="task-step"><strong>1. 看今日判断</strong><span>先确认今天是否值得开设计讨论。</span></div>
            <div class="task-step"><strong>2. 处理 Top 3</strong><span>每条信号都有推荐动作和证据。</span></div>
            <div class="task-step"><strong>3. 进入 Review</strong><span>对剩余信号打分、取舍、沉淀。</span></div>
          </div>

          <div class="daily-judgement">
            <p class="eyebrow">今日一句话判断</p>
            <h2>{h(hero_judgement())}</h2>
            <div class="chips">{tag_chips}</div>
          </div>

          <div class="kpis">
            <div class="kpi"><strong>{len(in_window)}</strong><span>近七天有效信号</span></div>
            <div class="kpi"><strong>{len(config.get('targets', []))}</strong><span>监控竞品</span></div>
            <div class="kpi"><strong>{official_count}</strong><span>官方来源</span></div>
            <div class="kpi"><strong>{design_topic_count}</strong><span>建议转设计议题</span></div>
          </div>

          <div id="signals">
            <div class="section-head">
              <div>
                <h2>今日 Top 3 信号</h2>
                <p>按 demo 交互目标排序：优先展示有视觉证据、能启发设计动作的信号。</p>
              </div>
            </div>
            <div class="signal-stack">{''.join(top_signal_cards)}</div>
          </div>
        </section>

        <aside class="drawer">
          <h3>下一步动作</h3>
          <p>右侧只回答“读完今天该做什么”，不承担导航职责。</p>
          <div class="right-note">{next_actions_html}</div>
          <div class="drawer-tip">低置信/第三方信号：{review_needed_count} 条。它们不直接进入结论，先补官方来源、一手体验截图或录屏。</div>
        </aside>
      </div>
    </section>

    <section id="visuals">
      <div class="section-head">
        <div>
          <h2>视觉证据墙</h2>
          <p>优先展示真实产品截图、官方视频缩略图、GIF 或录屏；每个媒体都保留来源和说明，方便设计师快速建立画面感。</p>
        </div>
      </div>
      <div class="media-evidence-grid">{media_wall_html}</div>
    </section>

    <section id="insights">
      <div class="section-head">
        <div>
          <h2>对我方 Agent 设计的启发</h2>
          <p>把证据转成可讨论的交互范式，而不是停留在竞品动态本身。</p>
        </div>
      </div>
      <div class="insight-grid">{insight_cards_html}</div>
    </section>

    <section id="competitors">
      <div class="section-head">
        <div>
          <h2>竞品变化</h2>
          <p>按竞品看本周 delta：发生了什么、意味着什么、下一步该看什么。</p>
        </div>
        <span class="muted">覆盖：{h(target_counts)}</span>
      </div>
      <div class="targets">{''.join(cards)}</div>
    </section>

    <section class="panel" id="matrix">
      <h2>能力矩阵</h2>
      <p class="muted">状态含义：新增=本周新进入视野；强化=本周和历史基线同时出现；已有=历史基线；待确认=低置信或第三方线索。</p>
      <div class="table-wrap">
        <table>
          <thead>
            <tr><th>竞品</th>{matrix_header}<th>近七天证据数</th><th>最高置信</th></tr>
          </thead>
          <tbody>{''.join(rows)}</tbody>
        </table>
      </div>
    </section>

    <section class="viz-grid">
      <div class="viz-card">
        <h2>竞品证据分布</h2>
        {''.join(target_bar_items)}
      </div>
      <div class="viz-card">
        <h2>能力标签分布</h2>
        {''.join(tag_bar_items)}
      </div>
      <div class="viz-card">
        <h2>近七天时间线</h2>
        <div class="timeline">{''.join(timeline_items) or '<p class="muted">暂无窗口内证据。</p>'}</div>
      </div>
      <div class="viz-card">
        <h2>来源可信度结构</h2>
        <div class="source-pills">{source_pills}</div>
        <p class="muted">官方来源可直接进入报告结论；第三方和社媒来源默认进入待复核队列。</p>
      </div>
    </section>

    <section class="panel">
      <h2>机会 / 风险象限</h2>
      <div class="quadrant-grid">{quadrant_html}</div>
    </section>

    <section class="panel" id="review">
      <h2>人工 Review 工作台</h2>
      <p class="muted">建议每天只评 Top 10。人工分数和理由应写回 <code>reviews.jsonl</code>，后续用于更新偏好和排序逻辑。</p>
      <div class="review-grid">{review_cards_html}</div>
    </section>

    <section class="panel">
      <h2>值得继续跟进的问题</h2>
      <ul class="plain-list">{question_items}</ul>
    </section>

    <details class="panel raw-details" id="raw">
      <summary>
        <div class="raw-summary">
          <div>
            <h2>原始证据列表</h2>
            <p class="muted">默认折叠，供追溯和调试使用。</p>
          </div>
          <span>展开查看 {len(items)} 条证据</span>
        </div>
      </summary>
      <div class="table-wrap">
        <table class="evidence-table">
          <thead>
            <tr><th>状态</th><th>竞品</th><th>标题</th><th>来源类型</th><th>日期</th><th>标签</th><th>媒体</th><th>评分</th><th>链接</th></tr>
          </thead>
          <tbody>{''.join(evidence_rows)}</tbody>
        </table>
      </div>
    </details>
  </main>
</body>
</html>
"""


def summarize_target_counts(items: List[Evidence]) -> List[str]:
    counts: Dict[str, int] = {}
    for item in items:
        counts[item.target] = counts.get(item.target, 0) + 1
    return [f"{name}({count})" for name, count in sorted(counts.items(), key=lambda x: x[1], reverse=True)]


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a minimal Agent competitor intelligence report.")
    parser.add_argument("--config", default="config.example.json", help="Path to JSON config.")
    parser.add_argument("--out", default="", help="Output path. Defaults to reports/agent-intel-YYYY-MM-DD.[md/html]")
    parser.add_argument("--today", default="", help="Override date, e.g. 2026-06-09.")
    parser.add_argument("--no-live", action="store_true", help="Disable live DuckDuckGo search.")
    parser.add_argument("--format", choices=["md", "html", "both"], default="html", help="Output format.")
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parent
    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = base_dir / config_path

    config = load_config(config_path)
    if args.no_live:
        config["live_search_enabled"] = False

    today = parse_date(args.today) if args.today else dt.date.today()
    if not today:
        raise SystemExit("Invalid --today value.")

    items = evidence_from_manual(config)
    items.extend(evidence_from_live_search(config))
    analyzed = analyze_items(config, items, today)

    default_base = base_dir / "reports" / f"agent-intel-{today.isoformat()}"
    explicit_out = Path(args.out) if args.out else None

    written: List[Path] = []
    if args.format in ("md", "both"):
        out = output_path(explicit_out, default_base, ".md", base_dir)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(clean_output(render_markdown(config, analyzed, today)), encoding="utf-8")
        written.append(out)
    if args.format in ("html", "both"):
        out = output_path(explicit_out, default_base, ".html", base_dir)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(clean_output(render_html(config, analyzed, today)), encoding="utf-8")
        written.append(out)

    for out in written:
        print(f"Wrote {out}")
    print(f"Evidence: {len(analyzed)} total, {sum(1 for i in analyzed if i.in_window)} in window")
    return 0


def output_path(explicit_out: Optional[Path], default_base: Path, suffix: str, base_dir: Path) -> Path:
    if explicit_out is None:
        return default_base.with_suffix(suffix)
    out = explicit_out
    if not out.is_absolute():
        out = base_dir / out
    if out.suffix.lower() in {".md", ".html"}:
        if out.suffix.lower() != suffix:
            out = out.with_suffix(suffix)
        return out
    return out.with_suffix(suffix)


if __name__ == "__main__":
    raise SystemExit(main())
