import { useEffect, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import {
  Search as SearchIcon,
  Boxes,
  Route,
  Cog,
  Database,
  LayoutTemplate,
  FileCode2,
} from 'lucide-react'
import { api } from '../lib/api'
import { Card, Spinner, PageHeader } from '../components/ui'
import { FeatureDataChips } from '../components/FeatureDataChips'

const KIND_ICON: Record<string, typeof Route> = {
  feature: Boxes,
  api: Route,
  service: Cog,
  model: Database,
  page: LayoutTemplate,
  controller: Cog,
  repository: Database,
}

export default function Search() {
  const { id } = useParams()
  const projectId = Number(id)
  const navigate = useNavigate()
  const [term, setTerm] = useState('')
  const [debounced, setDebounced] = useState('')

  useEffect(() => {
    const t = setTimeout(() => setDebounced(term.trim()), 250)
    return () => clearTimeout(t)
  }, [term])

  const { data, isFetching } = useQuery({
    queryKey: ['search', projectId, debounced],
    queryFn: () => api.search(projectId, debounced),
    enabled: debounced.length > 0,
  })

  return (
    <div>
      <PageHeader
        title="Search"
        subtitle="Where is this functionality? Search in plain language."
      />

      <div className="relative mb-6">
        <SearchIcon
          size={18}
          className="absolute left-4 top-1/2 -translate-y-1/2 text-[var(--color-muted)]"
        />
        <input
          autoFocus
          value={term}
          onChange={(e) => setTerm(e.target.value)}
          placeholder="Try “authentication”, “payments”, “where are users created”…"
          className="w-full rounded-2xl border border-[var(--color-line)] bg-[var(--color-surface)] py-3.5 pl-11 pr-11 text-[15px] outline-none focus:border-[var(--color-accent)]"
        />
        {isFetching && (
          <Spinner className="absolute right-4 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--color-muted)]" />
        )}
      </div>

      {debounced && data && (
        <div className="flex flex-col gap-2">
          {data.results.length === 0 && !isFetching && (
            <p className="py-10 text-center text-sm text-[var(--color-muted)]">
              No results for “{debounced}”.
            </p>
          )}
          {data.results.map((r, i) => {
            const Icon = KIND_ICON[r.kind] ?? FileCode2
            const clickable = !!r.feature_slug
            return (
              <Card
                key={`${r.title}-${i}`}
                onClick={
                  clickable
                    ? () => navigate(`/project/${projectId}/features/${r.feature_slug}`)
                    : undefined
                }
                className="flex items-center gap-3 p-3.5"
              >
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[var(--color-canvas)] text-[var(--color-muted)]">
                  <Icon size={17} />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="truncate text-sm font-medium">{r.title}</div>
                  {r.subtitle && (
                    <div className="truncate text-xs text-[var(--color-muted)]">{r.subtitle}</div>
                  )}
                  {r.data_info && (
                    <FeatureDataChips
                      className="mt-1.5"
                      data={r.data_info}
                      size="xs"
                    />
                  )}
                </div>
                <span className="shrink-0 rounded-md bg-[var(--color-canvas)] px-2 py-0.5 text-xs capitalize text-[var(--color-muted)]">
                  {r.kind}
                </span>
              </Card>
            )
          })}
        </div>
      )}

      {!debounced && (
        <p className="py-10 text-center text-sm text-[var(--color-muted)]">
          Start typing to search features, APIs, services, and models.
        </p>
      )}
    </div>
  )
}
