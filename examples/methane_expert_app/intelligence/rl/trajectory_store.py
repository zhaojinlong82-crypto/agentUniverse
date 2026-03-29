from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any


class TrajectoryStore:
    """Persists lightweight decision trajectories for later offline training."""

    def __init__(self):
        base_dir = Path(__file__).resolve().parents[1] / "test" / ".rl_logs"
        base_dir.mkdir(parents=True, exist_ok=True)
        self._base_dir = base_dir
        self._stats_file = self._base_dir / "policy_stats.json"

    @property
    def stats_path(self) -> Path:
        return self._stats_file

    def load_stats(self) -> dict[str, Any]:
        if not self._stats_file.exists():
            return {}
        try:
            return json.loads(self._stats_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}

    def save_stats(self, payload: dict[str, Any]) -> None:
        self._stats_file.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )

    def append_event(self, name: str, payload: dict[str, Any]) -> None:
        event = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            **payload,
        }
        file_path = self._base_dir / f"{name}.jsonl"
        with file_path.open("a", encoding="utf-8") as file_obj:
            file_obj.write(json.dumps(event, ensure_ascii=False) + "\n")
