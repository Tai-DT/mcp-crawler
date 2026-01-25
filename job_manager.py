"""
Job Manager for tracking and managing crawl jobs
"""
import uuid
import json
import os
import logging
from datetime import datetime
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field, asdict
from threading import Lock
from enum import Enum

logger = logging.getLogger("job_manager")


class JobStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class CrawlJob:
    """Represents a single crawl job"""
    job_id: str
    job_type: str  # extract, smart_extract, deep_crawl, etc.
    status: JobStatus = JobStatus.PENDING
    created_at: str = ""
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    
    # Input parameters
    url: str = ""
    params: Dict[str, Any] = field(default_factory=dict)
    
    # Progress tracking
    total_items: int = 0
    processed_items: int = 0
    failed_items: int = 0
    
    # Results
    result: Optional[Dict[str, Any]] = None
    errors: List[Dict[str, Any]] = field(default_factory=list)
    
    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.now().isoformat()
    
    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["status"] = self.status.value
        data["progress_percent"] = (
            round(self.processed_items / self.total_items * 100, 1)
            if self.total_items > 0 else 0
        )
        return data
    
    def start(self):
        """Mark job as started"""
        self.status = JobStatus.RUNNING
        self.started_at = datetime.now().isoformat()
    
    def complete(self, result: Dict[str, Any]):
        """Mark job as completed with results"""
        self.status = JobStatus.COMPLETED
        self.completed_at = datetime.now().isoformat()
        self.result = result
    
    def fail(self, error: str):
        """Mark job as failed"""
        self.status = JobStatus.FAILED
        self.completed_at = datetime.now().isoformat()
        self.errors.append({
            "message": error,
            "timestamp": datetime.now().isoformat()
        })
    
    def add_error(self, url: str, error: str):
        """Add an error for a specific URL"""
        self.failed_items += 1
        self.errors.append({
            "url": url,
            "message": error,
            "timestamp": datetime.now().isoformat()
        })
    
    def update_progress(self, processed: int, total: Optional[int] = None):
        """Update progress counters"""
        self.processed_items = processed
        if total is not None:
            self.total_items = total


class JobManager:
    """
    Manages crawl jobs - creation, tracking, persistence.
    
    Usage:
        manager = JobManager()
        job = manager.create_job("deep_crawl", url="https://example.com")
        manager.start_job(job.job_id)
        manager.update_progress(job.job_id, processed=5, total=10)
        manager.complete_job(job.job_id, result={...})
    """
    
    def __init__(self, storage_dir: str = "jobs"):
        self.storage_dir = storage_dir
        self.jobs: Dict[str, CrawlJob] = {}
        self._lock = Lock()
        
        # Create storage directory
        os.makedirs(storage_dir, exist_ok=True)
        
        # Load existing jobs from disk
        self._load_jobs()
    
    def _load_jobs(self):
        """Load jobs from disk"""
        try:
            for filename in os.listdir(self.storage_dir):
                if filename.endswith(".json"):
                    filepath = os.path.join(self.storage_dir, filename)
                    with open(filepath, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        data["status"] = JobStatus(data["status"])
                        job = CrawlJob(**data)
                        self.jobs[job.job_id] = job
        except Exception as e:
            logger.warning(f"Failed to load jobs: {e}")
    
    def _save_job(self, job: CrawlJob):
        """Save a job to disk"""
        try:
            filepath = os.path.join(self.storage_dir, f"{job.job_id}.json")
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(job.to_dict(), f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"Failed to save job {job.job_id}: {e}")
    
    def create_job(
        self,
        job_type: str,
        url: str = "",
        params: Optional[Dict[str, Any]] = None
    ) -> CrawlJob:
        """Create a new crawl job"""
        with self._lock:
            job_id = str(uuid.uuid4())[:8]
            job = CrawlJob(
                job_id=job_id,
                job_type=job_type,
                url=url,
                params=params or {}
            )
            self.jobs[job_id] = job
            self._save_job(job)
            logger.info(f"Created job {job_id} ({job_type})")
            return job
    
    def get_job(self, job_id: str) -> Optional[CrawlJob]:
        """Get a job by ID"""
        return self.jobs.get(job_id)
    
    def list_jobs(
        self,
        status: Optional[JobStatus] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[CrawlJob]:
        """List jobs with optional filtering"""
        jobs = list(self.jobs.values())
        
        if status:
            jobs = [j for j in jobs if j.status == status]
        
        # Sort by created_at descending (newest first)
        jobs.sort(key=lambda j: j.created_at, reverse=True)
        
        return jobs[offset:offset + limit]
    
    def start_job(self, job_id: str) -> Optional[CrawlJob]:
        """Mark a job as started"""
        with self._lock:
            job = self.jobs.get(job_id)
            if job:
                job.start()
                self._save_job(job)
                logger.info(f"Started job {job_id}")
            return job
    
    def update_progress(
        self,
        job_id: str,
        processed: int,
        total: Optional[int] = None
    ) -> Optional[CrawlJob]:
        """Update job progress"""
        with self._lock:
            job = self.jobs.get(job_id)
            if job:
                job.update_progress(processed, total)
                self._save_job(job)
            return job
    
    def complete_job(
        self,
        job_id: str,
        result: Dict[str, Any]
    ) -> Optional[CrawlJob]:
        """Mark a job as completed"""
        with self._lock:
            job = self.jobs.get(job_id)
            if job:
                job.complete(result)
                self._save_job(job)
                logger.info(f"Completed job {job_id}")
            return job
    
    def fail_job(self, job_id: str, error: str) -> Optional[CrawlJob]:
        """Mark a job as failed"""
        with self._lock:
            job = self.jobs.get(job_id)
            if job:
                job.fail(error)
                self._save_job(job)
                logger.error(f"Failed job {job_id}: {error}")
            return job
    
    def add_job_error(
        self,
        job_id: str,
        url: str,
        error: str
    ) -> Optional[CrawlJob]:
        """Add an error to a job"""
        with self._lock:
            job = self.jobs.get(job_id)
            if job:
                job.add_error(url, error)
                self._save_job(job)
            return job
    
    def delete_job(self, job_id: str) -> bool:
        """Delete a job"""
        with self._lock:
            if job_id in self.jobs:
                del self.jobs[job_id]
                filepath = os.path.join(self.storage_dir, f"{job_id}.json")
                if os.path.exists(filepath):
                    os.remove(filepath)
                logger.info(f"Deleted job {job_id}")
                return True
            return False
    
    def get_stats(self) -> Dict[str, Any]:
        """Get overall job statistics"""
        stats = {
            "total": len(self.jobs),
            "by_status": {},
            "by_type": {},
        }
        
        for job in self.jobs.values():
            status = job.status.value
            stats["by_status"][status] = stats["by_status"].get(status, 0) + 1
            stats["by_type"][job.job_type] = stats["by_type"].get(job.job_type, 0) + 1
        
        return stats


# Global job manager instance
job_manager = JobManager()
