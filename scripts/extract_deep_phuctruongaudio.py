#!/usr/bin/env python3

import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from crawler_engine import CrawlerEngine


def main() -> None:
    url = "https://phuctruongaudio.vn/am-thanh-quan-cafe/"

    fields = {
        "h1": "css:h1",
        "canonical": {"selector": "css:link[rel=canonical]", "attribute": "href"},
        "meta_description": {
            "selector": "css:meta[name=description]",
            "attribute": "content",
        },
        "og_title": {"selector": "css:meta[property=\"og:title\"]", "attribute": "content"},
        "og_description": {
            "selector": "css:meta[property=\"og:description\"]",
            "attribute": "content",
        },
        "h2": {"selector": "css:h2", "multiple": True},
        "h3": {"selector": "css:h3", "multiple": True},
        "jsonld": {
            "selector": "css:script[type=\"application/ld+json\"]",
            "attribute": "textContent",
            "multiple": True,
        },
        "main_links": {"selector": "css:main a", "attribute": "href", "multiple": True},
        "main_link_texts": {"selector": "css:main a", "attribute": "text", "multiple": True},
        "main_image_srcs": {"selector": "css:main img", "attribute": "src", "multiple": True},
        "main_image_alts": {"selector": "css:main img", "attribute": "alt", "multiple": True},
        "products": {
            "selector": "css:div.product-small",
            "limit": 200,
            "items": {
                "url": {"selector": "css:p.name a", "attribute": "href"},
                "name": "css:p.name a",
                "brand": "css:.pwb-brands-in-loop a",
                "price": {"selector": "css:span.price", "attribute": "textContent"},
                "image_src": {"selector": "css:img.attachment-woocommerce_thumbnail", "attribute": "src"},
                "image_alt": {"selector": "css:img.attachment-woocommerce_thumbnail", "attribute": "alt"},
            },
        },
        "main_text": {"selector": "css:main", "attribute": "textContent"},
    }

    engine = CrawlerEngine()
    result = engine.run_extract(
        url=url,
        fields=fields,
        headless=True,
        wait=0,
        wait_for="css:h1",
        wait_timeout=25,
    )

    out_path = Path(__file__).resolve().parents[1] / "outputs" / "phuctruongaudio_am-thanh-quan-cafe.json"
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    products = result.get("results", {}).get("products") or []
    h2 = result.get("results", {}).get("h2") or []
    links = result.get("results", {}).get("main_links") or []
    images = result.get("results", {}).get("main_image_srcs") or []

    print(f"Wrote: {out_path}")
    print(f"Products: {len(products)}")
    print(f"H2: {len(h2)}")
    print(f"Links: {len(links)}")
    print(f"Images: {len(images)}")


if __name__ == "__main__":
    main()
