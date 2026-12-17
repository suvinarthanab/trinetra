import { useEffect, useMemo, useState } from 'react'
import { Canvas } from '@react-three/fiber'
import { OrbitControls, RoundedBox, Text } from '@react-three/drei'
import { motion } from 'framer-motion'
import './App.css'

type CaseItem = {
  id: number
  title: string
  description: string
  difficulty: string
  estimated_duration: number
  status: string
}

type RoomProps = { fallback?: boolean }

function EvidenceHotspot({ position, label, onClick }: { position: [number, number, number]; label: string; onClick: () => void }) {
  return (
    <RoundedBox args={[0.34, 0.34, 0.34]} position={position} radius={0.06} onClick={onClick}>
      <meshStandardMaterial color="#00B4FF" emissive="#00B4FF" emissiveIntensity={0.7} />
      <Text position={[0, -0.55, 0]} fontSize={0.11} color="#d8f5ff" anchorX="center">
        {label}
      </Text>
    </RoundedBox>
  )
}

function Room({ fallback = false }: RoomProps) {
  const [selected, setSelected] = useState('')
  return (
    <div className="room">
      {fallback ? (
        <div className="fallback-map" role="application" aria-label="Interactive 2D investigation map">
          <div className="room-grid">
            {['Evidence Cabinet', 'Exhibit Terminal', 'Relay Desk'].map((label) => (
              <button key={label} className="hotspot-2d" onClick={() => setSelected(label)}>
                <span className="hotspot-dot" />{label}
              </button>
            ))}
          </div>
          {selected && <div className="selection-toast">Selected: {selected}</div>}
        </div>
      ) : (
        <Canvas camera={{ position: [4, 3, 6], fov: 48 }} fallback={<div>2D fallback unavailable</div>}>
          <color attach="background" args={['#05070F']} />
          <ambientLight intensity={0.7} />
          <pointLight position={[4, 5, 4]} intensity={18} color="#00B4FF" />
          <mesh position={[0, -0.2, 0]}>
            <boxGeometry args={[7, 0.12, 5]} />
            <meshStandardMaterial color="#0A0A0C" metalness={0.7} roughness={0.25} />
          </mesh>
          <EvidenceHotspot position={[-1.8, 1, 0]} label="Evidence Cabinet" onClick={() => setSelected('Evidence Cabinet')} />
          <EvidenceHotspot position={[1.8, 1, 0]} label="Exhibit Terminal" onClick={() => setSelected('Exhibit Terminal')} />
          <Text position={[0, 2.1, -1.8]} fontSize={0.16} color="#00B4FF">ARCHIVE LABORATORY</Text>
          <OrbitControls makeDefault minDistance={4} maxDistance={9} enablePan={false} />
        </Canvas>
      )}
      {selected && <div className="room-inspector"><strong>Inspection panel</strong><span>{selected}</span><button onClick={() => setSelected('')}>Close</button></div>}
    </div>
  )
}

const sampleCases: CaseItem[] = [{
  id: 1,
  title: 'The Vanishing Signal',
  description: 'A fictional relay archive loses a critical record before midnight.',
  difficulty: 'Medium',
  estimated_duration: 45,
  status: 'Published',
}]

function App() {
  const [cases, setCases] = useState<CaseItem[]>(sampleCases)
  const [activeCase, setActiveCase] = useState<CaseItem | null>(null)
  const [panel, setPanel] = useState('Locker')
  const [fallback, setFallback] = useState(false)
  const [guidelinesAck, setGuidelinesAck] = useState(false)
  const [timer, setTimer] = useState(45 * 60)

  useEffect(() => {
    fetch('/api/v1/cases')
      .then((response) => response.ok ? response.json() : null)
      .then((data) => data?.cases?.length ? setCases(data.cases) : undefined)
      .catch(() => undefined)
  }, [])

  useEffect(() => {
    const canvas = document.createElement('canvas')
    const gl = canvas.getContext('webgl2') || canvas.getContext('webgl')
    if (!gl) setFallback(true)
  }, [])

  useEffect(() => {
    if (!activeCase) return
    const id = window.setInterval(() => setTimer((value) => Math.max(0, value - 1)), 1000)
    return () => window.clearInterval(id)
  }, [activeCase])

  const time = useMemo(() => `${String(Math.floor(timer / 60)).padStart(2, '0')}:${String(timer % 60).padStart(2, '0')}`, [timer])

  if (!activeCase) {
    return (
      <main className="app-shell">
        <header className="topbar">
          <div className="brand"><span className="brand-mark">T</span><div><strong>TRINETRA</strong><small>DIGITAL FORENSICS LAB</small></div></div>
          <div className="top-actions"><span className="simulation-badge">Fictional Simulation</span><button className="avatar">IV</button></div>
        </header>
        <section className="catalogue">
          <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }}>
            <p className="eyebrow">INVESTIGATION CATALOGUE</p>
            <h1>Choose a case</h1>
          </motion.div>
          <div className="case-grid">
            {cases.map((item) => (
              <motion.article className="case-card" key={item.id} whileHover={{ y: -4 }}>
                <div className="case-index">{String(item.id).padStart(2, '0')}</div>
                <span className="difficulty">{item.difficulty}</span>
                <h2>{item.title}</h2>
                <p>{item.description}</p>
                <div className="case-meta"><span>{item.estimated_duration} min</span><span>1–4 investigators</span></div>
                <button onClick={() => setActiveCase(item)}>Start investigation</button>
              </motion.article>
            ))}
          </div>
        </section>
      </main>
    )
  }

  return (
    <main className="investigation-shell">
      <header className="investigation-header">
        <button className="back" onClick={() => setActiveCase(null)}>← CASES</button>
        <div><span className="eyebrow">ACTIVE CASE</span><h1>{activeCase.title}</h1></div>
        <div className="header-status"><span className="simulation-badge">Fictional Simulation</span><span className="timer">{time}</span></div>
      </header>
      <aside className="side-dock" aria-label="Investigation tools">
        {['Locker', 'Timeline', 'Suspects', 'Puzzles', 'Report'].map((name) => (
          <button key={name} className={panel === name ? 'active' : ''} onClick={() => setPanel(name)}>
            <span>{name === 'Locker' ? '◈' : name === 'Timeline' ? '⌁' : name === 'Suspects' ? '◎' : name === 'Puzzles' ? '◇' : '▤'}</span>
            {name}
          </button>
        ))}
      </aside>
      <section className="workspace">
        <Room fallback={fallback} />
        {!guidelinesAck && (
          <motion.div className="briefing-modal" initial={{ opacity: 0 }} animate={{ opacity: 1 }} role="dialog" aria-modal="true" aria-label="Case guidelines">
            <span className="simulation-badge">Fictional Simulation</span>
            <p className="eyebrow">CASE BRIEFING</p>
            <h2>The Vanishing Signal</h2>
            <p>A fictional relay archive lost a critical record. Reconstruct the event, identify the culprit, and submit a structured report.</p>
            <ul><li>Collect evidence from hotspots and devices.</li><li>Hints reveal progressively and may reduce points.</li><li>All environments and records are simulated.</li></ul>
            <button onClick={() => setGuidelinesAck(true)}>Acknowledge and begin</button>
          </motion.div>
        )}
      </section>
      <aside className="context-panel">
        <div className="panel-head"><span>{panel}</span><button aria-label="Close panel">×</button></div>
        {panel === 'Locker' && <div className="empty-panel"><span>◈</span><h3>Evidence Locker</h3><p>Collected artifacts appear here with search, tags and notes.</p></div>}
        {panel === 'Timeline' && <TimelinePanel />}
        {panel === 'Suspects' && <SuspectsPanel />}
        {panel === 'Puzzles' && <PuzzlesPanel />}
        {panel === 'Report' && <ReportPanel />}
      </aside>
    </main>
  )
}

function TimelinePanel() {
  const [events, setEvents] = useState<string[]>([])
  return <div className="panel-content"><h3>Shared timeline</h3>{events.length === 0 && <p className="muted">No events recorded.</p>}<button onClick={() => setEvents([...events, '22:41 — Archive cabinet opened'])}>Add event</button></div>
}

function SuspectsPanel() {
  return <div className="panel-content"><h3>Suspect analysis</h3><article><strong>Mira Vale</strong><p>Archive Keeper</p></article><article><strong>Orin Moss</strong><p>Signal Operator</p></article></div>
}

function PuzzlesPanel() {
  const [answer, setAnswer] = useState('')
  const [result, setResult] = useState('')
  return <div className="panel-content"><h3>Relay Pattern</h3><p>Enter the fictional code shown on the evidence cabinet.</p><input value={answer} onChange={(event) => setAnswer(event.target.value)} aria-label="Puzzle answer" /><button onClick={() => setResult(answer.trim().toLowerCase() === '4-trinetra' ? 'Correct' : 'Incorrect')}>Submit</button>{result && <strong className={result === 'Correct' ? 'success' : 'danger'}>{result}</strong>}</div>
}

function ReportPanel() {
  return <div className="panel-content"><h3>Final report</h3><textarea aria-label="Investigation summary" placeholder="Summary" /><textarea aria-label="Recommendations" placeholder="Recommendations" /><button>Save draft</button></div>
}

export default App
