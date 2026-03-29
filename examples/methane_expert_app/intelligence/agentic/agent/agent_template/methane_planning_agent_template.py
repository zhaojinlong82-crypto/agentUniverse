# !/usr/bin/env python3
# -*- coding:utf-8 -*-

import re

from langchain_core.utils.json import parse_json_markdown

from agentuniverse.agent.input_object import InputObject
from agentuniverse.agent.template.planning_agent_template import PlanningAgentTemplate
from agentuniverse.base.util.logging.logging_util import LOGGER


class MethanePlanningAgentTemplate(PlanningAgentTemplate):
    """Planning template that consumes explicit router metadata."""

    def parse_input(self, input_object: InputObject, agent_input: dict) -> dict:
        agent_input = super().parse_input(input_object, agent_input)
        agent_input["route_code"] = input_object.get_data("route_code", "Q1_REGION_TIME_FILTER")
        agent_input["question_type"] = input_object.get_data("question_type", "inventory_filtering")
        agent_input["route_reason"] = input_object.get_data("route_reason", "")
        agent_input["route_sql_hint"] = input_object.get_data("route_sql_hint", "")
        agent_input["schema_context"] = input_object.get_data("schema_context", "schema_context unavailable")
        return agent_input

    def parse_result(self, agent_result: dict) -> dict:
        output = parse_json_markdown(agent_result.get("output", ""))
        raw_framework = output.get("framework") or []
        thought = output.get("thought", "")

        route_code = str(agent_result.get("route_code", ""))
        question = str(agent_result.get("input", ""))
        framework, dropped = self._denoise_framework(raw_framework, route_code, question)

        if dropped:
            LOGGER.info(f"[PLANNING_DENOISE] route={route_code}, dropped={dropped}")

        logger_info = "\nPlanning agent execution result is :\n"
        for index, one_framework in enumerate(framework):
            logger_info += f"[{index + 1}] {one_framework} \n"
        LOGGER.info(logger_info)
        return {"framework": framework, "thought": thought}

    def _denoise_framework(self, framework: list, route_code: str, question: str) -> tuple[list[str], list[str]]:
        normalized: list[str] = []
        dropped: list[str] = []
        seen = set()
        q = question.lower()
        schema_intent = bool(re.search(r"字段|表结构|schema|information_schema|列名|ddl|describe", q, re.IGNORECASE))

        for item in framework:
            sql = str(item or "").strip()
            if not sql:
                continue
            sql = re.sub(r"\s+", " ", sql).strip()
            if not sql.lower().startswith("select "):
                dropped.append(sql)
                continue
            if not schema_intent and "information_schema" in sql.lower():
                dropped.append(sql)
                continue
            if re.search(r"\bselect\s+\*", sql, re.IGNORECASE):
                dropped.append(sql)
                continue
            key = sql.lower().rstrip(";")
            if key in seen:
                dropped.append(sql)
                continue
            seen.add(key)
            normalized.append(sql)

        if not normalized:
            first = str((framework or [""])[0]).strip()
            return ([first] if first else []), dropped

        one_sql_routes = {
            "Q1_REGION_TIME_FILTER",
            "Q2_TYPE_FILTER",
            "Q3_THRESHOLD_RANKING",
            "Q4_TIME_TREND",
            "Q5_REGION_TYPE_COMPARISON",
            "Q6_SPATIAL_LOCATION",
            "Q7_SPATIAL_NEARBY",
            "Q10_ACTION_PRIORITIZATION",
            "Q11_MONITORING_VALIDATION",
        }
        if route_code in one_sql_routes and len(normalized) > 1:
            dropped.extend(normalized[1:])
            normalized = normalized[:1]

        return normalized, dropped
