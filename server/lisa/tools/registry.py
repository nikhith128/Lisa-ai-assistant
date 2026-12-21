from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from lisa.audit.log import AuditLog
from lisa.tools.policy import RiskLevel, ToolPolicy, ToolPolicyError

ToolHandler = Callable[[BaseModel, ToolPolicy, Path], Awaitable[dict[str, Any]]]


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(slots=True)
class RegisteredTool:
    name: str
    description: str
    default_risk: RiskLevel
    args_model: type[BaseModel]
    handler: ToolHandler

    def describe(self, policy: ToolPolicy) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "risk": policy.effective_risk(self.name, self.default_risk),
            "requires_approval": policy.effective_risk(self.name, self.default_risk) != "low",
            "schema": self.args_model.model_json_schema(),
        }


@dataclass(slots=True)
class PendingApproval:
    id: str
    tool: str
    risk: RiskLevel
    args: dict[str, Any]
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "tool": self.tool,
            "risk": self.risk,
            "args": self.args,
            "created_at": self.created_at,
        }


class ToolRegistry:
    """Typed tool registry with default-deny policy, approval queue, and audit log."""

    def __init__(
        self,
        *,
        policy: ToolPolicy,
        base_root: Path,
        audit_log: AuditLog,
    ) -> None:
        self.policy = policy
        self.base_root = base_root
        self.audit_log = audit_log
        self._tools: dict[str, RegisteredTool] = {}
        self._pending: dict[str, PendingApproval] = {}
        self._lock = asyncio.Lock()

    def register(self, tool: RegisteredTool) -> None:
        self._tools[tool.name] = tool

    def list_tools(self) -> list[dict[str, Any]]:
        return [tool.describe(self.policy) for tool in self._tools.values()]

    async def list_pending(self) -> list[dict[str, Any]]:
        async with self._lock:
            return [item.to_dict() for item in self._pending.values()]

    async def execute(self, tool_name: str, raw_args: dict[str, Any] | None = None) -> dict[str, Any]:
        tool = self._tools.get(tool_name)
        args = raw_args or {}
        if tool is None:
            await self.audit_log.record(
                tool=tool_name,
                risk="high",
                status="denied",
                args=args,
                summary=f"Unknown tool '{tool_name}' blocked.",
            )
            raise ToolPolicyError(f"Unknown tool: {tool_name}")

        parsed = tool.args_model.model_validate(args)
        risk = self.policy.effective_risk(tool.name, tool.default_risk)

        if risk != "low":
            approval = PendingApproval(
                id=str(uuid.uuid4()),
                tool=tool.name,
                risk=risk,
                args=parsed.model_dump(),
                created_at=_now_iso(),
            )
            async with self._lock:
                self._pending[approval.id] = approval
            await self.audit_log.record(
                tool=tool.name,
                risk=risk,
                status="pending_approval",
                args=approval.args,
                summary=f"Approval requested ({risk} risk).",
            )
            return {
                "status": "pending_approval",
                "approval": approval.to_dict(),
            }

        return await self._run_tool(tool, parsed, risk, status_label="executed")

    async def approve(self, approval_id: str) -> dict[str, Any]:
        async with self._lock:
            approval = self._pending.pop(approval_id, None)
        if approval is None:
            raise KeyError("Approval request not found.")
        tool = self._tools[approval.tool]
        parsed = tool.args_model.model_validate(approval.args)
        return await self._run_tool(tool, parsed, approval.risk, status_label="approved_and_executed")

    async def reject(self, approval_id: str) -> bool:
        async with self._lock:
            approval = self._pending.pop(approval_id, None)
        if approval is None:
            return False
        await self.audit_log.record(
            tool=approval.tool,
            risk=approval.risk,
            status="rejected",
            args=approval.args,
            summary="User rejected tool execution.",
        )
        return True

    async def stop_all(self) -> int:
        async with self._lock:
            count = len(self._pending)
            items = list(self._pending.values())
            self._pending.clear()
        for item in items:
            await self.audit_log.record(
                tool=item.tool,
                risk=item.risk,
                status="cancelled",
                args=item.args,
                summary="Cancelled by global stop.",
            )
        return count

    async def _run_tool(
        self,
        tool: RegisteredTool,
        parsed: BaseModel,
        risk: RiskLevel,
        *,
        status_label: str,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            result = await tool.handler(parsed, self.policy, self.base_root)
        except ToolPolicyError as exc:
            await self.audit_log.record(
                tool=tool.name,
                risk=risk,
                status="denied",
                args=parsed.model_dump(),
                summary=str(exc),
            )
            raise
        except Exception as exc:
            await self.audit_log.record(
                tool=tool.name,
                risk=risk,
                status="error",
                args=parsed.model_dump(),
                summary=str(exc),
            )
            raise
        elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
        await self.audit_log.record(
            tool=tool.name,
            risk=risk,
            status=status_label,
            args=parsed.model_dump(),
            summary=f"Completed in {elapsed_ms} ms.",
        )
        return {
            "status": status_label,
            "tool": tool.name,
            "risk": risk,
            "elapsed_ms": elapsed_ms,
            "result": result,
        }
