import { useState } from 'react'

function App() {
  const [url, setUrl] = useState('https://example.com')
  const [fields, setFields] = useState([{ name: 'title', selector: 'css:h1' }])
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)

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

  const handleExtract = async () => {
    setLoading(true)
    setError(null)
    setResult(null)

    const fieldsObj = {}
    fields.forEach(f => {
      if (f.name) fieldsObj[f.name] = f.selector
    })

    try {
      const response = await fetch('http://localhost:8000/extract', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          url,
          fields: fieldsObj,
          headless: true
        })
      })

      if (!response.ok) throw new Error('Failed to fetch from API')
      const data = await response.json()
      setResult(data)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="container">
      <header>
        <h1>MCP Crawler Control</h1>
        <p style={{color: 'var(--text-dim)'}}>Adjust and test your Selenium MCP server in real-time</p>
      </header>

      <div className="dashboard-grid">
        <div className="card">
          <div className="input-group">
            <label>Target URL</label>
            <input 
              type="text" 
              value={url} 
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://..."
            />
          </div>

          <div className="field-builder">
            <label>Extraction Fields</label>
            {fields.map((field, index) => (
              <div key={index} className="field-row">
                <input 
                  placeholder="Key (e.g. title)" 
                  value={field.name}
                  onChange={(e) => updateField(index, 'name', e.target.value)}
                  style={{flex: 1}}
                />
                <input 
                  placeholder="Selector (css/xpath)" 
                  value={field.selector}
                  onChange={(e) => updateField(index, 'selector', e.target.value)}
                  style={{flex: 2}}
                />
                <button 
                  onClick={() => removeField(index)}
                  style={{background: 'rgba(239, 68, 68, 0.2)', border: 'none', color: '#ef4444', borderRadius: '0.5rem', padding: '0.5rem', cursor: 'pointer'}}
                >
                  ✕
                </button>
              </div>
            ))}
            <button 
              onClick={addField}
              style={{background: 'var(--border)', border: 'none', color: 'var(--text)', borderRadius: '0.5rem', padding: '0.5rem 1rem', marginTop: '0.5rem', cursor: 'pointer', fontSize: '0.8rem'}}
            >
              + Add Field
            </button>
          </div>

          <div style={{marginTop: '2rem'}}>
            <button className="btn" onClick={handleExtract} disabled={loading}>
              {loading ? 'Processing...' : 'Run Extraction'}
            </button>
          </div>
        </div>

        <div className="card">
          <label>Results / Logs</label>
          <div className="results-area">
            {loading && <div className="pulse">Waiting for Selenium driver to initialize...</div>}
            {error && <div style={{color: '#ef4444'}}>Error: {error}</div>}
            {result ? (
              <pre>{JSON.stringify(result, null, 2)}</pre>
            ) : (
              !loading && <div style={{color: '#475569'}}>// Results will appear here...</div>
            )}
          </div>
          {result && (
            <div style={{marginTop: '1rem'}}>
              <span className="badge badge-success">Status: {result.status}</span>
              <span style={{fontSize: '0.8rem', color: 'var(--text-dim)'}}>Extraction complete</span>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

export default App
