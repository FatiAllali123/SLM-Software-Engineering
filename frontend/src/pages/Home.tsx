import { Link } from 'react-router-dom'
import { Badge, statusLabel, statusTone } from '../components/Badge'
import { TASK_META } from '../components/taskMeta'
import { useHistory } from '../state/history'

const SHORTCUTS = [
  {
    to: '/nouvelle-analyse?task=analyze',
    title: 'Analyse de code',
    description: 'Détecter bugs, vulnérabilités et problèmes de qualité.',
  },
  {
    to: '/nouvelle-analyse?task=generate_tests',
    title: 'Génération de tests',
    description: 'Générer des tests unitaires pour un module Python.',
  },
  {
    to: '/nouvelle-analyse?task=review',
    title: 'Revue de code',
    description: "Obtenir un avis structuré avant une fusion.",
  },
  {
    to: '/devops',
    title: 'DevOps',
    description: "Vérifier un Dockerfile, un workflow CI ou un journal de build.",
  },
  {
    to: '/execution',
    title: 'Exécution',
    description: 'Exécuter un script Python dans le bac à sable isolé.',
  },
]

export function Home() {
  const { entries, clear } = useHistory()

  return (
    <div className="page">
      <div className="page-header">
        <p className="eyebrow">Lumen · assistant génie logiciel</p>
        <h1 className="display">Que voulez-vous faire ?</h1>
        <p className="subtitle">Choisissez un type de tâche pour démarrer.</p>
      </div>

      <div className="shortcuts-grid">
        {SHORTCUTS.map((shortcut) => (
          <Link key={shortcut.to} to={shortcut.to} className="shortcut-card">
            <h3>{shortcut.title}</h3>
            <p>{shortcut.description}</p>
          </Link>
        ))}
      </div>

      <div className="section">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', flexWrap: 'wrap', gap: 12 }}>
          <h2 className="section-title">Activité de cette session</h2>
          {entries.length > 0 && (
            <button className="btn btn-secondary" onClick={clear}>
              Effacer l'historique
            </button>
          )}
        </div>
        <p className="muted" style={{ marginTop: -8, marginBottom: 20, fontSize: 13 }}>
          Conservé uniquement en mémoire le temps de cette session : rien n'est écrit sur disque, et le code envoyé n'est
          jamais gardé ici.
        </p>

        {entries.length === 0 ? (
          <p className="empty-state">Aucune activité pour l'instant. Lancez une tâche pour la voir apparaître ici.</p>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Heure</th>
                <th>Tâche</th>
                <th>Statut</th>
                <th>Identifiant de requête</th>
              </tr>
            </thead>
            <tbody>
              {entries.map((entry, i) => (
                <tr key={`${entry.requestId}-${i}`}>
                  <td className="mono">{new Date(entry.time).toLocaleTimeString('fr-FR')}</td>
                  <td>
                    {TASK_META[entry.task]?.icon} {TASK_META[entry.task]?.title ?? entry.task}
                  </td>
                  <td>
                    <Badge tone={statusTone(entry.status)}>{statusLabel(entry.status)}</Badge>
                  </td>
                  <td className="mono">{entry.requestId}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
