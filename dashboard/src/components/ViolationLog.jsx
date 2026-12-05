import { HUB } from '../hub.js'

export default function ViolationLog({ bundle }) {
  const list = bundle?.violations || []
  const total = bundle?.violation_total || 0
  return (
    <div>
      <h2>Red-light violations ({total})</h2>
      <p className="small">From Lens 1. These never go to the signal optimizer.</p>
      {list.length === 0 && <p className="empty">None yet.</p>}
      <ul className="violations">
        {list.map((v) => (
          <li key={v.id}>
            <a href={`${HUB}/evidence/${v.photo}`} target="_blank" rel="noreferrer">
              <img src={`${HUB}/evidence/${v.photo}`} alt={`Violation ${v.id}`} />
            </a>
            <div>
              <strong>#{v.id}</strong> {v.approach} arm, toy car {v.track}
              <div className="small">{new Date(v.t * 1000).toLocaleTimeString()}</div>
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}
