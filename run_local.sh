#!/bin/bash
# run_local.sh - Start the MCP Crawler suite locally

# Color definitions
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${BLUE}=== Starting MCP Crawler Suite ===${NC}"

# 1. Kill existing processes
echo -e "${YELLOW}Stopping existing processes...${NC}"
lsof -i :8000 -t | xargs kill -9 2>/dev/null

# 2. Start API Server
echo -e "${YELLOW}Starting API Server (FastAPI)...${NC}"
source venv/bin/activate
python3 server_api.py > server.log 2>&1 &
API_PID=$!
echo $API_PID > server.pid

# Wait for API
sleep 2
if curl -s http://localhost:8000/health > /dev/null; then
    echo -e "${GREEN}✓ API Server is running on http://localhost:8000${NC}"
else
    echo -e "\033[0;31m✗ API Server failed to start. Check server.log${NC}"
fi

echo -e "${BLUE}===============================${NC}"
echo -e "Press Ctrl+C to see logs or stop servers (manually kill PID: $API_PID)"
echo -e "Logs: tail -f server.log"
