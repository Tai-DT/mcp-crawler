"""
Complete FastAPI server for MCP Crawler
Exposes all MCP tools as REST endpoints
"""
from fastapi import FastAPI, HTTPException, BackgroundTasks, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from typing import Any, Dict, Optional, Union, List
import os
import json
import logging
from datetime import datetime

from crawler_engine import CrawlerEngine
from job_manager import JobManager, JobStatus
from config import CrawlerConfig, load_config_from_env

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("server_api")

# Initialize
app = FastAPI(
    title="MCP Crawler API",
    description="Complete REST API for Selenium-based web crawling and extraction",
    version="2.0.0",
)

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize components
engine = CrawlerEngine()
job_manager = JobManager()
config = load_config_from_env()


# ============================================================
# Request/Response Models
# ============================================================

class ExtractRequest(BaseModel):
    url: str
    fields: Dict[str, Union[str, Dict[str, Any]]]
    headless: Optional[bool] = True
    wait: Optional[float] = 0
    wait_for: Optional[str] = None
    wait_timeout: Optional[float] = 15


class SmartExtractRequest(BaseModel):
    url: str
    extract_type: str = "auto"  # auto, products, article, all
    headless: bool = True
    wait: float = 0
    wait_for: Optional[str] = None
    wait_timeout: float = 15
    normalize_prices: bool = True
    dedupe: bool = True
    limit: int = 100


class AnalyzePageRequest(BaseModel):
    url: str
    headless: bool = True
    wait_for: Optional[str] = None
    wait_timeout: float = 15


class CrawlAllPagesRequest(BaseModel):
    url: str
    extract_type: str = "products"
    max_pages: int = 10
    headless: bool = True
    wait: float = 1
    normalize_prices: bool = True
    dedupe: bool = True


class CrawlInfiniteScrollRequest(BaseModel):
    url: str
    max_scrolls: int = 20
    scroll_pause: float = 1.5
    headless: bool = True
    normalize_prices: bool = True
    dedupe: bool = True


class DiscoverSiteRequest(BaseModel):
    url: str
    headless: bool = True


class CrawlCategoryListRequest(BaseModel):
    urls: List[str]
    max_pages_per_category: int = 5
    headless: bool = True
    wait: float = 1
    normalize_prices: bool = True


class DeepCrawlRequest(BaseModel):
    url: str
    follow_links: str = "products"  # products, articles, all
    max_links: int = 20
    headless: bool = True
    wait: float = 1
    normalize_prices: bool = True


class ExtractProductDetailsRequest(BaseModel):
    urls: List[str]
    headless: bool = True
    wait: float = 1
    normalize_prices: bool = True


class ScreenshotRequest(BaseModel):
    url: str
    filename: Optional[str] = None
    full_page: bool = True
    headless: bool = True
    wait: float = 1
    wait_for: Optional[str] = None
    width: int = 1920
    height: int = 1080


class ExportPDFRequest(BaseModel):
    url: str
    filename: Optional[str] = None
    headless: bool = True
    wait: float = 2
    print_background: bool = True
    landscape: bool = False
    page_ranges: str = ""


class ExportRequest(BaseModel):
    data: List[Dict]
    filename: str = "export.csv"
    format: str = "csv"  # csv or json


# ============================================================
# API Endpoints
# ============================================================

@app.get("/")
async def root():
    """API root - health check and info"""
    return {
        "name": "MCP Crawler API",
        "version": "2.0.0",
        "status": "running",
        "endpoints": [
            "/extract",
            "/smart-extract",
            "/analyze",
            "/crawl/pages",
            "/crawl/infinite-scroll",
            "/crawl/categories",
            "/crawl/deep",
            "/discover",
            "/products/details",
            "/screenshot",
            "/export",
            "/jobs",
        ],
    }


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "timestamp": datetime.now().isoformat()}


# --- Background Job Helpers ---

def run_job_wrapper(job_id: str, func, *args, **kwargs):
    """Wrapper to run a tool as a background job"""
    job_manager.start_job(job_id)
    try:
        result = func(*args, **kwargs)
        if result.get("status") == "error":
            job_manager.fail_job(job_id, result.get("error", "Unknown error"))
        else:
            job_manager.complete_job(job_id, result)
    except Exception as e:
        logger.exception(f"Job {job_id} failed")
        job_manager.fail_job(job_id, str(e))


# --- Extraction Endpoints ---

@app.post("/extract")
async def extract_api(req: ExtractRequest):
    """Basic extraction with CSS/XPath selectors"""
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
        logger.exception(f"Extract failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/smart-extract")
async def smart_extract_api(req: SmartExtractRequest):
    """Smart extraction - auto-detects page type"""
    try:
        # Import from MCP server
        from selenium_mcp_server import smart_extract
        
        result = smart_extract(
            url=req.url,
            extract_type=req.extract_type,
            headless=req.headless,
            wait=req.wait,
            wait_for=req.wait_for,
            wait_timeout=req.wait_timeout,
            normalize_prices=req.normalize_prices,
            dedupe=req.dedupe,
            limit=req.limit,
        )
        return result
    except Exception as e:
        logger.exception(f"Smart extract failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/analyze")
async def analyze_page_api(req: AnalyzePageRequest):
    """Analyze page structure before extraction"""
    try:
        from selenium_mcp_server import analyze_page
        
        result = analyze_page(
            url=req.url,
            headless=req.headless,
            wait_for=req.wait_for,
            wait_timeout=req.wait_timeout,
        )
        return result
    except Exception as e:
        logger.exception(f"Analyze failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# --- Crawling Endpoints ---

@app.post("/crawl/pages")
async def crawl_all_pages_api(req: CrawlAllPagesRequest, background_tasks: BackgroundTasks):
    """Crawl multiple pages following pagination (Background Job)"""
    from selenium_mcp_server import crawl_all_pages
    job = job_manager.create_job("crawl_pages", url=req.url, params=req.model_dump())
    background_tasks.add_task(
        run_job_wrapper, 
        job.job_id, 
        crawl_all_pages,
        url=req.url,
        extract_type=req.extract_type,
        max_pages=req.max_pages,
        headless=req.headless,
        wait=req.wait,
        normalize_prices=req.normalize_prices,
        dedupe=req.dedupe,
    )
    return {"status": "accepted", "job_id": job.job_id}


@app.post("/crawl/infinite-scroll")
async def crawl_infinite_scroll_api(req: CrawlInfiniteScrollRequest, background_tasks: BackgroundTasks):
    """Crawl pages with infinite scroll (Background Job)"""
    from selenium_mcp_server import crawl_infinite_scroll
    job = job_manager.create_job("crawl_infinite_scroll", url=req.url, params=req.model_dump())
    background_tasks.add_task(
        run_job_wrapper, 
        job.job_id, 
        crawl_infinite_scroll,
        url=req.url,
        max_scrolls=req.max_scrolls,
        scroll_pause=req.scroll_pause,
        headless=req.headless,
        normalize_prices=req.normalize_prices,
        dedupe=req.dedupe,
    )
    return {"status": "accepted", "job_id": job.job_id}


@app.post("/crawl/categories")
async def crawl_category_list_api(req: CrawlCategoryListRequest, background_tasks: BackgroundTasks):
    """Crawl multiple category URLs (Background Job)"""
    from selenium_mcp_server import crawl_category_list
    job = job_manager.create_job("crawl_categories", url=", ".join(req.urls[:1]), params=req.model_dump())
    background_tasks.add_task(
        run_job_wrapper, 
        job.job_id, 
        crawl_category_list,
        urls=req.urls,
        max_pages_per_category=req.max_pages_per_category,
        headless=req.headless,
        wait=req.wait,
        normalize_prices=req.normalize_prices,
    )
    return {"status": "accepted", "job_id": job.job_id}


@app.post("/crawl/deep")
async def deep_crawl_api(req: DeepCrawlRequest, background_tasks: BackgroundTasks):
    """Deep crawl listing then detailed pages (Background Job)"""
    from selenium_mcp_server import deep_crawl
    job = job_manager.create_job("deep_crawl", url=req.url, params=req.model_dump())
    background_tasks.add_task(
        run_job_wrapper, 
        job.job_id, 
        deep_crawl,
        url=req.url,
        follow_links=req.follow_links,
        max_links=req.max_links,
        headless=req.headless,
        wait=req.wait,
        normalize_prices=req.normalize_prices,
    )
    return {"status": "accepted", "job_id": job.job_id}


# --- Discovery Endpoints ---

@app.post("/discover")
async def discover_site_api(req: DiscoverSiteRequest):
    """Discover site structure: sitemap, categories"""
    try:
        from selenium_mcp_server import discover_site
        
        result = discover_site(
            url=req.url,
            headless=req.headless,
        )
        return result
    except Exception as e:
        logger.exception(f"Discover failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# --- Product Details ---

@app.post("/products/details")
async def extract_product_details_api(req: ExtractProductDetailsRequest, background_tasks: BackgroundTasks):
    """Extract detailed product info from list of URLs (Background Job)"""
    from selenium_mcp_server import extract_product_details
    job = job_manager.create_job("product_details", url=", ".join(req.urls[:1]), params=req.model_dump())
    background_tasks.add_task(
        run_job_wrapper, 
        job.job_id, 
        extract_product_details,
        urls=req.urls,
        headless=req.headless,
        wait=req.wait,
        normalize_prices=req.normalize_prices,
    )
    return {"status": "accepted", "job_id": job.job_id}


# --- Screenshot ---

@app.post("/screenshot")
async def screenshot_api(req: ScreenshotRequest):
    """Capture screenshot of a webpage"""
    try:
        from selenium_mcp_server import take_screenshot
        
        result = take_screenshot(
            url=req.url,
            filename=req.filename,
            full_page=req.full_page,
            headless=req.headless,
            wait=req.wait,
            wait_for=req.wait_for,
            width=req.width,
            height=req.height,
        )
        return result
    except Exception as e:
        logger.exception(f"Screenshot failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/screenshot/{filename}")
async def get_screenshot(filename: str):
    """Get a captured screenshot file"""
    filepath = os.path.join("outputs/screenshots", filename)
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="Screenshot not found")
    return FileResponse(filepath, media_type="image/png")


# --- Export ---

@app.post("/export/pdf")
async def export_pdf_api(req: ExportPDFRequest):
    """Export webpage to PDF"""
    try:
        from selenium_mcp_server import export_to_pdf
        
        result = export_to_pdf(
            url=req.url,
            filename=req.filename,
            headless=req.headless,
            wait=req.wait,
            print_background=req.print_background,
            landscape=req.landscape,
            page_ranges=req.page_ranges,
        )
        return result
    except Exception as e:
        logger.exception(f"PDF export failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/export")
async def export_api(req: ExportRequest):
    """Export data to CSV or JSON file"""
    try:
        from selenium_mcp_server import export_results
        
        result = export_results(
            data=req.data,
            filename=req.filename,
            format=req.format,
        )
        return result
    except Exception as e:
        logger.exception(f"Export failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/export/{filename}")
async def get_export_file(filename: str):
    """Download an exported file"""
    filepath = os.path.join("outputs", filename)
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="File not found")
    
    media_type = "text/csv" if filename.endswith(".csv") else "application/json"
    return FileResponse(filepath, media_type=media_type, filename=filename)


# --- Job Management ---

@app.get("/jobs")
async def list_jobs(
    status: Optional[str] = None,
    limit: int = Query(default=50, le=100),
    offset: int = 0
):
    """List all crawl jobs"""
    job_status = JobStatus(status) if status else None
    jobs = job_manager.list_jobs(status=job_status, limit=limit, offset=offset)
    return {
        "jobs": [j.to_dict() for j in jobs],
        "total": len(job_manager.jobs),
        "stats": job_manager.get_stats(),
    }


@app.get("/jobs/{job_id}")
async def get_job(job_id: str):
    """Get a specific job by ID"""
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job.to_dict()


@app.delete("/jobs/{job_id}")
async def delete_job(job_id: str):
    """Delete a job"""
    if job_manager.delete_job(job_id):
        return {"status": "deleted", "job_id": job_id}
    raise HTTPException(status_code=404, detail="Job not found")


# --- Config ---

@app.get("/config")
async def get_config():
    """Get current configuration"""
    return {
        "headless": config.headless,
        "page_timeout": config.page_timeout,
        "max_retries": config.max_retries,
        "retry_delay": config.retry_delay,
        "requests_per_minute": config.requests_per_minute,
        "proxy_enabled": config.proxy_enabled,
        "screenshot_dir": config.screenshot_dir,
        "export_dir": config.export_dir,
    }


# --- Outputs ---

@app.get("/outputs")
async def list_outputs():
    """List all output files"""
    outputs_dir = "outputs"
    files = []
    
    if os.path.exists(outputs_dir):
        for filename in os.listdir(outputs_dir):
            filepath = os.path.join(outputs_dir, filename)
            if os.path.isfile(filepath):
                stat = os.stat(filepath)
                files.append({
                    "filename": filename,
                    "size": stat.st_size,
                    "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                })
    
    return {"files": files, "total": len(files)}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
