export interface BarDatum {
  label: string
  value: number
}

/**
 * Diagramme en barres horizontales en SVG, sans bibliothèque.
 * Tous les textes passent par React (échappés) : aucune valeur du serveur n'est interprétée comme du HTML.
 */
export function BarChart({ data, title, unit = '' }: { data: BarDatum[]; title: string; unit?: string }) {
  if (data.length === 0) return <p className="empty-state">Aucune donnée pour l'instant.</p>
  const max = Math.max(...data.map((d) => d.value), 1)
  const rowHeight = 30
  const labelWidth = 150
  const barArea = 300
  const height = data.length * rowHeight + 8
  return (
    <svg
      role="img"
      aria-label={title}
      viewBox={`0 0 ${labelWidth + barArea + 70} ${height}`}
      width="100%"
      style={{ maxWidth: 560 }}
    >
      <title>{title}</title>
      {data.map((d, i) => {
        const y = i * rowHeight + 4
        const width = Math.max(2, Math.round((d.value / max) * barArea))
        return (
          <g key={`${d.label}-${i}`}>
            <text x={0} y={y + 17} fontSize={12.5} fill="currentColor">
              {d.label.length > 22 ? `${d.label.slice(0, 21)}…` : d.label}
            </text>
            <rect x={labelWidth} y={y + 4} width={width} height={16} rx={3} fill="var(--accent, #c96442)" />
            <text x={labelWidth + width + 8} y={y + 17} fontSize={12.5} fill="currentColor">
              {d.value}
              {unit}
            </text>
          </g>
        )
      })}
    </svg>
  )
}
