#!/usr/bin/env python3
# selenium_mcp_server.py
#
# MCP server (Python) that uses Selenium to fetch a page and extract fields
# using CSS/XPath selectors.
#
# Tool: extract
# Input example:
# {
#   "url": "https://example.com",
#   "fields": {
#     "title": "css:h1",
#     "links": {"selector": "css:a", "attribute": "href", "multiple": true}
#   },
#   "headless": true,
#   "wait": 1,
#   "wait_for": "css:h1"
# }
#
# Requirements:
# pip install mcp selenium webdriver-manager

from __future__ import annotations

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
import os
import time
import logging
from typing import Any, Dict, Optional, Union
from urllib.parse import urlparse

try:
    from mcp.server.fastmcp import FastMCP
except Exception as e:  # pragma: no cover
    raise SystemExit(
        "Missing dependency 'mcp'. Install with: pip install -r requirements.txt\n"
        f"Import error: {e}"
    )

from extraction_utils import (
    normalize_price,
    dedupe_items,
    normalize_url,
    clean_text,
    detect_page_type,
    detect_pagination,
    scroll_to_load_all,
    discover_sitemap,
    discover_categories,
    export_to_csv,
    COMMON_PRODUCT_SELECTORS,
)
from typing import List

logging.basicConfig(level=logging.INFO)
mcp = FastMCP("selenium-crawler")

DEFAULT_PAGE_TIMEOUT = 30

def init_driver(headless=True):
    options = webdriver.ChromeOptions()
    if headless:
        # Use new headless mode when available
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

def parse_selector(raw: str):
    """
    Accepts selector in formats:
      - "css:div.class"
      - "xpath://div[@id='x']"
    If no prefix provided, treat as css.
    Returns (By, selector_string)
    """
    if not isinstance(raw, str):
        raise ValueError("selector must be a string")
    raw = raw.strip()
    if raw.startswith("css:"):
        return By.CSS_SELECTOR, raw[len("css:"):]
    if raw.startswith("xpath:"):
        return By.XPATH, raw[len("xpath:"):]
    # default
    return By.CSS_SELECTOR, raw

def extract_with_descriptor(context, descriptor):
    """
    descriptor can be:
      - string: treated as selector (css:... or xpath:...) -> returns element.text (first)
      - dict: { selector: "css:...", attribute: "href"|"text", multiple: bool }
      - dict (items): { selector: "css:...", items: {fieldName: <descriptor>}, limit?: int }
    Returns string or list.
    """
    if isinstance(descriptor, str):
        by, sel = parse_selector(descriptor)
        multiple = False
        attribute = "text"
        items = None
        limit = None
    elif isinstance(descriptor, dict):
        sel_raw = descriptor.get("selector")
        if not sel_raw:
            raise ValueError("descriptor dict must include 'selector'")
        by, sel = parse_selector(sel_raw)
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
        out = []
        for elem in elems:
            obj: Dict[str, Any] = {}
            for field_name, subdesc in items.items():
                try:
                    obj[field_name] = extract_with_descriptor(elem, subdesc)
                except Exception:
                    obj[field_name] = None
            out.append(obj)
        return out

    if multiple:
        elems = context.find_elements(by, sel)
        results = []
        for e in elems:
            if attribute == "text":
                results.append(e.text)
            else:
                results.append(e.get_attribute(attribute))
        return results
    else:
        try:
            elem = context.find_element(by, sel)
        except Exception:
            return None
        if attribute == "text":
            return elem.text
        return elem.get_attribute(attribute)

def _validate_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("url must start with http:// or https://")


def _wait_for_selector(driver: webdriver.Chrome, selector: str, timeout_s: float) -> None:
    by, sel = parse_selector(selector)
    WebDriverWait(driver, timeout_s).until(EC.presence_of_element_located((by, sel)))


@mcp.tool()
def extract(
    url: str,
    fields: Dict[str, Union[str, Dict[str, Any]]],
    headless: bool = True,
    wait: float = 0,
    wait_for: Optional[str] = None,
    wait_timeout: float = 15,
) -> Dict[str, Any]:
    """Fetch a web page with Selenium and extract data.

    - url: page URL (http/https)
    - fields: mapping key -> descriptor
        - descriptor can be string selector ("css:..." or "xpath:...") => returns .text
        - or dict: { selector: "css:..."|"xpath:...", attribute: "text"|"href"|..., multiple: bool }
    - headless: run browser headless (default True)
    - wait: seconds to sleep after page load (default 0)
    - wait_for: optional selector to wait for before extracting (css:/xpath:)
    - wait_timeout: seconds for wait_for (default 15)
    """

    _validate_url(url)
    if not isinstance(fields, dict) or not fields:
        raise ValueError("fields must be a non-empty object")

    driver = None
    try:
        driver = init_driver(headless=headless)
        logging.info("Navigating to %s", url)
        driver.get(url)

        if wait_for:
            _wait_for_selector(driver, wait_for, timeout_s=float(wait_timeout))
        if wait and float(wait) > 0:
            time.sleep(float(wait))

        results: Dict[str, Any] = {}
        for name, descriptor in fields.items():
            try:
                results[name] = extract_with_descriptor(driver, descriptor)
            except Exception as e:
                logging.exception("Failed to extract %s: %s", name, e)
                results[name] = None

        return {"status": "ok", "url": url, "results": results}
    finally:
        if driver is not None:
            try:
                driver.quit()
            except Exception:
                pass


@mcp.tool()
def analyze_page(
    url: str,
    headless: bool = True,
    wait_for: Optional[str] = None,
    wait_timeout: float = 15,
) -> Dict[str, Any]:
    """Analyze a web page structure before extraction.
    
    Returns detected page type, element counts, and suggested selectors.
    Use this first to understand the page structure, then use extract() with appropriate selectors.
    
    - url: page URL (http/https)
    - headless: run browser headless (default True)
    - wait_for: optional selector to wait for before analyzing
    - wait_timeout: seconds for wait_for (default 15)
    """
    _validate_url(url)
    
    driver = None
    try:
        driver = init_driver(headless=headless)
        logging.info("Analyzing page: %s", url)
        driver.get(url)
        
        if wait_for:
            _wait_for_selector(driver, wait_for, timeout_s=float(wait_timeout))
        
        # Detect page type and structure
        page_info = detect_page_type(driver)
        
        # Get basic page info
        page_info["url"] = url
        page_info["title"] = driver.title
        
        # Get meta info
        try:
            meta_desc = driver.find_element(By.CSS_SELECTOR, "meta[name='description']")
            page_info["meta_description"] = meta_desc.get_attribute("content")
        except:
            page_info["meta_description"] = None
        
        # Count key elements
        element_counts = {}
        for selector, name in [
            ("a", "links"),
            ("img", "images"),
            ("h1", "h1"),
            ("h2", "h2"),
            ("h3", "h3"),
            ("form", "forms"),
            ("table", "tables"),
            ("iframe", "iframes"),
        ]:
            try:
                element_counts[name] = len(driver.find_elements(By.CSS_SELECTOR, selector))
            except:
                element_counts[name] = 0
        
        page_info["element_counts"] = element_counts
        
        # Suggest extraction based on page type
        if page_info["type"] == "product_listing":
            page_info["suggested_extraction"] = {
                "description": "Product listing page detected. Use smart_extract for automatic extraction.",
                "example_call": {
                    "tool": "smart_extract",
                    "args": {"url": url, "extract_type": "products"}
                }
            }
        elif page_info["type"] == "article":
            page_info["suggested_extraction"] = {
                "description": "Article page detected. Use smart_extract for automatic extraction.",
                "example_call": {
                    "tool": "smart_extract", 
                    "args": {"url": url, "extract_type": "article"}
                }
            }
        
        return {"status": "ok", **page_info}
    finally:
        if driver is not None:
            try:
                driver.quit()
            except:
                pass


@mcp.tool()
def smart_extract(
    url: str,
    extract_type: str = "auto",
    headless: bool = True,
    wait: float = 0,
    wait_for: Optional[str] = None,
    wait_timeout: float = 15,
    normalize_prices: bool = True,
    dedupe: bool = True,
    limit: int = 100,
) -> Dict[str, Any]:
    """Smart extraction - automatically detects and extracts content.
    
    - url: page URL (http/https)
    - extract_type: "auto", "products", "article", or "all"
        - auto: detect page type and extract accordingly
        - products: extract product listings
        - article: extract article content
        - all: extract everything (SEO, products, content, links, images)
    - headless: run browser headless (default True)
    - wait: seconds to sleep after page load (default 0)
    - wait_for: optional selector to wait for before extracting
    - wait_timeout: seconds for wait_for (default 15)
    - normalize_prices: convert price strings to structured format (default True)
    - dedupe: remove duplicate items by URL (default True)
    - limit: max items to extract for lists (default 100)
    """
    _validate_url(url)
    
    driver = None
    try:
        driver = init_driver(headless=headless)
        logging.info("Smart extracting: %s (type=%s)", url, extract_type)
        driver.get(url)
        
        if wait_for:
            _wait_for_selector(driver, wait_for, timeout_s=float(wait_timeout))
        if wait and float(wait) > 0:
            time.sleep(float(wait))
        
        results: Dict[str, Any] = {
            "url": url,
            "title": driver.title,
        }
        
        # Detect page type if auto
        detected_type = extract_type
        if extract_type == "auto":
            page_info = detect_page_type(driver)
            detected_type = page_info.get("type", "unknown")
            results["detected_type"] = detected_type
            results["detection_confidence"] = page_info.get("confidence", 0)
        
        # Extract SEO/meta (always useful)
        results["seo"] = _extract_seo(driver)
        
        # Extract based on type
        if extract_type == "all" or detected_type == "product_listing" or extract_type == "products":
            products = _extract_products(driver, limit=limit)
            if normalize_prices:
                for p in products:
                    if p.get("price"):
                        p["price_normalized"] = normalize_price(p["price"])
            if dedupe:
                products = dedupe_items(products, key="url")
            results["products"] = products
            results["products_count"] = len(products)
        
        if extract_type == "all" or detected_type == "article" or extract_type == "article":
            results["article"] = _extract_article(driver)
        
        if extract_type == "all":
            # Extract all links
            links = []
            for elem in driver.find_elements(By.CSS_SELECTOR, "a[href]")[:limit]:
                href = elem.get_attribute("href")
                text = clean_text(elem.text)
                if href:
                    links.append({"url": normalize_url(href, url), "text": text})
            results["links"] = dedupe_items(links, key="url") if dedupe else links
            
            # Extract all images
            images = []
            for elem in driver.find_elements(By.CSS_SELECTOR, "img[src]")[:limit]:
                src = elem.get_attribute("src")
                alt = elem.get_attribute("alt") or ""
                if src:
                    images.append({"src": normalize_url(src, url), "alt": alt})
            results["images"] = images
        
        return {"status": "ok", "results": results}
    finally:
        if driver is not None:
            try:
                driver.quit()
            except:
                pass


def _extract_seo(driver) -> Dict[str, Any]:
    """Extract SEO-related metadata."""
    seo = {}
    
    # Title
    seo["title"] = driver.title
    
    # Meta tags
    meta_selectors = [
        ("description", "meta[name='description']", "content"),
        ("keywords", "meta[name='keywords']", "content"),
        ("canonical", "link[rel='canonical']", "href"),
        ("og_title", "meta[property='og:title']", "content"),
        ("og_description", "meta[property='og:description']", "content"),
        ("og_image", "meta[property='og:image']", "content"),
        ("og_url", "meta[property='og:url']", "content"),
        ("og_type", "meta[property='og:type']", "content"),
    ]
    
    for name, selector, attr in meta_selectors:
        try:
            elem = driver.find_element(By.CSS_SELECTOR, selector)
            seo[name] = elem.get_attribute(attr)
        except:
            seo[name] = None
    
    # Headings
    for tag in ["h1", "h2", "h3"]:
        try:
            elems = driver.find_elements(By.CSS_SELECTOR, tag)
            seo[tag] = [clean_text(e.text) for e in elems if e.text.strip()]
        except:
            seo[tag] = []
    
    # JSON-LD
    try:
        jsonld_elems = driver.find_elements(By.CSS_SELECTOR, "script[type='application/ld+json']")
        import json
        seo["jsonld"] = []
        for elem in jsonld_elems:
            try:
                data = json.loads(elem.get_attribute("textContent"))
                seo["jsonld"].append(data)
            except:
                pass
    except:
        seo["jsonld"] = []
    
    return seo


def _extract_products(driver, limit: int = 100) -> List[Dict[str, Any]]:
    """Try multiple selectors to extract products."""
    products = []
    
    for selector_set in COMMON_PRODUCT_SELECTORS:
        container_sel = selector_set["container"]
        try:
            containers = driver.find_elements(By.CSS_SELECTOR, container_sel)
            if len(containers) < 2:
                continue
            
            for container in containers[:limit]:
                product = {}
                
                # Name
                for name_sel in selector_set["name"].split(", "):
                    try:
                        elem = container.find_element(By.CSS_SELECTOR, name_sel)
                        product["name"] = clean_text(elem.text)
                        break
                    except:
                        pass
                
                # URL
                for url_sel in selector_set["url"].split(", "):
                    try:
                        elem = container.find_element(By.CSS_SELECTOR, url_sel)
                        product["url"] = elem.get_attribute("href")
                        break
                    except:
                        pass
                
                # Price
                try:
                    elem = container.find_element(By.CSS_SELECTOR, selector_set["price"])
                    product["price"] = clean_text(elem.text)
                except:
                    product["price"] = None
                
                # Image
                try:
                    elem = container.find_element(By.CSS_SELECTOR, selector_set["image"])
                    product["image"] = elem.get_attribute("src") or elem.get_attribute("data-src") or elem.get_attribute("data-lazy-src")
                    product["image_alt"] = elem.get_attribute("alt")
                except:
                    product["image"] = None
                
                # Brand (common in Vietnamese e-commerce)
                try:
                    elem = container.find_element(By.CSS_SELECTOR, ".pwb-brands-in-loop a, .brand, .product-brand")
                    product["brand"] = clean_text(elem.text)
                except:
                    product["brand"] = None
                
                if product.get("name") or product.get("url"):
                    products.append(product)
            
            if products:
                break  # Found products with this selector set
        except:
            continue
    
    return products


def _extract_article(driver) -> Dict[str, Any]:
    """Extract article content."""
    article = {}
    
    # Title
    for sel in ["h1", ".entry-title", ".post-title", ".article-title", "[class*='title'] h1"]:
        try:
            elem = driver.find_element(By.CSS_SELECTOR, sel)
            if elem.text.strip():
                article["title"] = clean_text(elem.text)
                break
        except:
            pass
    
    # Content
    for sel in [".entry-content", ".post-content", ".article-content", "article", ".content", "main"]:
        try:
            elem = driver.find_element(By.CSS_SELECTOR, sel)
            text = elem.text.strip()
            if len(text) > 200:  # Substantial content
                article["content"] = text
                article["content_length"] = len(text)
                article["content_selector"] = sel
                break
        except:
            pass
    
    # Date
    for sel in [".entry-date", ".post-date", "time", ".date", "[class*='date']"]:
        try:
            elem = driver.find_element(By.CSS_SELECTOR, sel)
            date_text = elem.text.strip() or elem.get_attribute("datetime")
            if date_text:
                article["date"] = date_text
                break
        except:
            pass
    
    # Author
    for sel in [".author", ".entry-author", ".post-author", "[class*='author']"]:
        try:
            elem = driver.find_element(By.CSS_SELECTOR, sel)
            if elem.text.strip():
                article["author"] = clean_text(elem.text)
                break
        except:
            pass
    
    # Breadcrumbs
    try:
        breadcrumbs = driver.find_elements(By.CSS_SELECTOR, ".breadcrumb a, .breadcrumbs a, nav[class*='breadcrumb'] a")
        article["breadcrumbs"] = [clean_text(b.text) for b in breadcrumbs if b.text.strip()]
    except:
        article["breadcrumbs"] = []
    
    return article


@mcp.tool()
def crawl_all_pages(
    url: str,
    extract_type: str = "products",
    max_pages: int = 10,
    headless: bool = True,
    wait: float = 1,
    normalize_prices: bool = True,
    dedupe: bool = True,
) -> Dict[str, Any]:
    """Automatically crawl multiple pages following pagination.
    
    - url: starting page URL
    - extract_type: "products" or "article"
    - max_pages: maximum number of pages to crawl (default 10)
    - headless: run browser headless (default True)
    - wait: seconds between page loads (default 1)
    - normalize_prices: convert prices to structured format
    - dedupe: remove duplicate items by URL
    
    Returns all extracted items across all pages.
    """
    _validate_url(url)
    
    driver = None
    all_items = []
    pages_crawled = []
    current_url = url
    
    try:
        driver = init_driver(headless=headless)
        
        for page_num in range(1, max_pages + 1):
            logging.info(f"Crawling page {page_num}: {current_url}")
            driver.get(current_url)
            time.sleep(wait)
            
            pages_crawled.append({
                "page": page_num,
                "url": current_url,
            })
            
            # Extract products from current page
            if extract_type == "products":
                items = _extract_products(driver, limit=100)
                if normalize_prices:
                    for item in items:
                        if item.get("price"):
                            item["price_normalized"] = normalize_price(item["price"])
                item_count = len(items)
                all_items.extend(items)
                pages_crawled[-1]["items_found"] = item_count
            
            # Check for next page
            pagination = detect_pagination(driver)
            if pagination["has_pagination"] and pagination["next_url"]:
                next_url = pagination["next_url"]
                # Avoid loops
                if next_url == current_url or next_url in [p["url"] for p in pages_crawled]:
                    logging.info("No more new pages found")
                    break
                current_url = next_url
            else:
                logging.info("No pagination or end of pages")
                break
        
        # Dedupe all items
        if dedupe:
            all_items = dedupe_items(all_items, key="url")
        
        return {
            "status": "ok",
            "start_url": url,
            "pages_crawled": len(pages_crawled),
            "pages": pages_crawled,
            "total_items": len(all_items),
            "items": all_items,
        }
    finally:
        if driver:
            try:
                driver.quit()
            except:
                pass


@mcp.tool()
def crawl_infinite_scroll(
    url: str,
    max_scrolls: int = 20,
    scroll_pause: float = 1.5,
    headless: bool = True,
    normalize_prices: bool = True,
    dedupe: bool = True,
) -> Dict[str, Any]:
    """Crawl pages with infinite scroll / lazy loading.
    
    - url: page URL
    - max_scrolls: maximum scroll attempts (default 20)
    - scroll_pause: seconds between scrolls (default 1.5)
    - headless: run browser headless (default True)
    - normalize_prices: convert prices to structured format
    - dedupe: remove duplicate items
    
    Automatically scrolls to load all lazy-loaded content.
    """
    _validate_url(url)
    
    driver = None
    try:
        driver = init_driver(headless=headless)
        logging.info(f"Loading page with infinite scroll: {url}")
        driver.get(url)
        time.sleep(2)  # Initial load
        
        # Scroll to load all content
        scrolls_done = scroll_to_load_all(driver, max_scrolls=max_scrolls, scroll_pause=scroll_pause)
        
        # Extract products
        products = _extract_products(driver, limit=500)
        
        if normalize_prices:
            for p in products:
                if p.get("price"):
                    p["price_normalized"] = normalize_price(p["price"])
        
        if dedupe:
            products = dedupe_items(products, key="url")
        
        return {
            "status": "ok",
            "url": url,
            "scrolls_performed": scrolls_done,
            "products_count": len(products),
            "products": products,
        }
    finally:
        if driver:
            try:
                driver.quit()
            except:
                pass


@mcp.tool()
def discover_site(
    url: str,
    headless: bool = True,
) -> Dict[str, Any]:
    """Discover site structure: sitemap, categories, navigation links.
    
    - url: any page on the site
    
    Returns sitemap URLs (if found), category pages, and navigation links.
    Useful for planning a full site crawl.
    """
    _validate_url(url)
    
    result = {
        "status": "ok",
        "url": url,
    }
    
    # Try to find sitemap
    sitemap_info = discover_sitemap(url)
    result["sitemap"] = {
        "found": sitemap_info["found"],
        "url": sitemap_info.get("sitemap_url"),
        "total_urls": len(sitemap_info.get("urls", [])),
        "product_urls_count": len(sitemap_info.get("product_urls", [])),
        "category_urls_count": len(sitemap_info.get("category_urls", [])),
        "sample_product_urls": sitemap_info.get("product_urls", [])[:10],
        "sample_category_urls": sitemap_info.get("category_urls", [])[:10],
    }
    
    # Discover categories from page
    driver = None
    try:
        driver = init_driver(headless=headless)
        driver.get(url)
        time.sleep(2)
        
        categories = discover_categories(driver, url)
        result["categories"] = categories[:50]  # Limit
        result["categories_count"] = len(categories)
        
        # Get page info
        page_info = detect_page_type(driver)
        result["page_type"] = page_info.get("type")
        
        # Check pagination
        pagination = detect_pagination(driver)
        result["pagination"] = pagination
        
    finally:
        if driver:
            try:
                driver.quit()
            except:
                pass
    
    return result


@mcp.tool()
def crawl_category_list(
    urls: List[str],
    max_pages_per_category: int = 5,
    headless: bool = True,
    wait: float = 1,
    normalize_prices: bool = True,
) -> Dict[str, Any]:
    """Crawl multiple category URLs and extract all products.
    
    - urls: list of category page URLs to crawl
    - max_pages_per_category: max pagination pages per category (default 5)
    - headless: run browser headless
    - wait: seconds between pages
    - normalize_prices: convert prices to structured format
    
    Returns all products from all categories, deduplicated.
    """
    if not urls or not isinstance(urls, list):
        return {"status": "error", "error": "urls must be a non-empty list"}
    
    for u in urls:
        _validate_url(u)
    
    all_products = []
    category_results = []
    
    driver = None
    try:
        driver = init_driver(headless=headless)
        
        for category_url in urls[:20]:  # Limit to 20 categories
            logging.info(f"Crawling category: {category_url}")
            cat_products = []
            current_url = category_url
            
            for page_num in range(1, max_pages_per_category + 1):
                try:
                    driver.get(current_url)
                    time.sleep(wait)
                    
                    products = _extract_products(driver, limit=100)
                    if normalize_prices:
                        for p in products:
                            if p.get("price"):
                                p["price_normalized"] = normalize_price(p["price"])
                    
                    cat_products.extend(products)
                    
                    # Check for next page
                    pagination = detect_pagination(driver)
                    if pagination.get("next_url") and pagination["next_url"] != current_url:
                        current_url = pagination["next_url"]
                    else:
                        break
                except Exception as e:
                    logging.error(f"Error on {current_url}: {e}")
                    break
            
            cat_products = dedupe_items(cat_products, key="url")
            category_results.append({
                "url": category_url,
                "products_count": len(cat_products),
            })
            all_products.extend(cat_products)
        
        # Final dedup across all categories
        all_products = dedupe_items(all_products, key="url")
        
        return {
            "status": "ok",
            "categories_crawled": len(category_results),
            "category_results": category_results,
            "total_products": len(all_products),
            "products": all_products,
        }
    finally:
        if driver:
            try:
                driver.quit()
            except:
                pass


@mcp.tool()
def export_results(
    data: List[Dict],
    filename: str = "export.csv",
    format: str = "csv",
) -> Dict[str, Any]:
    """Export extracted data to file.
    
    - data: list of extracted items (from smart_extract, crawl_all_pages, etc.)
    - filename: output filename (default: export.csv)
    - format: "csv" or "json" (default: csv)
    
    Returns path to exported file.
    """
    import json as json_module
    import os
    
    if not data or not isinstance(data, list):
        return {"status": "error", "error": "data must be a non-empty list"}
    
    # Ensure outputs directory exists
    os.makedirs("outputs", exist_ok=True)
    filepath = os.path.join("outputs", filename)
    
    if format == "json":
        with open(filepath, 'w', encoding='utf-8') as f:
            json_module.dump(data, f, ensure_ascii=False, indent=2)
    else:
        filepath = export_to_csv(data, filepath)
    
    return {
        "status": "ok",
        "filepath": filepath,
        "items_exported": len(data),
        "format": format,
    }


@mcp.tool()
def deep_crawl(
    url: str,
    follow_links: str = "products",
    max_links: int = 20,
    headless: bool = True,
    wait: float = 1,
    normalize_prices: bool = True,
) -> Dict[str, Any]:
    """Deep crawl: extract items from listing page, then visit each detail page.
    
    - url: listing page URL (category, search results, etc.)
    - follow_links: what links to follow
        - "products": follow product links and extract product details
        - "articles": follow article links and extract content
        - "all": follow all internal links
    - max_links: maximum number of child links to visit (default 20)
    - headless: run browser headless (default True)
    - wait: seconds between page loads (default 1)
    - normalize_prices: convert prices to structured format
    
    Returns listing data + detailed data from each child page.
    """
    _validate_url(url)
    
    driver = None
    results = {
        "status": "ok",
        "listing_url": url,
        "items": [],
        "errors": [],
    }
    
    try:
        driver = init_driver(headless=headless)
        logging.info(f"Deep crawl starting: {url}")
        
        # Step 1: Get listing page and extract items with links
        driver.get(url)
        time.sleep(wait)
        
        listing_items = []
        child_urls = []
        
        if follow_links == "products":
            listing_items = _extract_products(driver, limit=max_links * 2)
            # Get unique product URLs
            for item in listing_items:
                if item.get("url") and item["url"] not in child_urls:
                    child_urls.append(item["url"])
        elif follow_links == "articles":
            # Find article links
            selectors = [
                ".post a", ".entry-title a", "article a", 
                ".blog-post a", "h2 a", "h3 a"
            ]
            for sel in selectors:
                try:
                    links = driver.find_elements(By.CSS_SELECTOR, sel)
                    for link in links[:max_links * 2]:
                        href = link.get_attribute("href")
                        text = clean_text(link.text)
                        if href and href not in child_urls and text:
                            child_urls.append(href)
                            listing_items.append({"title": text, "url": href})
                except:
                    pass
        else:  # "all"
            # Get all internal links
            parsed_base = urlparse(url)
            links = driver.find_elements(By.CSS_SELECTOR, "a[href]")
            for link in links:
                href = link.get_attribute("href")
                if not href:
                    continue
                parsed_href = urlparse(href)
                # Same domain only
                if parsed_href.netloc == parsed_base.netloc:
                    if href not in child_urls:
                        child_urls.append(href)
                        listing_items.append({
                            "text": clean_text(link.text) or "[no text]",
                            "url": href
                        })
        
        results["listing_items_count"] = len(listing_items)
        results["child_urls_found"] = len(child_urls)
        
        # Limit child URLs
        child_urls = child_urls[:max_links]
        
        # Step 2: Visit each child URL and extract details
        for i, child_url in enumerate(child_urls):
            logging.info(f"Deep crawl [{i+1}/{len(child_urls)}]: {child_url}")
            try:
                driver.get(child_url)
                time.sleep(wait)
                
                detail = _extract_detail_page(driver, child_url, follow_links)
                
                # Merge with listing info if available
                listing_info = next((item for item in listing_items if item.get("url") == child_url), {})
                merged = {**listing_info, **detail}
                
                # Normalize price
                if normalize_prices and merged.get("price"):
                    merged["price_normalized"] = normalize_price(merged["price"])
                
                results["items"].append(merged)
                
            except Exception as e:
                logging.error(f"Error on {child_url}: {e}")
                results["errors"].append({
                    "url": child_url,
                    "error": str(e)
                })
        
        results["items_extracted"] = len(results["items"])
        results["errors_count"] = len(results["errors"])
        
        return results
        
    finally:
        if driver:
            try:
                driver.quit()
            except:
                pass


def _extract_detail_page(driver, url: str, page_type: str = "products") -> Dict[str, Any]:
    """Extract detailed information from a single page."""
    detail = {"url": url}
    
    # Common metadata
    detail["title"] = driver.title
    
    # Canonical URL
    try:
        canonical = driver.find_element(By.CSS_SELECTOR, "link[rel='canonical']")
        detail["canonical"] = canonical.get_attribute("href")
    except:
        pass
    
    # Breadcrumbs
    try:
        breadcrumbs = driver.find_elements(By.CSS_SELECTOR, ".breadcrumb a, .breadcrumbs a, nav[class*='breadcrumb'] a")
        detail["breadcrumbs"] = [clean_text(b.text) for b in breadcrumbs if b.text.strip()]
    except:
        detail["breadcrumbs"] = []
    
    if page_type == "products":
        # Product-specific extraction
        
        # Product name from various selectors
        for sel in ["h1.product_title", ".product-title h1", "h1", ".entry-title"]:
            try:
                elem = driver.find_element(By.CSS_SELECTOR, sel)
                if elem.text.strip():
                    detail["name"] = clean_text(elem.text)
                    break
            except:
                pass
        
        # Price - try multiple selectors
        price_selectors = [
            ".price .woocommerce-Price-amount",
            ".price ins .amount",
            ".price .amount",
            ".product-price",
            ".summary .price",
            "[class*='price']",
        ]
        for sel in price_selectors:
            try:
                elem = driver.find_element(By.CSS_SELECTOR, sel)
                price_text = clean_text(elem.text)
                if price_text and any(c.isdigit() for c in price_text):
                    detail["price"] = price_text
                    break
            except:
                pass
        
        # Sale price / Original price
        try:
            orig = driver.find_element(By.CSS_SELECTOR, ".price del .amount, .was-price")
            detail["original_price"] = clean_text(orig.text)
        except:
            pass
        
        # Product images (main + gallery)
        images = []
        try:
            # Main image
            main_img = driver.find_element(By.CSS_SELECTOR, ".woocommerce-product-gallery__image img, .product-image img, .single-product img")
            src = main_img.get_attribute("src") or main_img.get_attribute("data-src")
            if src:
                images.append({"src": src, "alt": main_img.get_attribute("alt"), "type": "main"})
        except:
            pass
        
        try:
            # Gallery images
            gallery_imgs = driver.find_elements(By.CSS_SELECTOR, ".woocommerce-product-gallery img, .product-gallery img, .thumbnails img")
            for img in gallery_imgs[:10]:
                src = img.get_attribute("src") or img.get_attribute("data-src") or img.get_attribute("data-large_image")
                if src and src not in [i["src"] for i in images]:
                    images.append({"src": src, "alt": img.get_attribute("alt"), "type": "gallery"})
        except:
            pass
        detail["images"] = images
        
        # Short description
        for sel in [".woocommerce-product-details__short-description", ".product-short-description", ".summary .description"]:
            try:
                elem = driver.find_element(By.CSS_SELECTOR, sel)
                text = clean_text(elem.text)
                if text and len(text) > 20:
                    detail["short_description"] = text
                    break
            except:
                pass
        
        # Full description - try clicking tab first if needed
        try:
            # Try to click description tab to reveal content
            tab_link = driver.find_element(By.CSS_SELECTOR, "a[href='#tab-description'], .description_tab a")
            driver.execute_script("arguments[0].click();", tab_link)
            time.sleep(0.5)
        except:
            pass
        
        # Full description - expanded selectors
        desc_selectors = [
            "#tab-description",
            ".woocommerce-Tabs-panel--description",
            ".woocommerce-tabs .panel:first-child",
            ".product-description",
            ".entry-content",
            ".single-product .entry-content",
            ".product_description",
            "#product-description",
            ".tab-content .active",
            ".wc-tabs-wrapper .panel",
        ]
        for sel in desc_selectors:
            try:
                elem = driver.find_element(By.CSS_SELECTOR, sel)
                text = elem.text.strip()
                if text and len(text) > 50:
                    detail["description"] = text
                    detail["description_length"] = len(text)
                    break
            except:
                pass
        
        # If still no description, try to get product summary content
        if not detail.get("description"):
            try:
                summary = driver.find_element(By.CSS_SELECTOR, ".summary.entry-summary, .product-summary")
                text = summary.text.strip()
                if text and len(text) > 100:
                    detail["description"] = text
                    detail["description_length"] = len(text)
            except:
                pass
        
        # If still no description, try main content (Vietnamese WooCommerce sites)
        if not detail.get("description"):
            try:
                main = driver.find_element(By.CSS_SELECTOR, "main, #main, .site-main")
                text = main.text.strip()
                if text and len(text) > 200:
                    # Extract just the product description part (skip header/footer stuff)
                    lines = text.split('\n')
                    content_lines = []
                    capturing = False
                    for line in lines:
                        line = line.strip()
                        # Start capturing after price or product name
                        if any(kw in line.lower() for kw in ['thông số', 'mô tả', 'description', 'chi tiết']):
                            capturing = True
                        if capturing:
                            # Stop at footer-like content
                            if any(kw in line.lower() for kw in ['sản phẩm liên quan', 'related', 'đánh giá', 'review', 'bình luận']):
                                break
                            content_lines.append(line)
                    
                    if content_lines:
                        detail["description"] = '\n'.join(content_lines)
                        detail["description_length"] = len(detail["description"])
                    else:
                        # Just take a portion of main text
                        detail["description"] = text[:3000]
                        detail["description_length"] = len(text)
            except:
                pass
        
        # Product specifications / features list
        try:
            specs = []
            # Try bullet lists in description area
            for sel in [".woocommerce-Tabs-panel ul li", "#tab-description ul li", ".entry-content ul li", ".product-description ul li", "main ul li"]:
                try:
                    items = driver.find_elements(By.CSS_SELECTOR, sel)
                    for item in items[:20]:
                        text = clean_text(item.text)
                        if text and len(text) > 5:
                            specs.append(text)
                except:
                    pass
                if specs:
                    break
            if specs:
                detail["specifications"] = specs
        except:
            pass
        
        # SKU
        try:
            sku = driver.find_element(By.CSS_SELECTOR, ".sku, .product-sku, [class*='sku']")
            detail["sku"] = clean_text(sku.text).replace("SKU:", "").strip()
        except:
            pass
        
        # Categories
        try:
            cats = driver.find_elements(By.CSS_SELECTOR, ".posted_in a, .product-categories a, .product_meta .product_cat a")
            detail["categories"] = [clean_text(c.text) for c in cats if c.text.strip()]
        except:
            detail["categories"] = []
        
        # Brand
        try:
            brand = driver.find_element(By.CSS_SELECTOR, ".pwb-single-product-brands a, .brand, .product-brand, [class*='brand'] a")
            detail["brand"] = clean_text(brand.text)
        except:
            pass
        
        # Stock status
        try:
            stock = driver.find_element(By.CSS_SELECTOR, ".stock, .availability, .in-stock, .out-of-stock")
            detail["stock_status"] = clean_text(stock.text)
        except:
            pass
        
        # Attributes / Specifications
        try:
            attrs = {}
            rows = driver.find_elements(By.CSS_SELECTOR, ".woocommerce-product-attributes tr, .product-attributes tr, table.shop_attributes tr")
            for row in rows:
                try:
                    th = row.find_element(By.CSS_SELECTOR, "th, .label")
                    td = row.find_element(By.CSS_SELECTOR, "td, .value")
                    attrs[clean_text(th.text)] = clean_text(td.text)
                except:
                    pass
            if attrs:
                detail["attributes"] = attrs
        except:
            pass
        
        # Related products
        try:
            related = []
            rel_items = driver.find_elements(By.CSS_SELECTOR, ".related.products .product, .related-products .product")
            for item in rel_items[:5]:
                try:
                    name_elem = item.find_element(By.CSS_SELECTOR, ".woocommerce-loop-product__title, h2, h3")
                    link_elem = item.find_element(By.CSS_SELECTOR, "a")
                    related.append({
                        "name": clean_text(name_elem.text),
                        "url": link_elem.get_attribute("href")
                    })
                except:
                    pass
            if related:
                detail["related_products"] = related
        except:
            pass
        
    elif page_type == "articles":
        # Article-specific extraction
        
        # Title
        for sel in ["h1", ".entry-title", ".post-title", ".article-title"]:
            try:
                elem = driver.find_element(By.CSS_SELECTOR, sel)
                if elem.text.strip():
                    detail["title"] = clean_text(elem.text)
                    break
            except:
                pass
        
        # Date
        for sel in [".entry-date", ".post-date", "time", ".date", "[class*='date']"]:
            try:
                elem = driver.find_element(By.CSS_SELECTOR, sel)
                date_text = elem.text.strip() or elem.get_attribute("datetime")
                if date_text:
                    detail["date"] = date_text
                    break
            except:
                pass
        
        # Author
        for sel in [".author", ".entry-author", ".post-author", "[class*='author']"]:
            try:
                elem = driver.find_element(By.CSS_SELECTOR, sel)
                if elem.text.strip():
                    detail["author"] = clean_text(elem.text)
                    break
            except:
                pass
        
        # Content
        for sel in [".entry-content", ".post-content", ".article-content", "article", ".content"]:
            try:
                elem = driver.find_element(By.CSS_SELECTOR, sel)
                text = elem.text.strip()
                if len(text) > 200:
                    detail["content"] = text
                    detail["content_length"] = len(text)
                    # Extract headings from content
                    headings = elem.find_elements(By.CSS_SELECTOR, "h2, h3")
                    detail["headings"] = [clean_text(h.text) for h in headings if h.text.strip()]
                    break
            except:
                pass
        
        # Featured image
        try:
            img = driver.find_element(By.CSS_SELECTOR, ".post-thumbnail img, .featured-image img, article img")
            detail["featured_image"] = img.get_attribute("src")
        except:
            pass
        
        # Tags
        try:
            tags = driver.find_elements(By.CSS_SELECTOR, ".tags a, .post-tags a, [rel='tag']")
            detail["tags"] = [clean_text(t.text) for t in tags if t.text.strip()]
        except:
            detail["tags"] = []
    
    else:
        # Generic extraction for "all"
        detail["h1"] = []
        try:
            h1s = driver.find_elements(By.CSS_SELECTOR, "h1")
            detail["h1"] = [clean_text(h.text) for h in h1s if h.text.strip()]
        except:
            pass
        
        # Main content
        for sel in ["main", "article", ".content", "#content", ".entry-content"]:
            try:
                elem = driver.find_element(By.CSS_SELECTOR, sel)
                text = elem.text.strip()
                if len(text) > 100:
                    detail["content"] = text[:5000]  # Limit
                    detail["content_length"] = len(text)
                    break
            except:
                pass
        
        # All images
        try:
            imgs = driver.find_elements(By.CSS_SELECTOR, "img[src]")
            detail["images"] = []
            for img in imgs[:20]:
                src = img.get_attribute("src")
                if src and not src.startswith("data:"):
                    detail["images"].append({
                        "src": src,
                        "alt": img.get_attribute("alt")
                    })
        except:
            pass
    
    # JSON-LD structured data
    try:
        import json
        jsonld_elems = driver.find_elements(By.CSS_SELECTOR, "script[type='application/ld+json']")
        for elem in jsonld_elems:
            try:
                data = json.loads(elem.get_attribute("textContent"))
                # Extract useful product info from JSON-LD
                if isinstance(data, dict):
                    if data.get("@type") == "Product":
                        detail["jsonld_product"] = {
                            "name": data.get("name"),
                            "description": data.get("description", "")[:500] if data.get("description") else None,
                            "sku": data.get("sku"),
                            "brand": data.get("brand", {}).get("name") if isinstance(data.get("brand"), dict) else data.get("brand"),
                            "offers": data.get("offers"),
                        }
                        break
            except:
                pass
    except:
        pass
    
    return detail


@mcp.tool()
def extract_product_details(
    urls: List[str],
    headless: bool = True,
    wait: float = 1,
    normalize_prices: bool = True,
) -> Dict[str, Any]:
    """Extract detailed product information from a list of product URLs.
    
    - urls: list of product page URLs
    - headless: run browser headless (default True)
    - wait: seconds between page loads (default 1)
    - normalize_prices: convert prices to structured format
    
    Returns detailed product information for each URL.
    """
    if not urls or not isinstance(urls, list):
        return {"status": "error", "error": "urls must be a non-empty list"}
    
    for u in urls:
        _validate_url(u)
    
    results = {
        "status": "ok",
        "products": [],
        "errors": [],
    }
    
    driver = None
    try:
        driver = init_driver(headless=headless)
        
        for i, url in enumerate(urls[:50]):  # Limit to 50 URLs
            logging.info(f"Extracting product [{i+1}/{min(len(urls), 50)}]: {url}")
            try:
                driver.get(url)
                time.sleep(wait)
                
                detail = _extract_detail_page(driver, url, "products")
                
                if normalize_prices and detail.get("price"):
                    detail["price_normalized"] = normalize_price(detail["price"])
                if normalize_prices and detail.get("original_price"):
                    detail["original_price_normalized"] = normalize_price(detail["original_price"])
                
                results["products"].append(detail)
                
            except Exception as e:
                logging.error(f"Error on {url}: {e}")
                results["errors"].append({"url": url, "error": str(e)})
        
        results["products_count"] = len(results["products"])
        results["errors_count"] = len(results["errors"])
        
        return results
        
    finally:
        if driver:
            try:
                driver.quit()
            except:
                pass


@mcp.tool()
def take_screenshot(
    url: str,
    filename: Optional[str] = None,
    full_page: bool = True,
    headless: bool = True,
    wait: float = 1,
    wait_for: Optional[str] = None,
    width: int = 1920,
    height: int = 1080,
) -> Dict[str, Any]:
    """Capture a screenshot of a webpage.
    
    - url: page URL to capture
    - filename: output filename (auto-generated if not provided)
    - full_page: capture full page or just viewport (default True)
    - headless: run browser headless (default True)
    - wait: seconds to wait after page load (default 1)
    - wait_for: optional selector to wait for before capture
    - width: viewport width (default 1920)
    - height: viewport height (default 1080)
    
    Returns path to saved screenshot.
    """
    import os
    from datetime import datetime
    
    _validate_url(url)
    
    # Create screenshots directory
    screenshot_dir = "outputs/screenshots"
    os.makedirs(screenshot_dir, exist_ok=True)
    
    # Generate filename if not provided
    if not filename:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        parsed = urlparse(url)
        domain = parsed.netloc.replace(".", "_")
        filename = f"{domain}_{timestamp}.png"
    
    filepath = os.path.join(screenshot_dir, filename)
    
    driver = None
    try:
        driver = init_driver(headless=headless)
        driver.set_window_size(width, height)
        
        logging.info(f"Taking screenshot of: {url}")
        driver.get(url)
        
        if wait_for:
            _wait_for_selector(driver, wait_for, timeout_s=15)
        
        if wait > 0:
            time.sleep(wait)
        
        if full_page:
            # Get full page dimensions
            total_height = driver.execute_script("return document.body.scrollHeight")
            total_width = driver.execute_script("return document.body.scrollWidth")
            driver.set_window_size(max(width, total_width), total_height)
            time.sleep(0.5)  # Allow reflow
        
        driver.save_screenshot(filepath)
        
        # Get file size
        file_size = os.path.getsize(filepath)
        
        return {
            "status": "ok",
            "url": url,
            "filepath": filepath,
            "filename": filename,
            "file_size": file_size,
            "dimensions": {
                "width": width if not full_page else driver.execute_script("return document.body.scrollWidth"),
                "height": height if not full_page else driver.execute_script("return document.body.scrollHeight"),
            },
        }
    except Exception as e:
        logging.exception(f"Screenshot failed: {e}")
        return {"status": "error", "error": str(e)}
    finally:
        if driver:
            try:
                driver.quit()
            except:
                pass


@mcp.tool()
def take_element_screenshot(
    url: str,
    selector: str,
    filename: Optional[str] = None,
    headless: bool = True,
    wait: float = 1,
    wait_for: Optional[str] = None,
) -> Dict[str, Any]:
    """Capture screenshot of a specific element on a page.
    
    - url: page URL
    - selector: CSS or XPath selector for the element (e.g., "css:.product-image")
    - filename: output filename (auto-generated if not provided)
    - headless: run browser headless (default True)
    - wait: seconds to wait after page load (default 1)
    - wait_for: optional selector to wait for before capture
    
    Returns path to saved screenshot.
    """
    import os
    from datetime import datetime
    
    _validate_url(url)
    
    screenshot_dir = "outputs/screenshots"
    os.makedirs(screenshot_dir, exist_ok=True)
    
    if not filename:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"element_{timestamp}.png"
    
    filepath = os.path.join(screenshot_dir, filename)
    
    driver = None
    try:
        driver = init_driver(headless=headless)
        driver.get(url)
        
        if wait_for:
            _wait_for_selector(driver, wait_for, timeout_s=15)
        
        if wait > 0:
            time.sleep(wait)
        
        by, sel = parse_selector(selector)
        element = driver.find_element(by, sel)
        
        # Scroll element into view
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
        time.sleep(0.3)
        
        element.screenshot(filepath)
        
        return {
            "status": "ok",
            "url": url,
            "selector": selector,
            "filepath": filepath,
            "filename": filename,
            "element_size": {
                "width": element.size["width"],
                "height": element.size["height"],
            },
        }
    except Exception as e:
        logging.exception(f"Element screenshot failed: {e}")
        return {"status": "error", "error": str(e)}
    finally:
        if driver:
            try:
                driver.quit()
            except:
                pass


@mcp.tool()
def manage_cookies(
    url: str,
    action: str = "get",
    cookies: Optional[List[Dict[str, Any]]] = None,
    headless: bool = True,
) -> Dict[str, Any]:
    """Manage browser cookies - get, set, or clear.
    
    - url: page URL to navigate to
    - action: "get" (retrieve cookies), "set" (add cookies), "clear" (delete all), "delete" (delete specific)
    - cookies: list of cookie dicts for "set" action, format: [{"name": "key", "value": "val", ...}]
    - headless: run browser headless (default True)
    
    Returns current cookies after action.
    """
    _validate_url(url)
    
    driver = None
    try:
        driver = init_driver(headless=headless)
        driver.get(url)
        time.sleep(1)
        
        if action == "get":
            current_cookies = driver.get_cookies()
            return {
                "status": "ok",
                "action": "get",
                "cookies": current_cookies,
                "count": len(current_cookies),
            }
        
        elif action == "set":
            if not cookies:
                return {"status": "error", "error": "cookies parameter required for 'set' action"}
            
            for cookie in cookies:
                try:
                    driver.add_cookie(cookie)
                except Exception as e:
                    logging.warning(f"Failed to add cookie {cookie.get('name')}: {e}")
            
            # Refresh to apply cookies
            driver.refresh()
            time.sleep(0.5)
            
            return {
                "status": "ok",
                "action": "set",
                "cookies_added": len(cookies),
                "current_cookies": driver.get_cookies(),
            }
        
        elif action == "clear":
            driver.delete_all_cookies()
            return {
                "status": "ok",
                "action": "clear",
                "message": "All cookies cleared",
            }
        
        elif action == "delete":
            if not cookies:
                return {"status": "error", "error": "cookies parameter required with cookie names to delete"}
            
            deleted = []
            for cookie in cookies:
                name = cookie.get("name") if isinstance(cookie, dict) else cookie
                try:
                    driver.delete_cookie(name)
                    deleted.append(name)
                except:
                    pass
            
            return {
                "status": "ok",
                "action": "delete",
                "deleted": deleted,
                "current_cookies": driver.get_cookies(),
            }
        
        else:
            return {"status": "error", "error": f"Unknown action: {action}. Use 'get', 'set', 'clear', or 'delete'"}
    
    finally:
        if driver:
            try:
                driver.quit()
            except:
                pass


@mcp.tool()
def login_and_extract(
    login_url: str,
    target_url: str,
    username_selector: str,
    password_selector: str,
    submit_selector: str,
    username: str,
    password: str,
    fields: Dict[str, Union[str, Dict[str, Any]]],
    success_indicator: Optional[str] = None,
    headless: bool = True,
    wait_after_login: float = 2,
) -> Dict[str, Any]:
    """Login to a website and then extract data from a protected page.
    
    - login_url: URL of the login page
    - target_url: URL to extract data from after login
    - username_selector: CSS/XPath selector for username input
    - password_selector: CSS/XPath selector for password input  
    - submit_selector: CSS/XPath selector for submit button
    - username: username/email to login
    - password: password to login
    - fields: extraction fields (same format as extract tool)
    - success_indicator: optional selector to verify login success
    - headless: run browser headless (default True)
    - wait_after_login: seconds to wait after login (default 2)
    
    Returns extracted data from target URL.
    """
    _validate_url(login_url)
    _validate_url(target_url)
    
    driver = None
    try:
        driver = init_driver(headless=headless)
        
        # Step 1: Navigate to login page
        logging.info(f"Navigating to login page: {login_url}")
        driver.get(login_url)
        time.sleep(1)
        
        # Step 2: Fill in credentials
        by_user, sel_user = parse_selector(username_selector)
        by_pass, sel_pass = parse_selector(password_selector)
        by_submit, sel_submit = parse_selector(submit_selector)
        
        username_input = driver.find_element(by_user, sel_user)
        password_input = driver.find_element(by_pass, sel_pass)
        submit_button = driver.find_element(by_submit, sel_submit)
        
        username_input.clear()
        username_input.send_keys(username)
        password_input.clear()
        password_input.send_keys(password)
        
        # Step 3: Submit
        submit_button.click()
        time.sleep(wait_after_login)
        
        # Step 4: Verify login success
        login_success = True
        if success_indicator:
            try:
                by, sel = parse_selector(success_indicator)
                driver.find_element(by, sel)
            except:
                login_success = False
                return {
                    "status": "error",
                    "error": "Login failed - success indicator not found",
                    "current_url": driver.current_url,
                }
        
        # Step 5: Navigate to target URL
        logging.info(f"Navigating to target: {target_url}")
        driver.get(target_url)
        time.sleep(1)
        
        # Step 6: Extract data
        results: Dict[str, Any] = {}
        for name, descriptor in fields.items():
            try:
                results[name] = extract_with_descriptor(driver, descriptor)
            except Exception as e:
                logging.exception(f"Failed to extract {name}: {e}")
                results[name] = None
        
        return {
            "status": "ok",
            "login_success": login_success,
            "login_url": login_url,
            "target_url": target_url,
            "results": results,
        }
    
    except Exception as e:
        logging.exception(f"Login and extract failed: {e}")
        return {"status": "error", "error": str(e)}
    finally:
        if driver:
            try:
                driver.quit()
            except:
                pass


@mcp.tool()
def execute_javascript(
    url: str,
    script: str,
    headless: bool = True,
    wait: float = 1,
    wait_for: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute custom JavaScript on a page and return the result.
    
    - url: page URL
    - script: JavaScript code to execute (use 'return' to get a value back)
    - headless: run browser headless (default True)
    - wait: seconds to wait after page load (default 1)
    - wait_for: optional selector to wait for before executing
    
    Example scripts:
        - "return document.title"
        - "return document.querySelectorAll('.product').length"
        - "return JSON.stringify(performance.timing)"
    
    Returns the result of the JavaScript execution.
    """
    _validate_url(url)
    
    driver = None
    try:
        driver = init_driver(headless=headless)
        driver.get(url)
        
        if wait_for:
            _wait_for_selector(driver, wait_for, timeout_s=15)
        
        if wait > 0:
            time.sleep(wait)
        
        result = driver.execute_script(script)
        
        return {
            "status": "ok",
            "url": url,
            "script": script,
            "result": result,
        }
    except Exception as e:
        logging.exception(f"JavaScript execution failed: {e}")
        return {"status": "error", "error": str(e)}
    finally:
        if driver:
            try:
                driver.quit()
            except:
                pass


@mcp.tool()
def get_page_metrics(
    url: str,
    headless: bool = True,
    wait: float = 2,
) -> Dict[str, Any]:
    """Get performance metrics and page statistics.
    
    - url: page URL to analyze
    - headless: run browser headless (default True)
    - wait: seconds to wait for page to fully load (default 2)
    
    Returns performance timing, resource counts, console logs, etc.
    """
    _validate_url(url)
    
    driver = None
    try:
        driver = init_driver(headless=headless)
        
        # Enable performance logging
        driver.get(url)
        time.sleep(wait)
        
        metrics = {
            "url": url,
            "title": driver.title,
            "current_url": driver.current_url,
        }
        
        # Performance timing
        try:
            timing = driver.execute_script("""
                const timing = performance.timing;
                return {
                    dns: timing.domainLookupEnd - timing.domainLookupStart,
                    connect: timing.connectEnd - timing.connectStart,
                    ttfb: timing.responseStart - timing.requestStart,
                    download: timing.responseEnd - timing.responseStart,
                    domInteractive: timing.domInteractive - timing.navigationStart,
                    domComplete: timing.domComplete - timing.navigationStart,
                    load: timing.loadEventEnd - timing.navigationStart,
                };
            """)
            metrics["timing"] = timing
        except:
            pass
        
        # Resource counts
        try:
            resources = driver.execute_script("""
                const entries = performance.getEntriesByType('resource');
                const counts = {};
                entries.forEach(e => {
                    const type = e.initiatorType || 'other';
                    counts[type] = (counts[type] || 0) + 1;
                });
                return {
                    total: entries.length,
                    by_type: counts,
                    total_size: entries.reduce((sum, e) => sum + (e.transferSize || 0), 0),
                };
            """)
            metrics["resources"] = resources
        except:
            pass
        
        # Page dimensions
        metrics["dimensions"] = {
            "viewport_width": driver.execute_script("return window.innerWidth"),
            "viewport_height": driver.execute_script("return window.innerHeight"),
            "page_width": driver.execute_script("return document.body.scrollWidth"),
            "page_height": driver.execute_script("return document.body.scrollHeight"),
        }
        
        # Element counts
        metrics["elements"] = {
            "total": driver.execute_script("return document.getElementsByTagName('*').length"),
            "images": len(driver.find_elements(By.CSS_SELECTOR, "img")),
            "links": len(driver.find_elements(By.CSS_SELECTOR, "a")),
            "forms": len(driver.find_elements(By.CSS_SELECTOR, "form")),
            "scripts": len(driver.find_elements(By.CSS_SELECTOR, "script")),
            "stylesheets": len(driver.find_elements(By.CSS_SELECTOR, "link[rel='stylesheet']")),
        }
        
        return {"status": "ok", "metrics": metrics}
    
    except Exception as e:
        logging.exception(f"Get metrics failed: {e}")
        return {"status": "error", "error": str(e)}
    finally:
        if driver:
            try:
                driver.quit()
            except:
                pass


@mcp.tool()
def export_to_pdf(
    url: str,
    filename: Optional[str] = None,
    headless: bool = True,
    wait: float = 2,
    print_background: bool = True,
    landscape: bool = False,
    page_ranges: str = "",
) -> Dict[str, Any]:
    """Export a webpage to a PDF file using Chrome Print-to-PDF.
    
    - url: page URL to export
    - filename: output filename (auto-generated if not provided)
    - headless: must be True for PDF export to work
    - wait: seconds to wait for page to stabilize (default 2)
    - print_background: include background colors and images (default True)
    - landscape: use landscape orientation (default False)
    - page_ranges: specific pages to print (e.g. '1-5, 8, 11-13')
    
    Returns path to saved PDF.
    """
    import os
    import base64
    from datetime import datetime
    from urllib.parse import urlparse
    
    if not headless:
        return {"status": "error", "error": "PDF export requires headless=True"}
    
    _validate_url(url)
    
    # Create outputs directory
    output_dir = "outputs"
    os.makedirs(output_dir, exist_ok=True)
    
    # Generate filename
    if not filename:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        parsed = urlparse(url)
        domain = parsed.netloc.replace(".", "_")
        filename = f"{domain}_{timestamp}.pdf"
    
    if not filename.endswith(".pdf"):
        filename += ".pdf"
        
    filepath = os.path.join(output_dir, filename)
    
    driver = None
    try:
        driver = init_driver(headless=True)
        driver.get(url)
        time.sleep(wait)
        
        # Chrome DevTools Protocol command for PDF
        params = {
            "printBackground": print_background,
            "landscape": landscape,
            "pageRanges": page_ranges,
            "displayHeaderFooter": False,
        }
        
        # Execute CDP command
        result = driver.execute_cdp_cmd("Page.printToPDF", params)
        
        # Write base64 data to file
        with open(filepath, "wb") as f:
            f.write(base64.b64decode(result["data"]))
            
        file_size = os.path.getsize(filepath)
        
        return {
            "status": "ok",
            "url": url,
            "filepath": filepath,
            "filename": filename,
            "file_size": file_size,
            "message": f"PDF exported successfully to {filename}",
        }
    except Exception as e:
        logging.exception(f"PDF export failed: {e}")
        return {"status": "error", "error": str(e)}
    finally:
        if driver:
            try:
                driver.quit()
            except:
                pass


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Selenium MCP server")
    parser.add_argument(
        "--transport",
        default="stdio",
        choices=["stdio", "streamable-http", "sse"],
        help="Transport to use. 'stdio' is for MCP clients; 'streamable-http' is helpful for debugging.",
    )
    parser.add_argument("--host", default=mcp.settings.host)
    parser.add_argument("--port", default=mcp.settings.port, type=int)
    parser.add_argument(
        "--path",
        default=mcp.settings.streamable_http_path,
        help="Only used for streamable-http (default: /mcp)",
    )
    parser.add_argument(
        "--mount-path",
        default=mcp.settings.mount_path,
        help="Only used for SSE transport (default: /)",
    )
    args = parser.parse_args()

    mcp.settings.host = args.host
    mcp.settings.port = args.port
    mcp.settings.streamable_http_path = args.path

    mcp.run(transport=args.transport, mount_path=args.mount_path)