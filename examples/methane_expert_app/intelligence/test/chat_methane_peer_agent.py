# !/usr/bin/env python3
# -*- coding:utf-8 -*-

import argparse
import sys
import warnings
from contextlib import redirect_stdout
from datetime import datetime
from io import StringIO
from pathlib import Path


APP_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = APP_ROOT.parents[1]
EXAMPLES_ROOT = APP_ROOT.parent

for path in (str(REPO_ROOT), str(EXAMPLES_ROOT)):
    if path not in sys.path:
        sys.path.insert(0, path)

warnings.filterwarnings("ignore", message=".*Did not recognize type 'geometry'.*", category=Warning)
warnings.filterwarnings("ignore", message=".*Valid config keys have changed in V2.*", category=UserWarning)
warnings.filterwarnings("ignore", message=".*Mixing V1 models and V2 models.*", category=UserWarning)
warnings.filterwarnings("ignore", message=".*pkg_resources is deprecated as an API.*", category=UserWarning)

from agentuniverse.agent.agent import Agent
from agentuniverse.agent.agent_manager import AgentManager
from agentuniverse.base.agentuniverse import AgentUniverse

QUIET_CONFIG_PATH = APP_ROOT / "config" / "config_cli.toml"
VERBOSE_CONFIG_PATH = APP_ROOT / "config" / "config.toml"
EXIT_COMMANDS = {"exit", "quit", "q", ":q"}


def _build_session_id() -> str:
    return f"methane-cli-{datetime.now().strftime('%Y%m%d%H%M%S')}"


def _print_help() -> None:
    print("可用命令:")
    print("  /help    查看帮助")
    print("  /reset   重置当前会话，清空上下文")
    print("  /session 查看当前 session_id")
    print("  exit     退出")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Methane expert terminal chat")
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="在控制台显示主控链路中各智能体的调用与输出日志",
    )
    return parser.parse_args()


def _start_agent(verbose: bool) -> Agent:
    config_path = VERBOSE_CONFIG_PATH if verbose else QUIET_CONFIG_PATH
    if verbose:
        AgentUniverse().start(config_path=str(config_path), core_mode=True)
    else:
        with redirect_stdout(StringIO()):
            AgentUniverse().start(config_path=str(config_path), core_mode=True)
    return AgentManager().get_instance_obj("methane_peer_agent")


def main() -> int:
    args = _parse_args()
    instance = _start_agent(verbose=args.verbose)
    session_id = _build_session_id()

    print("甲烷专家终端已启动。")
    print(f"当前 session_id: {session_id}")
    print(f"当前模式: {'verbose 调试模式' if args.verbose else 'quiet 聊天模式'}")
    print("直接输入问题即可；如果系统先让你选 1/2/3/4/5，下一句直接回复编号就能继续。")
    print("输入 /help 查看命令，输入 exit 退出。")

    while True:
        try:
            user_input = input("\n你: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n已退出。")
            return 0

        if not user_input:
            continue
        if user_input.lower() in EXIT_COMMANDS:
            print("已退出。")
            return 0
        if user_input == "/help":
            _print_help()
            continue
        if user_input == "/session":
            print(f"当前 session_id: {session_id}")
            continue
        if user_input == "/reset":
            session_id = _build_session_id()
            print(f"已重置会话。新的 session_id: {session_id}")
            continue

        try:
            output = instance.run(input=user_input, session_id=session_id)
            answer = output.get_data("output") if output else ""
        except Exception as exc:
            print(f"系统: 处理失败，错误信息: {exc}")
            continue

        print("\n系统:")
        print(answer or "这次没有返回可显示的结果。")


if __name__ == "__main__":
    raise SystemExit(main())
