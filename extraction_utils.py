"""
Extraction utilities for data cleaning and normalization.
"""

import re
from typing import Any, Dict, List, Optional, Union
from urllib.parse import urljoin, urlparse


def normalize_price(price_str: Optional[str]) -> Optional[Dict[str, Any]]:
    """
    Convert Vietnamese price string to structured format.
    
    Examples:
        "37.750.000₫" -> {"value": 37750000, "currency": "VND", "formatted": "37.750.000₫"}
        "10,600,000 VND" -> {"value": 10600000, "currency": "VND", "formatted": "10,600,000 VND"}
        "$99.99" -> {"value": 99.99, "currency": "USD", "formatted": "$99.99"}
    """
    if not price_str or not isinstance(price_str, str):
        return None
    
    price_str = price_str.strip()
    if not price_str:
        return None
    
    # Detect currency
    currency = "VND"  # default for Vietnamese sites
    if "₫" in price_str or "VND" in price_str.upper() or "đ" in price_str.lower():
        currency = "VND"
    elif "$" in price_str or "USD" in price_str.upper():
        currency = "USD"
    elif "€" in price_str or "EUR" in price_str.upper():
        currency = "EUR"
    
    # Extract numeric value
    # Remove currency symbols and whitespace
    cleaned = re.sub(r'[₫đ$€\s]', '', price_str, flags=re.IGNORECASE)
    cleaned = re.sub(r'(VND|USD|EUR)', '', cleaned, flags=re.IGNORECASE)
    
    # Handle Vietnamese format: 37.750.000 (dots as thousand separators)
    # vs Western format: 37,750.00 (comma as thousand, dot as decimal)
    if currency == "VND":
        # Vietnamese: dots are thousand separators, no decimals typically
        cleaned = cleaned.replace('.', '').replace(',', '')
    else:
        # Western: remove commas (thousand sep), keep dots (decimal)
        cleaned = cleaned.replace(',', '')
    
    try:
        value = float(cleaned) if '.' in cleaned else int(cleaned)
        return {
            "value": value,
            "currency": currency,
            "formatted": price_str
        }
    except (ValueError, TypeError):
        return {"value": None, "currency": currency, "formatted": price_str}


def dedupe_items(items: List[Dict], key: str = "url") -> List[Dict]:
    """
    Remove duplicate items based on a key field.
    Keeps first occurrence.
    """
    if not items:
        return []
    
    seen = set()
    unique = []
    for item in items:
        if not isinstance(item, dict):
            continue
        k = item.get(key)
        if not k or k in seen:
            continue
        seen.add(k)
        unique.append(item)
    return unique


def normalize_url(url: str, base_url: str) -> str:
    """Convert relative URL to absolute."""
    if not url:
        return ""
    url = url.strip()
    if url.startswith(('http://', 'https://', '//')):
        if url.startswith('//'):
            parsed = urlparse(base_url)
            return f"{parsed.scheme}:{url}"
        return url
    return urljoin(base_url, url)


def clean_text(text: Optional[str]) -> str:
    """Clean and normalize extracted text."""
    if not text:
        return ""
    # Normalize whitespace
    text = re.sub(r'\s+', ' ', text.strip())
    # Remove zero-width characters
    text = re.sub(r'[\u200b\u200c\u200d\ufeff]', '', text)
    return text


def extract_structured_data(html_content: str) -> Dict[str, Any]:
    """
    Extract JSON-LD and Open Graph data from HTML.
    This is a simple regex-based extraction; for production use BeautifulSoup.
    """
    result = {
        "jsonld": [],
        "og": {},
        "meta": {}
    }
    
    # JSON-LD
    jsonld_pattern = r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>'
    for match in re.finditer(jsonld_pattern, html_content, re.DOTALL | re.IGNORECASE):
        try:
            import json
            data = json.loads(match.group(1).strip())
            result["jsonld"].append(data)
        except:
            pass
    
    # Open Graph
    og_pattern = r'<meta[^>]*property=["\']og:(\w+)["\'][^>]*content=["\']([^"\']*)["\']'
    for match in re.finditer(og_pattern, html_content, re.IGNORECASE):
        result["og"][match.group(1)] = match.group(2)
    
    # Also try reverse order (content before property)
    og_pattern2 = r'<meta[^>]*content=["\']([^"\']*)["\'][^>]*property=["\']og:(\w+)["\']'
    for match in re.finditer(og_pattern2, html_content, re.IGNORECASE):
        result["og"][match.group(2)] = match.group(1)
    
    return result


# ============================================================
# Pagination & Crawling Utilities
# ============================================================

PAGINATION_SELECTORS = [
    # WooCommerce
    "nav.woocommerce-pagination a.next",
    ".woocommerce-pagination a.next",
    # WordPress
    ".nav-links a.next",
    ".pagination a.next",
    ".page-numbers a.next",
    # Generic
    "a.next-page",
    "a[rel='next']",
    ".pager a.next",
    "li.next a",
    ".next a",
    # Vietnamese specific
    "a:contains('Tiếp')",
    "a:contains('Trang sau')",
    "a:contains('>')",
    "a:contains('»')",
]

INFINITE_SCROLL_INDICATORS = [
    "[data-infinite-scroll]",
    ".infinite-scroll",
    "[class*='lazy-load']",
    "[data-load-more]",
    ".load-more",
]


def detect_pagination(driver) -> Dict[str, Any]:
    """Detect pagination on a page."""
    from selenium.webdriver.common.by import By
    
    result = {
        "has_pagination": False,
        "type": None,
        "next_url": None,
        "page_numbers": [],
        "current_page": 1,
        "total_pages": None,
    }
    
    # Check for infinite scroll
    for selector in INFINITE_SCROLL_INDICATORS:
        try:
            if driver.find_elements(By.CSS_SELECTOR, selector):
                result["has_pagination"] = True
                result["type"] = "infinite_scroll"
                return result
        except:
            pass
    
    # Check for next button
    for selector in PAGINATION_SELECTORS:
        try:
            # Handle :contains pseudo-selector (not native CSS)
            if ":contains(" in selector:
                text = selector.split(":contains('")[1].split("')")[0]
                links = driver.find_elements(By.CSS_SELECTOR, "a")
                for link in links:
                    if text in link.text:
                        href = link.get_attribute("href")
                        if href and href != "#":
                            result["has_pagination"] = True
                            result["type"] = "numbered"
                            result["next_url"] = href
                            break
            else:
                elem = driver.find_element(By.CSS_SELECTOR, selector)
                href = elem.get_attribute("href")
                if href and href != "#":
                    result["has_pagination"] = True
                    result["type"] = "numbered"
                    result["next_url"] = href
                    break
        except:
            pass
    
    # Try to get page numbers
    try:
        page_links = driver.find_elements(By.CSS_SELECTOR, ".page-numbers, .pagination a, .pager a")
        numbers = []
        for link in page_links:
            text = link.text.strip()
            if text.isdigit():
                numbers.append(int(text))
        if numbers:
            result["page_numbers"] = sorted(set(numbers))
            result["total_pages"] = max(numbers)
            # Find current page
            try:
                current = driver.find_element(By.CSS_SELECTOR, ".page-numbers.current, .pagination .active, .pager .active")
                if current.text.strip().isdigit():
                    result["current_page"] = int(current.text.strip())
            except:
                pass
    except:
        pass
    
    return result


def scroll_to_load_all(driver, max_scrolls: int = 20, scroll_pause: float = 1.5) -> int:
    """Scroll down page to trigger lazy loading. Returns number of scrolls performed."""
    import time
    
    last_height = driver.execute_script("return document.body.scrollHeight")
    scrolls = 0
    
    for _ in range(max_scrolls):
        # Scroll down
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(scroll_pause)
        
        # Calculate new scroll height
        new_height = driver.execute_script("return document.body.scrollHeight")
        scrolls += 1
        
        if new_height == last_height:
            # Try clicking load more button
            try:
                load_more = driver.find_element(By.CSS_SELECTOR, ".load-more, [data-load-more], button:contains('Xem thêm')")
                load_more.click()
                time.sleep(scroll_pause)
                new_height = driver.execute_script("return document.body.scrollHeight")
            except:
                break
        
        last_height = new_height
    
    return scrolls


def discover_sitemap(base_url: str) -> Dict[str, Any]:
    """Try to discover sitemap.xml from a website."""
    import requests
    import xml.etree.ElementTree as ET
    
    result = {
        "found": False,
        "sitemap_url": None,
        "urls": [],
        "product_urls": [],
        "category_urls": [],
    }
    
    parsed = urlparse(base_url)
    base = f"{parsed.scheme}://{parsed.netloc}"
    
    # Common sitemap locations
    sitemap_paths = [
        "/sitemap.xml",
        "/sitemap_index.xml",
        "/wp-sitemap.xml",
        "/sitemap/sitemap.xml",
        "/sitemaps/sitemap.xml",
    ]
    
    for path in sitemap_paths:
        try:
            resp = requests.get(base + path, timeout=10, headers={
                "User-Agent": "Mozilla/5.0 (compatible; Crawler/1.0)"
            })
            if resp.status_code == 200 and "xml" in resp.headers.get("content-type", ""):
                result["found"] = True
                result["sitemap_url"] = base + path
                
                # Parse XML
                root = ET.fromstring(resp.content)
                ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
                
                # Handle sitemap index
                sitemaps = root.findall(".//sm:sitemap/sm:loc", ns)
                if sitemaps:
                    for sm in sitemaps[:5]:  # Limit to first 5 sitemaps
                        try:
                            sm_resp = requests.get(sm.text, timeout=10)
                            sm_root = ET.fromstring(sm_resp.content)
                            for url in sm_root.findall(".//sm:url/sm:loc", ns):
                                result["urls"].append(url.text)
                        except:
                            pass
                else:
                    # Direct sitemap
                    for url in root.findall(".//sm:url/sm:loc", ns):
                        result["urls"].append(url.text)
                
                # Categorize URLs
                for url in result["urls"]:
                    url_lower = url.lower()
                    if any(kw in url_lower for kw in ["/product", "/san-pham", "/sp-", "/-p-"]):
                        result["product_urls"].append(url)
                    elif any(kw in url_lower for kw in ["/category", "/danh-muc", "/loai-", "/c-"]):
                        result["category_urls"].append(url)
                
                break
        except:
            pass
    
    return result


def discover_categories(driver, base_url: str) -> List[Dict[str, str]]:
    """Discover category/menu links on a page."""
    from selenium.webdriver.common.by import By
    
    categories = []
    seen_urls = set()
    
    # Common category selectors
    category_selectors = [
        # Navigation menus
        "nav a",
        ".menu a",
        ".main-menu a",
        ".primary-menu a",
        "#menu a",
        # Category specific
        ".product-categories a",
        ".widget_product_categories a",
        ".category-list a",
        ".cat-list a",
        # Sidebar
        ".sidebar a",
        "aside a",
    ]
    
    parsed = urlparse(base_url)
    base_domain = parsed.netloc
    
    for selector in category_selectors:
        try:
            links = driver.find_elements(By.CSS_SELECTOR, selector)
            for link in links:
                href = link.get_attribute("href")
                text = link.text.strip()
                
                if not href or not text or len(text) > 100:
                    continue
                
                # Only same domain
                link_parsed = urlparse(href)
                if link_parsed.netloc and link_parsed.netloc != base_domain:
                    continue
                
                # Skip non-category patterns
                skip_patterns = [
                    "#", "javascript:", "mailto:", "tel:",
                    "/cart", "/checkout", "/account", "/login", "/contact",
                    ".jpg", ".png", ".pdf"
                ]
                if any(p in href.lower() for p in skip_patterns):
                    continue
                
                if href not in seen_urls:
                    seen_urls.add(href)
                    categories.append({
                        "name": text,
                        "url": href,
                        "selector": selector,
                    })
        except:
            pass
    
    return categories


def export_to_csv(data: List[Dict], filepath: str, fields: List[str] = None) -> str:
    """Export extracted data to CSV file."""
    import csv
    
    if not data:
        return "No data to export"
    
    # Auto-detect fields if not specified
    if not fields:
        fields = []
        for item in data:
            for key in item.keys():
                if key not in fields:
                    fields.append(key)
    
    with open(filepath, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        for item in data:
            # Flatten nested dicts
            flat_item = {}
            for k, v in item.items():
                if isinstance(v, dict):
                    flat_item[k] = str(v.get('value', v))
                elif isinstance(v, list):
                    flat_item[k] = "; ".join(str(x) for x in v)
                else:
                    flat_item[k] = v
            writer.writerow(flat_item)
    
    return filepath


# Common selectors for Vietnamese e-commerce sites
COMMON_PRODUCT_SELECTORS = [
    # WooCommerce
    {"container": "div.product-small", "name": "p.name a, .woocommerce-loop-product__title", 
     "price": "span.price", "url": "a.woocommerce-LoopProduct-link, p.name a", "image": "img.attachment-woocommerce_thumbnail"},
    {"container": "li.product", "name": ".woocommerce-loop-product__title", 
     "price": "span.price", "url": "a.woocommerce-LoopProduct-link", "image": "img"},
    # Generic
    {"container": ".product-item, .product-card, .product-box", "name": ".product-title, .product-name, h3", 
     "price": ".price, .product-price", "url": "a", "image": "img"},
    # Shopify
    {"container": ".product-card, .grid__item", "name": ".product-card__title, .card__heading", 
     "price": ".price, .product-price", "url": "a.product-card__link, a.card__link", "image": "img"},
]

COMMON_ARTICLE_SELECTORS = [
    {"container": "article, .post, .entry", "title": "h1, .entry-title, .post-title",
     "content": ".entry-content, .post-content, .article-content", "date": ".entry-date, .post-date, time"},
]


def detect_page_type(driver) -> Dict[str, Any]:
    """
    Analyze page structure and detect type (product listing, article, etc.)
    Returns detected type and suggested selectors.
    """
    from selenium.webdriver.common.by import By
    
    result = {
        "type": "unknown",
        "confidence": 0,
        "detected_elements": {},
        "suggested_selectors": {}
    }
    
    # Check for product listings
    product_indicators = [
        ("div.product-small", "woocommerce"),
        ("li.product", "woocommerce"),
        (".product-item", "generic"),
        (".product-card", "generic/shopify"),
        ("[class*='product']", "generic"),
    ]
    
    for selector, platform in product_indicators:
        try:
            elements = driver.find_elements(By.CSS_SELECTOR, selector)
            if len(elements) >= 3:  # At least 3 products = listing page
                result["type"] = "product_listing"
                result["confidence"] = min(0.9, 0.5 + len(elements) * 0.05)
                result["detected_elements"]["products"] = {
                    "selector": selector,
                    "count": len(elements),
                    "platform": platform
                }
                break
        except:
            pass
    
    # Check for article content
    if result["type"] == "unknown":
        article_indicators = [
            "article",
            ".entry-content",
            ".post-content", 
            ".article-content",
            "[class*='content']"
        ]
        for selector in article_indicators:
            try:
                elements = driver.find_elements(By.CSS_SELECTOR, selector)
                if elements:
                    text_len = len(elements[0].text)
                    if text_len > 500:  # Substantial content
                        result["type"] = "article"
                        result["confidence"] = min(0.9, 0.5 + text_len / 5000)
                        result["detected_elements"]["content"] = {
                            "selector": selector,
                            "text_length": text_len
                        }
                        break
            except:
                pass
    
    # Detect common elements
    common_checks = [
        ("h1", "headings"),
        ("nav, .navigation, .menu", "navigation"),
        (".breadcrumb, .breadcrumbs", "breadcrumbs"),
        ("form", "forms"),
        (".pagination, .pager, nav.woocommerce-pagination", "pagination"),
    ]
    
    for selector, element_type in common_checks:
        try:
            elements = driver.find_elements(By.CSS_SELECTOR, selector)
            if elements:
                result["detected_elements"][element_type] = {
                    "selector": selector,
                    "count": len(elements)
                }
        except:
            pass
    
    return result
