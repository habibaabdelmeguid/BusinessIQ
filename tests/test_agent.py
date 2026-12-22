from langchain_core.messages import AIMessage

from agents.graph import BusinessAgent


class MockModel:
    def __init__(self):
        self.calls = 0

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        self.calls += 1
        if self.calls == 1:
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "get_total_sales_and_profit",
                        "args": {},
                        "id": "call-1",
                        "type": "tool_call",
                    }
                ],
            )
        return AIMessage(
            content="Verified database answer: total sales are 2297200.8603 and total profit is 286397.0217."
        )


def test_agent_executes_tool_then_terminates(tmp_path):
    database = tmp_path / "businessiq.sqlite"
    from database.ingestion import ingest_csv
    from pathlib import Path

    ingest_csv(
        Path(__file__).resolve().parents[1] / "Sample - Superstore.csv",
        database,
    )
    model = MockModel()
    agent = BusinessAgent(db_path=str(database), max_iterations=8, model=model)

    result = agent.ask("What are our total sales and profits?")

    assert "2297200.8603" in result["answer"]
    assert result["iterations"] == 2
    assert any(item["name"] == "get_total_sales_and_profit" for item in result["trace"] if item["type"] == "tool")


def test_agent_iteration_limit(tmp_path):
    from langchain_core.messages import AIMessage

    class AlwaysToolModel:
        def bind_tools(self, tools):
            return self

        def invoke(self, messages):
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "get_unique_order_count",
                        "args": {},
                        "id": "loop",
                        "type": "tool_call",
                    }
                ],
            )

    from database.ingestion import ingest_csv
    from pathlib import Path

    database = tmp_path / "businessiq.sqlite"
    ingest_csv(Path(__file__).resolve().parents[1] / "Sample - Superstore.csv", database)
    agent = BusinessAgent(db_path=str(database), max_iterations=2, model=AlwaysToolModel())

    result = agent.ask("Keep checking.")

    assert result["iterations"] == 2


def test_agent_answers_without_tools_for_unsupported_question(tmp_path):
    from langchain_core.messages import AIMessage
    from database.ingestion import ingest_csv
    from pathlib import Path

    class TextOnlyModel:
        def bind_tools(self, tools):
            return self

        def invoke(self, messages):
            return AIMessage(
                content="This dataset does not contain employee records, so I cannot verify that question."
            )

    database = tmp_path / "businessiq.sqlite"
    ingest_csv(Path(__file__).resolve().parents[1] / "Sample - Superstore.csv", database)
    agent = BusinessAgent(db_path=str(database), max_iterations=4, model=TextOnlyModel())

    result = agent.ask("How many employees does the company have?")

    assert "does not contain" in result["answer"]
    assert result["iterations"] == 1
    assert not any(item["type"] == "tool" for item in result["trace"])


def test_api_authentication_error_is_friendly(tmp_path):
    from agents.graph import _classify_error, GeminiAgentError

    result = _classify_error(Exception("401 UNAUTHENTICATED: invalid API key"))

    assert isinstance(result, GeminiAgentError)
    assert "authentication" in str(result).lower()


def test_api_rate_limit_error_is_friendly():
    from agents.graph import _classify_error

    result = _classify_error(Exception("429 Resource exhausted"))

    assert "rate-limited" in str(result).lower()


def test_multistep_investigation_preserves_targeted_trace(tmp_path):
    class MultiStepModel:
        def __init__(self):
            self.calls = 0

        def bind_tools(self, tools):
            return self

        def invoke(self, messages):
            self.calls += 1
            if self.calls == 1:
                return AIMessage(
                    content="",
                    tool_calls=[{
                        "name": "get_category_performance",
                        "args": {"limit": 10},
                        "id": "category",
                        "type": "tool_call",
                    }],
                )
            if self.calls == 2:
                return AIMessage(
                    content="",
                    tool_calls=[{
                        "name": "get_dimension_discount_profitability",
                        "args": {
                            "dimension": "category",
                            "value": "Furniture",
                            "limit": 20,
                        },
                        "id": "discount",
                        "type": "tool_call",
                    }],
                )
            return AIMessage(
                content="Verified finding: Furniture profit margin is low. The discount breakdown is only an association."
            )

    from database.ingestion import ingest_csv
    from pathlib import Path

    database = tmp_path / "businessiq.sqlite"
    ingest_csv(Path(__file__).resolve().parents[1] / "Sample - Superstore.csv", database)
    agent = BusinessAgent(db_path=str(database), max_iterations=5, model=MultiStepModel())

    result = agent.ask("Why is Furniture profitability low?")

    names = [item["name"] for item in result["trace"] if item["type"] == "tool"]
    assert names == ["get_category_performance", "get_dimension_discount_profitability"]
    assert "association" in result["answer"]


def test_follow_up_can_reuse_earlier_evidence(tmp_path):
    class ContextModel:
        def __init__(self):
            self.calls = 0

        def bind_tools(self, tools):
            return self

        def invoke(self, messages):
            self.calls += 1
            if self.calls == 1:
                return AIMessage(
                    content="",
                    tool_calls=[{
                        "name": "get_region_performance",
                        "args": {"limit": 10},
                        "id": "regions",
                        "type": "tool_call",
                    }],
                )
            if self.calls == 2:
                return AIMessage(
                    content="West has the highest total sales.",
                )
            return AIMessage(
                content="Using the earlier regional evidence, West total profit is $108,418.4489.",
            )

    from database.ingestion import ingest_csv
    from pathlib import Path

    database = tmp_path / "businessiq.sqlite"
    ingest_csv(Path(__file__).resolve().parents[1] / "Sample - Superstore.csv", database)
    agent = BusinessAgent(db_path=str(database), max_iterations=5, model=ContextModel())

    first = agent.ask("Which region has the highest sales?")
    follow = agent.ask("What about its profitability?", first["messages"])

    assert follow["relied_on_earlier_evidence"] is True
    assert follow["tool_names"] == []


def test_ambiguous_question_requests_clarification(tmp_path):
    class AmbiguousModel:
        def bind_tools(self, tools):
            return self

        def invoke(self, messages):
            return AIMessage(
                content="The data covers 2014-01-03 to 2017-12-30. What period do you mean by 'last year'?"
            )

    from database.ingestion import ingest_csv
    from pathlib import Path

    database = tmp_path / "businessiq.sqlite"
    ingest_csv(Path(__file__).resolve().parents[1] / "Sample - Superstore.csv", database)
    agent = BusinessAgent(db_path=str(database), max_iterations=4, model=AmbiguousModel())

    result = agent.ask("How did sales perform last year?")

    assert "what period" in result["answer"].lower()
    assert result["iterations"] == 1


def test_out_of_period_question_is_not_invented(tmp_path):
    class OutsideModel:
        def bind_tools(self, tools):
            return self

        def invoke(self, messages):
            return AIMessage(
                content="The dataset cannot verify 2025 sales because its available order dates end in 2017."
            )

    from database.ingestion import ingest_csv
    from pathlib import Path

    database = tmp_path / "businessiq.sqlite"
    ingest_csv(Path(__file__).resolve().parents[1] / "Sample - Superstore.csv", database)
    agent = BusinessAgent(db_path=str(database), max_iterations=4, model=OutsideModel())

    result = agent.ask("What were sales in 2025?")

    assert "cannot verify" in result["answer"].lower()
    assert "2017" in result["answer"]
