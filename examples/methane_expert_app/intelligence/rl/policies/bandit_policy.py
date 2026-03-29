from __future__ import annotations

from typing import Any

from methane_expert_app.intelligence.rl.trajectory_store import TrajectoryStore


class BanditPolicy:
    """Safe online bandit that only overrides rules after enough positive evidence."""

    def __init__(self, store: TrajectoryStore, min_count: int = 3, min_advantage: float = 0.08):
        self._store = store
        self._min_count = min_count
        self._min_advantage = min_advantage

    def choose(
        self,
        action_type: str,
        context_key: str,
        candidates: list[str],
        default_action: str,
    ) -> dict[str, Any]:
        candidates = [candidate for candidate in candidates if candidate]
        if not candidates:
            return self._decision_payload(default_action, default_action, action_type, context_key, "rule", {})

        stats = self._store.load_stats()
        action_stats = (
            stats.get(action_type, {})
            .get(context_key, {})
        )

        candidate_scores = {
            candidate: self._score_candidate(action_stats.get(candidate, {}))
            for candidate in candidates
        }
        default_score = candidate_scores.get(default_action) or self._score_candidate(action_stats.get(default_action, {}))

        best_action = default_action
        best_score = default_score
        source = "rule"

        for candidate, score in candidate_scores.items():
            if candidate == default_action:
                continue
            if score["count"] < self._min_count:
                continue
            if score["mean_reward"] <= best_score["mean_reward"] + self._min_advantage:
                continue
            best_action = candidate
            best_score = score
            source = "bandit"

        return self._decision_payload(
            selected_action=best_action,
            default_action=default_action,
            action_type=action_type,
            context_key=context_key,
            source=source,
            stats={
                "selected": best_score,
                "default": default_score,
            },
        )

    def record(
        self,
        action_type: str,
        context_key: str,
        action: str,
        reward: float,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        if not action:
            return

        stats = self._store.load_stats()
        action_bucket = stats.setdefault(action_type, {}).setdefault(context_key, {}).setdefault(
            action,
            {"count": 0, "reward_sum": 0.0, "success_count": 0},
        )
        action_bucket["count"] += 1
        action_bucket["reward_sum"] += float(reward)
        if reward >= 0.6:
            action_bucket["success_count"] += 1
        if metadata:
            action_bucket["last_metadata"] = metadata
        self._store.save_stats(stats)

    @staticmethod
    def _score_candidate(raw_stats: dict[str, Any]) -> dict[str, float]:
        count = int(raw_stats.get("count", 0) or 0)
        reward_sum = float(raw_stats.get("reward_sum", 0.0) or 0.0)
        mean_reward = reward_sum / count if count else 0.0
        success_count = int(raw_stats.get("success_count", 0) or 0)
        success_rate = success_count / count if count else 0.0
        return {
            "count": count,
            "mean_reward": round(mean_reward, 4),
            "success_rate": round(success_rate, 4),
        }

    @staticmethod
    def _decision_payload(
        selected_action: str,
        default_action: str,
        action_type: str,
        context_key: str,
        source: str,
        stats: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "selected_action": selected_action,
            "default_action": default_action,
            "action_type": action_type,
            "context_key": context_key,
            "policy_source": source,
            "stats": stats,
        }
