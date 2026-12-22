from __future__ import annotations

import json
import os
import time
from typing import Callable, Iterable

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, StateGraph

from agents.prompts import SYSTEM_PROMPT
from agents.state import AgentState
from tools.analytics_tool import (
    get_average_order_value,
    get_category_performance,
    get_discount_profitability,
    get_dimension_discount_profitability,
    get_loss_making_products,
    get_profit_margin,
    get_region_performance,
    get_sales_profit_growth,
    get_segment_performance,
    get_total_sales_and_profit,
    get_unique_order_count,
)
from tools.sql_tool import execute_approved_sql, get_database_schema


class GeminiAgentError(RuntimeError):
    pass


def _classify_error(error: Exception) -> GeminiAgentError:
    text = str(error).lower()
    if "401" in text or "403" in text or "api key" in text or "unauthenticated" in text:
        return GeminiAgentError("Gemini authentication failed. Check GEMINI_API_KEY in the local .env file.")
    if "429" in text or "quota" in text or "resource exhausted" in text:
        return GeminiAgentError("Gemini is rate-limited or has exhausted the configured free-tier allowance.")
    if "timeout" in text or "connection" in text or "network" in text or "dns" in text:
        return GeminiAgentError("Could not reach Gemini due to a network or timeout failure.")
    if "404" in text or "not found" in text or "model" in text:
        return GeminiAgentError("The configured Gemini model is unavailable. Set GEMINI_MODEL to a supported model.")
    return GeminiAgentError(f"Gemini request failed: {type(error).__name__}")


class BusinessAgent:
    def __init__(
        self,
        db_path: str,
        model_name: str | None = None,
        api_key: str | None = None,
        max_iterations: int | None = None,
        model: object | None = None,
    ) -> None:
        self.db_path = db_path
        configured_iterations = max_iterations
        if configured_iterations is None:
            configured_iterations = int(os.getenv("MAX_AGENT_ITERATIONS", "8"))
        if configured_iterations < 1:
            raise ValueError("MAX_AGENT_ITERATIONS must be a positive integer")
        self.max_iterations = configured_iterations
        self.tools = [
            get_database_schema,
            execute_approved_sql,
            get_total_sales_and_profit,
            get_profit_margin,
            get_unique_order_count,
            get_average_order_value,
            get_sales_profit_growth,
            get_region_performance,
            get_category_performance,
            get_segment_performance,
            get_discount_profitability,
            get_dimension_discount_profitability,
            get_loss_making_products,
        ]

        if model is not None:
            self.model = model
            if hasattr(model, "bind_tools"):
                self.model = model.bind_tools(self.tools)
        else:
            resolved_key = api_key or os.getenv("GEMINI_API_KEY")
            if not resolved_key:
                raise GeminiAgentError("GEMINI_API_KEY is missing. Set it in the local .env file.")
            resolved_model = model_name or os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
            base_model = ChatGoogleGenerativeAI(
                model=resolved_model,
                google_api_key=resolved_key,
                temperature=0,
                max_output_tokens=1024,
                max_retries=1,
            )
            self.model = base_model.bind_tools(self.tools)

        self.graph = self._build_graph()

    def _build_graph(self):
        graph = StateGraph(AgentState)
        graph.add_node("agent", self._agent_node)
        graph.add_node("tools", self._tools_node)
        graph.set_entry_point("agent")
        graph.add_conditional_edges(
            "agent",
            self._route,
            {"tools": "tools", "end": END},
        )
        graph.add_conditional_edges(
            "tools",
            self._route_after_tools,
            {"agent": "agent", "end": END},
        )
        return graph.compile()

    def _agent_node(self, state: AgentState) -> dict:
        iteration = state["iteration"] + 1
        messages = list(state["messages"])
        if not any(isinstance(message, SystemMessage) for message in messages):
            messages = [SystemMessage(content=SYSTEM_PROMPT), *messages]
        try:
            response = self.model.invoke(messages)
        except Exception as error:
            friendly = _classify_error(error)
            response = AIMessage(
                content=str(friendly),
                additional_kwargs={"businessiq_error": True},
            )
        return {
            "messages": [response],
            "iteration": iteration,
            "trace": [
                {
                    "type": "model",
                    "iteration": iteration,
                    "tool_calls": (
                        [call["name"] for call in response.tool_calls]
                        if isinstance(response, AIMessage)
                        else []
                    ),
                    "error": None if not getattr(response, "additional_kwargs", {}).get("businessiq_error") else response.content,
                }
            ],
        }

    def _tools_node(self, state: AgentState) -> dict:
        last_message = state["messages"][-1]
        tool_messages: list[ToolMessage] = []
        trace: list[dict] = []

        tool_by_name = {tool.name: tool for tool in self.tools}
        for call in getattr(last_message, "tool_calls", []):
            name = call["name"]
            arguments = dict(call["args"])
            arguments["db_path"] = self.db_path
            started = time.perf_counter()
            try:
                tool = tool_by_name[name]
                result = tool.invoke(arguments)
                if hasattr(result, "model_dump"):
                    result = result.model_dump()
                content = json.dumps(result, default=str)
                error = None
            except Exception as error_object:
                result = {"error": str(error_object)}
                content = json.dumps(result)
                error = str(error_object)
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            trace.append(
                {
                    "type": "tool",
                    "name": name,
                    "arguments": {k: v for k, v in arguments.items() if k != "db_path"},
                    "result": result,
                    "elapsed_ms": elapsed_ms,
                    "error": error,
                }
            )
            tool_messages.append(
                ToolMessage(content=content, tool_call_id=call["id"])
            )

        return {"messages": tool_messages, "trace": trace}

    def _route(self, state: AgentState) -> str:
        last_message = state["messages"][-1]
        if isinstance(last_message, AIMessage) and not last_message.tool_calls:
            return "end"
        if state["iteration"] >= self.max_iterations:
            return "end"
        if getattr(last_message, "additional_kwargs", {}).get("businessiq_error"):
            return "end"
        return "tools"

    def _route_after_tools(self, state: AgentState) -> str:
        if state["iteration"] >= self.max_iterations:
            return "end"
        if any(item.get("error") for item in state["trace"][-len(state["trace"]):]):
            return "agent"
        return "agent"

    def ask(self, question: str, history: list | None = None) -> dict:
        messages = list(history or [])
        messages.append(HumanMessage(content=question))
        result = self.graph.invoke(
            {
                "messages": messages,
                "iteration": 0,
                "trace": [],
            }
        )
        final_messages = [
            message for message in result["messages"] if isinstance(message, AIMessage)
        ]
        answer = final_messages[-1].content if final_messages else "No response was generated."
        if isinstance(answer, list):
            answer = "\n".join(
                item.get("text", "") if isinstance(item, dict) else str(item)
                for item in answer
            )
        return {
            "answer": answer,
            "trace": result["trace"],
            "iterations": result["iteration"],
            "messages": result["messages"],
            "tool_names": [
                item["name"]
                for item in result["trace"]
                if item["type"] == "tool"
            ],
            "relied_on_earlier_evidence": bool(history)
            and not any(item["type"] == "tool" for item in result["trace"]),
        }
