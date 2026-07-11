import { useEffect } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Sparkles } from 'lucide-react'
import { api } from '../lib/api'
import {
  Card,
  SectionTitle,
  StatTile,
  TechBadge,
  Spinner,
  EmptyState,
  PageHeader,
} from '../components/ui'
import ArchitectureDiagram from '../components/ArchitectureDiagram'
import FeatureCard from '../components/FeatureCard'
import type { TechItem } from '../lib/types'

const TECH_CATEGORY_LABELS: Record<string, string> = {
  backend_framework: 'Backend',
  frontend_framework: 'Frontend',
  database: 'Database',
  orm: 'Data / ORM',
  testing: 'Testing',
  package_manager: 'Package Manager',
  auth: 'Authentication',
  deployment: 'Deployment',
  build_tool: 'Build Tool',
  language: 'Language',
  library: 'Libraries',
}

const STAT_LABELS: [string, string][] = [
  ['lines_of_code', 'Lines of Code'],
  ['files', 'Files'],
  ['folders', 'Folders'],
  ['classes', 'Classes'],
  ['functions', 'Functions'],
  ['apis', 'APIs'],
  ['database_tables', 'DB Tables'],
  ['tests', 'Tests'],
]

function groupTech(items: TechItem[]) {
  const groups: Record<string, TechItem[]> = {}
  for (const it of items) {
    ;(groups[it.category] ??= []).push(it)
  }
  return groups
}

export default function Dashboard() {
  const { id } = useParams()
  const projectId = Number(id)
  const navigate = useNavigate()

  const { data, isLoading } = useQuery({
    queryKey: ['dashboard', projectId],
    queryFn: () => api.dashboard(projectId),
  })

  const { data: analysisStatus } = useQuery({
    queryKey: ['status', projectId],
    queryFn: () => api.analysisStatus(projectId),
    enabled: !isLoading && (!data || data.summary.total_features === 0),
    refetchInterval: (query) => (query.state.data?.status === 'running' ? 1500 : false),
  })

  useEffect(() => {
    if (
      analysisStatus?.status === 'running' &&
      (!data || data.summary.total_features === 0)
    ) {
      navigate(`/project/${projectId}/analyzing`)
    }
  }, [analysisStatus?.status, data, projectId, navigate])

  if (isLoading) {
    return (
      <div className="flex h-[60vh] items-center justify-center">
        <Spinner className="h-6 w-6 text-[var(--color-muted)]" />
      </div>
    )
  }

  if (!data || data.summary.total_features === 0) {
    const analysisRunning = analysisStatus?.status === 'running'

    if (analysisRunning) {
      return (
        <div className="flex h-[60vh] items-center justify-center">
          <Spinner className="h-6 w-6 text-[var(--color-muted)]" />
        </div>
      )
    }

    return (
      <div>
        <PageHeader title="Dashboard" />
        <EmptyState
          title="This project hasn't been analyzed yet"
          hint="Run analysis to explore its features."
        />
        <div className="mt-4 flex justify-center">
          <button
            onClick={() => navigate(`/project/${projectId}/analyzing`)}
            className="flex items-center gap-1.5 rounded-xl bg-[var(--color-accent)] px-4 py-2 text-sm font-medium text-white"
          >
            <Sparkles size={15} /> Analyze now
          </button>
        </div>
      </div>
    )
  }

  const { summary, architecture, features, tech_stack, stats } = data
  const techGroups = groupTech(tech_stack)

  const summaryStats: [string, number][] = [
    ['Features', summary.total_features],
    ['Modules', summary.total_modules],
    ['APIs', summary.total_apis],
    ['Models', summary.total_models],
    ['Services', summary.total_services],
    ['Tests', summary.total_tests],
  ]

  return (
    <div>
      <PageHeader title={summary.project.name} subtitle="What is this project?" />

      {/* Project summary */}
      <Card className="mb-8 p-6">
        <div className="flex items-start gap-3">
          <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[var(--color-accent-soft)] text-[var(--color-accent)]">
            <Sparkles size={18} />
          </div>
          <div className="flex-1">
            <p className="text-[15px] leading-relaxed text-[var(--color-ink)]">
              {summary.project.description || 'No description available.'}
            </p>
            <div className="mt-4 flex flex-wrap gap-2">
              {summary.languages.map((l) => (
                <TechBadge key={l} name={l} />
              ))}
              {summary.frameworks.map((f) => (
                <span
                  key={f}
                  className="inline-flex items-center rounded-lg bg-[var(--color-accent-soft)] px-2.5 py-1 text-sm font-medium text-[var(--color-accent)]"
                >
                  {f}
                </span>
              ))}
            </div>
          </div>
        </div>
        <div className="mt-6 grid grid-cols-3 gap-3 sm:grid-cols-6">
          {summaryStats.map(([label, value]) => (
            <div key={label} className="rounded-xl bg-[var(--color-canvas)] px-3 py-3 text-center">
              <div className="text-xl font-semibold tabular-nums">{value}</div>
              <div className="text-xs text-[var(--color-muted)]">{label}</div>
            </div>
          ))}
        </div>
      </Card>

      {/* Architecture + Tech stack */}
      <div className="mb-8 grid gap-6 lg:grid-cols-2">
        <div>
          <SectionTitle title="Architecture" subtitle="How the project is organized" />
          <Card className="p-6">
            <ArchitectureDiagram layers={architecture.layers} />
          </Card>
        </div>
        <div>
          <SectionTitle title="Technology Stack" subtitle="What was detected" />
          <Card className="p-6">
            <div className="flex flex-col gap-4">
              {Object.entries(techGroups).map(([cat, items]) => (
                <div key={cat}>
                  <div className="mb-1.5 text-xs font-medium uppercase tracking-wide text-[var(--color-muted)]">
                    {TECH_CATEGORY_LABELS[cat] ?? cat}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {items.map((it) => (
                      <TechBadge key={it.name} name={it.name} version={it.version} />
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </Card>
        </div>
      </div>

      {/* Business features */}
      <div className="mb-8">
        <SectionTitle
          title="Business Features"
          subtitle="Explore the project by what it does"
          action={
            <button
              onClick={() => navigate(`/project/${projectId}/features`)}
              className="text-sm font-medium text-[var(--color-accent)]"
            >
              View all
            </button>
          }
        />
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {features.slice(0, 6).map((f) => (
            <FeatureCard key={f.slug} feature={f} />
          ))}
        </div>
      </div>

      {/* Statistics */}
      <div>
        <SectionTitle title="Project Statistics" subtitle="At a glance" />
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {STAT_LABELS.map(([key, label]) => (
            <StatTile key={key} label={label} value={(stats[key] ?? 0).toLocaleString()} />
          ))}
        </div>
      </div>
    </div>
  )
}
