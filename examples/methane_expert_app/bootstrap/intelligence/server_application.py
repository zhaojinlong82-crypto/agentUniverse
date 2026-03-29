# !/usr/bin/env python3
# -*- coding:utf-8 -*-

import sys
from pathlib import Path

from flask import send_from_directory
from agentuniverse.agent_serve.web.web_booster import start_web_server
from agentuniverse.agent_serve.web.flask_server import app as flask_app
from agentuniverse.agent_serve.web.web_util import FlaskServerManager
from agentuniverse.base.agentuniverse import AgentUniverse


class ServerApplication:
    @staticmethod
    def _mount_frontend(app_root: Path):
        frontend_dir = app_root / "frontend"
        if not frontend_dir.exists():
            return

        @flask_app.route("/", methods=["GET"])
        def methane_ui_index():
            return send_from_directory(str(frontend_dir), "index.html")

        @flask_app.route("/ui/<path:filename>", methods=["GET"])
        def methane_ui_assets(filename: str):
            return send_from_directory(str(frontend_dir), filename)

    @classmethod
    def start(cls):
        app_root = Path(__file__).resolve().parents[2]
        project_root = app_root.parents[1]
        examples_root = project_root / "examples"
        if str(examples_root) not in sys.path:
            sys.path.insert(0, str(examples_root))

        config_path = app_root / "config" / "config.toml"
        AgentUniverse().start(config_path=str(config_path), core_mode=True)
        FlaskServerManager().sync_service_timeout = 120
        cls._mount_frontend(app_root)
        start_web_server()


if __name__ == "__main__":
    ServerApplication.start()
