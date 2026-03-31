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

TEST_QUESTIONS = [
    "2023年甲烷泄漏最严重的前五个油气开采区是什么？",
    "2023年井口到处理厂这段甲烷泄漏最高的前五个盆地是什么？",
    "2023年天然气长输途中甲烷泄漏最高的前五个州是什么？",
    "2023年城市燃气管网甲烷泄漏最高的前五个州是什么？",
]


def main() -> int:
    AgentUniverse().start(config_path=str(CONFIG_PATH), core_mode=True)
    instance: Agent = AgentManager().get_instance_obj("methane_peer_agent")

    for idx, question in enumerate(TEST_QUESTIONS, start=1):
        print(f"\n=== Test {idx} ===")
        print(f"Q: {question}")
        output = instance.run(input=question, session_id=f"methane-system-test-{idx}")
        answer = output.get_data("output")
        print("--- Final Answer ---")
        print(answer)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
