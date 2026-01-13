# Selenium MCP Server (Python)

MCP server (stdio) that uses [Selenium](https://www.selenium.dev) to fetch pages and extract data by CSS/XPath selectors.

## Requirements

- Python 3.8+
- pip install -r requirements.txt

Contents of requirements.txt:

```text
mcp
selenium
webdriver-manager
```

## Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

This is a stdio MCP server (it waits for JSON-RPC messages on stdin).

- Stdio (default, for MCP clients):

```bash
python3 selenium_mcp_server.py
```

- HTTP (streamable, helpful for debugging):

```bash
python3 selenium_mcp_server.py --transport streamable-http --host 127.0.0.1 --port 8000
```

### VS Code (mcp.json)

In your VS Code user `mcp.json`, add a new server entry under `servers`.

Recommended (use your project venv Python so dependencies are found):

```json
{
  "servers": {
    "local/selenium-crawler": {
      "type": "stdio",
      "command": "/Users/macbook/Desktop/CODE/mcp-crawler/.venv/bin/python",
      "args": ["/Users/macbook/Desktop/CODE/mcp-crawler/selenium_mcp_server.py"],
      "env": {}
    }
  }
}
```

Alternative (connect over HTTP, if you started `--transport streamable-http`):

```json
{
  "servers": {
    "local/selenium-crawler": {
      "type": "http",
      "url": "http://127.0.0.1:8000/mcp"
    }
  }
}
```

If you are not using a venv, you can set `command` to `python3`.

After saving `mcp.json`, reload VS Code window (or restart MCP servers) and you should see tool `extract` available.

### Claude Desktop style

Typical usage is to register it in your MCP client, for example:

```json
{
  "mcpServers": {
    "selenium-crawler": {
      "command": "python3",
      "args": ["/absolute/path/to/mcp-crawler/selenium_mcp_server.py"]
    }
  }
}
```

### Local smoke test

You can verify the MCP server works without VS Code using:

```bash
python3 scripts/smoke_test_stdio.py
```

## MCP Tool

Tool: `extract`

- Input:
  - url: string (required, http/https)
  - fields: object mapping keys -> descriptor (required)
    - descriptor can be string (e.g. "css:h1" or "xpath://...")
    - or object:
      - selector: "css:..." | "xpath:..."
      - attribute: "text" (default) or attribute name like "href"
      - multiple: true|false
  - headless: bool (default true)
  - wait: seconds to sleep after load (default 0)
  - wait_for: selector to wait for before extracting (optional)
  - wait_timeout: seconds for wait_for (default 15)

Example input:

```json
{
  "url": "https://example.com",
  "fields": {
    "title": "css:h1",
    "links": {"selector": "css:a", "attribute": "href", "multiple": true}
  },
  "headless": true,
  "wait_for": "css:h1",
  "wait": 1
}
```

## Notes and next steps

- You need Chrome/Chromium installed; `webdriver-manager` downloads a matching driver.
- If a site renders content late, prefer `wait_for` over a fixed `wait`.

### Structured lists (`items`)

For pages that repeat a “card” pattern (products, articles, rows), you can extract a list of objects using an `items` descriptor.

- Shape:
  - `{ "selector": "css:<repeated-node>", "items": { "field": <descriptor>, ... }, "limit": 100 }`
- Each `<descriptor>` inside `items` is evaluated **relative to the matched node** (not the whole page).

Example (product cards):

```json
{
  "products": {
    "selector": "css:div.product-small",
    "limit": 200,
    "items": {
      "url": {"selector": "css:p.name a", "attribute": "href"},
      "name": "css:p.name a",
      "brand": "css:.pwb-brands-in-loop a",
      "price": {"selector": "css:span.price", "attribute": "textContent"},
      "image_src": {"selector": "css:img.attachment-woocommerce_thumbnail", "attribute": "src"},
      "image_alt": {"selector": "css:img.attachment-woocommerce_thumbnail", "attribute": "alt"}
    }
  }
}
```
