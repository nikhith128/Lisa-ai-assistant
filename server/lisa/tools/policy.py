from __future__ import annotations

import difflib
import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

import yaml

APP_ALIASES: dict[str, str] = {
    "google chrome": "chrome",
    "microsoft edge": "edge",
    "vs code": "vscode",
    "visual studio code": "vscode",
    "vs": "vscode",
    "code": "vscode",
    "calc": "calculator",
    "calci": "calculator",
    "wp": "whatsapp",
    "wa": "whatsapp",
    "whats app": "whatsapp",
    "spot": "spotify",
    "dc": "discord",
    "tg": "telegram",
    "ms paint": "paint",
    "file explorer": "explorer",
    "files": "explorer",
    "my computer": "explorer",
    "winword": "word",
    "ms word": "word",
    "ms excel": "excel",
    "ppt": "powerpoint",
    "power point": "powerpoint",
    "win settings": "settings",
}

SITE_SHORTCUTS: dict[str, str] = {
    "youtube": "https://www.youtube.com",
    "you tube": "https://www.youtube.com",
    "yt": "https://www.youtube.com",
    "instagram": "https://www.instagram.com",
    "insta": "https://www.instagram.com",
    "ig": "https://www.instagram.com",
    "facebook": "https://www.facebook.com",
    "fb": "https://www.facebook.com",
    "twitter": "https://x.com",
    "x.com": "https://x.com",
    "reddit": "https://www.reddit.com",
    "netflix": "https://www.netflix.com",
    "prime video": "https://www.primevideo.com",
    "google": "https://www.google.com",
    "github": "https://github.com",
    "gh": "https://github.com",
    "gmail": "https://mail.google.com",
    "gm": "https://mail.google.com",
    "chatgpt": "https://chatgpt.com",
    "claude": "https://claude.ai",
    "wikipedia": "https://www.wikipedia.org",
    "wiki": "https://www.wikipedia.org",
    "linkedin": "https://www.linkedin.com",
    "google maps": "https://maps.google.com",
    "maps": "https://maps.google.com",
    "google drive": "https://drive.google.com",
    "drive": "https://drive.google.com",
}

# Never auto-expose shells or high-risk admin tools from the Start Menu.
BLOCKED_APP_NAMES = frozenset(
    {
        "cmd",
        "cmd.exe",
        "command prompt",
        "powershell",
        "powershell.exe",
        "windows powershell",
        "windows powershell ise",
        "terminal",
        "windows terminal",
        "regedit",
        "registry editor",
        "task manager",
        "diskpart",
        "bash",
        "git bash",
        "wsl",
        "control panel",
        "run",
        "python",
        "node",
        "node.js",
    }
)

_OPEN_APP_CMD = re.compile(
    r"(?i)(?:^|[.,!?]\s*)(?:please\s+)?(?:can\s+you\s+|could\s+you\s+|would\s+you\s+)?"
    r"(?:open|opn|pen|launch|start|run|bring\s+up|switch\s+to)\s+(?:up\s+)?(?:the\s+)?(.+?)(?:\s+app|\s+application)?\s*[.!?]*$"
)
_YES_RE = re.compile(
    r"(?i)^\s*(?:yes+|yeah+|yep+|yup+|sure|ok|okay|please|go\s+ahead|do\s+it|open\s+it|open\s+in\s+(?:the\s+)?browser|yes\s+please|of\s+course|y)\s*[.!]*\s*$"
)
_NO_RE = re.compile(
    r"(?i)^\s*(?:no+|nope|nah|cancel|don'?t|do\s+not|never\s*mind|skip|n)\s*[.!]*\s*$"
)
_BROWSER_HINT_RE = re.compile(
    r"(?i)\b(?:browser|chrome|edge|firefox|web|tab|website|site|in\s+it|in\s+there|on\s+it)\b"
)

_OPEN_NEGATION = re.compile(
    r"(?i)\b(?:don'?t|do\s+not|never|stop|how\s+do\s+i|how\s+to|should\s+i|why)\b.*\b(?:open|launch|start)\b"
)
_INFO_NEGATION = re.compile(
    r"(?i)\b(?:don'?t|do\s+not|never|stop|no)\s+(?:show|tell|check|give|fetch|read|mention)?\s*(?:me\s+)?(?:the\s+)?(?:weather|forecast|temperature|news|headlines?)\b"
)
_WEATHER_HINT_RE = re.compile(
    r"(?i)\b(?:weather|forecast|temperature|temp|raining|rain|humidity|how\s+(?:hot|cold|warm)\s+is\s+it)\b"
)
_WEATHER_CITY_RE = re.compile(
    r"(?i)\b(?:in|for|at)\s+([a-z][a-z .'-]{1,48})$"
)
_WEATHER_TIME_WORDS = frozenset(
    {
        "today",
        "tonight",
        "tomorrow",
        "now",
        "right now",
        "outside",
        "this week",
        "this morning",
        "this evening",
        "this afternoon",
        "currently",
    }
)
_NEWS_HINT_RE = re.compile(
    r"(?i)\b(?:news|headlines?|top\s+stories|latest\s+updates?|what'?s\s+happening)\b"
)
_NEWS_TOPIC_ABOUT_RE = re.compile(
    r"(?i)\b(?:about|on|for|in|regarding)\s+(.+)$"
)
_NEWS_TOPIC_PREFIX_RE = re.compile(
    r"(?i)(?:^|\b(?:show|tell|give|get|read|fetch|check|what'?s|latest|today'?s|top|breaking|some|the|me)\s+)+"
    r"([a-z][a-z0-9 '&-]{1,36}?)\s+(?:news|headlines?)\b"
)
_NEWS_NOISE_TOPICS = frozenset(
    {
        "today",
        "todays",
        "today's",
        "now",
        "latest",
        "top",
        "breaking",
        "current",
        "recent",
        "some",
        "the",
        "me",
        "my",
        "live",
        "right now",
        "daily",
    }
)

def detect_confirmation(text: str) -> Literal["yes", "no"] | None:
    """Detect simple yes/no replies to a pending confirmation prompt."""
    if _YES_RE.match(text):
        return "yes"
    if _NO_RE.match(text):
        return "no"
    return None


def has_browser_intent(text: str) -> bool:
    """Return True if the user explicitly asked to open something in a browser."""
    return bool(_BROWSER_HINT_RE.search(text))


RiskLevel = Literal["low", "medium", "high"]

BLOCKED_FILENAMES = frozenset({".env", ".env.local", ".env.production", "id_rsa", "id_ed25519"})
BLOCKED_SUFFIXES = frozenset({".pem", ".key", ".pfx", ".p12"})
BLOCKED_DIRS = frozenset({".git", ".venv", "node_modules", "__pycache__"})


class ToolPolicyError(PermissionError):
    """Raised when a tool call is blocked by the default-deny policy."""


@dataclass(slots=True)
class ToolPolicy:
    default_policy: str = "default_deny"
    allowed_applications: dict[str, str] = field(default_factory=dict)
    allowed_urls: list[str] = field(default_factory=list)
    workspace_root: Path = field(default_factory=lambda: Path("workspace"))
    risk_overrides: dict[str, RiskLevel] = field(default_factory=dict)
    chrome_profile: str = ""
    auto_discover_apps: bool = False
    default_city: str = ""
    weather_unit: Literal["celsius", "fahrenheit"] = "celsius"
    news_language: str = "en-IN"
    news_region: str = "IN"
    news_limit: int = 5
    _discovered: bool = field(default=False, repr=False)

    def ensure_apps_discovered(self) -> None:
        if not self.auto_discover_apps or self._discovered:
            return
        self._discovered = True
        discovered = discover_installed_apps()
        # Explicit tools.yaml entries always take precedence (e.g. Chrome exe path).
        for name, cmd in discovered.items():
            self.allowed_applications.setdefault(name, cmd)

    def resolved_workspace(self, base_root: Path) -> Path:
        root = self.workspace_root
        if not root.is_absolute():
            root = base_root / root
        return root.resolve()

    def guard_workspace_path(self, raw_path: str, base_root: Path) -> Path:
        ws = self.resolved_workspace(base_root)
        ws.mkdir(parents=True, exist_ok=True)
        rel = raw_path.strip() or "."
        candidate = (ws / rel).resolve()
        try:
            parts = candidate.relative_to(ws).parts
        except ValueError as exc:
            raise ToolPolicyError("Path escapes the allowed workspace root.") from exc

        for part in parts:
            if part.lower() in BLOCKED_DIRS:
                raise ToolPolicyError(f"Access to '{part}' directory is blocked.")

        name = candidate.name.lower()
        if name in BLOCKED_FILENAMES or name.startswith(".env."):
            raise ToolPolicyError(f"Access to secret file '{candidate.name}' is blocked.")
        if candidate.suffix.lower() in BLOCKED_SUFFIXES:
            raise ToolPolicyError(f"Access to key/cert file '{candidate.name}' is blocked.")
        return candidate

    def guard_url(self, raw_url: str) -> str:
        url = raw_url.strip()
        parsed = urlparse(url)
        if parsed.scheme not in {"https", "http"} or not parsed.netloc:
            raise ToolPolicyError("Only http/https URLs are permitted.")
        if not self.allowed_urls:
            raise ToolPolicyError("URL allowlist is empty (default-deny policy).")
        host = parsed.netloc.lower()
        for entry in self.allowed_urls:
            allowed = entry.strip().lower()
            if not allowed:
                continue
            allowed_host = urlparse(allowed).netloc.lower() if "://" in allowed else allowed
            if host == allowed_host or host.endswith(f".{allowed_host}"):
                return url
        raise ToolPolicyError(f"URL host '{host}' is not in the allowlist.")

    def resolve_app_key(self, app_name: str) -> str | None:
        self.ensure_apps_discovered()
        raw = " ".join(app_name.strip().lower().split())
        if raw.startswith("the "):
            raw = raw[4:].strip()
        if raw.endswith(" app"):
            raw = raw[:-4].strip()
        if raw.endswith(" application"):
            raw = raw[:-12].strip()
        if raw in BLOCKED_APP_NAMES:
            return None
        key = APP_ALIASES.get(raw, raw)
        if key in BLOCKED_APP_NAMES:
            return None
        if key and key in self.allowed_applications:
            return key
        return None

    def guard_application(self, app_name: str) -> str:
        key = self.resolve_app_key(app_name)
        if not key:
            raise ToolPolicyError(f"Application '{app_name}' is not in the allowlist.")
        return self.allowed_applications[key]

    def detect_open_app_request(self, text: str) -> str | None:
        """Detect explicit user requests like 'open WhatsApp' or 'open spotify'."""
        self.ensure_apps_discovered()
        cleaned = text.strip()
        if not cleaned or _OPEN_NEGATION.search(cleaned):
            return None
        match = _OPEN_APP_CMD.search(cleaned)
        if not match:
            return None
        used_pen = bool(re.search(r"(?i)\bpen\s+", cleaned))
        candidate = match.group(1).strip(" '\"?.!")
        # Avoid matching long sentences.
        if not candidate or len(candidate) > 40:
            return None
        exact = self.resolve_app_key(candidate)
        if exact:
            return exact
        lower = candidate.lower()
        # For 'pen' typo, require a direct app/fuzzy match (skip loose phrases like 'pen and paper').
        if not used_pen:
            for alias, target in APP_ALIASES.items():
                if target in self.allowed_applications and re.search(rf"\b{re.escape(alias)}\b", lower):
                    return target
            for app_key in self.allowed_applications:
                if re.search(rf"\b{re.escape(app_key)}\b", lower):
                    return app_key
            # Match concise name against versioned Start Menu names (e.g. 'blender' -> 'blender 5.3').
            if len(lower) >= 3:
                for app_key in self.allowed_applications:
                    if lower in app_key.split():
                        return app_key
        # Fuzzy match single-word/short app names for small typos (e.g. 'whatsap' -> 'whatsapp').
        words = re.findall(r"[a-z]+", lower)
        vocab = [
            k for k in self.allowed_applications if k not in BLOCKED_APP_NAMES
        ] + [
            k for k, v in APP_ALIASES.items() if v in self.allowed_applications
        ]
        for word in words:
            if len(word) < 4:
                continue
            hits = difflib.get_close_matches(word, vocab, n=1, cutoff=0.78)
            if hits:
                hit = hits[0]
                return APP_ALIASES.get(hit, hit)
        return None

    def detect_open_url_request_with_label(self, text: str) -> tuple[str, str] | None:
        """Return (display_name, url) for allowlisted site requests."""
        cleaned = text.strip()
        if not cleaned or _OPEN_NEGATION.search(cleaned):
            return None
        lower = cleaned.lower()
        if not re.search(r"\b(?:open|opn|pen|launch|go\s+to|visit)\b", lower):
            return None

        url_match = re.search(r"https?://[^\s'\"<>]+", cleaned, flags=re.IGNORECASE)
        if url_match:
            candidate = url_match.group(0).rstrip(".,!?)")
            try:
                safe = self.guard_url(candidate)
                return (urlparse(safe).netloc, safe)
            except ToolPolicyError:
                return None

        display_names = {
            "youtube": "YouTube",
            "you tube": "YouTube",
            "yt": "YouTube",
            "instagram": "Instagram",
            "insta": "Instagram",
            "ig": "Instagram",
            "facebook": "Facebook",
            "fb": "Facebook",
            "twitter": "X (Twitter)",
            "x.com": "X (Twitter)",
            "reddit": "Reddit",
            "netflix": "Netflix",
            "prime video": "Prime Video",
            "google": "Google",
            "github": "GitHub",
            "gh": "GitHub",
            "gmail": "Gmail",
            "gm": "Gmail",
            "chatgpt": "ChatGPT",
            "claude": "Claude",
            "wikipedia": "Wikipedia",
            "wiki": "Wikipedia",
            "linkedin": "LinkedIn",
            "google maps": "Google Maps",
            "maps": "Google Maps",
            "google drive": "Google Drive",
            "drive": "Google Drive",
        }

        for name, url in SITE_SHORTCUTS.items():
            if re.search(rf"\b{re.escape(name)}\b", lower):
                try:
                    return (display_names.get(name, name.title()), self.guard_url(url))
                except ToolPolicyError:
                    return None
        for word in re.findall(r"[a-z]+", lower):
            if len(word) < 5:
                continue
            hits = difflib.get_close_matches(word, list(SITE_SHORTCUTS.keys()), n=1, cutoff=0.8)
            if hits:
                hit = hits[0]
                try:
                    return (display_names.get(hit, hit.title()), self.guard_url(SITE_SHORTCUTS[hit]))
                except ToolPolicyError:
                    return None
        return None

    def detect_open_url_request(self, text: str) -> str | None:
        """Detect explicit requests like 'open youtube' or 'open chrome and open youtube in it'."""
        result = self.detect_open_url_request_with_label(text)
        return result[1] if result else None

    def detect_youtube_request(self, text: str) -> str | None:
        """Detect requests to search or play a video/song on YouTube."""
        cleaned = text.strip()
        if not cleaned:
            return None
        lower = cleaned.lower()
        if re.search(r"\b(?:don'?t|do\s+not|never|stop)\b.*\b(?:play|search|open)\b", lower):
            return None
        if not re.search(r"\b(?:youtube|you\s+tube|youtub|yt)\b", lower):
            return None
        # Ensure youtube.com is permitted by the allowlist.
        try:
            self.guard_url("https://www.youtube.com")
        except ToolPolicyError:
            return None

        if not re.search(r"\b(?:play|search|find|watch|put\s+on|listen\s+to)\b", lower):
            return None

        # Extract query after 'play', 'search (for)', 'watch', 'put on', 'listen to'
        match = re.search(
            r"(?i)\b(?:play|search(?:\s+for)?|find|watch|put\s+on|listen\s+to)\s+(.+)$",
            cleaned,
        )
        if not match:
            return "popular music"
        query = match.group(1)
        # Strip trailing/inline boilerplate like "on youtube", "on yt", "in there", "please".
        query = re.sub(
            r"(?i)\b(?:on|in|from|at|using)\s+(?:the\s+)?(?:youtube|you\s+tube|youtub|yt|chrome|there|it)\b",
            "",
            query,
        )
        query = re.sub(r"(?i)\b(?:in\s+there|on\s+it|right\s+now|for\s+me|please)\b", "", query)
        query = " ".join(query.strip(" '\".,!?").split())
        if query.lower().startswith("a ") and len(query) > 4:
            query = query[2:].strip()

        if not query or query.lower() in {"song", "some music", "music", "video", "something"}:
            return "popular music"
        return query[:120]

    def detect_weather_request(self, text: str) -> str | None:
        """Return optional city name ('' for default city) if text asks for weather."""
        cleaned = text.strip()
        if not cleaned or _INFO_NEGATION.search(cleaned):
            return None
        lower = cleaned.lower()
        # Leave explicit app/browser open requests to the app/URL launcher.
        if re.search(r"\b(?:open|opn|pen|launch|start)\s+(?:the\s+)?weather\b", lower):
            return None
        if not _WEATHER_HINT_RE.search(cleaned):
            return None
        stripped = cleaned.rstrip(" ?!.")
        # Strip trailing time modifiers so "weather in London today" extracts "London".
        stripped = re.sub(
            r"(?i)\s+(?:right\s+now|today|tonight|tomorrow|now|outside|this\s+(?:morning|afternoon|evening|week)|currently)$",
            "",
            stripped,
        ).strip()
        match = _WEATHER_CITY_RE.search(stripped)
        if match:
            city = " ".join(match.group(1).strip(" '\".,!?").split())
            if city.lower() in _WEATHER_TIME_WORDS:
                return ""
            return city[:60]
        return ""

    def detect_news_request(self, text: str) -> str | None:
        """Return optional topic/query ('' for top headlines) if text asks for news."""
        cleaned = text.strip()
        if not cleaned or _INFO_NEGATION.search(cleaned):
            return None
        lower = cleaned.lower()
        # Avoid hijacking explicit "open news app" requests.
        if re.search(r"\b(?:open|opn|pen|launch|start)\s+(?:the\s+)?(?:google\s+)?news\s+app\b", lower):
            return None
        if re.search(r"\b(?:good|bad|great)\s+news\b", lower):
            return None
        if not _NEWS_HINT_RE.search(cleaned):
            return None

        stripped = cleaned.rstrip(" ?!.")
        about_match = _NEWS_TOPIC_ABOUT_RE.search(stripped)
        if about_match:
            topic = about_match.group(1).strip(" '\".,!?")
            topic = re.sub(
                r"(?i)\s+(?:today|tonight|now|right\s+now|please|for\s+me)$",
                "",
                topic,
            ).strip()
            topic = " ".join(topic.split())
            if topic and topic.lower() not in _NEWS_NOISE_TOPICS:
                return topic[:80]

        prefix_match = _NEWS_TOPIC_PREFIX_RE.search(stripped)
        if prefix_match:
            topic = " ".join(prefix_match.group(1).strip(" '\".,!?").split())
            if topic and topic.lower() not in _NEWS_NOISE_TOPICS:
                # Filter out standalone trailing helper verbs/articles.
                words = [w for w in topic.split() if w.lower() not in _NEWS_NOISE_TOPICS]
                cleaned_topic = " ".join(words).strip()
                if cleaned_topic:
                    return cleaned_topic[:80]
        return ""

    def effective_risk(self, tool_name: str, default_risk: RiskLevel) -> RiskLevel:
        return self.risk_overrides.get(tool_name, default_risk)


def filter_discovered_apps(entries: list[dict]) -> dict[str, str]:
    """Convert Get-StartApps records into a safe lowercase name -> appsfolder mapping."""
    discovered: dict[str, str] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        raw_name = str(entry.get("Name") or "").strip()
        app_id = str(entry.get("AppID") or "").strip()
        if not raw_name or not app_id:
            continue
        name = " ".join(raw_name.lower().split())
        if name in BLOCKED_APP_NAMES:
            continue
        # Block shell/admin executables embedded in name or AppID.
        if any(
            token in name
            for token in (
                "powershell",
                "command prompt",
                "registry editor",
                "task manager",
                "uninstall",
                "command line",
                "developer command",
                "terminal",
                "bash",
                "wsl",
            )
        ):
            continue
        discovered[name] = f"appsfolder:{app_id}"
    return discovered


def discover_installed_apps() -> dict[str, str]:
    """Read installed Windows Start Menu apps via Get-StartApps (read-only, no shell)."""
    try:
        proc = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-Command",
                "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress",
            ],
            capture_output=True,
            text=True,
            timeout=6,
            shell=False,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return {}
        data = json.loads(proc.stdout)
        entries = [data] if isinstance(data, dict) else data
        if not isinstance(entries, list):
            return {}
        return filter_discovered_apps(entries)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return {}


def load_tool_policy(path: Path) -> ToolPolicy:
    if not path.exists():
        return ToolPolicy()
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        return ToolPolicy()
    allowlists = raw.get("allowlists") or {}
    raw_apps = allowlists.get("applications") or []
    apps: dict[str, str] = {}
    if isinstance(raw_apps, dict):
        apps = {str(k).lower(): str(v) for k, v in raw_apps.items()}
    elif isinstance(raw_apps, list):
        for item in raw_apps:
            if isinstance(item, dict) and "name" in item and "command" in item:
                apps[str(item["name"]).lower()] = str(item["command"])
    urls = [str(u) for u in (allowlists.get("urls") or []) if u]
    ws_root = Path(str(allowlists.get("workspace_root") or "workspace"))
    overrides: dict[str, RiskLevel] = {}
    for k, v in (raw.get("risk_overrides") or {}).items():
        if v in {"low", "medium", "high"}:
            overrides[str(k)] = v
    info_cfg = raw.get("info") or {}
    if not isinstance(info_cfg, dict):
        info_cfg = {}
    raw_unit = str(info_cfg.get("weather_unit") or "celsius").strip().lower()
    weather_unit: Literal["celsius", "fahrenheit"] = (
        "fahrenheit" if raw_unit == "fahrenheit" else "celsius"
    )
    raw_limit = info_cfg.get("news_limit", 5)
    try:
        news_limit = max(1, min(int(raw_limit), 10))
    except (TypeError, ValueError):
        news_limit = 5
    return ToolPolicy(
        default_policy=str(raw.get("default_policy") or "default_deny"),
        allowed_applications=apps,
        allowed_urls=urls,
        workspace_root=ws_root,
        risk_overrides=overrides,
        chrome_profile=str(raw.get("chrome_profile") or "").strip(),
        auto_discover_apps=bool(raw.get("auto_discover_apps", False)),
        default_city=str(info_cfg.get("default_city") or "").strip(),
        weather_unit=weather_unit,
        news_language=str(info_cfg.get("news_language") or "en-IN").strip(),
        news_region=str(info_cfg.get("news_region") or "IN").strip().upper(),
        news_limit=news_limit,
    )
