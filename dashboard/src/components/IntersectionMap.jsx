const LAMP = { G: '#1f9d4c', Y: '#e0a800', R: '#d62f2f' }

// Top view of our board: E-W main road across, N-S side road down the middle.
// Queue bars grow back from each stop line, scaled from queue_cm.
const CM_TO_PX = 4 // the board's 30 cm approaches become about 120 px

function Head({ x, y, lamp }) {
  return (
    <g>
      <rect x={x - 9} y={y - 9} width={18} height={18} rx={4} fill="#222" />
      <circle cx={x} cy={y} r={6} fill={LAMP[lamp] || '#555'} />
    </g>
  )
}

export default function IntersectionMap({ bundle }) {
  const s = bundle?.signal
  const a = bundle?.flow?.approaches || {}
  const q = (k) => Math.min((a[k]?.queue_cm || 0) * CM_TO_PX, 150)
  const label = (k) => (a[k] ? `${a[k].count} car${a[k].count === 1 ? '' : 's'} · ${a[k].max_wait_s.toFixed(0)} s` : '–')
  const ns = s?.ns
  const ew = s?.ew
  const watched = bundle?.watched_approach || 'W'

  return (
    <svg viewBox="0 0 400 300" className="map" role="img" aria-label="Live view of the intersection">
      <rect x="0" y="0" width="400" height="300" fill="#eef1ec" />
      {/* roads */}
      <rect x="0" y="120" width="400" height="60" fill="#4a4f55" />
      <rect x="170" y="0" width="60" height="300" fill="#4a4f55" />
      <line x1="0" y1="150" x2="170" y2="150" stroke="#f2d16b" strokeDasharray="8 6" />
      <line x1="230" y1="150" x2="400" y2="150" stroke="#f2d16b" strokeDasharray="8 6" />
      <line x1="200" y1="0" x2="200" y2="120" stroke="#f2d16b" strokeDasharray="8 6" />
      <line x1="200" y1="180" x2="200" y2="300" stroke="#f2d16b" strokeDasharray="8 6" />
      {/* stop lines */}
      <line x1="160" y1="150" x2="160" y2="180" stroke="#fff" strokeWidth="3" />
      <line x1="240" y1="120" x2="240" y2="150" stroke="#fff" strokeWidth="3" />
      <line x1="170" y1="110" x2="200" y2="110" stroke="#fff" strokeWidth="3" />
      <line x1="200" y1="190" x2="230" y2="190" stroke="#fff" strokeWidth="3" />
      {/* queues: W arm queues in the south lane going left from x=160, and so on */}
      <rect x={160 - q('W')} y="155" width={q('W')} height="20" fill="#5b8def" opacity="0.85" />
      <rect x="240" y="125" width={q('E')} height="20" fill="#5b8def" opacity="0.85" />
      <rect x="175" y={110 - q('N')} width="20" height={q('N')} fill="#5b8def" opacity="0.85" />
      <rect x="205" y="190" width="20" height={q('S')} fill="#5b8def" opacity="0.85" />
      {/* both signal heads sit on the NE corner, as on the model */}
      <Head x={250} y={102} lamp={ew} />
      <Head x={270} y={102} lamp={ns} />
      <text x="248" y="84" className="map-note">EW</text>
      <text x="268" y="84" className="map-note">NS</text>
      {/* labels */}
      <text x="8" y="112" className="map-label">W arm: {label('W')}</text>
      <text x="392" y="196" className="map-label" textAnchor="end">E arm: {label('E')}</text>
      <text x="238" y="20" className="map-label">N arm: {label('N')}</text>
      <text x="238" y="290" className="map-label">S arm: {label('S')}</text>
      <text x="8" y="200" className="map-note">Lens 1 watches the {watched} arm</text>
    </svg>
  )
}
