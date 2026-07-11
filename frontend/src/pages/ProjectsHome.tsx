import { useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Sparkles, FolderGit2, Plus, Trash2, ArrowRight } from 'lucide-react'
import { api } from '../lib/api'
import { Card, Spinner, EmptyState } from '../components/ui'

export default function ProjectsHome() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const { data: projects, isLoading } = useQuery({
    queryKey: ['projects'],
    queryFn: api.listProjects,
  })

  const del = useMutation({
    mutationFn: (id: number) => api.deleteProject(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['projects'] }),
  })

  return (
    <div className="mx-auto flex min-h-screen max-w-3xl flex-col px-6 py-16">
      <div className="mb-10 flex items-center gap-3">
        <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-[var(--color-accent)] text-white">
          <Sparkles size={22} />
        </div>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Feavibe</h1>
          <p className="text-sm text-[var(--color-muted)]">
            Open any project and understand it in minutes.
          </p>
        </div>
      </div>

      <Card
        onClick={() => navigate('/open')}
        className="mb-8 flex items-center gap-4 p-5"
      >
        <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-[var(--color-accent-soft)] text-[var(--color-accent)]">
          <Plus size={22} />
        </div>
        <div className="flex-1">
          <div className="font-semibold">Open a project</div>
          <div className="text-sm text-[var(--color-muted)]">
            Select a local Git repository to analyze automatically.
          </div>
        </div>
        <ArrowRight size={18} className="text-[var(--color-muted)]" />
      </Card>

      <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-[var(--color-muted)]">
        Recent projects
      </h2>

      {isLoading ? (
        <div className="flex justify-center py-10">
          <Spinner className="h-6 w-6 text-[var(--color-muted)]" />
        </div>
      ) : projects && projects.length > 0 ? (
        <div className="flex flex-col gap-2">
          {projects.map((p) => (
            <Card key={p.id} className="group flex items-center gap-3 p-4">
              <div
                onClick={() => navigate(`/project/${p.id}`)}
                className="flex flex-1 cursor-pointer items-center gap-3"
              >
                <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[var(--color-canvas)] text-[var(--color-muted)]">
                  <FolderGit2 size={18} />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="truncate font-medium">{p.name}</div>
                  <div className="truncate text-xs text-[var(--color-muted)]">{p.path}</div>
                </div>
                {p.primary_language && (
                  <span className="rounded-md bg-[var(--color-canvas)] px-2 py-0.5 text-xs text-[var(--color-muted)]">
                    {p.primary_language}
                  </span>
                )}
              </div>
              <button
                onClick={() => {
                  if (
                    window.confirm(
                      `Delete "${p.name}" from Feavibe? This removes all analysis data and cannot be undone.`,
                    )
                  ) {
                    del.mutate(p.id)
                  }
                }}
                className="rounded-lg p-2 text-[var(--color-muted)] opacity-0 transition hover:bg-rose-50 hover:text-rose-600 group-hover:opacity-100"
                title="Delete project"
              >
                <Trash2 size={16} />
              </button>
            </Card>
          ))}
        </div>
      ) : (
        <EmptyState title="No projects yet" hint="Open a repository to get started." />
      )}
    </div>
  )
}
