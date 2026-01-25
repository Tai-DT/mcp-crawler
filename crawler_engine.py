import os
import logging
import time
from typing import Any, Dict, Optional, Union
from urllib.parse import urlparse
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

DEFAULT_PAGE_TIMEOUT = 30

class CrawlerEngine:
    def __init__(self):
        self.logger = logging.getLogger("crawler_engine")

    def init_driver(self, headless=True):
        options = webdriver.ChromeOptions()
        if headless:
            try:
                options.add_argument("--headless=new")
            except Exception:
                options.add_argument("--headless")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--disable-extensions")
        
        # Docker specific checks
        if os.path.exists("/usr/bin/chromium"):
            options.binary_location = "/usr/bin/chromium"
        
        if os.path.exists("/usr/bin/chromedriver"):
            service = Service("/usr/bin/chromedriver")
        else:
            service = Service(ChromeDriverManager().install())
            
        driver = webdriver.Chrome(service=service, options=options)
        driver.set_page_load_timeout(DEFAULT_PAGE_TIMEOUT)
        return driver

    def parse_selector(self, raw: str):
        if not isinstance(raw, str):
            raise ValueError("selector must be a string")
        raw = raw.strip()
        if raw.startswith("css:"):
            return By.CSS_SELECTOR, raw[len("css:"):]
        if raw.startswith("xpath:"):
            return By.XPATH, raw[len("xpath:"):]
        return By.CSS_SELECTOR, raw

    def extract_with_descriptor(self, context, descriptor):
        """Extract a value (or list) from a Selenium context.

        Supported descriptor formats:
        - "css:..." / "xpath:..." string: extract first element `.text`
        - dict: {selector, attribute="text", multiple=false}
        - dict (items): {selector, items: {fieldName: <descriptor>}, limit?}
          Returns a list of objects, one per matched element.

        `context` can be a WebDriver or WebElement.
        """

        if isinstance(descriptor, str):
            by, sel = self.parse_selector(descriptor)
            multiple = False
            attribute = "text"
            items = None
            limit = None
        elif isinstance(descriptor, dict):
            sel_raw = descriptor.get("selector")
            if not sel_raw:
                raise ValueError("descriptor dict must include 'selector'")
            by, sel = self.parse_selector(sel_raw)
            items = descriptor.get("items")
            limit = descriptor.get("limit")
            attribute = descriptor.get("attribute", "text")
            multiple = bool(descriptor.get("multiple", False))
        else:
            raise ValueError("descriptor must be string or dict")

        if items is not None:
            if not isinstance(items, dict) or not items:
                raise ValueError("'items' must be a non-empty object")
            elems = context.find_elements(by, sel)
            if isinstance(limit, int) and limit > 0:
                elems = elems[:limit]
            results = []
            for elem in elems:
                obj: Dict[str, Any] = {}
                for field_name, subdesc in items.items():
                    try:
                        obj[field_name] = self.extract_with_descriptor(elem, subdesc)
                    except Exception:
                        obj[field_name] = None
                results.append(obj)
            return results

        if multiple:
            elems = context.find_elements(by, sel)
            results = []
            for e in elems:
                if attribute == "text":
                    results.append(e.text)
                else:
                    results.append(e.get_attribute(attribute))
            return results

        try:
            elem = context.find_element(by, sel)
        except Exception:
            return None
        if attribute == "text":
            return elem.text
        return elem.get_attribute(attribute)

    def validate_url(self, url: str) -> None:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            raise ValueError("url must start with http:// or https://")

    def wait_for_selector(self, driver: webdriver.Chrome, selector: str, timeout_s: float) -> None:
        by, sel = self.parse_selector(selector)
        WebDriverWait(driver, timeout_s).until(EC.presence_of_element_located((by, sel)))

    def run_extract(
        self,
        url: str,
        fields: Dict[str, Union[str, Dict[str, Any]]],
        headless: bool = True,
        wait: float = 0,
        wait_for: Optional[str] = None,
        wait_timeout: float = 15,
    ) -> Dict[str, Any]:
        self.validate_url(url)
        driver = None
        try:
            driver = self.init_driver(headless=headless)
            self.logger.info("Navigating to %s", url)
            driver.get(url)

            if wait_for:
                self.wait_for_selector(driver, wait_for, timeout_s=float(wait_timeout))
            if wait and float(wait) > 0:
                time.sleep(float(wait))

            results: Dict[str, Any] = {}
            for name, descriptor in fields.items():
                try:
                    results[name] = self.extract_with_descriptor(driver, descriptor)
                except Exception as e:
                    self.logger.exception("Failed to extract %s: %s", name, e)
                    results[name] = None

            return {"status": "ok", "url": url, "results": results}
        finally:
            if driver is not None:
                try:
                    driver.quit()
                except Exception:
                    pass
