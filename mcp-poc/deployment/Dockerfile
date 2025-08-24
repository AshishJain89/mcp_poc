# Multi-stage build: Node + Python
# Location: mcp-poc/deployment/Dockerfile

# --- Stage 1: build Node servers ---
    FROM node:18-alpine AS node-build

    WORKDIR /usr/src/app/mcp-servers
    
    # Copy and install dependencies
    COPY mcp-poc/mcp-servers/package*.json ./
    RUN npm ci --only=production || npm install --only=production
    
    # Copy server source code
    COPY mcp-poc/mcp-servers/ ./
    
    # --- Stage 2: Python runtime ---
    FROM python:3.11-slim AS runtime
    
    ENV PYTHONDONTWRITEBYTECODE=1
    ENV PYTHONUNBUFFERED=1
    
    WORKDIR /app
    
    # Install system deps
    RUN apt-get update && apt-get install -y --no-install-recommends \
        curl build-essential \
        && rm -rf /var/lib/apt/lists/*
    
    # Copy Python requirements & install
    COPY mcp-poc/deployment/requirements.txt ./requirements.txt
    RUN pip install --no-cache-dir -r requirements.txt
    
    # Copy Python app code
    COPY mcp-poc/src ./src
    COPY main.py ./main.py
    
    # Copy Node build artifacts from Stage 1
    COPY --from=node-build /usr/src/app/mcp-servers ./mcp-servers
    
    # Ports: Python orchestrator + Node services
    EXPOSE 8000 3001 3002
    
    # Healthcheck (use curl instead of relying on requests in image)
    HEALTHCHECK CMD curl --silent --fail http://localhost:8000/health || exit 1
    
    # Default command: run orchestrator (override in compose for Node)
    CMD ["uvicorn", "src.services.http_server:app", "--host", "0.0.0.0", "--port", "8000"]
    