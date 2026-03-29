# !/usr/bin/env python3
# -*- coding:utf-8 -*-

import json
import re
from datetime import datetime
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Dict, List

from agentuniverse.agent.input_object import InputObject
from agentuniverse.agent.memory.memory import Memory
from agentuniverse.agent.template.peer_agent_template import PeerAgentTemplate
from agentuniverse.agent.work_pattern.peer_work_pattern import PeerWorkPattern
from agentuniverse.base.util.logging.logging_util import LOGGER
from agentuniverse.database.sqldb_wrapper_manager import SQLDBWrapperManager
from methane_expert_app.intelligence.rl import get_policy_manager


@dataclass
class RouteResult:
    route_code: str
    question_type: str
    reason: str
    sql_hint: str


class MethanePeerRouterAgentTemplate(PeerAgentTemplate):
    """PEER entry agent with explicit question-type routing for methane domain."""
    _SCHEMA_CACHE: ClassVar[Dict[str, Dict[str, List[str]]]] = {}
    _ROUTE_LIBRARY: ClassVar[Dict[str, Dict[str, str]]] = {
        "Q12_CONFLICT_UNCERTAINTY": {
            "question_type": "conflict_uncertainty",
            "sql_hint": "先给出当前库内统计事实，再标注不确定性来源与待补充数据项。",
        },
        "Q11_MONITORING_VALIDATION": {
            "question_type": "monitoring_validation",
            "sql_hint": "先找高排放对象与位置，再输出建议核查对象清单与原因。",
        },
        "Q10_ACTION_PRIORITIZATION": {
            "question_type": "action_support",
            "sql_hint": "先统计高排放对象，再给出可执行优先级依据（排放量、波动、覆盖范围）。",
        },
        "Q9_MISSING_ANOMALY_EXPLANATION": {
            "question_type": "missing_anomaly_explanation",
            "sql_hint": "先查询时间序列与字段覆盖，再定位异常年份与缺失模式。",
        },
        "Q8_RESULT_TRACEABILITY": {
            "question_type": "explanation_traceability",
            "sql_hint": "先查询字段和样例，再查询目标值；最终输出过滤条件、单位、年份、可能缺失原因。",
        },
        "Q7_SPATIAL_NEARBY": {
            "question_type": "spatial_nearby",
            "sql_hint": "若仅有 county/state 字段，先给出行政区近似；若后续接入 geom，使用 ST_DWithin。",
        },
        "Q6_SPATIAL_LOCATION": {
            "question_type": "spatial_filter",
            "sql_hint": "优先使用 state/county 筛选；若问题包含年份和CH4，追加 reporting_year 与 gas 过滤。",
        },
        "Q5_REGION_TYPE_COMPARISON": {
            "question_type": "comparison_analysis",
            "sql_hint": "按对比维度分组（如盆地/类型/县州）并汇总 CH4 排放，输出差异。",
        },
        "Q4_TIME_TREND": {
            "question_type": "trend_analysis",
            "sql_hint": "按 reporting_year 聚合 CH4 排放并排序，必要时按 state/county 分组；输出多年的序列结果用于趋势判断。",
        },
        "Q3_THRESHOLD_RANKING": {
            "question_type": "threshold_ranking",
            "sql_hint": "按对象(state/county/facility)聚合 SUM(value)，结合 LIMIT 或 HAVING。",
        },
        "Q2_TYPE_FILTER": {
            "question_type": "type_filtering",
            "sql_hint": "先识别设施类型字段（若存在），再按类型过滤并统计 CH4 排放。",
        },
        "Q1_REGION_TIME_FILTER": {
            "question_type": "inventory_filtering",
            "sql_hint": "按年份、区域、类型过滤，并返回清单/聚合结果。",
        },
    }

    def customized_execute(
        self,
        input_object: InputObject,
        agent_input: dict,
        memory: Memory,
        peer_work_pattern: PeerWorkPattern,
        **kwargs
    ) -> dict:
        self.build_expert_framework(input_object)
        question = input_object.get_data("input", "")
        route = self._classify_question(question)
        policy_manager = get_policy_manager()
        route_decision = policy_manager.choose_route(
            question=question,
            default_route_code=route.route_code,
            candidate_route_codes=self._route_catalog(),
            input_data=input_object.to_dict(),
        )
        route = self._route_from_code(
            route_decision.selected_action,
            fallback=route,
            reason=route.reason if route_decision.selected_action == route.route_code else (
                f"RL策略根据历史反馈将路由从 {route.route_code} 调整为 {route_decision.selected_action}"
            ),
        )
        input_object.add_data("rl_route_decision", route_decision.to_dict())
        self._emit_route_audit(input_object=input_object, route=route, route_decision=route_decision.to_dict())
        input_object.add_data("route_code", route.route_code)
        input_object.add_data("question_type", route.question_type)
        input_object.add_data("route_reason", route.reason)
        input_object.add_data("route_sql_hint", route.sql_hint)
        schema_columns = self._load_schema_columns()
        input_object.add_data("schema_context", self._format_schema_context(schema_columns))
        work_pattern_result = peer_work_pattern.invoke(input_object, agent_input)
        route_reward = policy_manager.record_route_outcome(
            decision=route_decision,
            work_pattern_result=work_pattern_result,
            input_data=input_object.to_dict(),
        )
        LOGGER.info(
            f"[RL_ROUTE_FEEDBACK] decision_id={route_decision.decision_id}, "
            f"selected={route_decision.selected_action}, reward={route_reward:.3f}"
        )
        return work_pattern_result

    def _load_schema_columns(self) -> Dict[str, List[str]]:
        cache_key = "methane_pg"
        if cache_key in self._SCHEMA_CACHE:
            return self._SCHEMA_CACHE[cache_key]
        try:
            wrapper = SQLDBWrapperManager().get_instance_obj("methane_pg")
            if wrapper is None:
                return {}
            db = wrapper.sql_database
            schema = (wrapper.db_wrapper_configer.sql_database_args or {}).get("schema")
            table_names = list(db.get_usable_table_names())
            table_columns: Dict[str, List[str]] = {}
            for table_name in table_names:
                cols = db._inspector.get_columns(table_name, schema=schema)
                table_columns[table_name] = [str(c.get("name")) for c in cols if c.get("name")]
            self._SCHEMA_CACHE[cache_key] = table_columns
            LOGGER.info(f"[SCHEMA_AUDIT] loaded_schema_tables={list(table_columns.keys())}")
            return table_columns
        except Exception as e:
            LOGGER.warning(f"[SCHEMA_AUDIT] failed_to_load_schema: {e}")
            return {}

    @staticmethod
    def _format_schema_context(schema_columns: Dict[str, List[str]]) -> str:
        if not schema_columns:
            return "schema_context unavailable"
        lines = []
        for table_name in sorted(schema_columns.keys()):
            col_str = ", ".join(schema_columns[table_name])
            lines.append(f"- core.{table_name}: {col_str}")
        return "\n".join(lines)

    def _classify_question(self, question: str) -> RouteResult:
        q = question.lower().strip()

        def has(*patterns: str) -> bool:
            return any(re.search(p, q, re.IGNORECASE) for p in patterns)

        if has(r"冲突", r"不一致", r"遥感", r"核查", r"差异"):
            return self._build_route("Q12_CONFLICT_UNCERTAINTY", "检测到多源冲突/不确定性关键词")
        if has(r"监测", r"识别", r"实地", r"遥感核查", r"进一步核查"):
            return self._build_route("Q11_MONITORING_VALIDATION", "检测到监测与核查支持关键词")
        if has(r"优先", r"排查", r"治理", r"投入", r"建议", r"行动"):
            return self._build_route("Q10_ACTION_PRIORITIZATION", "检测到行动建议关键词")
        if has(r"缺失", r"异常", r"突然", r"升高", r"为何", r"为什么没有数据"):
            return self._build_route("Q9_MISSING_ANOMALY_EXPLANATION", "检测到缺失与异常解释关键词")
        if has(r"来源", r"口径", r"单位", r"筛选条件", r"应用了哪些条件"):
            return self._build_route("Q8_RESULT_TRACEABILITY", "检测到结果来源说明关键词")
        if has(r"周边", r"\d+\s*公里", r"附近", r"半径", r"缓冲区"):
            return self._build_route("Q7_SPATIAL_NEARBY", "检测到空间邻近关键词")
        if has(r"位于", r"区域内", r"某县", r"某州", r"盆地", r"保护区", r"范围内"):
            return self._build_route("Q6_SPATIAL_LOCATION", "检测到空间范围判断关键词")
        if has(r"对比", r"差异", r"哪一类", r"相比", r"之间"):
            return self._build_route("Q5_REGION_TYPE_COMPARISON", "检测到区域或类型对比关键词")
        if has(r"趋势", r"变化", r"近\s*\d+\s*年", r"上升", r"下降", r"同比", r"环比"):
            return self._build_route("Q4_TIME_TREND", "检测到时间变化/趋势关键词")
        if has(r"前\s*\d+", r"top\s*\d+", r"超过", r"高于", r"阈值", r"最高", r"最低", r"排名"):
            return self._build_route("Q3_THRESHOLD_RANKING", "检测到阈值或排名关键词")
        if has(r"压缩站", r"处理厂", r"集输站", r"油井", r"类型", r"分类"):
            return self._build_route("Q2_TYPE_FILTER", "检测到设施类型筛选关键词")
        if has(r"\d{4}", r"德州", r"texas", r"permian", r"清单", r"有哪些", r"名单"):
            return self._build_route("Q1_REGION_TIME_FILTER", "检测到区域+时间筛选或清单关键词")
        return self._build_route("Q1_REGION_TIME_FILTER", "默认归入清单筛选类问题")

    @classmethod
    def _build_route(cls, route_code: str, reason: str) -> RouteResult:
        route_meta = cls._ROUTE_LIBRARY[route_code]
        return RouteResult(
            route_code=route_code,
            question_type=route_meta["question_type"],
            reason=reason,
            sql_hint=route_meta["sql_hint"],
        )

    @classmethod
    def _route_catalog(cls) -> List[str]:
        return list(cls._ROUTE_LIBRARY.keys())

    @classmethod
    def _route_from_code(
        cls,
        route_code: str,
        fallback: RouteResult,
        reason: str | None = None,
    ) -> RouteResult:
        if route_code not in cls._ROUTE_LIBRARY:
            return fallback
        route_meta = cls._ROUTE_LIBRARY[route_code]
        return RouteResult(
            route_code=route_code,
            question_type=route_meta["question_type"],
            reason=reason or fallback.reason,
            sql_hint=route_meta["sql_hint"],
        )

    def _emit_route_audit(
        self,
        input_object: InputObject,
        route: RouteResult,
        route_decision: dict | None = None,
    ) -> None:
        payload = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "session_id": input_object.get_data("session_id", ""),
            "trace_id": input_object.get_data("trace_id", ""),
            "route_code": route.route_code,
            "question_type": route.question_type,
            "route_reason": route.reason,
            "route_sql_hint": route.sql_hint,
            "question": input_object.get_data("input", ""),
            "policy_source": (route_decision or {}).get("policy_source", "rule"),
            "policy_selected_action": (route_decision or {}).get("selected_action", route.route_code),
            "policy_default_action": (route_decision or {}).get("default_action", route.route_code),
            "policy_context_key": (route_decision or {}).get("context_key", ""),
            "policy_decision_id": (route_decision or {}).get("decision_id", ""),
        }
        LOGGER.info(f"[ROUTE_AUDIT]{json.dumps(payload, ensure_ascii=False)}")
        log_dir = Path(__file__).resolve().parents[4] / "intelligence" / "test" / ".route_logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        with (log_dir / "route_audit.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False) + "\n")
