import { Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { Home } from './pages/Home'
import { NewAnalysis } from './pages/NewAnalysis'
import { Results } from './pages/Results'
import { DevOpsPage } from './pages/DevOpsPage'
import { ExecutePage } from './pages/ExecutePage'
import { MonitoringPage } from './pages/MonitoringPage'

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<Home />} />
        <Route path="/nouvelle-analyse" element={<NewAnalysis />} />
        <Route path="/resultats" element={<Results />} />
        <Route path="/devops" element={<DevOpsPage />} />
        <Route path="/execution" element={<ExecutePage />} />
        <Route path="/supervision" element={<MonitoringPage />} />
      </Route>
    </Routes>
  )
}
