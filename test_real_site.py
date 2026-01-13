#!/usr/bin/env python3
"""
Real-world test script for phuctruongaudio.vn
"""
import json
import logging
from crawler_engine import CrawlerEngine

# Setup logging
logging.basicConfig(level=logging.INFO)

def test_phuctruong_crawling():
    print("=" * 60)
    print("REAL WORLD TEST: phuctruongaudio.vn")
    print("=" * 60)
    
    url = "https://phuctruongaudio.vn/dan-am-thanh-cafe-hay-nhat-hien-nay/"
    
    engine = CrawlerEngine()
    
    # Define fields to extract
    fields = {
        "page_title": "css:h1",
        "product_names": {
            "selector": "css:h3.product-title, h2.entry-title", 
            "multiple": True
        },
        "prices": {
            "selector": "css:.price, ins .amount", 
            "multiple": True
        },
        "main_image": {
            "selector": "css:img.wp-post-image",
            "attribute": "src"
        }
    }
    
    print(f"Crawling {url}...")
    
    try:
        result = engine.run_extract(
            url=url,
            fields=fields,
            headless=True,
            wait=2 # Give some time for lazy loading if any
        )
        
        if result['status'] == 'ok':
            print("\n✅ Crawl Successful!")
            print(f"Title: {result['results'].get('page_title')}")
            
            products = result['results'].get('product_names', [])
            print(f"Found {len(products)} products/articles.")
            if products:
                print(f"First 3 products: {products[:3]}")
                
            prices = result['results'].get('prices', [])
            print(f"Found {len(prices)} price items.")
            
            # Save results to a file for review
            with open('real_test_results.json', 'w', encoding='utf-8') as f:
                json.dump(result, f, indent=2, ensure_ascii=False)
            print("\nResults saved to real_test_results.json")
        else:
            print(f"\n❌ Crawl Failed: {result}")
            
    except Exception as e:
        print(f"\n❌ Error during crawl: {e}")

if __name__ == "__main__":
    test_phuctruong_crawling()
