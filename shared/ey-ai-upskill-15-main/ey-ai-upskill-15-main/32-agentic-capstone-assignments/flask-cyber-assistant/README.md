# Sentinel Flask Cybersecurity Assistant

A local Flask chatbot that uses a LangGraph workflow and five defensive
security tools: CIS guidance, NVD CVEs, CISA KEV, MITRE ATT&CK, and EPSS. The
workflow plans which research branches to run, executes CIS retrieval and
threat-intelligence branches in parallel when both are needed, validates the
evidence, and generates a final report. Each response displays workflow steps
and any tools called, including their inputs and a short output preview.
Model completions and evidence passed to validation/reporting are bounded to
reduce failures on providers with low token-per-minute quotas.

The app calls the intelligence services directly; it does not depend on the
separate MCP server process.

## Setup

Use Python 3.10 or newer. From this folder, create and activate a virtual
environment, then install dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

The app reads API keys from the shared `key-vault` files when a corresponding
environment variable is not set. You can override these settings with a local
`.env` file:

```powershell
Copy-Item .env.example .env
```

Edit `.env` to override the defaults. For example, to select Groq explicitly:

```dotenv
GROQ_API_KEY=your-groq-api-key
```

Or use OpenAI instead:

```dotenv
OPENAI_API_KEY=your-openai-api-key
```

Optional settings can also be added to `.env`:

```dotenv
GROQ_MODEL=openai/gpt-oss-120b
NVD_API_KEY=your-nvd-api-key
LANGFLOW_API_KEY=your-langflow-api-key
LANGFLOW_FLOW_ID=your-workflow-id
LANGFLOW_URL=http://127.0.0.1:7860/api/v2/workflows
```

The CIS workflow ID defaults to the ID configured in the MCP server and can be
overridden with `LANGFLOW_FLOW_ID`. The CIS tool still requires a reachable
Langflow workflow. The NVD key is optional.
Set `KEY_VAULT_DIR` only if your local key-vault is outside the app's default
location; credentials and key files are not included in this repository.

The app loads `.env` from this folder at startup. Keep your real `.env` local;
it is excluded from version control. Restart the Flask app after changing it.

## Run

```powershell
python app.py
```

Open <http://127.0.0.1:5000>. The server binds to localhost by default.
Do not expose it to an untrusted network without adding authentication,
rate-limiting, and deployment-grade server configuration.

## Test

```powershell
python -m unittest discover -s tests -v
```

Tests mock model and tool-agent invocations and do not call external services.
