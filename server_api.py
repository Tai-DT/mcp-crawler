from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Any, Dict, Optional, Union
from crawler_engine import CrawlerEngine
import uvicorn

app = FastAPI(title="MCP Crawler API")

# Enable CORS for the React dashboard
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

engine = CrawlerEngine()

class ExtractRequest(BaseModel):
    url: str
    fields: Dict[str, Union[str, Dict[str, Any]]]
    headless: Optional[bool] = True
    wait: Optional[float] = 0
    wait_for: Optional[str] = None
    wait_timeout: Optional[float] = 15

@app.post("/extract")
async def extract_api(req: ExtractRequest):
    try:
        result = engine.run_extract(
            url=req.url,
            fields=req.fields,
            headless=req.headless,
            wait=req.wait,
            wait_for=req.wait_for,
            wait_timeout=req.wait_timeout
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
