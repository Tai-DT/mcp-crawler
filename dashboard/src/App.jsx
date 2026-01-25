import { useState, useEffect } from 'react'

const TOOLS = [
  { id: 'extract', name: 'Extract', description: 'Basic extraction with selectors' },
  { id: 'smart-extract', name: 'Smart Extract', description: 'Auto-detect page type' },
  { id: 'analyze', name: 'Analyze Page', description: 'Analyze page structure' },
  { id: 'crawl-pages', name: 'Crawl Pages', description: 'Crawl with pagination (Async)' },
  { id: 'crawl-infinite', name: 'Infinite Scroll', description: 'Handle lazy loading (Async)' },
  { id: 'deep-crawl', name: 'Deep Crawl', description: 'Listing + details (Async)' },
  { id: 'discover', name: 'Discover Site', description: 'Find sitemap & categories' },
  { id: 'screenshot', name: 'Screenshot', description: 'Capture webpage' },
  { id: 'pdf', name: 'Export PDF', description: 'Save as PDF' },
  { id: 'jobs', name: 'Job History', description: 'View background tasks' },
]

function App() {
  const [activeTool, setActiveTool] = useState('extract')
  const [url, setUrl] = useState('https://example.com')
  const [fields, setFields] = useState([{ name: 'title', selector: 'css:h1' }])
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)
  const [jobs, setJobs] = useState([])

  // Smart extract options
  const [extractType, setExtractType] = useState('auto')
  const [limit, setLimit] = useState(100)

  // Crawl options
  const [maxPages, setMaxPages] = useState(10)
  const [maxScrolls, setMaxScrolls] = useState(20)
  const [maxLinks, setMaxLinks] = useState(20)
  const [followLinks, setFollowLinks] = useState('products')

  // Screenshot options
  const [fullPage, setFullPage] = useState(true)
  const [screenshotWidth, setScreenshotWidth] = useState(1920)
  const [screenshotHeight, setScreenshotHeight] = useState(1080)

  // PDF options
  const [landscape, setLandscape] = useState(false)
  const [printBg, setPrintBg] = useState(true)

  // Fetch jobs on mount and when activeTool is 'jobs'
  useEffect(() => {
    fetchJobs()
    const interval = setInterval(fetchJobs, 5000)
    return () => clearInterval(interval)
  }, [])

  const fetchJobs = async () => {
    try {
      const response = await fetch('http://localhost:8000/jobs')
      if (response.ok) {
        const data = await response.json()
        setJobs(data.jobs || [])
      }
    } catch (err) {
      console.error('Failed to fetch jobs:', err)
    }
  }

  const addField = () => {
    setFields([...fields, { name: '', selector: '' }])
  }

  const removeField = (index) => {
    setFields(fields.filter((_, i) => i !== index))
  }

  const updateField = (index, key, value) => {
    const newFields = [...fields]
    newFields[index][key] = value
    setFields(newFields)
  }

  const handleSubmit = async () => {
    setLoading(true)
    setError(null)
    setResult(null)

    const baseUrl = 'http://localhost:8000'
    let endpoint = ''
    let body = {}

    try {
      switch (activeTool) {
        case 'extract':
          endpoint = '/extract'
          const fieldsObj = {}
          fields.forEach(f => {
            if (f.name) fieldsObj[f.name] = f.selector
          })
          body = { url, fields: fieldsObj, headless: true }
          break

        case 'smart-extract':
          endpoint = '/smart-extract'
          body = { url, extract_type: extractType, limit, headless: true }
          break

        case 'analyze':
          endpoint = '/analyze'
          body = { url, headless: true }
          break

        case 'crawl-pages':
          endpoint = '/crawl/pages'
          body = { url, max_pages: maxPages, headless: true }
          break

        case 'crawl-infinite':
          endpoint = '/crawl/infinite-scroll'
          body = { url, max_scrolls: maxScrolls, headless: true }
          break

        case 'deep-crawl':
          endpoint = '/crawl/deep'
          body = { url, follow_links: followLinks, max_links: maxLinks, headless: true }
          break

        case 'discover':
          endpoint = '/discover'
          body = { url, headless: true }
          break

        case 'screenshot':
          endpoint = '/screenshot'
          body = { url, full_page: fullPage, width: screenshotWidth, height: screenshotHeight, headless: true }
          break

        case 'pdf':
          endpoint = '/export/pdf'
          body = { url, landscape, print_background: printBg, headless: true }
          break

        default:
          throw new Error('Unknown tool or background task selected')
      }

      const options = {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body)
      }

      const response = await fetch(baseUrl + endpoint, options)

      if (!response.ok) throw new Error('Failed to fetch from API')
      const data = await response.json()

      if (data.job_id) {
        setResult({ message: 'Job accepted and running in background', job_id: data.job_id })
        fetchJobs()
        setActiveTool('jobs')
      } else {
        setResult(data)
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const renderToolOptions = () => {
    switch (activeTool) {
      case 'extract':
        return (
          <div className="field-builder">
            <label>Extraction Fields</label>
            {fields.map((field, index) => (
              <div key={index} className="field-row">
                <input
                  placeholder="Key (e.g. title)"
                  value={field.name}
                  onChange={(e) => updateField(index, 'name', e.target.value)}
                  style={{ flex: 1 }}
                />
                <input
                  placeholder="Selector (css/xpath)"
                  value={field.selector}
                  onChange={(e) => updateField(index, 'selector', e.target.value)}
                  style={{ flex: 2 }}
                />
                <button
                  onClick={() => removeField(index)}
                  className="btn-icon btn-danger"
                >
                  ✕
                </button>
              </div>
            ))}
            <button onClick={addField} className="btn-secondary">
              + Add Field
            </button>
          </div>
        )

      case 'smart-extract':
        return (
          <div className="options-grid">
            <div className="input-group">
              <label>Extract Type</label>
              <select value={extractType} onChange={(e) => setExtractType(e.target.value)}>
                <option value="auto">Auto Detect</option>
                <option value="products">Products</option>
                <option value="article">Article</option>
                <option value="all">All Content</option>
              </select>
            </div>
            <div className="input-group">
              <label>Limit</label>
              <input
                type="number"
                value={limit}
                onChange={(e) => setLimit(parseInt(e.target.value))}
                min="1"
                max="500"
              />
            </div>
          </div>
        )

      case 'crawl-pages':
        return (
          <div className="input-group">
            <label>Max Pages</label>
            <input
              type="number"
              value={maxPages}
              onChange={(e) => setMaxPages(parseInt(e.target.value))}
              min="1"
              max="100"
            />
          </div>
        )

      case 'crawl-infinite':
        return (
          <div className="input-group">
            <label>Max Scrolls</label>
            <input
              type="number"
              value={maxScrolls}
              onChange={(e) => setMaxScrolls(parseInt(e.target.value))}
              min="1"
              max="100"
            />
          </div>
        )

      case 'deep-crawl':
        return (
          <div className="options-grid">
            <div className="input-group">
              <label>Follow Links</label>
              <select value={followLinks} onChange={(e) => setFollowLinks(e.target.value)}>
                <option value="products">Products</option>
                <option value="articles">Articles</option>
                <option value="all">All Links</option>
              </select>
            </div>
            <div className="input-group">
              <label>Max Links</label>
              <input
                type="number"
                value={maxLinks}
                onChange={(e) => setMaxLinks(parseInt(e.target.value))}
                min="1"
                max="100"
              />
            </div>
          </div>
        )

      case 'screenshot':
        return (
          <div className="options-grid">
            <div className="input-group">
              <label>
                <input
                  type="checkbox"
                  checked={fullPage}
                  onChange={(e) => setFullPage(e.target.checked)}
                />
                {' '}Full Page
              </label>
            </div>
            <div className="input-group">
              <label>Width</label>
              <input
                type="number"
                value={screenshotWidth}
                onChange={(e) => setScreenshotWidth(parseInt(e.target.value))}
              />
            </div>
          </div>
        )

      case 'pdf':
        return (
          <div className="options-grid">
            <div className="input-group">
              <label>
                <input
                  type="checkbox"
                  checked={landscape}
                  onChange={(e) => setLandscape(e.target.checked)}
                />
                {' '}Landscape
              </label>
            </div>
            <div className="input-group">
              <label>
                <input
                  type="checkbox"
                  checked={printBg}
                  onChange={(e) => setPrintBg(e.target.checked)}
                />
                {' '}Print Background
              </label>
            </div>
          </div>
        )

      default:
        return null
    }
  }

  const renderJobStatus = (status) => {
    switch (status) {
      case 'completed': return <span className="badge badge-success">Completed</span>
      case 'running': return <span className="badge badge-warning">Running</span>
      case 'failed': return <span className="badge badge-error">Failed</span>
      default: return <span className="badge">{status}</span>
    }
  }

  const viewJobResult = (job) => {
    setResult(job.result || { error: job.errors[0]?.message || 'No result available' })
    setActiveTool('extract') // Switch to any tool to see result area
    window.scrollTo(0, 0)
  }

  return (
    <div className="container">
      <header>
        <h1>🕷️ MCP Crawler Control</h1>
        <p className="subtitle">Selenium-powered web extraction & crawling</p>
      </header>

      <div className="tool-selector">
        {TOOLS.map(tool => (
          <button
            key={tool.id}
            className={`tool-btn ${activeTool === tool.id ? 'active' : ''}`}
            onClick={() => setActiveTool(tool.id)}
            title={tool.description}
          >
            {tool.name}
          </button>
        ))}
      </div>

      <div className="dashboard-grid">
        <div className="card">
          {activeTool === 'jobs' ? (
            <div className="job-history">
              <h2>Recent Jobs</h2>
              <div className="job-list">
                {jobs.length === 0 ? (
                  <p className="placeholder-text">No jobs found in history.</p>
                ) : (
                  jobs.map(job => (
                    <div key={job.job_id} className="job-item">
                      <div className="job-info">
                        <strong>{job.job_type.toUpperCase()}</strong>
                        <span className="job-id">#{job.job_id}</span>
                        <div className="job-url">{job.url}</div>
                        <div className="job-time">{new Date(job.created_at).toLocaleString()}</div>
                      </div>
                      <div className="job-actions">
                        {renderJobStatus(job.status)}
                        {job.status === 'completed' && (
                          <button
                            className="btn-secondary btn-sm"
                            onClick={() => viewJobResult(job)}
                          >
                            View
                          </button>
                        )}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          ) : (
            <>
              <h2>{TOOLS.find(t => t.id === activeTool)?.name}</h2>
              <p className="card-description">{TOOLS.find(t => t.id === activeTool)?.description}</p>

              <div className="input-group">
                <label>Target URL</label>
                <input
                  type="text"
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                  placeholder="https://..."
                />
              </div>

              {renderToolOptions()}

              <div className="action-bar">
                <button className="btn" onClick={handleSubmit} disabled={loading}>
                  {loading ? (
                    <>
                      <span className="spinner"></span>
                      Processing...
                    </>
                  ) : (
                    `Run ${TOOLS.find(t => t.id === activeTool)?.name}`
                  )}
                </button>
              </div>
            </>
          )}
        </div>

        <div className="card">
          <div className="results-header">
            <h2>Results</h2>
            {result && result.status && (
              <span className={`badge ${result.status === 'ok' ? 'badge-success' : 'badge-error'}`}>
                {result.status}
              </span>
            )}
          </div>

          <div className="results-area">
            {loading && (
              <div className="loading-state">
                <div className="pulse-ring"></div>
                <p>Initializing Selenium driver...</p>
              </div>
            )}
            {error && <div className="error-message">❌ Error: {error}</div>}
            {result ? (
              <pre>{JSON.stringify(result, null, 2)}</pre>
            ) : (
              !loading && <div className="placeholder-text">// Results will appear here...</div>
            )}
          </div>

          {result && (
            <div className="results-footer">
              {result.filepath && (
                <div className="download-bar">
                  <a
                    href={`http://localhost:8000/export/${result.filename}`}
                    target="_blank"
                    rel="noreferrer"
                    className="btn btn-secondary"
                  >
                    📥 Download Result File
                  </a>
                </div>
              )}
              <div className="stats-row">
                {result.products_count !== undefined && <span className="stat">📦 {result.products_count} items</span>}
                {result.pages_crawled !== undefined && <span className="stat">📄 {result.pages_crawled} pages</span>}
              </div>
            </div>
          )}
        </div>
      </div>

      <footer className="status-bar">
        <div className="status-item">
          <span className="status-dot online"></span>
          API Status: Online
        </div>
        <div className="status-item">
          Server: http://localhost:8000
        </div>
        <div className="status-item">
          Active Jobs: {jobs.filter(j => j.status === 'running').length}
        </div>
      </footer>
    </div>
  )
}

export default App
