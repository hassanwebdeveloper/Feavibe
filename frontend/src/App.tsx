import { Routes, Route, Navigate } from 'react-router-dom'
import ProjectsHome from './pages/ProjectsHome'
import OpenProject from './pages/OpenProject'
import ProjectLayout from './components/ProjectLayout'
import Analyzing from './pages/Analyzing'
import Dashboard from './pages/Dashboard'
import Features from './pages/Features'
import FeaturePage from './pages/FeaturePage'
import Architecture from './pages/Architecture'
import Search from './pages/Search'
import Settings from './pages/Settings'

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<ProjectsHome />} />
      <Route path="/open" element={<OpenProject />} />
      <Route path="/project/:id/analyzing" element={<Analyzing />} />
      <Route path="/project/:id" element={<ProjectLayout />}>
        <Route index element={<Navigate to="dashboard" replace />} />
        <Route path="dashboard" element={<Dashboard />} />
        <Route path="features" element={<Features />} />
        <Route path="features/:slug" element={<FeaturePage />} />
        <Route path="architecture" element={<Architecture />} />
        <Route path="search" element={<Search />} />
        <Route path="settings" element={<Settings />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
