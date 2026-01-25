"""
Configuration settings for MCP Crawler
"""
import os
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any

@dataclass
class CrawlerConfig:
    """Main configuration for the crawler"""
    
    # Browser settings
    headless: bool = True
    page_timeout: int = 30
    wait_timeout: float = 15
    
    # Retry settings
    max_retries: int = 3
    retry_delay: float = 1.0  # seconds
    retry_backoff: float = 2.0  # exponential backoff multiplier
    
    # Rate limiting
    requests_per_minute: int = 30
    delay_between_requests: float = 0.5  # seconds
    
    # Proxy settings
    proxy_enabled: bool = False
    proxy_list: List[str] = field(default_factory=list)
    proxy_rotation: bool = True
    
    # User agent rotation
    user_agent_rotation: bool = True
    user_agents: List[str] = field(default_factory=lambda: [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
    ])
    
    # Screenshot settings
    screenshot_dir: str = "outputs/screenshots"
    screenshot_format: str = "png"  # png or jpeg
    screenshot_full_page: bool = True
    
    # Export settings
    export_dir: str = "outputs"
    
    # Logging
    log_level: str = "INFO"
    log_file: Optional[str] = "logs/crawler.log"
    
    def get_random_user_agent(self) -> str:
        """Get a random user agent from the list"""
        import random
        return random.choice(self.user_agents)
    
    def get_next_proxy(self) -> Optional[str]:
        """Get next proxy from rotation"""
        if not self.proxy_enabled or not self.proxy_list:
            return None
        import random
        return random.choice(self.proxy_list)


@dataclass
class JobStatus:
    """Status tracking for crawl jobs"""
    job_id: str
    status: str  # pending, running, completed, failed
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    total_items: int = 0
    processed_items: int = 0
    failed_items: int = 0
    errors: List[Dict[str, Any]] = field(default_factory=list)
    result: Optional[Dict[str, Any]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "job_id": self.job_id,
            "status": self.status,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "total_items": self.total_items,
            "processed_items": self.processed_items,
            "failed_items": self.failed_items,
            "errors": self.errors,
            "progress": f"{self.processed_items}/{self.total_items}" if self.total_items > 0 else "0/0",
        }


# Default configuration instance
default_config = CrawlerConfig()


# Environment-based configuration
def load_config_from_env() -> CrawlerConfig:
    """Load configuration from environment variables"""
    config = CrawlerConfig()
    
    if os.getenv("CRAWLER_HEADLESS"):
        config.headless = os.getenv("CRAWLER_HEADLESS", "true").lower() == "true"
    
    if os.getenv("CRAWLER_MAX_RETRIES"):
        config.max_retries = int(os.getenv("CRAWLER_MAX_RETRIES", "3"))
    
    if os.getenv("CRAWLER_PROXY_LIST"):
        config.proxy_enabled = True
        config.proxy_list = os.getenv("CRAWLER_PROXY_LIST", "").split(",")
    
    if os.getenv("CRAWLER_LOG_LEVEL"):
        config.log_level = os.getenv("CRAWLER_LOG_LEVEL", "INFO")
    
    return config
