import { useEffect, useRef, useState } from 'react'
import { useHub } from './hub.js'
import IntersectionMap from './components/IntersectionMap.jsx'
import QueueChart from './components/QueueChart.jsx'
import ViolationLog from './components/ViolationLog.jsx'
import SavingsPanel from './components/SavingsPanel.jsx'
import StatusBar from './components/StatusBar.jsx'

const HISTORY_SECONDS = 90

export default function App() {
  const { bundle, connected } = useHub()
  const [history, setHistory] = useState([])
  const lastSample = useRef(0)

  // keep one sample per second for the chart
  useEffect(() => {
    if (!bundle || !bundle.flow) return
    if (bundle.t - lastSample.current < 1) return
    lastSample.current = bundle.t
    const a = bundle.flow.approaches
    const sample = { t: bundle.t }
    for (const k of ['N', 'E', 'S', 'W']) sample[k] = a[k] ? a[k].count : 0
    setHistory((h) => [...h, sample].filter((s) => bundle.t - s.t <= HISTORY_SECONDS))
  }, [bundle])

  return (
    <div className="page">
      <StatusBar bundle={bundle} connected={connected} />
      <main className="grid">
        <section className="card map-card">
          <h2>Live intersection</h2>
          <IntersectionMap bundle={bundle} />
          <p className="reason">
            <span className="label">Why the lights are doing this:</span>{' '}
            {bundle?.signal?.reason || 'waiting for the controller'}
          </p>
        </section>
        <section className="card">
          <SavingsPanel bundle={bundle} />
        </section>
        <section className="card">
          <h2>Cars waiting, last {HISTORY_SECONDS} s</h2>
          <QueueChart history={history} />
        </section>
        <section className="card">
          <ViolationLog bundle={bundle} />
        </section>
      </main>
      <footer>
        Miniature demo with toy cars. Lens 2 sends the optimizer counts only; Lens 1 evidence
        stays on this laptop. Fuel and CO2 figures are modelled with NRCan factors, not measured.
      </footer>
    </div>
  )
}
