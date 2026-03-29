from __future__ import annotations

from typing import Any


class RewardModel:
    """Simple reward model aligned with current methane QA objectives."""

    _FAILURE_MARKERS = (
        "error",
        "exception",
        "traceback",
        "syntax error",
        "column does not exist",
        "unknown column",
        "invalid",
        "failed",
        "失败",
        "报错",
        "异常",
    )

    def score_route(self, work_pattern_result: dict[str, Any]) -> float:
        peer_results = work_pattern_result.get("result") or []
        if not peer_results:
            return 0.0

        last_round = peer_results[-1]
        expressing_result = last_round.get("expressing_result") or {}
        reviewing_result = last_round.get("reviewing_result") or {}
        executing_result = last_round.get("executing_result") or {}

        reward = 0.0

        output = str(expressing_result.get("output", "")).strip()
        if output:
            reward += 0.35
        if len(output) >= 80:
            reward += 0.1

        score = reviewing_result.get("score")
        if isinstance(score, (int, float)):
            reward += max(0.0, min(float(score), 100.0)) / 100.0 * 0.4

        executing_payload = executing_result.get("executing_result")
        if self._has_nonempty_result(executing_payload):
            reward += 0.15

        return max(0.0, min(reward, 1.0))

    def score_tool(self, tool_name: str, tool_output: Any) -> float:
        if self._is_failure(tool_output):
            return 0.0
        if not self._has_nonempty_result(tool_output):
            return 0.2 if tool_name == "list_sql_database_tool" else 0.1

        reward = 0.65
        normalized = str(tool_output).lower()
        if tool_name == "query_sql_database_tool" and "select" not in normalized:
            reward -= 0.1
        if tool_name == "info_sql_database_tool" and "column" in normalized:
            reward += 0.1
        if tool_name == "list_sql_database_tool" and ("table" in normalized or "emission_record" in normalized):
            reward += 0.1
        return max(0.0, min(reward, 1.0))

    def _is_failure(self, payload: Any) -> bool:
        text = str(payload or "").lower()
        return any(marker in text for marker in self._FAILURE_MARKERS)

    def _has_nonempty_result(self, payload: Any) -> bool:
        if payload is None:
            return False
        if isinstance(payload, (list, tuple, dict, set)):
            return len(payload) > 0
        text = str(payload).strip()
        return text not in {"", "[]", "{}", "none", "null"}
