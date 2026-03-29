from __future__ import annotations

import re
from typing import Any


class FeatureBuilder:
    """Builds compact, auditable state features for lightweight RL policies."""

    @staticmethod
    def build_route_features(question: str, input_data: dict[str, Any] | None = None) -> dict[str, Any]:
        text = (question or "").strip().lower()
        data = input_data or {}
        year_matches = re.findall(r"\b(19|20)\d{2}\b", text)

        features = {
            "route_code": str(data.get("route_code", "")),
            "question_type": str(data.get("question_type", "")),
            "session_id": str(data.get("session_id", "")),
            "has_year": bool(year_matches),
            "year_count": len(year_matches),
            "has_region": bool(re.search(r"州|县|county|state|permian|德州|texas|区域", text, re.IGNORECASE)),
            "has_ranking": bool(
                re.search(r"前\s*\d+|top\s*\d+|排名|最高|最低|超过|高于|阈值", text, re.IGNORECASE)
            ),
            "has_trend": bool(re.search(r"趋势|变化|上升|下降|同比|环比|近\s*\d+\s*年", text, re.IGNORECASE)),
            "has_explanation": bool(re.search(r"为什么|为何|来源|口径|依据|证据|溯源", text, re.IGNORECASE)),
            "has_action": bool(re.search(r"建议|治理|优先|行动|核查|排查", text, re.IGNORECASE)),
            "has_spatial": bool(re.search(r"周边|附近|半径|公里|位于|范围内|缓冲区", text, re.IGNORECASE)),
            "question_len_bucket": FeatureBuilder._length_bucket(text),
        }
        features["context_key"] = FeatureBuilder.route_context_key(features)
        return features

    @staticmethod
    def build_tool_features(
        subtask: str,
        input_data: dict[str, Any] | None = None,
        default_tools: list[str] | None = None,
    ) -> dict[str, Any]:
        text = (subtask or "").strip().lower()
        data = input_data or {}

        features = {
            "route_code": str(data.get("route_code", "")),
            "question_type": str(data.get("question_type", "")),
            "default_tool": (default_tools or [""])[0],
            "has_select": "select " in text,
            "has_join": " join " in f" {text} ",
            "has_group": " group by " in f" {text} ",
            "has_limit": " limit " in f" {text} ",
            "needs_schema": bool(
                re.search(r"字段|表结构|columns|describe|ddl|information_schema", text, re.IGNORECASE)
            ),
            "needs_list": bool(re.search(r"列出表|所有表|有哪些表|list tables|show tables", text, re.IGNORECASE)),
            "sql_len_bucket": FeatureBuilder._length_bucket(text),
        }
        features["context_key"] = FeatureBuilder.tool_context_key(features)
        return features

    @staticmethod
    def route_context_key(features: dict[str, Any]) -> str:
        parts = [
            f"type={features.get('question_type') or 'unknown'}",
            f"year={int(bool(features.get('has_year')))}",
            f"rank={int(bool(features.get('has_ranking')))}",
            f"trend={int(bool(features.get('has_trend')))}",
            f"exp={int(bool(features.get('has_explanation')))}",
            f"action={int(bool(features.get('has_action')))}",
            f"spatial={int(bool(features.get('has_spatial')))}",
            f"region={int(bool(features.get('has_region')))}",
            f"len={features.get('question_len_bucket') or 'm'}",
        ]
        return "|".join(parts)

    @staticmethod
    def tool_context_key(features: dict[str, Any]) -> str:
        parts = [
            f"route={features.get('route_code') or 'unknown'}",
            f"default={features.get('default_tool') or 'query_sql_database_tool'}",
            f"schema={int(bool(features.get('needs_schema')))}",
            f"list={int(bool(features.get('needs_list')))}",
            f"join={int(bool(features.get('has_join')))}",
            f"group={int(bool(features.get('has_group')))}",
            f"len={features.get('sql_len_bucket') or 'm'}",
        ]
        return "|".join(parts)

    @staticmethod
    def _length_bucket(text: str) -> str:
        size = len(text or "")
        if size < 40:
            return "s"
        if size < 120:
            return "m"
        return "l"
