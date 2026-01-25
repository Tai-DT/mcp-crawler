"""
Retry handler with exponential backoff for robust crawling
"""
import time
import logging
import functools
from typing import Callable, Any, Optional, Type, Tuple, Union
from selenium.common.exceptions import (
    TimeoutException,
    WebDriverException,
    NoSuchElementException,
    StaleElementReferenceException,
)

logger = logging.getLogger("retry_handler")


# Exceptions that should trigger a retry
RETRYABLE_EXCEPTIONS: Tuple[Type[Exception], ...] = (
    TimeoutException,
    WebDriverException,
    ConnectionError,
    ConnectionResetError,
    StaleElementReferenceException,
)

# Exceptions that should NOT trigger a retry (immediate fail)
NON_RETRYABLE_EXCEPTIONS: Tuple[Type[Exception], ...] = (
    ValueError,
    TypeError,
    NoSuchElementException,
)


class RetryExhausted(Exception):
    """Raised when all retry attempts have been exhausted"""
    def __init__(self, message: str, last_exception: Optional[Exception] = None):
        super().__init__(message)
        self.last_exception = last_exception


def retry_with_backoff(
    max_retries: int = 3,
    initial_delay: float = 1.0,
    backoff_factor: float = 2.0,
    max_delay: float = 30.0,
    retryable_exceptions: Tuple[Type[Exception], ...] = RETRYABLE_EXCEPTIONS,
    on_retry: Optional[Callable[[Exception, int], None]] = None,
):
    """
    Decorator for retrying functions with exponential backoff.
    
    Args:
        max_retries: Maximum number of retry attempts
        initial_delay: Initial delay between retries in seconds
        backoff_factor: Factor to multiply delay by after each retry
        max_delay: Maximum delay between retries
        retryable_exceptions: Tuple of exception types that trigger retry
        on_retry: Optional callback function called on each retry
    
    Usage:
        @retry_with_backoff(max_retries=3)
        def fetch_page(url):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            delay = initial_delay
            last_exception = None
            
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except NON_RETRYABLE_EXCEPTIONS as e:
                    # Don't retry these
                    raise
                except retryable_exceptions as e:
                    last_exception = e
                    
                    if attempt == max_retries:
                        logger.error(
                            f"All {max_retries} retry attempts exhausted for {func.__name__}: {e}"
                        )
                        raise RetryExhausted(
                            f"Failed after {max_retries} retries: {str(e)}",
                            last_exception=e
                        )
                    
                    logger.warning(
                        f"Attempt {attempt + 1}/{max_retries + 1} failed for {func.__name__}: {e}. "
                        f"Retrying in {delay:.1f}s..."
                    )
                    
                    if on_retry:
                        on_retry(e, attempt)
                    
                    time.sleep(delay)
                    delay = min(delay * backoff_factor, max_delay)
                except Exception as e:
                    # Unexpected exception - log and re-raise
                    logger.exception(f"Unexpected error in {func.__name__}: {e}")
                    raise
            
            return None
        
        return wrapper
    return decorator


class RetryHandler:
    """
    Class-based retry handler for more control.
    
    Usage:
        handler = RetryHandler(max_retries=3)
        result = handler.execute(fetch_page, url)
    """
    
    def __init__(
        self,
        max_retries: int = 3,
        initial_delay: float = 1.0,
        backoff_factor: float = 2.0,
        max_delay: float = 30.0,
    ):
        self.max_retries = max_retries
        self.initial_delay = initial_delay
        self.backoff_factor = backoff_factor
        self.max_delay = max_delay
        self.attempts = 0
        self.last_error: Optional[Exception] = None
    
    def reset(self):
        """Reset the retry handler state"""
        self.attempts = 0
        self.last_error = None
    
    def execute(
        self,
        func: Callable,
        *args,
        on_retry: Optional[Callable[[Exception, int], None]] = None,
        **kwargs
    ) -> Any:
        """
        Execute a function with retry logic.
        
        Args:
            func: Function to execute
            *args: Positional arguments for the function
            on_retry: Optional callback on retry
            **kwargs: Keyword arguments for the function
        
        Returns:
            Result of the function
        
        Raises:
            RetryExhausted: If all retries are exhausted
        """
        self.reset()
        delay = self.initial_delay
        
        for attempt in range(self.max_retries + 1):
            self.attempts = attempt + 1
            try:
                return func(*args, **kwargs)
            except NON_RETRYABLE_EXCEPTIONS as e:
                self.last_error = e
                raise
            except RETRYABLE_EXCEPTIONS as e:
                self.last_error = e
                
                if attempt == self.max_retries:
                    raise RetryExhausted(
                        f"Failed after {self.max_retries} retries: {str(e)}",
                        last_exception=e
                    )
                
                logger.warning(
                    f"Attempt {attempt + 1}/{self.max_retries + 1} failed: {e}. "
                    f"Retrying in {delay:.1f}s..."
                )
                
                if on_retry:
                    on_retry(e, attempt)
                
                time.sleep(delay)
                delay = min(delay * self.backoff_factor, self.max_delay)
            except Exception as e:
                self.last_error = e
                raise
        
        return None
    
    def get_stats(self) -> dict:
        """Get retry statistics"""
        return {
            "attempts": self.attempts,
            "max_retries": self.max_retries,
            "last_error": str(self.last_error) if self.last_error else None,
            "success": self.last_error is None,
        }


class RateLimiter:
    """
    Simple rate limiter to prevent too many requests.
    
    Usage:
        limiter = RateLimiter(requests_per_minute=30)
        limiter.wait()  # Call before each request
    """
    
    def __init__(self, requests_per_minute: int = 30):
        self.requests_per_minute = requests_per_minute
        self.min_interval = 60.0 / requests_per_minute
        self.last_request_time: Optional[float] = None
    
    def wait(self):
        """Wait if necessary to respect rate limit"""
        if self.last_request_time is not None:
            elapsed = time.time() - self.last_request_time
            if elapsed < self.min_interval:
                sleep_time = self.min_interval - elapsed
                logger.debug(f"Rate limiting: sleeping for {sleep_time:.2f}s")
                time.sleep(sleep_time)
        
        self.last_request_time = time.time()
    
    def reset(self):
        """Reset the rate limiter"""
        self.last_request_time = None
