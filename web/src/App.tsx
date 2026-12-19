import { useEffect, useState } from 'react'
import './App.css'

type BackendHealth = {
  ok: boolean
  name: string
  service: string
  provider: string
}

function App() {
  const [health, setHealth] = useState<BackendHealth | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    fetch('http://127.0.0.1:8000/health')
      .then((res) => {
        if (!res.ok) throw new Error(`Backend returned ${res.status}`)
        return res.json() as Promise<BackendHealth>
      })
      .then(setHealth)
      .catch((err) => setError(String(err)))
  }, [])

  return (
    <main className="shell">
      <div className="stage" aria-hidden="true">
        <div className="halo" />
        <div className="avatar-placeholder">
          <span>LISA</span>
        </div>
        <div className="projection" />
      </div>

      <header className="topbar">
        <div className="brand">◉ Lisa</div>
        <div className="state">Desktop companion · Phase 1</div>
      </header>

      <section className="panel">
        <h1>Foundation check</h1>
        <p>Backend status:</p>
        {error ? <p className="error">Not connected: {error}</p> : null}
        {health ? (
          <pre>{JSON.stringify(health, null, 2)}</pre>
        ) : (
          <p className="muted">Checking http://127.0.0.1:8000/health ...</p>
        )}
      </section>
    </main>
  )
}

export default App
