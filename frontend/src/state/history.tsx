import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'
import type { EnvelopeStatus, TaskName } from '../types/api'

export interface HistoryEntry {
  requestId: string
  task: TaskName
  status: EnvelopeStatus
  time: string
}

interface HistoryContextValue {
  entries: HistoryEntry[]
  record: (entry: HistoryEntry) => void
  clear: () => void
}

const HistoryContext = createContext<HistoryContextValue | null>(null)

const MAX_ENTRIES = 100

export function HistoryProvider({ children }: { children: ReactNode }) {
  const [entries, setEntries] = useState<HistoryEntry[]>([])

  const record = useCallback((entry: HistoryEntry) => {
    setEntries((prev) => [entry, ...prev].slice(0, MAX_ENTRIES))
  }, [])

  const clear = useCallback(() => setEntries([]), [])

  const value = useMemo(() => ({ entries, record, clear }), [entries, record, clear])

  return <HistoryContext.Provider value={value}>{children}</HistoryContext.Provider>
}

export function useHistory(): HistoryContextValue {
  const ctx = useContext(HistoryContext)
  if (!ctx) {
    throw new Error('useHistory doit être utilisé à l’intérieur de HistoryProvider')
  }
  return ctx
}
