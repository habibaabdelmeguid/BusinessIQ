# Agent Architecture

## Component roles

- **Gemini** provides natural-language understanding and function-call decisions.
- **LangChain tools** describe callable Python functions and validate Pydantic arguments.
- **LangGraph** maintains agent state and routes between model and tool nodes.
- **Pydantic** validates tool parameters and output-oriented schemas.
- **SQLite/Pandas** provide the verified analytical source and deterministic calculations.

## Workflow

```text
Human question
      |
      v
+-------------------+
| agent node        |
| Gemini + tools    |
+-------------------+
      |
      | tool calls?
      v
+-------------------+
| tools node        |
| execute + trace   |
+-------------------+
      |
      v
+-------------------+
| agent node        |
| interpret results |
+-------------------+
      |
      v
Final evidence-based answer
```

The graph starts at the agent node. If Gemini returns tool calls, LangGraph routes to
the tools node. Tool results become `ToolMessage` objects and are added to conversation
history. Execution then routes back to Gemini. If Gemini returns no tool calls, returns
an error, or reaches `MAX_AGENT_ITERATIONS`, execution terminates.

## State

`AgentState` contains:

- `messages`: conversation and tool messages
- `iteration`: number of model calls
- `trace`: model/tool execution observations

State is separate from private model reasoning. The trace records tool names,
arguments, elapsed time, results, and errors; it does not expose hidden chain-of-thought.
For follow-up questions, the agent may reuse conversation tool results and the
`relied_on_earlier_evidence` result metadata indicates that no new tool call was needed.

## Tool calling

Gemini receives only tool names and argument schemas. LangChain converts each Pydantic
schema into a function-call definition. The agent node returns tool calls, and the tools
node invokes the matching local Python function.

The database path is supplied internally by the application rather than requested from
the model. Every SQL tool uses the read-only, approved-table execution path.

The architecture supports targeted follow-up analysis by category, sub-category,
region, segment, and discount level. Recommendations remain conditional; the dataset
does not establish causal effects or unavailable operational cost structures.
