# !/usr/bin/env python3
# -*- coding:utf-8 -*-

import sys
from pathlib import Path

from agentuniverse.agent.agent import Agent
from agentuniverse.agent.agent_manager import AgentManager
from agentuniverse.base.agentuniverse import AgentUniverse


APP_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = APP_ROOT.parents[1]
EXAMPLES_ROOT = PROJECT_ROOT / "examples"

if str(EXAMPLES_ROOT) not in sys.path:
    sys.path.insert(0, str(EXAMPLES_ROOT))

CONFIG_PATH = APP_ROOT / "config" / "config.toml"


def main() -> int:
    AgentUniverse().start(config_path=str(CONFIG_PATH), core_mode=True)
    instance: Agent = AgentManager().get_instance_obj("methane_peer_agent")

    session_id = "methane-scope-followup-demo"
    turns = [
        "哪里甲烷泄漏最严重？",
        "1",
        "哪里甲烷泄漏最严重？",
        "看城市燃气管网",
    ]

    for idx, question in enumerate(turns, start=1):
        print(f"\n=== Follow-up Turn {idx} ===")
        print(f"Q: {question}")
        output = instance.run(input=question, session_id=session_id)
        print("--- Final Answer ---")
        print(output.get_data("output"))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
