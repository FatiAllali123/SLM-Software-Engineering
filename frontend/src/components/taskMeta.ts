import type { TaskName } from '../types/api'

export const TASK_META: Record<TaskName, { icon: string; title: string }> = {
  analyze: { icon: '🔍', title: 'Analyse' },
  generate_tests: { icon: '🧪', title: 'Tests' },
  review: { icon: '⇄', title: 'Revue' },
  devops: { icon: '🛠', title: 'DevOps' },
  execute: { icon: '▶', title: 'Exécution' },
}
