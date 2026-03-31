# !/usr/bin/env python3
# -*- coding:utf-8 -*-

import re
import uuid
import os
from typing import ClassVar

from agentuniverse.agent.input_object import InputObject
from agentuniverse.agent.agent import Agent
from agentuniverse.agent.memory.conversation_memory.conversation_memory_module import ConversationMemoryModule
from agentuniverse.agent.memory.memory import Memory
from agentuniverse.agent.template.executing_agent_template import ExecutingAgentTemplate
from agentuniverse.base.context.framework_context_manager import FrameworkContextManager
from agentuniverse.base.util.logging.logging_util import LOGGER
from agentuniverse.base.util.prompt_util import process_llm_token
from agentuniverse.llm.llm import LLM
from agentuniverse.prompt.prompt import Prompt
from langchain_core.output_parsers import StrOutputParser
from methane_expert_app.intelligence.rl import get_policy_manager


class MethaneExecutingAgentTemplate(ExecutingAgentTemplate):
    """Executing template that routes subtasks to list/info/query SQL tools."""

    _SQL_KEYWORDS: ClassVar[set[str]] = {
        "select", "from", "where", "join", "left", "right", "inner", "outer", "on",
        "group", "order", "by", "limit", "having", "and", "or", "not", "as",
        "count", "sum", "avg", "min", "max", "distinct", "in", "is", "null",
        "create", "table", "schema", "core", "information_schema", "columns",
    }
    _DEFAULT_INFO_TABLES: ClassVar[str] = os.getenv(
        "METHANE_INFO_TABLES_DEFAULT",
        "emission_record,facility,facility_year,methane_system,methane_system_year",
    )
    _TOOL_CANDIDATES: ClassVar[list[str]] = [
        "list_sql_database_tool",
        "info_sql_database_tool",
        "query_sql_database_tool",
    ]

    def _rule_select_tools_for_subtask(self, subtask: str) -> list[str]:
        text = (subtask or "").lower()
        if not text:
            return ["query_sql_database_tool"]

        if any(k in text for k in ["列出表", "所有表", "有哪些表", "list tables", "show tables"]):
            return ["list_sql_database_tool"]

        if "information_schema.columns" in text or any(
            k in text for k in ["表结构", "字段", "columns", "describe table", "ddl"]
        ):
            return ["info_sql_database_tool"]

        return ["query_sql_database_tool"]

    def _select_tools_for_subtask(self, subtask: str, input_object: InputObject) -> tuple[list[str], object]:
        default_tools = self._rule_select_tools_for_subtask(subtask)
        default_tool = default_tools[0]
        decision = get_policy_manager().choose_tool(
            subtask=subtask,
            default_tool=default_tool,
            candidate_tools=self._TOOL_CANDIDATES,
            input_data=input_object.to_dict(),
        )
        return [decision.selected_action], decision

    def _extract_table_names(self, subtask: str) -> str:
        text = subtask or ""
        tables = []
        # Prefer explicit schema.table mentions.
        for matched in re.findall(r"\b(?:core\.)?([a-z_][a-z0-9_]*)\b", text, re.IGNORECASE):
            t = matched.lower()
            if t in self._SQL_KEYWORDS:
                continue
            if t not in tables:
                tables.append(t)
        if not tables:
            return self._DEFAULT_INFO_TABLES
        return ",".join(tables[:8])

    def _prepare_tool_input(self, subtask: str, tool_name: str) -> str:
        if tool_name == "list_sql_database_tool":
            return ""
        if tool_name == "info_sql_database_tool":
            return self._extract_table_names(subtask)
        return subtask

    def _execute_subtask(self, subtask, input_object, agent_input, index, memory, llm, prompt, **kwargs) -> dict:
        context_tokens = {}
        FrameworkContextManager().set_all_contexts(kwargs.get("context_values", {}))
        try:
            pair_id = uuid.uuid4().hex
            ConversationMemoryModule().add_agent_input_info(
                start_info=input_object.get_data("memory_source_info"),
                instance=self,
                params={"input": agent_input.get("framework")[index]},
                pair_id=pair_id,
                auto=False,
            )

            input_object_copy = InputObject(input_object.to_dict())
            agent_input_copy = dict(agent_input)

            selected_tools, tool_decision = self._select_tools_for_subtask(subtask, input_object)
            LOGGER.info(
                f"[MethaneExecuting] subtask_index={index + 1}, selected_tools={selected_tools}, "
                f"policy_source={tool_decision.policy_source}, subtask={subtask}"
            )
            for tool_name in selected_tools:
                tool_input = self._prepare_tool_input(subtask, tool_name)
                input_object_copy.add_data("input", tool_input)
                LOGGER.info(
                    f"[MethaneExecuting] subtask_index={index + 1}, tool={tool_name}, tool_input={tool_input}"
                )

            knowledge_res = self.invoke_knowledge(subtask, input_object_copy)
            # AgentTemplate.invoke_tools ignores kwargs tool_names and always runs all tools.
            # Call Agent.invoke_tools directly so this subtask only executes selected tools.
            tools_res = Agent.invoke_tools(self, input_object_copy, tool_names=selected_tools)
            tool_reward = get_policy_manager().record_tool_outcome(
                decision=tool_decision,
                subtask=subtask,
                tool_output=tools_res,
                input_data=input_object.to_dict(),
            )
            LOGGER.info(f"[MethaneExecuting] subtask_index={index + 1}, tool_output={tools_res}")
            LOGGER.info(
                f"[RL_TOOL_FEEDBACK] decision_id={tool_decision.decision_id}, "
                f"selected={tool_decision.selected_action}, reward={tool_reward:.3f}"
            )
            agent_input_copy["background"] = (
                f"selected_tools: {selected_tools}\n"
                f"tool_policy_source: {tool_decision.policy_source}\n"
                f"knowledge result: {knowledge_res} \n\n tools result: {tools_res}"
            )
            agent_input_copy["input"] = subtask

            process_llm_token(llm, prompt.as_langchain(), self.agent_model.profile, agent_input_copy)
            self.load_memory(memory, agent_input_copy)
            chain = (
                prompt.as_langchain()
                | llm.as_langchain_runnable(self.agent_model.llm_params())
                | StrOutputParser()
            )
            res = self.invoke_chain(chain, agent_input_copy, input_object_copy)
            self.add_memory(memory, f"Human: {agent_input.get('input')}, AI: {res}", agent_input=agent_input)
            ConversationMemoryModule().add_agent_result_info(
                agent_instance=self,
                agent_result={"output": res},
                target_info=input_object.get_data("memory_source_info"),
                pair_id=pair_id,
                auto=False,
            )
            return {
                "index": index,
                "input": f"Question {index + 1}: {subtask}",
                "output": f"Answer {index + 1}: {res}",
            }
        finally:
            for var_name, token in context_tokens.items():
                FrameworkContextManager().reset_context(var_name, token)
