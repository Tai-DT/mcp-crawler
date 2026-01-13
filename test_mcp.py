#!/usr/bin/env python3
"""
Test script for MCP Crawler - tests the crawler engine directly
"""
import json
from crawler_engine import CrawlerEngine

def test_basic_extraction():
    """Test basic extraction from example.com"""
    print("=" * 60)
    print("TEST 1: Basic Extraction from example.com")
    print("=" * 60)
    
    engine = CrawlerEngine()
    result = engine.run_extract(
        url="https://example.com",
        fields={
            "title": "css:h1",
            "description": "css:p"
        },
        headless=True
    )
    
    print(f"Status: {result['status']}")
    print(f"URL: {result['url']}")
    print(f"Results: {json.dumps(result['results'], indent=2, ensure_ascii=False)}")
    
    assert result['status'] == 'ok', "Status should be 'ok'"
    assert result['results']['title'] is not None, "Title should not be None"
    print("✅ TEST 1 PASSED\n")
    return result

def test_multiple_elements():
    """Test extracting multiple elements"""
    print("=" * 60)
    print("TEST 2: Multiple Elements Extraction")
    print("=" * 60)
    
    engine = CrawlerEngine()
    result = engine.run_extract(
        url="https://example.com",
        fields={
            "all_links": {
                "selector": "css:a",
                "attribute": "href",
                "multiple": True
            }
        },
        headless=True
    )
    
    print(f"Status: {result['status']}")
    print(f"Links found: {result['results']['all_links']}")
    
    assert result['status'] == 'ok', "Status should be 'ok'"
    print("✅ TEST 2 PASSED\n")
    return result

def test_xpath_selector():
    """Test XPath selector"""
    print("=" * 60)
    print("TEST 3: XPath Selector")
    print("=" * 60)
    
    engine = CrawlerEngine()
    result = engine.run_extract(
        url="https://example.com",
        fields={
            "title_xpath": "xpath://h1"
        },
        headless=True
    )
    
    print(f"Status: {result['status']}")
    print(f"Title (XPath): {result['results']['title_xpath']}")
    
    assert result['status'] == 'ok', "Status should be 'ok'"
    print("✅ TEST 3 PASSED\n")
    return result

def test_wait_for_element():
    """Test wait_for functionality"""
    print("=" * 60)
    print("TEST 4: Wait For Element")
    print("=" * 60)
    
    engine = CrawlerEngine()
    result = engine.run_extract(
        url="https://example.com",
        fields={
            "title": "css:h1"
        },
        headless=True,
        wait_for="css:h1",
        wait_timeout=10
    )
    
    print(f"Status: {result['status']}")
    print(f"Title: {result['results']['title']}")
    
    assert result['status'] == 'ok', "Status should be 'ok'"
    print("✅ TEST 4 PASSED\n")
    return result

if __name__ == "__main__":
    print("\n🚀 MCP CRAWLER ENGINE TEST SUITE\n")
    
    try:
        test_basic_extraction()
        test_multiple_elements()
        test_xpath_selector()
        test_wait_for_element()
        
        print("=" * 60)
        print("🎉 ALL TESTS PASSED!")
        print("=" * 60)
    except Exception as e:
        print(f"❌ TEST FAILED: {e}")
        raise
