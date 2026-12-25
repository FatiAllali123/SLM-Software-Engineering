interface ScenarioPickerProps {
  options: { id: string; label: string }[]
  selectedId: string
  onSelect: (id: string) => void
}

export function ScenarioPicker({ options, selectedId, onSelect }: ScenarioPickerProps) {
  return (
    <div>
      <p className="field-label">Exemples de démonstration</p>
      <div className="scenario-row">
        {options.map((option) => (
          <button
            key={option.id}
            type="button"
            className={`scenario-chip${option.id === selectedId ? ' active' : ''}`}
            onClick={() => onSelect(option.id)}
          >
            {option.label}
          </button>
        ))}
      </div>
    </div>
  )
}
