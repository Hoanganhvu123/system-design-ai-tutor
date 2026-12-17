"""Layer 3: LangGraph Tool Node — Read-Pool / Write-Barrier + HITL interrupt() + Guardrails."""

from __future__ import annotations

from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt

from deeptutor.agent.events import AgentEventEmitter
from deeptutor.agent.memory import LearnerMemoryStore
from deeptutor.agent.states import DeepTutorState
from deeptutor.agent.tools import (
    CallBudgetGuard,
    CallLimitExceededError,
    error_envelope,
    execute_tool_batch,
    execute_tutor_tool,
)

DEFAULT_ALLOWED_DECISIONS: tuple[str, ...] = ("approve", "edit", "reject", "respond")


def _evaluate_interrupt_rule(
    rule: Any,
    tool_name: str,
    arguments: dict[str, Any],
) -> dict[str, Any] | None:
    """Return review config if this tool call should trigger a LangGraph HITL interrupt."""
    if not rule:
        return None
    if rule is True:
        return {"action_name": tool_name, "allowed_decisions": list(DEFAULT_ALLOWED_DECISIONS)}
    if isinstance(rule, dict):
        when_fn = rule.get("when")
        if callable(when_fn) and not bool(when_fn({"name": tool_name, "args": arguments})):
            return None
        allowed = list(rule.get("allowed_decisions") or DEFAULT_ALLOWED_DECISIONS)
        return {"action_name": tool_name, "allowed_decisions": allowed}
    return None


async def tool_node(state: DeepTutorState, config: RunnableConfig) -> dict[str, Any]:
    """Execute pending tutor tool calls with HITL interrupt(), budget guards, and write barrier."""
    configurable = (config or {}).get("configurable", {})
    emitter: AgentEventEmitter | None = configurable.get("emitter")
    interrupt_on: dict[str, Any] = dict(configurable.get("interrupt_on") or {})
    budget_guard: CallBudgetGuard | None = configurable.get("budget_guard")
    memory_store: LearnerMemoryStore | None = configurable.get("memory_store")
    pending = list(state.get("pending_tool_calls") or [])

    if not pending:
        return {
            "pending_tool_calls": [],
            "node_trace": ["tools"],
        }

    # --- DeepAgents Human-in-the-Loop (interrupt / Command(resume=...)) ---
    guarded_indices: list[int] = []
    action_requests: list[dict[str, Any]] = []
    review_configs: list[dict[str, Any]] = []
    for idx, call in enumerate(pending):
        t_name = str(call.get("name") or "")
        t_args = dict(call.get("arguments") or {})
        review_cfg = _evaluate_interrupt_rule(interrupt_on.get(t_name), t_name, t_args)
        if review_cfg is not None:
            guarded_indices.append(idx)
            action_requests.append({"name": t_name, "args": t_args})
            review_configs.append(review_cfg)

    approved_calls: list[tuple[int, dict[str, Any]]] = []
    rejected_results: dict[int, dict[str, Any]] = {}

    if action_requests:
        interrupt_payload = {
            "type": "tool_approval",
            "action_requests": action_requests,
            "review_configs": review_configs,
        }
        if emitter is not None and not configurable.get("_resuming_interrupt"):
            await emitter.interrupt_request(interrupt_payload)
        resume_value = interrupt(interrupt_payload)
        decisions: list[dict[str, Any]] = []
        if isinstance(resume_value, dict) and isinstance(resume_value.get("decisions"), list):
            decisions = list(resume_value["decisions"])
        elif isinstance(resume_value, list):
            decisions = list(resume_value)

        guarded_map = {
            orig_idx: (
                decisions[pos]
                if pos < len(decisions)
                else {"type": "reject", "message": "No decision provided."},
                set(review_configs[pos].get("allowed_decisions") or DEFAULT_ALLOWED_DECISIONS),
            )
            for pos, orig_idx in enumerate(guarded_indices)
        }
        for idx, call in enumerate(pending):
            if idx not in guarded_map:
                approved_calls.append((idx, call))
                continue
            decision, allowed_decisions = guarded_map[idx]
            dtype = str(decision.get("type") or "reject").strip().lower()
            t_name = str(call.get("name") or "")
            if dtype not in allowed_decisions:
                rejected_results[idx] = error_envelope(
                    f"Decision '{dtype}' is not allowed for `{t_name}` "
                    f"(allowed: {', '.join(sorted(allowed_decisions))}).",
                    tool=t_name,
                    action="decision_not_allowed",
                    decision_type=dtype,
                )
            elif dtype == "approve":
                approved_calls.append((idx, call))
            elif dtype == "edit":
                edited = decision.get("edited_action")
                if isinstance(edited, dict):
                    edited_name = str(edited.get("name") or t_name)
                    raw_edited_args = edited.get("args")
                    if raw_edited_args is None:
                        raw_edited_args = edited.get("arguments")
                    edited_args = dict(raw_edited_args) if isinstance(raw_edited_args, dict) else {}
                    approved_calls.append((idx, {"name": edited_name, "arguments": edited_args}))
                else:
                    rejected_results[idx] = error_envelope(
                        f"Edit decision for `{t_name}` requires an `edited_action` object.",
                        tool=t_name,
                        action="invalid_edit_decision",
                        decision_type=dtype,
                    )
            else:
                reason = str(
                    decision.get("message")
                    or f"User rejected executing `{t_name}`. Do not retry this tool call unless asked."
                )
                rejected_results[idx] = error_envelope(
                    reason,
                    tool=t_name,
                    action="rejected_by_human",
                    decision_type=dtype,
                )
    else:
        approved_calls = list(enumerate(pending))

    # --- Tool Call Limit Guardrail ---
    session_id = str(state.get("session_id") or "default")
    user_id = str(state.get("user_id") or "")

    async def _run_one(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if budget_guard is not None:
            try:
                budget_guard.consume_tool_call(1)
            except CallLimitExceededError as exc:
                return error_envelope(str(exc), tool=name, action="budget_exceeded")
        if emitter is not None:
            await emitter.tool_start(name, arguments)
        envelope = await execute_tutor_tool(
            name,
            arguments,
            session_id=session_id,
            user_id=user_id,
            memory_store=memory_store,
        )
        if emitter is not None:
            await emitter.tool_result(name, envelope)
        return envelope

    batch_calls = [call for _, call in approved_calls]
    executed_batch = await execute_tool_batch(batch_calls, _run_one)

    combined: dict[int, dict[str, Any]] = dict(rejected_results)
    for (orig_idx, _), res in zip(approved_calls, executed_batch, strict=True):
        combined[orig_idx] = res
    results = [combined[i] for i in range(len(pending))]

    ui_actions: list[dict[str, Any]] = []
    updated_todos: list[dict[str, Any]] | None = None
    for res in results:
        data = res.get("data")
        if res.get("ok") and isinstance(data, dict):
            if isinstance(data.get("ui_action"), dict):
                action = dict(data["ui_action"])
                ui_actions.append(action)
                if emitter is not None:
                    await emitter.ui_action(action)
            if isinstance(data.get("todos"), list):
                updated_todos = list(data["todos"])
                if emitter is not None:
                    await emitter.todos_update(updated_todos)

    update: dict[str, Any] = {
        "pending_tool_calls": [],
        "pending_interrupt": None,
        "tool_results": results,
        "ui_actions": ui_actions,
        "tool_round": int(state.get("tool_round", 0)) + 1,
        "node_trace": ["tools"],
    }
    if updated_todos is not None:
        update["todos"] = updated_todos
    return update
