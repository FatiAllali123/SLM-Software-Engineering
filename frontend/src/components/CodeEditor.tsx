interface CodeEditorProps {
  filename: string
  value: string
  onChange: (value: string) => void
  placeholder?: string
}

export function CodeEditor({ filename, value, onChange, placeholder }: CodeEditorProps) {
  return (
    <div className="code-editor">
      <div className="code-editor-bar">
        <span className="code-editor-filename">{filename}</span>
      </div>
      <textarea
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        spellCheck={false}
      />
    </div>
  )
}
