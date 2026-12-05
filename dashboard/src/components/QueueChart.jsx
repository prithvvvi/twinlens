import { useEffect, useRef } from 'react'
import {
  Chart, LineController, LineElement, PointElement, LinearScale, CategoryScale, Legend, Tooltip,
} from 'chart.js'

Chart.register(LineController, LineElement, PointElement, LinearScale, CategoryScale, Legend, Tooltip)

const SERIES = [
  { key: 'W', label: 'W arm (main road)', color: '#2f6fe4' },
  { key: 'E', label: 'E arm (main road)', color: '#14a3a3' },
  { key: 'N', label: 'N arm (side road)', color: '#d9822b' },
  { key: 'S', label: 'S arm (side road)', color: '#9b59b6' },
]

export default function QueueChart({ history }) {
  const canvas = useRef(null)
  const chart = useRef(null)

  useEffect(() => {
    chart.current = new Chart(canvas.current, {
      type: 'line',
      data: {
        labels: [],
        datasets: SERIES.map((s) => ({
          label: s.label, data: [], borderColor: s.color, backgroundColor: s.color,
          pointRadius: 0, borderWidth: 2, tension: 0.2,
        })),
      },
      options: {
        animation: false,
        maintainAspectRatio: false,
        scales: {
          y: { beginAtZero: true, ticks: { precision: 0 }, title: { display: true, text: 'cars waiting' } },
          x: { title: { display: true, text: 'seconds ago' } },
        },
        plugins: { legend: { position: 'bottom' } },
      },
    })
    return () => chart.current.destroy()
  }, [])

  useEffect(() => {
    if (!chart.current || history.length === 0) return
    const last = history[history.length - 1].t
    chart.current.data.labels = history.map((s) => Math.round(last - s.t))
    SERIES.forEach((s, i) => {
      chart.current.data.datasets[i].data = history.map((h) => h[s.key])
    })
    chart.current.update('none')
  }, [history])

  return (
    <div className="chart-box">
      <canvas ref={canvas} />
    </div>
  )
}
