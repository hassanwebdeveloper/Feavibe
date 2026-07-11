import { NavLink, Outlet, useParams, useNavigate } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import {
  LayoutDashboard,
  Boxes,
  Network,
  Search as SearchIcon,
  Settings as SettingsIcon,
  ChevronLeft,
  Sparkles,
} from 'lucide-react'
import { api } from '../lib/api'
import { cn } from '../lib/cn'
import { isBackgroundDrillStep } from '../lib/analysisStatus'

const navItems = [
  { to: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: 'features', label: 'Features', icon: Boxes },
  { to: 'architecture', label: 'Architecture', icon: Network },
  { to: 'search', label: 'Search', icon: SearchIcon },
  { to: 'settings', label: 'Settings', icon: SettingsIcon },
]

export default function ProjectLayout() {
  const { id } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const projectId = Number(id)

  const { data: project } = useQuery({
    queryKey: ['project', projectId],
    queryFn: () => api.getProject(projectId),
    enabled: !Number.isNaN(projectId),
  })

  const { data: analysisStatus } = useQuery({
    queryKey: ['status', projectId],
    queryFn: () => api.analysisStatus(projectId),
    refetchInterval: (query) => {
      const s = query.state.data?.status
      if (s === 'running') return 1500
      return false
    },
  })

  useEffect(() => {
    if (analysisStatus?.status === 'completed' && analysisStatus.step === 'Complete') {
      queryClient.invalidateQueries({ queryKey: ['dashboard', projectId] })
      queryClient.invalidateQueries({ queryKey: ['features', projectId] })
    }
    if (
      analysisStatus?.status === 'running' &&
      isBackgroundDrillStep(analysisStatus.step ?? '')
    ) {
      queryClient.invalidateQueries({ queryKey: ['features', projectId] })
      queryClient.invalidateQueries({ queryKey: ['feature', projectId] })
    }
    if (analysisStatus?.status === 'completed' && analysisStatus.step === 'Drill-down complete') {
      queryClient.invalidateQueries({ queryKey: ['features', projectId] })
      queryClient.invalidateQueries({ queryKey: ['dashboard', projectId] })
      queryClient.invalidateQueries({ queryKey: ['feature', projectId] })
    }
  }, [analysisStatus?.status, analysisStatus?.step, projectId, queryClient])

  return (
    <div className="flex h-screen w-full overflow-hidden">
      <aside className="flex w-64 shrink-0 flex-col border-r border-[var(--color-line)] bg-[var(--color-surface)]">
        <div className="flex items-center gap-2 px-5 py-4">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[var(--color-accent)] text-white">
            <Sparkles size={18} />
          </div>
          <span className="text-sm font-semibold tracking-tight">Feavibe</span>
        </div>

        <div className="px-3 pb-2">
          <button
            onClick={() => navigate('/')}
            className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-xs font-medium text-[var(--color-muted)] transition-colors hover:bg-[var(--color-canvas)]"
          >
            <ChevronLeft size={14} /> All projects
          </button>
        </div>

        <div className="mx-3 mb-3 rounded-xl bg-[var(--color-canvas)] px-3 py-2.5">
          <div className="truncate text-sm font-semibold" title={project?.name}>
            {project?.name ?? 'Loading…'}
          </div>
          {project?.primary_language && (
            <div className="mt-0.5 text-xs text-[var(--color-muted)]">
              {project.primary_language}
            </div>
          )}
        </div>

        <nav className="flex flex-1 flex-col gap-0.5 px-3">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors',
                  isActive
                    ? 'bg-[var(--color-accent-soft)] text-[var(--color-accent)]'
                    : 'text-[var(--color-ink)] hover:bg-[var(--color-canvas)]',
                )
              }
            >
              <item.icon size={17} />
              {item.label}
            </NavLink>
          ))}
        </nav>

        <div className="px-5 py-4 text-xs text-[var(--color-muted)]">
          Understand any codebase
        </div>
      </aside>

      <main className="flex-1 overflow-y-auto">
        <div className="mx-auto max-w-6xl px-8 py-8">
          <Outlet />
        </div>
      </main>
    </div>
  )
}
