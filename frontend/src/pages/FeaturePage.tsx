import { useParams, useNavigate, Link } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import {
  ChevronLeft,
  Route,
  Cog,
  Database,
  LayoutTemplate,
  Target,
  Workflow,
  Link2,
  Layers,
} from 'lucide-react'
import { api } from '../lib/api'
import { parseBusinessFlowSteps } from '../lib/businessFlow'
import { featureMatchesDrillStep, isDrillQueueRunning } from '../lib/analysisStatus'
import { Card, ComplexityBadge, Spinner, SectionTitle } from '../components/ui'
import { FileTree } from '../components/FileTree'
import { FeatureDataChips } from '../components/FeatureDataChips'
import { filterFilePaths } from '../lib/filePaths'
import type { Component, DatabaseDetail, FrontendItem, FeatureCard as FeatureCardType } from '../lib/types'

function ComponentList({
  title,
  icon: Icon,
  items,
}: {
  title: string
  icon: typeof Route
  items: Component[]
}) {
  if (!items.length) return null
  return (
    <div>
      <div className="mb-2 flex items-center gap-2 text-sm font-medium text-[var(--color-muted)]">
        <Icon size={15} /> {title}
        <span className="rounded-full bg-[var(--color-canvas)] px-1.5 text-xs">{items.length}</span>
      </div>
      <Card className="divide-y divide-[var(--color-line)]">
        {items.map((c, i) => (
          <div key={`${c.name}-${i}`} className="flex items-center justify-between gap-3 px-4 py-2.5">
            <span className="truncate text-sm font-medium">{c.detail || c.name}</span>
            {c.language && (
              <span className="shrink-0 text-xs text-[var(--color-muted)]">{c.language}</span>
            )}
          </div>
        ))}
      </Card>
    </div>
  )
}

function DatabaseDetailList({ items }: { items: DatabaseDetail[] }) {
  if (!items.length) return null
  return (
    <div>
      <div className="mb-2 flex items-center gap-2 text-sm font-medium text-[var(--color-muted)]">
        <Database size={15} /> Database
        <span className="rounded-full bg-[var(--color-canvas)] px-1.5 text-xs">{items.length}</span>
      </div>
      <Card className="divide-y divide-[var(--color-line)]">
        {items.map((item, i) => (
          <div key={`${item.name}-${i}`} className="px-4 py-2.5">
            <p className="text-sm font-medium">{item.name}</p>
            {item.storage && (
              <p className="mt-0.5 text-xs text-[var(--color-muted)]">{item.storage}</p>
            )}
            {item.description && (
              <p className="mt-1 text-sm leading-relaxed text-[var(--color-muted)]">
                {item.description}
              </p>
            )}
          </div>
        ))}
      </Card>
    </div>
  )
}

function FrontendItemList({ items }: { items: FrontendItem[] }) {
  if (!items.length) return null
  return (
    <div>
      <div className="mb-2 flex items-center gap-2 text-sm font-medium text-[var(--color-muted)]">
        <LayoutTemplate size={15} /> Frontend
        <span className="rounded-full bg-[var(--color-canvas)] px-1.5 text-xs">{items.length}</span>
      </div>
      <Card className="divide-y divide-[var(--color-line)]">
        {items.map((item, i) => (
          <div key={`${item.name}-${i}`} className="px-4 py-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <p className="text-sm font-medium">{item.name}</p>
              {item.kind && (
                <span className="rounded-md bg-[var(--color-canvas)] px-1.5 py-0.5 text-[10px] uppercase tracking-wide text-[var(--color-muted)]">
                  {item.kind}
                </span>
              )}
            </div>
            {item.path && (
              <p className="mt-0.5 truncate text-xs text-[var(--color-muted)]">{item.path}</p>
            )}
            {item.description && (
              <p className="mt-1 text-sm leading-relaxed text-[var(--color-muted)]">
                {item.description}
              </p>
            )}
          </div>
        ))}
      </Card>
    </div>
  )
}

function SubFeatureList({
  items,
  projectId,
}: {
  items: FeatureCardType[]
  projectId: number
}) {
  const navigate = useNavigate()
  if (!items.length) return null
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {items.map((sub) => (
        <Card
          key={sub.slug}
          onClick={() => navigate(`/project/${projectId}/features/${sub.slug}`)}
          className="cursor-pointer p-4 transition-colors hover:border-[var(--color-accent)]"
        >
          <div className="mb-1 flex items-start justify-between gap-2">
            <h3 className="text-sm font-semibold">{sub.name}</h3>
            <ComplexityBadge level={sub.complexity} />
          </div>
          <p className="line-clamp-2 text-sm text-[var(--color-muted)]">
            {sub.description || 'A specific action within this feature.'}
          </p>
          <div className="mt-3">
            <FeatureDataChips data={sub.data_info} filePaths={sub.file_paths} size="xs" />
          </div>
        </Card>
      ))}
    </div>
  )
}

function SubFeaturesSection({
  feature,
  projectId,
  drillInProgress,
  drillStep,
}: {
  feature: NonNullable<Awaited<ReturnType<typeof api.feature>>>
  projectId: number
  drillInProgress: boolean
  drillStep?: string
}) {
  const isTopLevel = !feature.parent_slug
  const showSection =
    isTopLevel &&
    (drillInProgress || (feature.sub_features?.length ?? 0) > 0 || feature.drill_status === 'pending')

  if (!showSection) return null

  const hasSubFeatures = (feature.sub_features?.length ?? 0) > 0
  const loading = drillInProgress && feature.drill_status === 'pending'
  const isActiveDrill = featureMatchesDrillStep(feature.name, drillStep)

  return (
    <div className="relative">
      <SectionTitle title="Sub-features" subtitle="Specific user actions within this feature" />
      <div className="relative min-h-[120px]">
        {loading && (
          <div className="absolute inset-0 z-10 flex flex-col items-center justify-center rounded-xl border border-[var(--color-line)] bg-[var(--color-surface)]/90 px-6 py-10 text-center backdrop-blur-[1px]">
            <Spinner className="mb-3 h-6 w-6 text-[var(--color-accent)]" />
            <p className="text-sm font-medium">
              {isActiveDrill ? 'Drill-down in progress' : 'Waiting in queue'}
            </p>
            <p className="mt-1 max-w-sm text-sm text-[var(--color-muted)]">
              {isActiveDrill && drillStep
                ? drillStep
                : 'Sub-features will appear here when this capability is drilled.'}
            </p>
          </div>
        )}
        {hasSubFeatures ? (
          <SubFeatureList items={feature.sub_features!} projectId={projectId} />
        ) : !loading ? (
          <p className="text-sm text-[var(--color-muted)]">
            {feature.drill_status === 'no_sub_features'
              ? 'No distinct sub-features were found for this capability.'
              : 'Sub-features will appear after drill-down completes.'}
          </p>
        ) : null}
      </div>
    </div>
  )
}

export default function FeaturePage() {
  const { id, slug } = useParams()
  const projectId = Number(id)
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const { data: feature, isLoading } = useQuery({
    queryKey: ['feature', projectId, slug],
    queryFn: () => api.feature(projectId, slug!),
    enabled: !!slug,
    refetchInterval: (query) => {
      const f = query.state.data
      if (f && !f.parent_slug && f.drill_status === 'pending') return 2000
      return false
    },
  })

  const { data: analysisStatus } = useQuery({
    queryKey: ['status', projectId],
    queryFn: () => api.analysisStatus(projectId),
    refetchInterval: () => {
      if (feature && !feature.parent_slug && feature.drill_status === 'pending') return 1500
      return false
    },
  })

  const drillQueueRunning = isDrillQueueRunning(analysisStatus?.status, analysisStatus?.step)

  useEffect(() => {
    if (
      analysisStatus?.status === 'completed' &&
      (analysisStatus.step === 'Drill complete' ||
        analysisStatus.step === 'Drill-down complete')
    ) {
      queryClient.invalidateQueries({ queryKey: ['feature', projectId, slug] })
      queryClient.invalidateQueries({ queryKey: ['features', projectId] })
    }
  }, [analysisStatus?.status, analysisStatus?.step, projectId, slug, queryClient])

  if (isLoading) {
    return (
      <div className="flex h-[60vh] items-center justify-center">
        <Spinner className="h-6 w-6 text-[var(--color-muted)]" />
      </div>
    )
  }

  if (!feature) return null

  const databaseDetails = feature.database_details ?? []
  const frontendItems = feature.frontend_items ?? []
  const flowSteps = parseBusinessFlowSteps(
    feature.business_flow_steps,
    feature.business_flow,
  )

  const dataInfo = feature.data_info ?? {
    api_count: feature.apis.length,
    service_count: feature.services.length,
    model_count: databaseDetails.length,
    page_count: frontendItems.length,
  }

  const filePaths = filterFilePaths(
    feature.file_paths?.length > 0
      ? feature.file_paths
      : [
          ...new Set(
            [...feature.apis, ...feature.services].map(
              (c) => c.file_path,
            ).filter(Boolean),
          ),
        ],
  )

  return (
    <div>
      <button
        onClick={() =>
          navigate(
            feature.parent_slug
              ? `/project/${projectId}/features/${feature.parent_slug}`
              : `/project/${projectId}/features`,
          )
        }
        className="mb-4 flex items-center gap-1.5 text-sm text-[var(--color-muted)] hover:text-[var(--color-ink)]"
      >
        <ChevronLeft size={16} />
        {feature.parent_slug ? feature.parent_name || 'Parent feature' : 'Features'}
      </button>

      {feature.parent_slug && (
        <div className="mb-3 flex items-center gap-1.5 text-xs text-[var(--color-muted)]">
          <Layers size={13} />
          <Link
            to={`/project/${projectId}/features/${feature.parent_slug}`}
            className="hover:text-[var(--color-accent)]"
          >
            {feature.parent_name}
          </Link>
          <span>/</span>
          <span className="text-[var(--color-ink)]">{feature.name}</span>
        </div>
      )}

      <div className="mb-6">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-semibold tracking-tight">{feature.name}</h1>
          <ComplexityBadge level={feature.complexity} />
        </div>
        <FeatureDataChips
          className="mt-3"
          data={dataInfo}
          filePaths={filePaths}
        />
        {feature.drill_message && feature.drill_status === 'no_sub_features' && (
          <p className="mt-3 text-sm text-[var(--color-muted)]">{feature.drill_message}</p>
        )}
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="flex flex-col gap-6 lg:col-span-2">
          <Card className="p-6">
            <div className="mb-2 flex items-center gap-2 text-sm font-medium text-[var(--color-muted)]">
              <Target size={15} /> Purpose
            </div>
            <p className="text-[15px] leading-relaxed">
              {feature.purpose || feature.description || 'No description available.'}
            </p>
          </Card>

          {flowSteps.length > 0 && (
            <Card className="p-6">
              <div className="mb-3 flex items-center gap-2 text-sm font-medium text-[var(--color-muted)]">
                <Workflow size={15} /> Business Flow
              </div>
              <ol className="flex list-decimal flex-col gap-2.5 pl-5 text-[15px] leading-relaxed">
                {flowSteps.map((step, i) => (
                  <li key={i}>{step}</li>
                ))}
              </ol>
            </Card>
          )}

          <SubFeaturesSection
            feature={feature}
            projectId={projectId}
            drillInProgress={drillQueueRunning}
            drillStep={analysisStatus?.step}
          />

          <div>
            <SectionTitle title="Related Components" />
            <div className="flex flex-col gap-5">
              <ComponentList title="APIs" icon={Route} items={feature.apis} />
              <ComponentList title="Services" icon={Cog} items={feature.services} />
              <DatabaseDetailList items={databaseDetails} />
              <FrontendItemList items={frontendItems} />
              {!feature.apis.length &&
                !feature.services.length &&
                !databaseDetails.length &&
                !frontendItems.length && (
                  <p className="text-sm text-[var(--color-muted)]">
                    No structured components were detected for this feature.
                  </p>
                )}
            </div>
          </div>
        </div>

        <div className="flex flex-col gap-6">
          <div>
            <SectionTitle title="Dependencies" />
            <Card className="p-4">
              <div className="mb-2 flex items-center gap-2 text-sm text-[var(--color-muted)]">
                <Link2 size={15} /> Interacts with
              </div>
              {feature.dependencies.length ? (
                <div className="flex flex-wrap gap-2">
                  {feature.dependencies.map((dep) => (
                    <Link
                      key={dep}
                      to={`/project/${projectId}/features/${dep}`}
                      className="rounded-lg bg-[var(--color-accent-soft)] px-2.5 py-1 text-sm font-medium capitalize text-[var(--color-accent)]"
                    >
                      {dep.replace(/-/g, ' ')}
                    </Link>
                  ))}
                </div>
              ) : (
                <p className="text-sm text-[var(--color-muted)]">
                  This feature is self-contained.
                </p>
              )}
            </Card>
          </div>

          <div>
            <SectionTitle title="Files" subtitle={`${filePaths.length} in this feature`} />
            <FileTree paths={filePaths} />
          </div>
        </div>
      </div>
    </div>
  )
}
