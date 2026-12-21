from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lisa.api.app import create_app
from lisa.audit import AuditLog
from lisa.brain import BrainService
from lisa.brain.persona import Persona
from lisa.memory import MemoryStore, PersistentSessionStore
from lisa.providers.echo import EchoTextProvider
from lisa.settings import Settings
from lisa.tools import ToolPolicy, ToolPolicyError, ToolRegistry, register_builtin_tools
from lisa.voice.echo import EchoVoiceProvider


def test_policy_blocks_path_escape_secrets_and_unlisted_targets(tmp_path: Path) -> None:
    policy = ToolPolicy(
        allowed_applications={"notepad": "notepad.exe"},
        allowed_urls=["https://example.com"],
        workspace_root=Path("workspace"),
    )

    with pytest.raises(ToolPolicyError):
        policy.guard_workspace_path("../secret.txt", tmp_path)
    with pytest.raises(ToolPolicyError):
        policy.guard_workspace_path(".env", tmp_path)
    with pytest.raises(ToolPolicyError):
        policy.guard_workspace_path("keys/private.pem", tmp_path)
    with pytest.raises(ToolPolicyError):
        policy.guard_url("javascript:alert(1)")
    with pytest.raises(ToolPolicyError):
        policy.guard_url("https://evil.invalid")
    with pytest.raises(ToolPolicyError):
        policy.guard_application("cmd.exe")

    assert policy.guard_url("https://docs.example.com/guide").startswith("https://")
    assert policy.guard_application("notepad") == "notepad.exe"

    alias_policy = ToolPolicy(
        allowed_applications={
            "whatsapp": "appsfolder:WA",
            "chrome": "appsfolder:Chrome",
            "vscode": "appsfolder:VSCode",
            "calculator": "appsfolder:Calc",
            "notepad": "appsfolder:Notepad",
        }
    )
    assert alias_policy.guard_application("the WhatsApp") == "appsfolder:WA"
    assert alias_policy.guard_application("Google Chrome") == "appsfolder:Chrome"
    assert alias_policy.guard_application("VS Code") == "appsfolder:VSCode"

    assert alias_policy.detect_open_app_request("open whatsapp") == "whatsapp"
    assert alias_policy.detect_open_app_request("Can you open the WhatsApp?") == "whatsapp"
    assert alias_policy.detect_open_app_request("please launch Google Chrome app") == "chrome"
    assert alias_policy.detect_open_app_request("start vs code") == "vscode"
    assert alias_policy.detect_open_app_request("open calc") == "calculator"
    assert alias_policy.detect_open_app_request("open whatsap") == "whatsapp"
    assert alias_policy.detect_open_app_request("pen whatsap") == "whatsapp"
    assert alias_policy.detect_open_app_request("pen and paper") is None
    assert alias_policy.detect_open_app_request("opn notpad") == "notepad"
    assert alias_policy.detect_open_app_request("don't open whatsapp") is None
    assert alias_policy.detect_open_app_request("how do I open whatsapp?") is None
    assert alias_policy.detect_open_app_request("open your eyes") is None
    assert alias_policy.detect_open_app_request("open cmd.exe") is None

    # Discovered apps filter blocks shells and admin utilities.
    from lisa.tools.policy import filter_discovered_apps

    discovered = filter_discovered_apps(
        [
            {"Name": "Spotify", "AppID": "SpotifyAB.SpotifyMusic!Spotify"},
            {"Name": "Windows PowerShell", "AppID": "PS.1"},
            {"Name": "Command Prompt", "AppID": "CMD.1"},
            {"Name": "Registry Editor", "AppID": "REG.1"},
            {"Name": "Uninstall Spotify", "AppID": "UNINST.1"},
            {"Name": "Blender", "AppID": "Blender.App"},
        ]
    )
    assert "spotify" in discovered
    assert "blender" in discovered
    assert "windows powershell" not in discovered
    assert "command prompt" not in discovered
    assert "registry editor" not in discovered
    assert "uninstall spotify" not in discovered

    url_policy = ToolPolicy(
        allowed_applications={"chrome": "chrome.exe"},
        allowed_urls=["https://www.youtube.com", "https://www.google.com"],
    )
    assert (
        url_policy.detect_open_url_request("open chrome and open youtube in it")
        == "https://www.youtube.com"
    )
    assert url_policy.detect_open_url_request("open youtub") == "https://www.youtube.com"
    assert url_policy.detect_open_url_request("open google") == "https://www.google.com"
    assert url_policy.detect_open_url_request("open yt on it") == "https://www.youtube.com"
    assert url_policy.detect_open_url_request("open python") is None
    assert url_policy.detect_open_url_request("don't open youtube") is None
    assert url_policy.detect_open_url_request("open https://evil.invalid") is None

    assert url_policy.detect_youtube_request("open youtube and play a song in there") == "popular music"
    assert url_policy.detect_youtube_request("open yt in there and play a calm music") == "calm music"
    assert url_policy.detect_youtube_request("play Believer on youtube") == "Believer"
    assert url_policy.detect_youtube_request("play Believer on yt") == "Believer"
    assert url_policy.detect_youtube_request("open youtube and play shape of you") == "shape of you"
    assert url_policy.detect_youtube_request("search lofi beats on youtube") == "lofi beats"
    assert url_policy.detect_youtube_request("open youtube") is None
    assert url_policy.detect_youtube_request("don't play music on youtube") is None

    from lisa.tools.policy import detect_confirmation, has_browser_intent

    assert detect_confirmation("yes") == "yes"
    assert detect_confirmation("sure!") == "yes"
    assert detect_confirmation("go ahead") == "yes"
    assert detect_confirmation("open in browser") == "yes"
    assert detect_confirmation("no") == "no"
    assert detect_confirmation("nope") == "no"
    assert detect_confirmation("what time is it?") is None
    assert has_browser_intent("open yt in chrome") is True
    assert has_browser_intent("open yt") is False


def test_non_desktop_site_asks_before_opening_browser(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "lisa.db"
    config = Settings(
        _env_file=None,
        LISA_PROVIDER="echo",
        LISA_VOICE_PROVIDER="echo",
        LISA_WORKSPACE_ROOT=str(tmp_path),
        LISA_MEMORY_DB_PATH=str(db_path),
    )
    store = MemoryStore(db_path)
    audit = AuditLog(db_path)
    policy = ToolPolicy(
        allowed_applications={"chrome": "chrome.exe"},
        allowed_urls=["https://www.youtube.com"],
        risk_overrides={"open_url": "low"},
    )
    registry = ToolRegistry(policy=policy, base_root=tmp_path, audit_log=audit)
    register_builtin_tools(registry)

    opened_urls: list[str] = []
    monkeypatch.setattr("webbrowser.open", lambda url: (opened_urls.append(url) or True))
    monkeypatch.setattr("lisa.tools.builtins._find_chrome_exe", lambda _p: None)

    brain = BrainService(
        provider=EchoTextProvider(),
        system_prompt=Persona().system_prompt,
        sessions=PersistentSessionStore(store, provider="echo"),
        memory_store=store,
    )
    client = TestClient(
        create_app(
            config=config,
            brain=brain,
            voice_provider=EchoVoiceProvider(),
            memory_store=store,
            audit_log=audit,
            tool_registry=registry,
        )
    )

    try:
        r1 = client.post("/api/chat", json={"text": "open yt"})
        assert r1.status_code == 200
        sid = r1.json()["session_id"]
        assert r1.json()["tool_events"][0]["status"] == "ask_browser"
        assert opened_urls == []

        r2 = client.post("/api/chat", json={"session_id": sid, "text": "yes"})
        assert r2.status_code == 200
        assert r2.json()["tool_events"][0]["status"] == "executed"
        assert opened_urls == ["https://www.youtube.com"]
    finally:
        store.close()
        audit.close()


def test_tools_approval_stop_and_audit_flow(tmp_path: Path) -> None:
    db_path = tmp_path / "lisa.db"
    config = Settings(
        _env_file=None,
        LISA_PROVIDER="echo",
        LISA_VOICE_PROVIDER="echo",
        LISA_WORKSPACE_ROOT=str(tmp_path),
        LISA_MEMORY_DB_PATH=str(db_path),
    )
    store = MemoryStore(db_path)
    audit = AuditLog(db_path)
    policy = ToolPolicy(workspace_root=Path("workspace"))
    registry = ToolRegistry(policy=policy, base_root=tmp_path, audit_log=audit)
    register_builtin_tools(registry)
    brain = BrainService(
        provider=EchoTextProvider(),
        system_prompt=Persona().system_prompt,
        sessions=PersistentSessionStore(store, provider="echo"),
        memory_store=store,
    )
    client = TestClient(
        create_app(
            config=config,
            brain=brain,
            voice_provider=EchoVoiceProvider(),
            memory_store=store,
            audit_log=audit,
            tool_registry=registry,
        )
    )

    try:
        # Unknown tool is denied and audited.
        denied = client.post("/api/tools/execute", json={"name": "shell_exec", "args": {}})
        assert denied.status_code == 403

        # Low-risk list runs immediately.
        listed = client.post("/api/tools/execute", json={"name": "workspace_list", "args": {}})
        assert listed.status_code == 200
        assert listed.json()["status"] == "executed"

        # High-risk write requires approval.
        req = client.post(
            "/api/tools/execute",
            json={"name": "workspace_write", "args": {"path": "hello.txt", "content": "hi lisa"}},
        )
        assert req.status_code == 200
        assert req.json()["status"] == "pending_approval"
        approval_id = req.json()["approval"]["id"]
        assert not (tmp_path / "workspace" / "hello.txt").exists()

        # Approve executes it.
        approved = client.post(f"/api/tools/approvals/{approval_id}/approve")
        assert approved.status_code == 200
        assert (tmp_path / "workspace" / "hello.txt").read_text(encoding="utf-8") == "hi lisa"

        # Low-risk read returns file content.
        read = client.post(
            "/api/tools/execute",
            json={"name": "workspace_read", "args": {"path": "hello.txt"}},
        )
        assert read.status_code == 200
        assert read.json()["result"]["content"] == "hi lisa"

        # Global stop clears pending approvals.
        req2 = client.post(
            "/api/tools/execute",
            json={"name": "workspace_write", "args": {"path": "other.txt", "content": "stop"}},
        )
        assert req2.status_code == 200
        stopped = client.post("/api/tools/stop")
        assert stopped.json()["cancelled"] == 1
        assert client.get("/api/tools/approvals").json()["approvals"] == []

        audit_entries = client.get("/api/audit").json()["entries"]
        statuses = {entry["status"] for entry in audit_entries}
        assert {"denied", "executed", "pending_approval", "approved_and_executed", "cancelled"} <= statuses
    finally:
        store.close()
        audit.close()
