import { useCallback, useEffect, useState } from 'react'
import type { EmotionCue } from '../features/emotion/emotionWorker'
import './CompanionDrawer.css'

const API_BASE = 'http://127.0.0.1:8000'

type MemoryItem = {
  id: string
  category: string
  content: string
  source: string
  updated_at: string
}

type ToolInfo = {
  name: string
  description: string
  risk: 'low' | 'medium' | 'high'
  requires_approval: boolean
}

type PendingApproval = {
  id: string
  tool: string
  risk: string
  args: Record<string, unknown>
  created_at: string
}

type AuditEntry = {
  id: number
  at: string
  tool: string
  risk: string
  status: string
  summary: string
}

type CompanionDrawerProps = {
  openTab: 'memory' | 'tools' | 'privacy' | null
  onClose: () => void
  onTabChange: (tab: 'memory' | 'tools' | 'privacy') => void
  cameraEnabled: boolean
  cameraCue: EmotionCue | null
  cameraError: string | null
  onToggleCamera: () => void
  onHardStopCamera: () => void
}

export function CompanionDrawer({
  openTab,
  onClose,
  onTabChange,
  cameraEnabled,
  cameraCue,
  cameraError,
  onToggleCamera,
  onHardStopCamera,
}: CompanionDrawerProps) {
  const [memories, setMemories] = useState<MemoryItem[]>([])
  const [memoryQuery, setMemoryQuery] = useState('')
  const [newMemory, setNewMemory] = useState('')
  const [newCategory, setNewCategory] = useState('note')
  const [memoryNotice, setMemoryNotice] = useState<string | null>(null)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [editingText, setEditingText] = useState('')

  const [tools, setTools] = useState<ToolInfo[]>([])
  const [approvals, setApprovals] = useState<PendingApproval[]>([])
  const [auditEntries, setAuditEntries] = useState<AuditEntry[]>([])
  const [toolOutput, setToolOutput] = useState<string | null>(null)
  const [writePath, setWritePath] = useState('notes.txt')
  const [writeContent, setWriteContent] = useState('')

  const loadMemories = useCallback(async (q?: string) => {
    try {
      const qs = q ? `?q=${encodeURIComponent(q)}` : ''
      const res = await fetch(`${API_BASE}/api/memories${qs}`)
      if (!res.ok) return
      const data = (await res.json()) as { memories: MemoryItem[] }
      setMemories(data.memories)
    } catch {
      setMemoryNotice('Backend offline.')
    }
  }, [])

  const loadToolsAndAudit = useCallback(async () => {
    try {
      const [tRes, aRes, logRes] = await Promise.all([
        fetch(`${API_BASE}/api/tools`),
        fetch(`${API_BASE}/api/tools/approvals`),
        fetch(`${API_BASE}/api/audit?limit=40`),
      ])
      if (tRes.ok) {
        const data = (await tRes.json()) as { tools: ToolInfo[] }
        setTools(data.tools)
      }
      if (aRes.ok) {
        const data = (await aRes.json()) as { approvals: PendingApproval[] }
        setApprovals(data.approvals)
      }
      if (logRes.ok) {
        const data = (await logRes.json()) as { entries: AuditEntry[] }
        setAuditEntries(data.entries)
      }
    } catch {
      setToolOutput('Backend offline.')
    }
  }, [])

  useEffect(() => {
    let active = true
    if (openTab === 'memory') {
      const qs = memoryQuery ? `?q=${encodeURIComponent(memoryQuery)}` : ''
      fetch(`${API_BASE}/api/memories${qs}`)
        .then((res) => (res.ok ? (res.json() as Promise<{ memories: MemoryItem[] }>) : null))
        .then((data) => {
          if (active && data) setMemories(data.memories)
        })
        .catch(() => {
          if (active) setMemoryNotice('Backend offline.')
        })
    } else if (openTab === 'tools') {
      Promise.all([
        fetch(`${API_BASE}/api/tools`).then((r) =>
          r.ok ? (r.json() as Promise<{ tools: ToolInfo[] }>) : null,
        ),
        fetch(`${API_BASE}/api/tools/approvals`).then((r) =>
          r.ok ? (r.json() as Promise<{ approvals: PendingApproval[] }>) : null,
        ),
        fetch(`${API_BASE}/api/audit?limit=40`).then((r) =>
          r.ok ? (r.json() as Promise<{ entries: AuditEntry[] }>) : null,
        ),
      ])
        .then(([tData, aData, logData]) => {
          if (!active) return
          if (tData) setTools(tData.tools)
          if (aData) setApprovals(aData.approvals)
          if (logData) setAuditEntries(logData.entries)
        })
        .catch(() => {
          if (active) setToolOutput('Backend offline.')
        })
    }
    return () => {
      active = false
    }
  }, [openTab, memoryQuery])

  if (!openTab) return null

  async function addMemory() {
    if (!newMemory.trim()) return
    const res = await fetch(`${API_BASE}/api/memories`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ content: newMemory, category: newCategory }),
    })
    if (res.ok) {
      const data = (await res.json()) as { redacted?: boolean }
      setNewMemory('')
      setMemoryNotice(data.redacted ? 'Saved with sensitive text redacted.' : 'Memory saved.')
      await loadMemories(memoryQuery)
    }
  }

  async function saveEdit(id: string) {
    if (!editingText.trim()) return
    const res = await fetch(`${API_BASE}/api/memories/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ content: editingText }),
    })
    if (res.ok) {
      setEditingId(null)
      await loadMemories(memoryQuery)
    }
  }

  async function deleteMemory(id: string) {
    await fetch(`${API_BASE}/api/memories/${encodeURIComponent(id)}`, { method: 'DELETE' })
    await loadMemories(memoryQuery)
  }

  async function forgetMatching() {
    if (!memoryQuery.trim()) return
    const res = await fetch(`${API_BASE}/api/memories/forget`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query: memoryQuery }),
    })
    if (res.ok) {
      const data = (await res.json()) as { removed: number }
      setMemoryNotice(`Forgot ${data.removed} matching memor${data.removed === 1 ? 'y' : 'ies'}.`)
      setMemoryQuery('')
      await loadMemories('')
    }
  }

  async function exportMemories() {
    const res = await fetch(`${API_BASE}/api/memories/export`)
    if (!res.ok) return
    const data = await res.json()
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = 'lisa-memory-export.json'
    link.click()
    URL.revokeObjectURL(url)
  }

  async function runTool(name: string, args: Record<string, unknown>) {
    const res = await fetch(`${API_BASE}/api/tools/execute`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, args }),
    })
    const data = await res.json()
    setToolOutput(JSON.stringify(data, null, 2))
    await loadToolsAndAudit()
  }

  async function handleApproval(id: string, action: 'approve' | 'reject') {
    const res = await fetch(`${API_BASE}/api/tools/approvals/${encodeURIComponent(id)}/${action}`, {
      method: 'POST',
    })
    const data = await res.json()
    setToolOutput(JSON.stringify(data, null, 2))
    await loadToolsAndAudit()
  }

  async function globalStop() {
    const res = await fetch(`${API_BASE}/api/tools/stop`, { method: 'POST' })
    const data = await res.json()
    setToolOutput(`Global stop triggered: ${JSON.stringify(data)}`)
    await loadToolsAndAudit()
  }

  return (
    <aside className="companion-drawer" aria-label="Lisa companion settings">
      <div className="drawer-header">
        <div className="drawer-tabs">
          <button
            type="button"
            className={openTab === 'memory' ? 'active' : ''}
            onClick={() => onTabChange('memory')}
          >
            Memory
          </button>
          <button
            type="button"
            className={openTab === 'tools' ? 'active' : ''}
            onClick={() => onTabChange('tools')}
          >
            Tools &amp; Audit
          </button>
          <button
            type="button"
            className={openTab === 'privacy' ? 'active' : ''}
            onClick={() => onTabChange('privacy')}
          >
            Privacy
          </button>
        </div>
        <button type="button" className="drawer-close" onClick={onClose} aria-label="Close drawer">
          ×
        </button>
      </div>

      {openTab === 'memory' ? (
        <div className="drawer-body">
          <div className="drawer-row">
            <input
              value={memoryQuery}
              onChange={(e) => setMemoryQuery(e.target.value)}
              placeholder="Search or forget matching..."
            />
            <button type="button" onClick={() => void forgetMatching()} disabled={!memoryQuery.trim()}>
              Forget
            </button>
            <button type="button" onClick={() => void exportMemories()}>
              Export
            </button>
          </div>

          <div className="drawer-row">
            <select value={newCategory} onChange={(e) => setNewCategory(e.target.value)}>
              <option value="note">note</option>
              <option value="profile">profile</option>
              <option value="preference">preference</option>
              <option value="project">project</option>
            </select>
            <input
              value={newMemory}
              onChange={(e) => setNewMemory(e.target.value)}
              placeholder="Add a memory..."
            />
            <button type="button" onClick={() => void addMemory()} disabled={!newMemory.trim()}>
              Save
            </button>
          </div>
          {memoryNotice ? <p className="drawer-note">{memoryNotice}</p> : null}

          <div className="drawer-list">
            {memories.length === 0 ? (
              <p className="drawer-empty">No saved memories yet.</p>
            ) : (
              memories.map((item) => (
                <div key={item.id} className="drawer-card">
                  <div className="drawer-card-top">
                    <span className="pill">{item.category}</span>
                    <span className="drawer-meta">{item.source}</span>
                  </div>
                  {editingId === item.id ? (
                    <div className="drawer-row">
                      <input
                        value={editingText}
                        onChange={(e) => setEditingText(e.target.value)}
                      />
                      <button type="button" onClick={() => void saveEdit(item.id)}>
                        Save
                      </button>
                      <button type="button" onClick={() => setEditingId(null)}>
                        Cancel
                      </button>
                    </div>
                  ) : (
                    <p>{item.content}</p>
                  )}
                  <div className="drawer-actions">
                    <button
                      type="button"
                      onClick={() => {
                        setEditingId(item.id)
                        setEditingText(item.content)
                      }}
                    >
                      Edit
                    </button>
                    <button type="button" className="danger" onClick={() => void deleteMemory(item.id)}>
                      Delete
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      ) : null}

      {openTab === 'tools' ? (
        <div className="drawer-body">
          <div className="drawer-row">
            <button type="button" onClick={() => void runTool('workspace_list', { path: '.' })}>
              List workspace
            </button>
            <button type="button" className="danger" onClick={() => void globalStop()}>
              Global Stop
            </button>
          </div>

          <div className="drawer-row">
            <input
              value={writePath}
              onChange={(e) => setWritePath(e.target.value)}
              placeholder="notes.txt"
            />
            <input
              value={writeContent}
              onChange={(e) => setWriteContent(e.target.value)}
              placeholder="Content (asks approval)..."
            />
            <button
              type="button"
              onClick={() => void runTool('workspace_write', { path: writePath, content: writeContent })}
              disabled={!writePath.trim()}
            >
              Request write
            </button>
          </div>

          {approvals.length > 0 ? (
            <div className="drawer-section">
              <h3>Pending Approvals</h3>
              {approvals.map((req) => (
                <div key={req.id} className="drawer-card approval">
                  <div className="drawer-card-top">
                    <strong>{req.tool}</strong>
                    <span className="pill warn">{req.risk} risk</span>
                  </div>
                  <pre className="drawer-pre">{JSON.stringify(req.args, null, 2)}</pre>
                  <div className="drawer-actions">
                    <button type="button" onClick={() => void handleApproval(req.id, 'approve')}>
                      Approve
                    </button>
                    <button type="button" className="danger" onClick={() => void handleApproval(req.id, 'reject')}>
                      Reject
                    </button>
                  </div>
                </div>
              ))}
            </div>
          ) : null}

          {toolOutput ? <pre className="drawer-pre">{toolOutput}</pre> : null}

          <div className="drawer-section">
            <h3>Registered Tools (default-deny)</h3>
            {tools.map((tool) => (
              <div key={tool.name} className="drawer-card">
                <div className="drawer-card-top">
                  <strong>{tool.name}</strong>
                  <span className="pill">{tool.risk}</span>
                </div>
                <p className="drawer-meta">{tool.description}</p>
              </div>
            ))}
          </div>

          <div className="drawer-section">
            <h3>Audit Log</h3>
            <div className="drawer-list">
              {auditEntries.length === 0 ? (
                <p className="drawer-empty">No tool events yet.</p>
              ) : (
                auditEntries.map((entry) => (
                  <div key={entry.id} className="drawer-card">
                    <div className="drawer-card-top">
                      <strong>{entry.tool}</strong>
                      <span className="pill">{entry.status}</span>
                    </div>
                    <p className="drawer-meta">{entry.summary}</p>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      ) : null}

      {openTab === 'privacy' ? (
        <div className="drawer-body">
          <div className="drawer-card">
            <div className="drawer-card-top">
              <strong>On-Device Visual Awareness</strong>
              <span className={`pill ${cameraEnabled ? 'live' : ''}`}>
                {cameraEnabled ? 'camera on' : 'camera off'}
              </span>
            </div>
            <p className="drawer-meta">
              Opt-in only. Coarse brightness &amp; motion cues run locally inside a Web Worker.
              No raw video frames ever leave your device, and confidence is capped so Lisa asks
              gently instead of assuming emotions.
            </p>
            <div className="drawer-actions">
              <button type="button" onClick={onToggleCamera}>
                {cameraEnabled ? 'Disable camera' : 'Enable camera'}
              </button>
              <button type="button" className="danger" onClick={onHardStopCamera} disabled={!cameraEnabled}>
                Hard stop
              </button>
            </div>
            {cameraError ? <p className="drawer-note">{cameraError}</p> : null}
            {cameraEnabled && cameraCue ? (
              <p className="drawer-note">
                Cue: <strong>{cameraCue.label}</strong> (conf {cameraCue.confidence}, motion{' '}
                {cameraCue.motion}, light {cameraCue.brightness})
              </p>
            ) : null}
          </div>
        </div>
      ) : null}
    </aside>
  )
}
