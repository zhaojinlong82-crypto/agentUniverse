# !/usr/bin/env python3
# -*- coding:utf-8 -*-

from queue import Queue

from agentuniverse.agent.input_object import InputObject
from agentuniverse.agent.template.agent_template import AgentTemplate
from agentuniverse.base.config.component_configer.configers.agent_configer import AgentConfiger


class MethaneRoleStubAgentTemplate(AgentTemplate):
    """Lightweight standalone role agent for future graph/action expansion."""

    def input_keys(self) -> list[str]:
        return ["input"]

    def output_keys(self) -> list[str]:
        return ["output"]

    def parse_input(self, input_object: InputObject, agent_input: dict) -> dict:
        agent_input["input"] = input_object.get_data("input")
        agent_input["engine_mode"] = input_object.get_data("engine_mode", "sql_only")
        agent_input["question_type"] = input_object.get_data("question_type", "")
        agent_input["route_reason"] = input_object.get_data("route_reason", "")
        agent_input["background"] = input_object.get_data("background", "")
        return agent_input

    def parse_result(self, agent_result: dict) -> dict:
        return {"output": agent_result.get("output", "")}

    def initialize_by_component_configer(self, component_configer: AgentConfiger) -> "MethaneRoleStubAgentTemplate":
        super().initialize_by_component_configer(component_configer)
        self.prompt_version = self.agent_model.profile.get("prompt_version")
        return self

    def add_output_stream(self, output_stream: Queue, agent_output: str) -> None:
        return
