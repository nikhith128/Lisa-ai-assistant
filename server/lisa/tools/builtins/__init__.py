from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from lisa.tools.policy import BLOCKED_DIRS, BLOCKED_FILENAMES, BLOCKED_SUFFIXES, ToolPolicy
from lisa.tools.registry import RegisteredTool, ToolRegistry


class WorkspaceListArgs(BaseModel):
    path: str = Field(".", max_length=260)


class WorkspaceReadArgs(BaseModel):
    path: str = Field(min_length=1, max_length=260)


class WorkspaceWriteArgs(BaseModel):
    path: str = Field(min_length=1, max_length=260)
    content: str = Field(max_length=100_000)


class OpenUrlArgs(BaseModel):
    url: str = Field(min_length=1, max_length=2000)


class PlayYouTubeArgs(BaseModel):
    query: str = Field(min_length=1, max_length=120)


class OpenAppArgs(BaseModel):
    name: str = Field(min_length=1, max_length=100)


def _is_hidden_entry(entry: Path) -> bool:
    name = entry.name.lower()
    if name in BLOCKED_DIRS or name in BLOCKED_FILENAMES or name.startswith(".env."):
        return True
    return entry.suffix.lower() in BLOCKED_SUFFIXES


async def _workspace_list(args: BaseModel, policy: ToolPolicy, base_root: Path) -> dict[str, Any]:
    parsed = WorkspaceListArgs.model_validate(args)
    target = policy.guard_workspace_path(parsed.path, base_root)
    if not target.exists():
        return {"path": parsed.path, "entries": []}
    if not target.is_dir():
        raise ValueError("Target path is not a directory.")
    ws = policy.resolved_workspace(base_root)
    entries = []
    for entry in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        if _is_hidden_entry(entry):
            continue
        rel = entry.relative_to(ws).as_posix()
        entries.append(
            {
                "name": entry.name,
                "path": rel,
                "kind": "dir" if entry.is_dir() else "file",
                "size": entry.stat().st_size if entry.is_file() else None,
            }
        )
    return {"workspace_root": str(ws), "path": parsed.path, "entries": entries[:200]}


async def _workspace_read(args: BaseModel, policy: ToolPolicy, base_root: Path) -> dict[str, Any]:
    parsed = WorkspaceReadArgs.model_validate(args)
    target = policy.guard_workspace_path(parsed.path, base_root)
    if not target.is_file():
        raise FileNotFoundError(f"File not found: {parsed.path}")
    size = target.stat().st_size
    if size > 65_536:
        raise ValueError("File exceeds 64 KB read limit.")
    content = target.read_text(encoding="utf-8", errors="replace")
    return {"path": parsed.path, "size": size, "content": content}


async def _workspace_write(args: BaseModel, policy: ToolPolicy, base_root: Path) -> dict[str, Any]:
    parsed = WorkspaceWriteArgs.model_validate(args)
    target = policy.guard_workspace_path(parsed.path, base_root)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(parsed.content, encoding="utf-8")
    return {"path": parsed.path, "bytes_written": len(parsed.content.encode("utf-8"))}


def _find_chrome_exe(policy: ToolPolicy) -> str | None:
    configured = policy.allowed_applications.get("chrome", "")
    if configured and not configured.startswith("appsfolder:") and Path(configured).exists():
        return configured
    for candidate in (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        shutil.which("chrome") or "",
    ):
        if candidate and Path(candidate).exists():
            return candidate
    return None


def _resolve_chrome_profile(policy: ToolPolicy) -> str:
    """Use configured chrome_profile, or Chrome's last_used profile, falling back to Default."""
    if policy.chrome_profile:
        return policy.chrome_profile
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        local_state = Path(local_app_data) / "Google" / "Chrome" / "User Data" / "Local State"
        try:
            data = json.loads(local_state.read_text(encoding="utf-8"))
            profile_info = data.get("profile") or {}
            info_cache = profile_info.get("info_cache") or {}
            last_used = str(profile_info.get("last_used") or "").strip()
            if last_used and last_used in info_cache:
                return last_used
            if "Default" in info_cache:
                return "Default"
            if info_cache:
                return str(next(iter(info_cache.keys())))
        except (OSError, json.JSONDecodeError, TypeError):
            pass
    return "Default"


async def _open_url(args: BaseModel, policy: ToolPolicy, base_root: Path) -> dict[str, Any]:
    del base_root
    parsed = OpenUrlArgs.model_validate(args)
    safe_url = policy.guard_url(parsed.url)
    chrome_exe = _find_chrome_exe(policy)
    if chrome_exe:
        profile = _resolve_chrome_profile(policy)
        await asyncio.to_thread(
            subprocess.Popen,
            [chrome_exe, f"--profile-directory={profile}", safe_url],
            shell=False,
        )
        return {"url": safe_url, "opened": True, "browser": "chrome", "profile": profile}
    opened = webbrowser.open(safe_url)
    return {"url": safe_url, "opened": bool(opened)}


def _find_first_youtube_video_url(query: str) -> str:
    """Resolve the first YouTube search result to a direct watch URL."""
    encoded = urllib.parse.quote_plus(query)
    search_url = f"https://www.youtube.com/results?search_query={encoded}"
    req = urllib.request.Request(
        search_url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        match = re.search(r'"videoId":"([A-Za-z0-9_-]{11})"', html)
        if match:
            return f"https://www.youtube.com/watch?v={match.group(1)}"
    except OSError:
        pass
    return search_url


async def _play_youtube(args: BaseModel, policy: ToolPolicy, base_root: Path) -> dict[str, Any]:
    del base_root
    parsed = PlayYouTubeArgs.model_validate(args)
    # Enforce youtube.com allowlist policy.
    policy.guard_url("https://www.youtube.com")
    watch_url = await asyncio.to_thread(_find_first_youtube_video_url, parsed.query)
    safe_url = policy.guard_url(watch_url)
    chrome_exe = _find_chrome_exe(policy)
    if chrome_exe:
        profile = _resolve_chrome_profile(policy)
        await asyncio.to_thread(
            subprocess.Popen,
            [chrome_exe, f"--profile-directory={profile}", safe_url],
            shell=False,
        )
        return {
            "query": parsed.query,
            "url": safe_url,
            "opened": True,
            "browser": "chrome",
            "profile": profile,
        }
    opened = webbrowser.open(safe_url)
    return {"query": parsed.query, "url": safe_url, "opened": bool(opened)}


async def _open_app(args: BaseModel, policy: ToolPolicy, base_root: Path) -> dict[str, Any]:
    del base_root
    parsed = OpenAppArgs.model_validate(args)
    command = policy.guard_application(parsed.name)
    resolved_key = policy.resolve_app_key(parsed.name)
    # Launch Chrome directly with a profile directory to skip the "Who's using Chrome?" picker.
    if resolved_key == "chrome":
        chrome_exe = _find_chrome_exe(policy)
        if chrome_exe:
            profile = _resolve_chrome_profile(policy)
            await asyncio.to_thread(
                subprocess.Popen,
                [chrome_exe, f"--profile-directory={profile}"],
                shell=False,
            )
            return {"name": parsed.name, "launched": True, "profile": profile}
    # Never invoke a shell; only launch allowlisted executables or AppsFolder IDs directly.
    if command.startswith("appsfolder:"):
        app_id = command.removeprefix("appsfolder:").strip()
        try:
            await asyncio.to_thread(
                subprocess.Popen,
                ["explorer.exe", f"shell:AppsFolder\\{app_id}"],
                shell=False,
            )
        except OSError:
            if resolved_key == "spotify":
                await asyncio.to_thread(os.startfile, "spotify:")
            else:
                raise
    else:
        await asyncio.to_thread(subprocess.Popen, [command], shell=False)
    return {"name": parsed.name, "launched": True}


def register_builtin_tools(registry: ToolRegistry) -> None:
    registry.register(
        RegisteredTool(
            name="workspace_list",
            description="List files inside the sandboxed workspace directory.",
            default_risk="low",
            args_model=WorkspaceListArgs,
            handler=_workspace_list,
        )
    )
    registry.register(
        RegisteredTool(
            name="workspace_read",
            description="Read a UTF-8 text file inside the sandboxed workspace (max 64 KB).",
            default_risk="low",
            args_model=WorkspaceReadArgs,
            handler=_workspace_read,
        )
    )
    registry.register(
        RegisteredTool(
            name="workspace_write",
            description="Write a UTF-8 text file inside the sandboxed workspace (requires approval).",
            default_risk="high",
            args_model=WorkspaceWriteArgs,
            handler=_workspace_write,
        )
    )
    registry.register(
        RegisteredTool(
            name="open_url",
            description="Open an allowlisted http/https URL in the default browser (requires approval).",
            default_risk="medium",
            args_model=OpenUrlArgs,
            handler=_open_url,
        )
    )
    registry.register(
        RegisteredTool(
            name="play_youtube",
            description="Search YouTube and open the top matching song/video in Chrome.",
            default_risk="low",
            args_model=PlayYouTubeArgs,
            handler=_play_youtube,
        )
    )
    registry.register(
        RegisteredTool(
            name="open_app",
            description="Launch an allowlisted Windows application without a shell (requires approval).",
            default_risk="high",
            args_model=OpenAppArgs,
            handler=_open_app,
        )
    )
