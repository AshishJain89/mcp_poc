# MCP Orchestrator Project

This project integrates **Rundeck**, **ServiceNow**, and **MCP agents** via a Python orchestrator and Node.js MCP servers.

## 📂 Project Structure
```
mcp-poc/
├── src/
│   ├── clients/            # Rundeck + ServiceNow API clients
│   ├── services/           # HTTP server, orchestrator
│   ├── utils/              # Helpers, error handler, workflow state
│   ├── config.py           # Environment settings
│   ├── logging_config.py   # Centralized logging
│   └── main.py             # Orchestrator entrypoint
├── mcp-servers/            # Node MCP microservices
│   ├── rundeck-mcp-server.js
│   ├── servicenow-mcp-server.js
│   ├── package.json
│   └── .env.example
├── tests/                  # Pytest test suite
├── deployment/             # Docker + Compose files
│   ├── Dockerfile
│   └── docker-compose.yml
└── .github/workflows/ci.yml # GitHub Actions CI
```

## ⚙️ Setup

### 1. Environment variables
Copy `.env.example` to `.env` (Python app) and fill values:
```env
SERVICENOW_URL=https://your-instance.service-now.com
SERVICENOW_USER=your-username
SERVICENOW_PASSWORD=your-password

RUNDECK_URL=http://your-rundeck-server:4440
RUNDECK_TOKEN=your-api-token

LOG_LEVEL=INFO
MAX_RETRIES=3
```

Copy `mcp-servers/.env.example` to `mcp-servers/.env` and fill values for Node servers.

### 2. Local Python setup
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
pytest -s -v
```

### 3. Local Node setup
```bash
cd mcp-servers
npm install
node rundeck-mcp-server.js
```

### 4. Docker setup
```bash
cd deployment
docker compose up --build
```
This starts:
- Python orchestrator on `http://localhost:8000`
- Rundeck MCP server on `http://localhost:3001`
- ServiceNow MCP server on `http://localhost:3002`

### 5. API Endpoints
- `GET /health` → health check
- `POST /workflows` → submit Rundeck job
- `GET /workflows/{id}` → fetch workflow status

## 🧪 Testing
```bash
pytest -s -v
```

## 🚀 CI/CD
- GitHub Actions runs tests + Docker build on every PR to `main`.

## 📖 Notes
- Update `src/logging_config.py` to change logging format or level.
- Extend orchestrator logic in `src/agentic_orchestrator.py` to support more workflows.
