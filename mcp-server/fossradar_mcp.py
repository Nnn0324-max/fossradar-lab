"""FossRadar MCP server.

A dependency-free Model Context Protocol server (JSON-RPC 2.0 over stdio)
that exposes the read-only FOSS Radar AI-coding toolchain knowledge base.

Run from the repository root::

    python -m mcp_server.fossradar_mcp --local-api-dir public/api

The server never writes data, never executes tools, and requires only the
Python 3.10+ standard library.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Iterable

try:  # pragma: no cover - normal package execution via ``python -m``
    from . import __version__
except ImportError:  # pragma: no cover - direct ``python path/to/file.py`` fallback
    __version__ = "1.0.0"


SERVER_NAME = "fossradar-mcp"
DEFAULT_API_BASE = "https://fossradar.com/api"
SUPPORTED_PROTOCOL_VERSIONS = ("2024-11-05", "2025-03-26")
DEFAULT_PROTOCOL_VERSION = "2024-11-05"
DEFAULT_CONTEXT_TOKENS = 200_000
MIN_CONTEXT_TOKENS = 1_000
MAX_CONTEXT_TOKENS = 2_000_000
DEFAULT_LISTING_RATIO = 0.01
CACHE_TTL_SECONDS = 300
FETCH_TIMEOUT_SECONDS = 15
KB_FILENAME = "kb.json"
REPLACES_FILENAME = "replaces.json"

METRIC_KEYS = (
    "startup_tokens",
    "startup_chars",
    "body_tokens",
    "skill_or_tool_count",
    "max_item_chars",
    "startup_hook_tokens",
)
DEFAULT_LOCAL_TOOLS = (
    "search_toolchain",
    "check_stack_conflicts",
    "recommend_stack",
    "compare_token_leaderboard",
    "get_tool_dossier",
    "list_replaces",
)


class DataError(Exception):
    """Raised when the knowledge base cannot be loaded."""


class ToolNotFound(Exception):
    """Raised when a requested tool id is not present in the KB."""


class InvalidParams(Exception):
    """Raised for JSON-RPC invalid params (mapped to -32602)."""


class MethodNotFound(Exception):
    """Raised for unknown JSON-RPC methods (mapped to -32601)."""


# ---------------------------------------------------------------------------
# JSON Schema tool definitions
# ---------------------------------------------------------------------------

VALID_SCENARIOS = ("ui_aesthetics", "browser_qa", "safety", "ultra_light")

_UI_AESTHETICS_IDS = frozenset(
    {
        "impeccable",
        "ui-ux-pro-max",
        "shadcn-mcp",
        "figma-context-mcp",
        "magic-mcp",
        "anthropic-skills",
    }
)
_BROWSER_QA_IDS = frozenset(
    {"playwright-mcp", "chrome-devtools-mcp", "firecrawl-mcp", "mcp-fetch"}
)
_UI_AESTHETICS_PATTERN = re.compile(
    r"\b(?:ui|ux|design|figma|shadcn|impeccable|frontend|aesthetics|chart)\b"
    r"|审美|设计|界面|图表",
    re.IGNORECASE,
)


def _matches_scenario(tool: dict[str, Any], scenario: str) -> bool:
    """Apply the canonical scenario rule shared with ``worker.js``/``workbench.js``."""

    if scenario == "safety":
        return tool.get("role") == "guardrail"
    identifier = tool.get("id") if isinstance(tool.get("id"), str) else ""
    if scenario == "browser_qa":
        return identifier in _BROWSER_QA_IDS
    if scenario == "ultra_light":
        tokens = _metric(tool, "startup_tokens")
        return tokens is not None and tokens <= 1000
    if scenario == "ui_aesthetics":
        if identifier in _UI_AESTHETICS_IDS:
            return True
        for field in ("name", "summary_zh", "summary_en"):
            value = tool.get(field)
            if isinstance(value, str) and _UI_AESTHETICS_PATTERN.search(value):
                return True
        return False
    raise InvalidParams(f"Unknown scenario: {scenario}")


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "search_toolchain",
        "description": (
            "Search the FOSS Radar toolchain knowledge base by free-text query, "
            "host, role, OS, startup-token budget, or evidence tier. Returns a "
            "compact list sorted hands-on first, then lowest measured startup cost."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": (
                        "Case-insensitive substring matched against tool name, "
                        "id, summary, and key caveat (both languages)."
                    ),
                },
                "host": {
                    "type": "string",
                    "description": "Exact host id, e.g. claude-code, codex, cursor.",
                },
                "role": {
                    "type": "string",
                    "description": "Exact role id, e.g. skill_pack, mcp_server.",
                },
                "os": {
                    "type": "string",
                    "description": "Exact OS id, e.g. windows, macos, linux.",
                },
                "max_startup_tokens": {
                    "type": "integer",
                    "minimum": 0,
                    "description": (
                        "Keep tools whose measured startup_tokens is <= this "
                        "bound; tools with null metrics are excluded."
                    ),
                },
                "hands_on_only": {
                    "type": "boolean",
                    "description": "Keep only evidence_tier == 'hands_on' tools.",
                },
                "scenario": {
                    "type": "string",
                    "enum": list(VALID_SCENARIOS),
                    "description": (
                        "Preset capability filter: ui_aesthetics, browser_qa, "
                        "safety, or ultra_light."
                    ),
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "check_stack_conflicts",
        "description": (
            "Check a proposed stack of up to 8 tool ids for startup listing "
            "budget pressure, shared hook events, and documented pairwise "
            "interactions on a given host. Deterministic and read-only."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tool_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 1,
                    "maxItems": 8,
                    "description": "1-8 tool ids; duplicates are collapsed.",
                },
                "host": {
                    "type": "string",
                    "description": "Host id used to filter interactions.",
                    "default": "claude-code",
                },
                "context_tokens": {
                    "type": "integer",
                    "minimum": 1000,
                    "maximum": 2000000,
                    "description": (
                        "Context window size; clamped to 1000..2000000, "
                        "invalid values fall back to 200000."
                    ),
                    "default": 200000,
                },
            },
            "required": ["tool_ids"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_tool_dossier",
        "description": (
            "Return the full knowledge-base entry for one tool id, plus its "
            "related pairwise interactions, presets that include it, and "
            "benchmark runs recorded for it."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tool_id": {
                    "type": "string",
                    "description": "Canonical tool id, e.g. superpowers.",
                }
            },
            "required": ["tool_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_replaces",
        "description": (
            "List commercial-to-open-source replacement mappings from "
            "replaces.json. Optionally filter by a case-insensitive substring "
            "matched against every string field."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {
                    "type": "string",
                    "description": (
                        "Optional case-insensitive substring filter, e.g. a "
                        "commercial product name."
                    ),
                }
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "recommend_stack",
        "description": (
            "Recommend two-to-six tool presets for a host, ranked by "
            "deterministic conflict, budget, and goal-keyword checks. No LLM "
            "is involved; every recommendation is computed from the KB."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "goal": {
                    "type": "string",
                    "minLength": 1,
                    "description": "Optional goal text, e.g. 'ship a React app'.",
                },
                "host": {
                    "type": "string",
                    "description": "Host filter, e.g. claude-code or codex.",
                    "default": "claude-code",
                },
                "max_startup_tokens": {
                    "type": "integer",
                    "minimum": 0,
                    "description": "Recommended-preset startup-token ceiling.",
                    "default": 2000,
                },
                "context_tokens": {
                    "type": "integer",
                    "minimum": 1000,
                    "maximum": 2000000,
                    "description": "Context window size used for listing-budget math.",
                    "default": 200000,
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "compare_token_leaderboard",
        "description": (
            "Rank measured tools by startup_tokens (heaviest or lightest first) "
            "and show each tool's share of Claude Code's 1% listing budget."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "role": {"type": "string", "description": "Optional role filter, e.g. mcp_server or skill_pack."},
                "host": {"type": "string", "description": "Optional host filter, e.g. claude-code."},
                "order": {"type": "string", "enum": ["desc", "asc"], "default": "desc"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10},
                "context_tokens": {"type": "integer", "minimum": 1000, "maximum": 2000000, "default": 200000},
            },
            "additionalProperties": False,
        },
    },
]

TOOL_NAMES = frozenset(item["name"] for item in TOOL_DEFINITIONS)


# ---------------------------------------------------------------------------
# Small parsing helpers
# ---------------------------------------------------------------------------


def _non_negative_int(value: Any) -> int | None:
    """Return *value* when it is a non-negative int (never bool), else None."""

    if isinstance(value, bool) or not isinstance(value, int):
        return None
    if value < 0:
        return None
    return value


def _metric(tool: dict[str, Any], key: str) -> int | None:
    metrics = tool.get("metrics")
    if not isinstance(metrics, dict):
        return None
    return _non_negative_int(metrics.get(key))


def _tool_list(kb: dict[str, Any]) -> list[dict[str, Any]]:
    raw = kb.get("tools") if isinstance(kb, dict) else None
    if not isinstance(raw, list):
        return []
    return [item for item in raw if isinstance(item, dict) and isinstance(item.get("id"), str)]


def _tools_by_id(kb: dict[str, Any]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for tool in _tool_list(kb):
        result.setdefault(tool["id"], tool)
    return result


def _dedupe(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            ordered.append(value)
    return ordered


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]


def _casefold_list(value: Any) -> set[str]:
    return {item.casefold() for item in _string_list(value)}


def _normalise_text(value: Any) -> str:
    return value.casefold() if isinstance(value, str) else ""


def _iter_strings(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for nested in value.values():
            yield from _iter_strings(nested)
    elif isinstance(value, (list, tuple)):
        for nested in value:
            yield from _iter_strings(nested)


# ---------------------------------------------------------------------------
# URL safety guard
# ---------------------------------------------------------------------------


def _validate_api_base(url: str) -> str:
    """Validate an API base URL and return it stripped.

    Rules:
      * scheme must be ``https`` or ``http``;
      * ``http`` is only allowed for loopback hosts;
      * userinfo (``user:pass@``) is rejected;
      * IP literals must be loopback or globally routable (private,
        link-local, reserved and unspecified literals are rejected);
      * ``localhost`` and ``::1`` / ``::ffff:127.0.0.1`` count as loopback.
    """

    if not isinstance(url, str):
        raise ValueError("API base URL must be a string")
    candidate = url.strip()
    if not candidate:
        raise ValueError("API base URL must not be empty")

    try:
        parsed = urllib.parse.urlsplit(candidate)
        host = parsed.hostname
    except ValueError as exc:
        raise ValueError(f"unparseable URL: {exc}") from exc

    if parsed.scheme not in ("http", "https"):
        raise ValueError("only https:// URLs (or loopback http://) are allowed")
    if "@" in parsed.netloc or parsed.username is not None or parsed.password is not None:
        raise ValueError("userinfo in API base URLs is not allowed")
    if not host:
        raise ValueError("API base URL must include a host")

    host_lower = host.lower().rstrip(".")
    loopback = False

    try:
        address = ipaddress.ip_address(host_lower)
    except ValueError:
        address = None

    if address is not None:
        mapped_v4 = None
        if address.version == 6:
            packed = address.packed
            if packed[:12] == b"\x00" * 10 + b"\xff\xff":
                mapped_v4 = ipaddress.IPv4Address(packed[12:])
        if address.is_loopback or (mapped_v4 is not None and mapped_v4.is_loopback):
            loopback = True
        elif not address.is_global:
            raise ValueError("private, link-local, or reserved IP literals are not allowed")
    else:
        if host_lower == "localhost" or host_lower.endswith(".localhost"):
            loopback = True
        elif host_lower.replace(".", "").isdigit():
            # Looks like a malformed/abbreviated IPv4 literal (e.g. 127.1).
            raise ValueError("invalid IP literal in API base URL")

    if parsed.scheme == "http" and not loopback:
        raise ValueError("http:// is only allowed for 127.0.0.1 or localhost")

    return candidate


def is_allowed_api_base(url: str) -> bool:
    """Return True when *url* is a safe MCP API base URL."""

    try:
        _validate_api_base(url)
    except ValueError:
        return False
    return True


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------


class KBStore:
    """Loads ``kb.json`` / ``replaces.json`` from disk or the HTTP API."""

    def __init__(
        self,
        local_api_dir: str | Path | None = None,
        api_base: str = DEFAULT_API_BASE,
        cache_ttl: float = CACHE_TTL_SECONDS,
        timeout: float = FETCH_TIMEOUT_SECONDS,
    ) -> None:
        self.local_api_dir = Path(local_api_dir) if local_api_dir else None
        self.api_base = _validate_api_base(api_base).rstrip("/")
        self.cache_ttl = float(cache_ttl)
        self.timeout = float(timeout)
        self._cache: dict[str, tuple[float, Any]] = {}

    # -- local ---------------------------------------------------------

    def _read_json_file(self, path: Path) -> Any:
        try:
            text = path.read_text(encoding="utf-8-sig")
        except OSError as exc:
            raise DataError(f"cannot read {path}: {exc}") from exc
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise DataError(f"invalid JSON in {path}: {exc}") from exc

    # -- remote --------------------------------------------------------

    def _fetch_json(self, url: str) -> Any:
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": f"{SERVER_NAME}/{__version__}",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = response.read()
        except urllib.error.HTTPError as exc:
            raise DataError(f"HTTP {exc.code} while fetching {url}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise DataError(f"cannot fetch {url}: {exc}") from exc
        try:
            return json.loads(payload.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise DataError(f"invalid JSON from {url}: {exc}") from exc

    def _fetch_cached(self, url: str) -> Any:
        now = time.monotonic()
        cached = self._cache.get(url)
        if cached is not None and now < cached[0]:
            return cached[1]
        value = self._fetch_json(url)
        self._cache[url] = (now + self.cache_ttl, value)
        return value

    # -- public --------------------------------------------------------

    def get_kb(self) -> dict[str, Any]:
        """Return the merged KB object or raise :class:`DataError`."""

        if self.local_api_dir is not None:
            path = self.local_api_dir / KB_FILENAME
            if not path.is_file():
                raise DataError(f"{KB_FILENAME} not found in local API dir: {inherited_path(path)}")
            data = self._read_json_file(path)
        else:
            data = self._fetch_cached(f"{self.api_base}/{KB_FILENAME}")

        if not isinstance(data, dict) or not isinstance(data.get("tools"), list):
            raise DataError(f"invalid {KB_FILENAME}: expected an object with a 'tools' array")
        return data

    def get_replaces(self) -> tuple[Any, str | None]:
        """Return ``(data, note)``; missing replaces is not an error."""

        if self.local_api_dir is not None:
            path = self.local_api_dir / REPLACES_FILENAME
            if not path.is_file():
                return None, f"{REPLACES_FILENAME} not found in local API dir: {inherited_path(path)}"
            try:
                return self._read_json_file(path), None
            except DataError as exc:
                return None, str(exc)

        try:
            return self._fetch_cached(f"{self.api_base}/{REPLACES_FILENAME}"), None
        except DataError as exc:
            return None, f"{REPLACES_FILENAME} unavailable: {exc}"


def inherited_path(path: Path) -> str:
    """Return a printable path (kept separate for easy test overrides)."""

    return str(path)


# ---------------------------------------------------------------------------
# Read-only tool implementations
# ---------------------------------------------------------------------------


def search_toolchain(
    kb: dict[str, Any],
    query: str | None = None,
    host: str | None = None,
    role: str | None = None,
    os: str | None = None,
    max_startup_tokens: int | None = None,
    hands_on_only: bool = False,
    scenario: str | None = None,
) -> dict[str, Any]:
    """Filter and sort compact tool summaries."""

    if scenario is not None and scenario not in VALID_SCENARIOS:
        raise InvalidParams(f"Unknown scenario: {scenario}")

    needle = query.casefold() if isinstance(query, str) and query else None
    host_folded = host.casefold() if isinstance(host, str) and host else None
    role_folded = role.casefold() if isinstance(role, str) and role else None
    os_folded = os.casefold() if isinstance(os, str) and os else None

    matches: list[dict[str, Any]] = []
    for tool in _tool_list(kb):
        if needle is not None:
            haystack = (
                _normalise_text(tool.get("name")),
                _normalise_text(tool.get("id")),
                _normalise_text(tool.get("summary_zh")),
                _normalise_text(tool.get("summary_en")),
                _normalise_text(tool.get("key_caveat_zh")),
                _normalise_text(tool.get("key_caveat_en")),
            )
            if not any(needle in chunk for chunk in haystack):
                continue
        if host_folded is not None and host_folded not in _casefold_list(tool.get("hosts")):
            continue
        if role_folded is not None and _normalise_text(tool.get("role")) != role_folded:
            continue
        if os_folded is not None and os_folded not in _casefold_list(tool.get("os")):
            continue
        startup_tokens = _metric(tool, "startup_tokens")
        if max_startup_tokens is not None:
            if startup_tokens is None or startup_tokens > max_startup_tokens:
                continue
        if hands_on_only and tool.get("evidence_tier") != "hands_on":
            continue
        if scenario is not None and not _matches_scenario(tool, scenario):
            continue
        matches.append(tool)

    def sort_key(tool: dict[str, Any]) -> tuple[int, int, int, str, str]:
        hands_on = 0 if tool.get("evidence_tier") == "hands_on" else 1
        startup_tokens = _metric(tool, "startup_tokens")
        measured = 0 if startup_tokens is not None else 1
        name = tool.get("name") if isinstance(tool.get("name"), str) else ""
        identifier = tool.get("id") if isinstance(tool.get("id"), str) else ""
        return (hands_on, measured, startup_tokens or 0, name.casefold(), identifier)

    matches.sort(key=sort_key)

    compact = [
        {
            "id": tool.get("id"),
            "name": tool.get("name"),
            "role": tool.get("role"),
            "evidence_tier": tool.get("evidence_tier"),
            "startup_tokens": _metric(tool, "startup_tokens"),
            "startup_hook_tokens": _metric(tool, "startup_hook_tokens"),
            "hosts": _string_list(tool.get("hosts")),
            "os": _string_list(tool.get("os")),
            "license": tool.get("license"),
            "article_url_zh": tool.get("article_url_zh"),
            "article_url_en": tool.get("article_url_en"),
        }
        for tool in matches
    ]
    return {"count": len(compact), "tools": compact}


def _clamp_context_tokens(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return DEFAULT_CONTEXT_TOKENS
    return max(MIN_CONTEXT_TOKENS, min(MAX_CONTEXT_TOKENS, value))


def build_workbench_url(
    kb: dict[str, Any],
    tool_ids: list[str],
    host: str,
    context_tokens: int,
) -> str:
    """Return a pre-filled workbench link for the selected tools."""

    site = kb.get("site")
    base = site.get("base_url") if isinstance(site, dict) else None
    if not isinstance(base, str) or not base.strip():
        base = "https://fossradar.com"
    base = base.rstrip("/")

    by_id = _tools_by_id(kb)
    known = _dedupe([value for value in tool_ids if isinstance(value, str) and value in by_id])
    if not known:
        return f"{base}/workbench/"
    query = (
        f"stack={','.join(known)}"
        f"&host={urllib.parse.quote(host, safe='')}"
        f"&ctx={context_tokens}"
    )
    return f"{base}/workbench/?{query}"


def check_stack_conflicts(
    kb: dict[str, Any],
    tool_ids: list[str],
    host: str = "claude-code",
    context_tokens: int = DEFAULT_CONTEXT_TOKENS,
) -> dict[str, Any]:
    """Compute deterministic listing-budget, hook, and interaction results."""

    context_tokens = _clamp_context_tokens(context_tokens)
    ordered_ids = _dedupe([value for value in tool_ids if isinstance(value, str) and value])
    by_id = _tools_by_id(kb)
    known_tools = [by_id[value] for value in ordered_ids if value in by_id]
    unknown_tool_ids = [value for value in ordered_ids if value not in by_id]

    totals = {
        key: sum(
            measured
            for tool in known_tools
            if (measured := _metric(tool, key)) is not None
        )
        for key in ("startup_tokens", "startup_chars", "startup_hook_tokens")
    }
    unmeasured_tool_ids = [
        tool["id"]
        for tool in known_tools
        if _metric(tool, "startup_tokens") is None or _metric(tool, "startup_chars") is None
    ]

    budgets = kb.get("context_budgets")
    ratio = budgets.get("claude_code_listing_ratio") if isinstance(budgets, dict) else DEFAULT_LISTING_RATIO
    if isinstance(ratio, bool) or not isinstance(ratio, (int, float)):
        ratio = DEFAULT_LISTING_RATIO
    ratio = float(ratio)

    listing_budget_tokens = int(context_tokens * ratio)
    if listing_budget_tokens > 0:
        listing_budget_pct = round(totals["startup_tokens"] / listing_budget_tokens * 100, 1)
    else:
        listing_budget_pct = 0.0

    if listing_budget_pct <= 50.0:
        listing_squeeze_risk = "low"
    elif listing_budget_pct <= 100.0:
        listing_squeeze_risk = "warning"
    else:
        listing_squeeze_risk = "high"

    event_members: dict[str, set[str]] = {}
    for tool in known_tools:
        for event in _string_list(tool.get("hook_events")):
            event_members.setdefault(event, set()).add(tool["id"])
    shared_hook_events = {
        event: sorted(members)
        for event, members in sorted(event_members.items())
        if len(members) >= 2
    }

    selected = set(ordered_ids)
    valid_ids = set(by_id)
    host_value = host if isinstance(host, str) and host else "claude-code"
    severity_order = {"conflict": 0, "caution": 1, "compatible": 2}

    interactions: list[dict[str, Any]] = []
    raw_interactions = kb.get("interactions")
    if isinstance(raw_interactions, list):
        for interaction in raw_interactions:
            if not isinstance(interaction, dict):
                continue
            pair = interaction.get("tools")
            if not isinstance(pair, list) or len(pair) != 2:
                continue
            if not all(isinstance(item, str) and item in selected and item in valid_ids for item in pair):
                continue
            hosts = interaction.get("hosts")
            if isinstance(hosts, list) and hosts and host_value not in hosts:
                continue
            interactions.append(
                {
                    "id": interaction.get("id"),
                    "tools": list(pair),
                    "status": interaction.get("status"),
                    "category": interaction.get("category"),
                    "summary_zh": interaction.get("summary_zh"),
                    "summary_en": interaction.get("summary_en"),
                    "mitigation_zh": interaction.get("mitigation_zh"),
                    "mitigation_en": interaction.get("mitigation_en"),
                    "evidence_url": interaction.get("evidence_url"),
                }
            )

    interactions.sort(
        key=lambda item: (
            severity_order.get(item.get("status"), 3),
            str(item.get("id") or ""),
        )
    )

    statuses = [item.get("status") for item in interactions]
    if "conflict" in statuses:
        overall_status = "conflict"
    elif "caution" in statuses or listing_squeeze_risk != "low" or shared_hook_events:
        overall_status = "caution"
    else:
        overall_status = "compatible"

    return {
        "tool_ids": ordered_ids,
        "known_tool_ids": [tool["id"] for tool in known_tools],
        "unknown_tool_ids": unknown_tool_ids,
        "host": host_value,
        "context_tokens": context_tokens,
        "total_startup_tokens": totals["startup_tokens"],
        "total_startup_chars": totals["startup_chars"],
        "total_startup_hook_tokens": totals["startup_hook_tokens"],
        "unmeasured_tool_ids": unmeasured_tool_ids,
        "listing_budget_tokens": listing_budget_tokens,
        "listing_budget_pct": listing_budget_pct,
        "listing_squeeze_risk": listing_squeeze_risk,
        "shared_hook_events": shared_hook_events,
        "interactions": interactions,
        "overall_status": overall_status,
        "workbench_url": build_workbench_url(kb, ordered_ids, host_value, context_tokens),
    }


def _goal_terms(goal: Any) -> list[str]:
    if not isinstance(goal, str):
        return []
    return [term for term in re.findall(r"[a-z0-9]+", goal.casefold()) if term]


_GOAL_SYNONYMS: dict[str, tuple[str, ...]] = {
    "ui": ("ui", "ux", "design", "figma", "shadcn", "impeccable", "frontend", "aesthetics", "css"),
    "ux": ("ui", "ux", "design", "figma", "shadcn", "impeccable", "frontend", "aesthetics"),
    "design": ("ui", "ux", "design", "figma", "shadcn", "impeccable", "frontend", "aesthetics"),
    "aesthetics": ("ui", "ux", "design", "figma", "shadcn", "impeccable", "frontend", "aesthetics"),
    "frontend": ("ui", "ux", "design", "figma", "shadcn", "impeccable", "frontend", "playwright"),
    "审美": ("ui", "ux", "design", "figma", "shadcn", "impeccable", "frontend", "aesthetics"),
    "界面": ("ui", "ux", "design", "figma", "shadcn", "impeccable", "frontend", "aesthetics"),
    "设计": ("ui", "ux", "design", "figma", "shadcn", "impeccable", "frontend", "aesthetics"),
}


def _expand_goal_terms(goal: Any) -> list[str]:
    """Union deterministic UI/aesthetics synonyms into the goal token set."""

    terms = _goal_terms(goal)
    if not isinstance(goal, str):
        return terms
    folded = goal.casefold()
    expanded = set(terms)
    for key, synonyms in _GOAL_SYNONYMS.items():
        if key.isascii():
            matched = re.search(rf"\b{re.escape(key)}\b", folded) is not None
        else:
            matched = key in folded
        if matched:
            expanded.update(synonyms)
    return sorted(expanded)


def _preset_keyword_hits(preset: dict[str, Any], tools: list[dict[str, Any]], terms: list[str]) -> int:
    parts: list[Any] = [
        preset.get("id"),
        preset.get("name_zh"),
        preset.get("name_en"),
        preset.get("rationale_zh"),
        preset.get("rationale_en"),
    ]
    for tool in tools:
        parts.extend(
            [
                tool.get("id"),
                tool.get("role"),
                tool.get("summary_zh"),
                tool.get("summary_en"),
            ]
        )
    haystack = " ".join(part for part in parts if isinstance(part, str)).casefold()
    return sum(haystack.count(term) for term in terms)


def recommend_stack(
    kb: dict[str, Any],
    goal: Any = None,
    host: str = "claude-code",
    max_startup_tokens: Any = 2000,
    context_tokens: Any = DEFAULT_CONTEXT_TOKENS,
) -> dict[str, Any]:
    """Rank host presets and synthesise a minimal fallback stack."""

    host_value = host if isinstance(host, str) and host else "claude-code"
    if isinstance(max_startup_tokens, bool) or not isinstance(max_startup_tokens, int) or max_startup_tokens < 0:
        max_startup_tokens = 2000
    context_tokens = _clamp_context_tokens(context_tokens)
    terms = _expand_goal_terms(goal)
    by_id = _tools_by_id(kb)

    raw_presets = kb.get("presets")
    presets = [
        preset
        for preset in raw_presets
        if isinstance(preset, dict)
        and isinstance(preset.get("id"), str)
        and isinstance(preset.get("tool_ids"), list)
    ] if isinstance(raw_presets, list) else []
    host_matched = [preset for preset in presets if preset.get("host") == host_value]
    candidates = host_matched or presets

    recommended: list[dict[str, Any]] = []
    for preset in candidates:
        tool_ids = _dedupe(
            [value for value in preset["tool_ids"] if isinstance(value, str) and value]
        )
        if not tool_ids:
            continue
        result = check_stack_conflicts(kb, tool_ids, host_value, context_tokens)
        tools = [by_id[value] for value in tool_ids if value in by_id]
        recommended.append(
            {
                "preset": preset["id"],
                "name_zh": preset.get("name_zh"),
                "name_en": preset.get("name_en"),
                "tool_ids": tool_ids,
                "total_startup_tokens": result["total_startup_tokens"],
                "listing_budget_pct": result["listing_budget_pct"],
                "overall_status": result["overall_status"],
                "goal_hits": _preset_keyword_hits(preset, tools, terms),
                "fits_budget": result["total_startup_tokens"] <= max_startup_tokens,
                "workbench_url": build_workbench_url(kb, tool_ids, host_value, context_tokens),
            }
        )

    recommended.sort(
        key=lambda entry: (
            entry["overall_status"] == "conflict",
            not entry["fits_budget"],
            -entry["goal_hits"],
            entry["total_startup_tokens"],
            entry["preset"],
        )
    )

    fallback: dict[str, Any] | None = None
    if not any(entry["fits_budget"] for entry in recommended):
        measured = sorted(
            (
                tool
                for tool in by_id.values()
                if tool.get("evidence_tier") == "hands_on"
                and host_value in _string_list(tool.get("hosts"))
                and isinstance(_metric(tool, "startup_tokens"), int)
            ),
            key=lambda tool: (_metric(tool, "startup_tokens"), tool["id"]),
        )
        stack_ids: list[str] = []
        stack_total = 0
        for tool in measured:
            tokens = _metric(tool, "startup_tokens")
            if len(stack_ids) >= 8:
                break
            if stack_total + tokens <= max_startup_tokens:
                stack_ids.append(tool["id"])
                stack_total += tokens
        if stack_ids:
            result = check_stack_conflicts(kb, stack_ids, host_value, context_tokens)
            fallback = {
                "tool_ids": stack_ids,
                "total_startup_tokens": result["total_startup_tokens"],
                "overall_status": result["overall_status"],
                "workbench_url": build_workbench_url(kb, stack_ids, host_value, context_tokens),
            }

    return {
        "goal": goal if isinstance(goal, str) and goal else None,
        "host": host_value,
        "max_startup_tokens": max_startup_tokens,
        "context_tokens": context_tokens,
        "recommended_presets": recommended,
        "fallback_minimal_stack": fallback,
    }


def compare_token_leaderboard(
    kb: dict[str, Any],
    role: str | None = None,
    host: str | None = None,
    order: str = "desc",
    limit: int = 10,
    context_tokens: int = DEFAULT_CONTEXT_TOKENS,
) -> dict[str, Any]:
    """Rank measured tools by startup tokens and listing-budget share."""

    context_tokens = _clamp_context_tokens(context_tokens)
    if isinstance(limit, bool) or not isinstance(limit, int):
        limit = 10
    limit = max(1, min(50, limit))
    if order not in ("desc", "asc"):
        raise InvalidParams("order must be 'desc' or 'asc'")

    budgets = kb.get("context_budgets")
    ratio = budgets.get("claude_code_listing_ratio") if isinstance(budgets, dict) else DEFAULT_LISTING_RATIO
    if isinstance(ratio, bool) or not isinstance(ratio, (int, float)):
        ratio = DEFAULT_LISTING_RATIO
    listing_budget_tokens = int(context_tokens * float(ratio))

    role_key = role.casefold() if isinstance(role, str) else None
    host_key = host.casefold() if isinstance(host, str) else None

    filtered: list[dict[str, Any]] = []
    for tool in _tool_list(kb):
        if _metric(tool, "startup_tokens") is None:
            continue
        if role_key is not None and _normalise_text(tool.get("role")) != role_key:
            continue
        if host_key is not None and host_key not in _casefold_list(tool.get("hosts")):
            continue
        filtered.append(tool)

    total_measured = len(filtered)
    if order == "desc":
        filtered.sort(key=lambda tool: (-_metric(tool, "startup_tokens"), str(tool.get("id", ""))))
    else:
        filtered.sort(key=lambda tool: (_metric(tool, "startup_tokens"), str(tool.get("id", ""))))

    items: list[dict[str, Any]] = []
    for index, tool in enumerate(filtered[:limit], start=1):
        startup_tokens = _metric(tool, "startup_tokens")
        items.append(
            {
                "rank": index,
                "id": tool.get("id"),
                "name": tool.get("name"),
                "role": tool.get("role"),
                "evidence_tier": tool.get("evidence_tier"),
                "startup_tokens": startup_tokens,
                "startup_chars": _metric(tool, "startup_chars"),
                "skill_or_tool_count": _metric(tool, "skill_or_tool_count"),
                "pct_of_listing_budget": (
                    round(startup_tokens / listing_budget_tokens * 100, 1)
                    if listing_budget_tokens > 0
                    else 0.0
                ),
                "dossier_url_zh": tool.get("dossier_url_zh") or "",
                "dossier_url_en": tool.get("dossier_url_en") or "",
                "repro_url": tool.get("repro_url") or "",
            }
        )

    return {
        "count": len(items),
        "total_measured": total_measured,
        "order": order,
        "listing_budget_tokens": listing_budget_tokens,
        "items": items,
    }


def get_tool_dossier(kb: dict[str, Any], tool_id: str) -> dict[str, Any]:
    """Return the full tool entry plus related KB records."""

    by_id = _tools_by_id(kb)
    tool = by_id.get(tool_id)
    if tool is None:
        raise ToolNotFound(f"Tool not found: '{tool_id}'")

    valid_ids = set(by_id)
    related_interactions: list[dict[str, Any]] = []
    raw_interactions = kb.get("interactions")
    if isinstance(raw_interactions, list):
        for interaction in raw_interactions:
            if not isinstance(interaction, dict):
                continue
            pair = interaction.get("tools")
            if (
                isinstance(pair, list)
                and tool_id in pair
                and all(isinstance(item, str) and item in valid_ids for item in pair)
            ):
                related_interactions.append(interaction)

    related_presets: list[dict[str, Any]] = []
    raw_presets = kb.get("presets")
    if isinstance(raw_presets, list):
        for preset in raw_presets:
            if not isinstance(preset, dict):
                continue
            preset_tools = preset.get("tool_ids")
            if isinstance(preset_tools, list) and tool_id in preset_tools:
                related_presets.append(preset)

    benchmark_runs: list[dict[str, Any]] = []
    raw_runs = kb.get("benchmark_runs")
    if isinstance(raw_runs, list):
        benchmark_runs = [
            run for run in raw_runs if isinstance(run, dict) and run.get("tool_id") == tool_id
        ]
    if not benchmark_runs and isinstance(tool.get("benchmark_runs"), list):
        benchmark_runs = [run for run in tool["benchmark_runs"] if isinstance(run, dict)]

    return {
        "tool": tool,
        "interactions": related_interactions,
        "presets": related_presets,
        "benchmark_runs": benchmark_runs,
    }


def _extract_replaces_items(data: Any) -> list[Any]:
    """Extract the alternatives list from any supported replaces.json shape."""

    if isinstance(data, list):
        return list(data)
    if isinstance(data, dict):
        for key in ("replaces", "alternatives", "items", "pairs", "entries"):
            value = data.get(key)
            if isinstance(value, list):
                return list(value)
        for value in data.values():
            if isinstance(value, list):
                return list(value)
    return []


def list_replaces(replaces_data: Any, target: str | None = None) -> dict[str, Any]:
    """Return replacement entries, optionally filtered by any string field."""

    items = _extract_replaces_items(replaces_data)
    if isinstance(target, str) and target:
        needle = target.casefold()
        items = [
            item
            for item in items
            if any(needle in text.casefold() for text in _iter_strings(item))
        ]
    return {"count": len(items), "items": items}


# ---------------------------------------------------------------------------
# JSON-RPC server
# ---------------------------------------------------------------------------


def _jsonrpc_result(request_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _jsonrpc_error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _tool_success(payload: Any) -> dict[str, Any]:
    return {
        "content": [
            {
                "type": "text",
                "text": json.dumps(payload, ensure_ascii=False, indent=None, separators=(",", ":")),
            }
        ],
        "isError": False,
    }


def _tool_error(text: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": True}


class FossRadarServer:
    """JSON-RPC request handler; transport is provided by :func:`serve_stdio`."""

    def __init__(self, store: KBStore) -> None:
        self.store = store

    # -- transport -----------------------------------------------------

    def handle_line(self, line: str | bytes) -> dict[str, Any] | None:
        if isinstance(line, bytes):
            line = line.decode("utf-8", "replace")
        stripped = line.strip()
        if not stripped:
            return None
        try:
            message = json.loads(stripped)
        except json.JSONDecodeError:
            return _jsonrpc_error(None, -32700, "Parse error")
        return self.handle_message(message)

    def handle_message(self, message: Any) -> dict[str, Any] | None:
        if isinstance(message, list):
            return _jsonrpc_error(None, -32600, "Invalid Request: batch requests are not supported")
        if not isinstance(message, dict):
            return _jsonrpc_error(None, -32600, "Invalid Request")

        has_id = "id" in message
        request_id = message.get("id")
        if not has_id:
            # JSON-RPC notification: never emit a response, even for unknown methods.
            return None

        method = message.get("method")
        if not isinstance(method, str) or not method:
            return _jsonrpc_error(request_id, -32600, "Invalid Request")

        params = message.get("params")
        if params is None:
            params = {}
        if not isinstance(params, dict):
            return _jsonrpc_error(request_id, -32602, "Invalid params: params must be an object")

        try:
            result = self._dispatch(method, params)
        except MethodNotFound as exc:
            return _jsonrpc_error(request_id, -32601, f"Method not found: {exc}")
        except InvalidParams as exc:
            return _jsonrpc_error(request_id, -32602, f"Invalid params: {exc}")
        except Exception as exc:  # pragma: no cover - defensive protocol hygiene
            return _jsonrpc_error(request_id, -32603, f"Internal error: {exc}")
        return _jsonrpc_result(request_id, result)

    # -- dispatch ------------------------------------------------------

    def _dispatch(self, method: str, params: dict[str, Any]) -> Any:
        if method == "initialize":
            requested = params.get("protocolVersion")
            protocol_version = (
                requested
                if isinstance(requested, str) and requested in SUPPORTED_PROTOCOL_VERSIONS
                else DEFAULT_PROTOCOL_VERSION
            )
            return {
                "protocolVersion": protocol_version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": __version__},
            }
        if method == "ping":
            return {}
        if method == "notifications/initialized":
            return {}
        if method == "tools/list":
            return {"tools": TOOL_DEFINITIONS}
        if method == "tools/call":
            return self._tool_call(params)
        raise MethodNotFound(method)

    def _tool_call(self, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        if not isinstance(name, str) or not name:
            raise InvalidParams("tool name must be a non-empty string")

        arguments = params.get("arguments")
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            raise InvalidParams("arguments must be an object")

        if name not in TOOL_NAMES:
            return _tool_error(
                f"Unknown tool: '{name}'. Available tools: {', '.join(DEFAULT_LOCAL_TOOLS)}."
            )

        try:
            # kb.json is the required dataset for this server; load it for
            # every tool call so a missing knowledge base yields a clean error.
            kb = self.store.get_kb()
            if name == "list_replaces":
                target = _optional_string(arguments, "target")
                replaces_data, note = self.store.get_replaces()
                payload = list_replaces(replaces_data, target)
                if note:
                    payload["note"] = note
                return _tool_success(payload)

            if name == "search_toolchain":
                return _tool_success(self._search(arguments, kb))
            if name == "check_stack_conflicts":
                return _tool_success(self._check(arguments, kb))
            if name == "recommend_stack":
                return _tool_success(self._recommend(arguments, kb))
            if name == "compare_token_leaderboard":
                return _tool_success(self._leaderboard(arguments, kb))
            if name == "get_tool_dossier":
                return _tool_success(self._dossier(arguments, kb))
        except InvalidParams:
            raise
        except DataError as exc:
            return _tool_error(f"Data unavailable: {exc}")
        except ToolNotFound as exc:
            return _tool_error(f"{exc}. Use search_toolchain to discover valid tool ids.")
        except Exception as exc:  # pragma: no cover - never crash the server
            return _tool_error(f"Tool execution failed: {exc}")

        return _tool_error(f"Unknown tool: '{name}'.")

    # -- argument validation ------------------------------------------

    def _search(self, arguments: dict[str, Any], kb: dict[str, Any]) -> dict[str, Any]:
        query = _optional_string(arguments, "query")
        host = _optional_string(arguments, "host")
        role = _optional_string(arguments, "role")
        os_name = _optional_string(arguments, "os")
        max_startup_tokens = _optional_non_negative_int(arguments, "max_startup_tokens")
        hands_on_only = arguments.get("hands_on_only", False)
        if not isinstance(hands_on_only, bool):
            raise InvalidParams("hands_on_only must be a boolean")
        scenario = arguments.get("scenario")
        if scenario is not None:
            if not isinstance(scenario, str):
                raise InvalidParams("scenario must be a string")
            if scenario not in VALID_SCENARIOS:
                raise InvalidParams(
                    "scenario must be one of: " + ", ".join(VALID_SCENARIOS)
                )
        return search_toolchain(
            kb,
            query=query,
            host=host,
            role=role,
            os=os_name,
            max_startup_tokens=max_startup_tokens,
            hands_on_only=hands_on_only,
            scenario=scenario,
        )

    def _check(self, arguments: dict[str, Any], kb: dict[str, Any]) -> dict[str, Any]:
        tool_ids = _required_tool_ids(arguments)
        host = _optional_string(arguments, "host")
        context_tokens = arguments.get("context_tokens", DEFAULT_CONTEXT_TOKENS)
        return check_stack_conflicts(
            kb,
            tool_ids,
            host=host if host else "claude-code",
            context_tokens=context_tokens,
        )

    def _leaderboard(self, arguments: dict[str, Any], kb: dict[str, Any]) -> dict[str, Any]:
        role = _optional_string(arguments, "role")
        host = _optional_string(arguments, "host")
        order = _optional_string(arguments, "order")
        if order is not None and order not in ("desc", "asc"):
            raise InvalidParams("order must be 'desc' or 'asc'")
        raw_limit = arguments.get("limit")
        if raw_limit is None:
            limit = 10
        elif isinstance(raw_limit, bool) or not isinstance(raw_limit, int):
            raise InvalidParams("limit must be an integer")
        else:
            limit = raw_limit
        context_tokens = arguments.get("context_tokens")
        if context_tokens is not None:
            if isinstance(context_tokens, bool) or not isinstance(context_tokens, int):
                raise InvalidParams("context_tokens must be an integer")
            context_tokens = _clamp_context_tokens(context_tokens)
        return compare_token_leaderboard(
            kb,
            role=role,
            host=host,
            order=order if order is not None else "desc",
            limit=limit,
            context_tokens=context_tokens if context_tokens is not None else DEFAULT_CONTEXT_TOKENS,
        )

    def _recommend(self, arguments: dict[str, Any], kb: dict[str, Any]) -> dict[str, Any]:
        goal = _optional_string(arguments, "goal")
        if goal is not None and not goal:
            raise InvalidParams("goal must be a non-empty string when provided")
        host = _optional_string(arguments, "host")
        max_startup_tokens = _optional_non_negative_int(arguments, "max_startup_tokens")
        context_tokens = arguments.get("context_tokens")
        if context_tokens is not None:
            if isinstance(context_tokens, bool) or not isinstance(context_tokens, int):
                raise InvalidParams("context_tokens must be an integer")
            context_tokens = _clamp_context_tokens(context_tokens)
        return recommend_stack(
            kb,
            goal=goal,
            host=host if host is not None else "claude-code",
            max_startup_tokens=max_startup_tokens if max_startup_tokens is not None else 2000,
            context_tokens=context_tokens if context_tokens is not None else DEFAULT_CONTEXT_TOKENS,
        )

    def _dossier(self, arguments: dict[str, Any], kb: dict[str, Any]) -> dict[str, Any]:
        tool_id = arguments.get("tool_id")
        if not isinstance(tool_id, str) or not tool_id:
            raise InvalidParams("tool_id must be a non-empty string")
        return get_tool_dossier(kb, tool_id)


def _optional_string(arguments: dict[str, Any], key: str) -> str | None:
    value = arguments.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise InvalidParams(f"{key} must be a string")
    return value


def _optional_non_negative_int(arguments: dict[str, Any], key: str) -> int | None:
    value = arguments.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise InvalidParams(f"{key} must be a non-negative integer")
    return value


def _required_tool_ids(arguments: dict[str, Any]) -> list[str]:
    value = arguments.get("tool_ids")
    if not isinstance(value, list):
        raise InvalidParams("tool_ids must be an array of 1-8 tool id strings")
    if not 1 <= len(value) <= 8:
        raise InvalidParams("tool_ids must contain between 1 and 8 entries")
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise InvalidParams("every tool_ids entry must be a non-empty string")
    return _dedupe(value)


# ---------------------------------------------------------------------------
# Stdio transport / CLI
# ---------------------------------------------------------------------------

def _reconfigure_utf8(stream: Any) -> None:
    reconfigure = getattr(stream, "reconfigure", None)
    if reconfigure is None:
        return
    try:
        reconfigure(encoding="utf-8")
    except (ValueError, OSError):  # pragma: no cover - platform dependent
        pass


def _iter_lines(stream: Any) -> Iterable[str]:
    buffer = getattr(stream, "buffer", None)
    source = buffer if buffer is not None else stream
    for raw in source:
        if isinstance(raw, bytes):
            yield raw.decode("utf-8", "replace")
        else:
            yield raw


def serve_stdio(server: FossRadarServer, stdin: Any = None, stdout: Any = None) -> int:
    """Serve line-delimited JSON-RPC until EOF. Returns a process exit code."""

    input_stream = stdin if stdin is not None else sys.stdin
    output_stream = stdout if stdout is not None else sys.stdout
    _reconfigure_utf8(input_stream)
    _reconfigure_utf8(output_stream)

    for line in _iter_lines(input_stream):
        response = server.handle_line(line)
        if response is None:
            continue
        output_stream.write(json.dumps(response, ensure_ascii=True, separators=(",", ":")) + "\n")
        output_stream.flush()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m mcp_server.fossradar_mcp",
        description=(
            "Read-only FOSS Radar MCP server over line-delimited JSON-RPC 2.0 stdio. "
            "Exposes search_toolchain, check_stack_conflicts, recommend_stack, "
            "get_tool_dossier, and list_replaces."
        ),
    )
    parser.add_argument(
        "--local-api-dir",
        metavar="DIR",
        help=(
            "Read DIR/kb.json and optional DIR/replaces.json from disk instead of "
            "the HTTP API (offline mode)."
        ),
    )
    parser.add_argument(
        "--api-base",
        default=DEFAULT_API_BASE,
        metavar="URL",
        help=(
            "Base URL for kb.json / replaces.json downloads "
            f"(default: {DEFAULT_API_BASE}; HTTPS, or loopback HTTP only)."
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        store = KBStore(local_api_dir=args.local_api_dir, api_base=args.api_base)
    except ValueError as exc:
        parser.error(f"invalid --api-base: {exc}")
    return serve_stdio(FossRadarServer(store))


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())