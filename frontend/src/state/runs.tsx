import { createContext, useContext, useState, type ReactNode } from 'react'
import type { Envelope, Mode, TaskName } from '../types/api'

export interface TaskRun {
  task: TaskName
  envelope: Envelope<unknown>
}

export interface CodeRun {
  runId: string
  mode: Mode
  lineCount: number
  submittedAt: string
  tasks: TaskRun[]
}

interface RunsContextValue {
  codeRun: CodeRun | null
  setCodeRun: (run: CodeRun) => void
  updateTask: (task: TaskName, envelope: Envelope<unknown>) => void
}

const RunsContext = createContext<RunsContextValue | null>(null)

export function RunsProvider({ children }: { children: ReactNode }) {
  const [codeRun, setCodeRun] = useState<CodeRun | null>(null)

  function updateTask(task: TaskName, envelope: Envelope<unknown>) {
    setCodeRun((prev) => {
      if (!prev) return prev
      return {
        ...prev,
        tasks: prev.tasks.map((entry) => (entry.task === task ? { task, envelope } : entry)),
      }
    })
  }

  return (
    <RunsContext.Provider value={{ codeRun, setCodeRun, updateTask }}>{children}</RunsContext.Provider>
  )
}

export function useRuns(): RunsContextValue {
  const ctx = useContext(RunsContext)
  if (!ctx) {
    throw new Error('useRuns doit être utilisé à l’intérieur de RunsProvider')
  }
  return ctx
}
