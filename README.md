# BusinessIQ – Agentic AI Business Analyst

BusinessIQ is an in-development portfolio project demonstrating an AI business
analyst that answers questions about sales data using natural language. The current
checkpoint focuses on a tested terminal agent and a reproducible SQLite analytics
foundation. This is not the final portfolio release.

## Business problem

Business users often need to manually prepare SQL, spreadsheets, or reports to answer
basic performance questions. BusinessIQ explores a safer alternative: ask a question
in plain language, let an AI model select appropriate analytical tools, verify results
against a local database, and return a clear explanation.

## Current implementation status

### Implemented

- CP1252/UTF-8-SIG/Latin-1 CSV ingestion and data validation
- Idempotent SQLite database creation and indexed `sales` table
- Read-only SQLite connections and approved-table SQL validation
- Deterministic analytical tools for sales, profit, margin, order counts, average
  order value, period comparisons, regional/category/segment analysis, discount
  associations, and loss-making products
- Gemini integration through LangChain with configurable model and API key
- LangGraph agent loop with tool selection, conversation history, observable tool
  traces, and a configurable iteration limit
- Terminal chat for manual testing
- Automated tests with mocked LLM interactions

### Planned, not implemented

- Streamlit user interface
- Plotly visualisations
- MCP integration and Langfuse observability
- FastAPI, PostgreSQL, Docker, deployment, and CI/CD
- Forecasting, report export, RAG, and multi-agent workflows

## Technology stack

| Technology | Current role |
|---|---|
| Python | Application and analytics |
| Gemini | Natural-language understanding and tool selection |
| LangChain | Tool definitions and Gemini integration |
| LangGraph | Stateful agent workflow and routing |
| Pydantic | Tool argument validation |
| SQLite | Local relational database |
| Pandas | CSV reading and cleaning |
| python-dotenv | Local environment configuration |
| Pytest | Automated tests |

Plotly and Streamlit are listed in dependencies for the planned UI, but are not used
by the current terminal agent.

## Architecture and workflow

```text
Question + conversation history
              |
              v
       LangGraph agent node
        Gemini selects tools
              |
       tool call requested?
          /         \
        yes          no
         |            |
         v            v
     Tool node      Final answer
  SQL/analytics          ^
         |               |
         +-- result -----+
             to agent
```

Gemini receives tool schemas and decides which tools to invoke. LangGraph routes
between the agent and tool nodes until the model returns a final answer or the
iteration limit is reached. The tools execute deterministic database queries; the
model interprets their results. Conversation messages can be passed back into the
next call so follow-up questions may reuse prior evidence. Tool traces describe
observable actions and results; private model reasoning is not exposed.

For detailed design notes, see [docs/agent_architecture.md](docs/agent_architecture.md).

## Project structure

```text
BusinessIQ/
├── agents/                 # Gemini-backed LangGraph agent and prompt
├── database/               # CSV ingestion, SQLite access, SQL validation
├── data/
│   ├── raw/                # Optional location for downloaded source data (ignored)
│   └── processed/          # Generated SQLite database (ignored)
├── docs/                   # Schema, data dictionary, architecture
├── schemas/                # Pydantic models
├── tests/                  # Database, SQL, analytics, agent tests
├── tools/                  # SQL and analytical LangChain tools
├── utils/                  # Shared environment/path configuration
├── .env.example            # Placeholder configuration only
├── requirements.txt
└── terminal_chat.py
```

## Installation

Use Python 3.11 or newer. From PowerShell in the project directory:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If PowerShell prevents environment activation, invoke the environment's Python
directly instead:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Gemini API configuration

Create a local `.env` file from the placeholder template:

```powershell
Copy-Item .env.example .env
notepad .env
```

Set `GEMINI_API_KEY` locally. Never paste the key into source code, chat, or
`.env.example`; `.env` is excluded from Git. The model can be changed through
`GEMINI_MODEL`. The current default is `gemini-3.5-flash-lite`, which was verified
with a minimal API request during development. Gemini free-tier quotas and model
availability are controlled by Google and can change.

Other environment settings:

- `MAX_AGENT_ITERATIONS`: maximum model calls per question (default: `8`)
- `DATABASE_PATH`: local SQLite database location

## Dataset setup and database creation

The local source file used for development is `Sample - Superstore.csv` in the
project root. Keep a downloaded copy local; raw CSV and spreadsheet datasets are
ignored by Git. Alternatively, place the CSV under `data/raw/` and pass its path
explicitly.

The dataset matches the Kaggle **Superstore Dataset Final** distribution:
[vivek468/superstore-dataset-final](https://www.kaggle.com/datasets/vivek468/superstore-dataset-final).
That distribution is a copy of the commonly used Tableau Sample Superstore data.
Download it through Kaggle and place `Sample - Superstore.csv` in the project root.
Check the source dataset's current licence and terms before redistributing any
original or derived data; this repository does not redistribute the dataset.

Recreate or refresh the local SQLite database with:

```powershell
python -m database.ingestion --csv "Sample - Superstore.csv" --database "data/processed/businessiq.sqlite"
```

For a copy stored under `data/raw/`:

```powershell
python -m database.ingestion --csv "data/raw/Sample - Superstore.csv" --database "data/processed/businessiq.sqlite"
```

The ingestion process reports source quality, validates required columns, converts
dates and numeric fields, preserves repeated order IDs, uses `Row ID` as the item
record key, and upserts records so reruns do not duplicate them. The generated
database is local-only and ignored by Git.

The verified order-date range in the supplied dataset is January 3, 2014 through
December 30, 2017. The agent should ask for clarification when relative periods are
ambiguous and should not extrapolate beyond that range.

## Run the terminal agent

After installation, dataset setup, and local API configuration:

```powershell
python terminal_chat.py
```

Enter `clear` to clear conversation history or `exit` to stop.

## Example business questions

- What are our total sales and profits?
- What is our overall profit margin?
- How many unique orders do we have?
- Which region generates the highest sales?
- Which category has the lowest profit margin?
- How are discounts associated with profitability?
- Investigate Furniture profitability by sub-category and discount level.
- Which products generate losses?
- What period do you mean by “last year”? (Tests ambiguous date handling.)

Simple questions are answered directly. More complex investigations may include
verified findings, possible explanations, potential recommendations, and limitations.
Observed historical associations are not presented as proven causal effects.

## Run automated tests

```powershell
python -m pytest -q
```

Tests use the local CSV and SQLite in temporary directories, and mock the model for
agent behavior checks. The routine test suite does not require Gemini API calls.

## Current limitations

- The dataset is historical (2014–2017) and cannot establish current performance.
- Available columns do not describe operating costs, employee information, or
  management decisions.
- Sales and profit findings reflect the provided dataset fields; the application
  does not classify profit as gross or net profit.
- Historical correlations do not prove causation.
- No Streamlit UI or charts are implemented at this checkpoint.
- Free-tier availability and request limits depend on Google's current policies.

## Development roadmap

### Next approved stages

- Build a Streamlit interface around the tested terminal agent.
- Add interactive Plotly visuals from verified analytical results.

### Later planned work

- MCP tools, Langfuse monitoring, broader evaluation, additional datasets,
  forecasting, and downloadable reports.
- FastAPI service, PostgreSQL, Docker, CI/CD, and deployment.
- RAG for business documents if supported by requirements.

These features are roadmap items only and are not implemented in the current
development checkpoint.
