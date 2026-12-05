const MODE_TEXT = {
  AUTO: 'Automatic (TwinLens)',
  FIXED: 'Fixed-time plan',
  FB: 'Fallback: laptop lost, fixed-time',
  MANUAL: 'Manual: button pressed',
  FAULT: 'FAULT: all red',
}

function Dot({ age, label }) {
  // green if we heard from it in the last 2 s
  const ok = age !== null && age !== undefined && age < 2
  return (
    <span className="health">
      <span className={ok ? 'dot ok' : 'dot bad'} />
      {label}
    </span>
  )
}

export default function StatusBar({ bundle, connected }) {
  const mode = bundle?.signal?.mode
  const h = bundle?.health || {}
  return (
    <header className="status">
      <div className="brand">
        <strong>TwinLens</strong> city dashboard
      </div>
      <div className={`mode mode-${(mode || 'none').toLowerCase()}`}>
        {mode ? MODE_TEXT[mode] || mode : 'No signal data'}
        {bundle?.signal?.source === 'model' && ' (no Arduino)'}
      </div>
      <div className="healths">
        <Dot age={connected ? 0 : null} label="Hub" />
        <Dot age={h.signal_age_s} label="Lights" />
        <Dot age={h.flow_age_s} label="Lens 2" />
        <Dot age={h.enforcement_age_s} label="Lens 1" />
      </div>
    </header>
  )
}
