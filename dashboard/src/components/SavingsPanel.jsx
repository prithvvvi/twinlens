function fmt(n, digits = 1) {
  return n === undefined || n === null ? '–' : Number(n).toFixed(digits)
}

export default function SavingsPanel({ bundle }) {
  const m = bundle?.metrics
  const c = bundle?.comparison
  return (
    <div>
      <h2>Idling and emissions <span className="tag">modelled</span></h2>
      <div className="stats">
        <div>
          <div className="big">{fmt(m?.vehicle_idle_s, 0)}</div>
          <div className="small">vehicle-seconds of idling this run ({m?.run === 'fixed' ? 'fixed-time baseline' : 'TwinLens'})</div>
        </div>
        <div>
          <div className="big">{fmt(m?.fuel_ml)}</div>
          <div className="small">mL of fuel, if these were real 3 L cars</div>
        </div>
        <div>
          <div className="big">{fmt(m?.co2_g)}</div>
          <div className="small">g of CO2</div>
        </div>
      </div>

      {c ? (
        <div className="compare">
          <h3>Same traffic, fixed-time vs TwinLens (simulation)</h3>
          <p className="small">{c.label}. {Math.round(c.duration_s / 60)} min, average of {c.runs} runs.</p>
          <table>
            <thead>
              <tr><th></th><th>Fixed-time</th><th>TwinLens</th></tr>
            </thead>
            <tbody>
              <tr><td>Average wait per car</td><td>{c.fixed.avg_wait_s} s</td><td>{c.twinlens.avg_wait_s} s</td></tr>
              <tr><td>Idling</td><td>{c.fixed.vehicle_idle_h} veh-h</td><td>{c.twinlens.vehicle_idle_h} veh-h</td></tr>
              <tr><td>Idle fuel</td><td>{c.fixed.fuel_l} L</td><td>{c.twinlens.fuel_l} L</td></tr>
              <tr><td>CO2</td><td>{c.fixed.co2_kg} kg</td><td>{c.twinlens.co2_kg} kg</td></tr>
            </tbody>
          </table>
          <p className="headline">
            {c.idle_cut_percent}% less idling, {c.co2_saved_kg} kg CO2 saved
          </p>
          <p className="small">{c.note}</p>
        </div>
      ) : (
        <p className="small">Run <code>python -m sim.compare</code> to add the fixed-time comparison.</p>
      )}
    </div>
  )
}
