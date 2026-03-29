from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from typing import Any

from methane_expert_app.intelligence.rl.feature_builder import FeatureBuilder
from methane_expert_app.intelligence.rl.policies.bandit_policy import BanditPolicy
from methane_expert_app.intelligence.rl.reward_model import RewardModel
from methane_expert_app.intelligence.rl.trajectory_store import TrajectoryStore


@dataclass
class PolicyDecision:
    decision_id: str
    action_type: str
    selected_action: str
    default_action: str
    policy_source: str
    context_key: str
    features: dict[str, Any] = field(default_factory=dict)
    stats: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class PolicyManager:
    """Coordinates route/tool policy decisions and trajectory persistence."""

    def __init__(self):
        self._store = TrajectoryStore()
        self._reward_model = RewardModel()
        self._bandit = BanditPolicy(store=self._store)

    def choose_route(
        self,
        question: str,
        default_route_code: str,
        candidate_route_codes: list[str],
        input_data: dict[str, Any] | None = None,
    ) -> PolicyDecision:
        features = FeatureBuilder.build_route_features(question=question, input_data=input_data)
        raw = self._bandit.choose(
            action_type="route",
            context_key=features["context_key"],
            candidates=candidate_route_codes,
            default_action=default_route_code,
        )
        decision = PolicyDecision(
            decision_id=uuid.uuid4().hex,
            action_type="route",
            selected_action=raw["selected_action"],
            default_action=raw["default_action"],
            policy_source=raw["policy_source"],
            context_key=raw["context_key"],
            features=features,
            stats=raw.get("stats", {}),
        )
        self._store.append_event(
            "route_decisions",
            {
                "phase": "decision",
                **decision.to_dict(),
                "question": question,
                "session_id": (input_data or {}).get("session_id", ""),
            },
        )
        return decision

    def record_route_outcome(
        self,
        decision: PolicyDecision,
        work_pattern_result: dict[str, Any],
        input_data: dict[str, Any] | None = None,
    ) -> float:
        reward = self._reward_model.score_route(work_pattern_result)
        metadata = {
            "decision_id": decision.decision_id,
            "selected_action": decision.selected_action,
            "default_action": decision.default_action,
            "policy_source": decision.policy_source,
        }
        self._bandit.record(
            action_type="route",
            context_key=decision.context_key,
            action=decision.selected_action,
            reward=reward,
            metadata=metadata,
        )
        self._store.append_event(
            "route_feedback",
            {
                "phase": "feedback",
                "reward": reward,
                **decision.to_dict(),
                "session_id": (input_data or {}).get("session_id", ""),
            },
        )
        return reward

    def choose_tool(
        self,
        subtask: str,
        default_tool: str,
        candidate_tools: list[str],
        input_data: dict[str, Any] | None = None,
    ) -> PolicyDecision:
        features = FeatureBuilder.build_tool_features(
            subtask=subtask,
            input_data=input_data,
            default_tools=[default_tool],
        )
        raw = self._bandit.choose(
            action_type="tool",
            context_key=features["context_key"],
            candidates=candidate_tools,
            default_action=default_tool,
        )
        decision = PolicyDecision(
            decision_id=uuid.uuid4().hex,
            action_type="tool",
            selected_action=raw["selected_action"],
            default_action=raw["default_action"],
            policy_source=raw["policy_source"],
            context_key=raw["context_key"],
            features=features,
            stats=raw.get("stats", {}),
        )
        self._store.append_event(
            "tool_decisions",
            {
                "phase": "decision",
                **decision.to_dict(),
                "subtask": subtask,
                "session_id": (input_data or {}).get("session_id", ""),
            },
        )
        return decision

    def record_tool_outcome(
        self,
        decision: PolicyDecision,
        subtask: str,
        tool_output: Any,
        input_data: dict[str, Any] | None = None,
    ) -> float:
        reward = self._reward_model.score_tool(
            tool_name=decision.selected_action,
            tool_output=tool_output,
        )
        metadata = {
            "decision_id": decision.decision_id,
            "selected_action": decision.selected_action,
            "default_action": decision.default_action,
            "policy_source": decision.policy_source,
        }
        self._bandit.record(
            action_type="tool",
            context_key=decision.context_key,
            action=decision.selected_action,
            reward=reward,
            metadata=metadata,
        )
        self._store.append_event(
            "tool_feedback",
            {
                "phase": "feedback",
                "reward": reward,
                "subtask": subtask,
                "tool_output_preview": str(tool_output)[:600],
                **decision.to_dict(),
                "session_id": (input_data or {}).get("session_id", ""),
            },
        )
        return reward


_POLICY_MANAGER: PolicyManager | None = None


def get_policy_manager() -> PolicyManager:
    global _POLICY_MANAGER
    if _POLICY_MANAGER is None:
        _POLICY_MANAGER = PolicyManager()
    return _POLICY_MANAGER
