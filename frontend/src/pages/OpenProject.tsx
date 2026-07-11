import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery, useMutation } from '@tanstack/react-query'
import {
  Folder,
  FolderGit2,
  ChevronLeft,
  CornerDownLeft,
  Sparkles,
  HardDrive,
} from 'lucide-react'
import { api } from '../lib/api'
import { Card, Spinner } from '../components/ui'

export default function OpenProject() {
  const navigate = useNavigate()
  const [path, setPath] = useState<string | undefined>(undefined)
  const [manual, setManual] = useState('')

  const { data: listing, isFetching } = useQuery({
    queryKey: ['fs', path ?? ''],
    queryFn: () => api.browse(path),
  })

  const open = useMutation({
    mutationFn: async (targetPath: string) => {
      const project = await api.createProject(targetPath)
      await api.startAnalysis(project.id)
      return project
    },
    onSuccess: (project) => navigate(`/project/${project.id}/analyzing`),
  })

  const current = listing?.current ?? ''

  return (
    <div className="mx-auto flex min-h-screen max-w-3xl flex-col px-6 py-14">
      <button
        onClick={() => navigate('/')}
        className="mb-6 flex items-center gap-1.5 text-sm text-[var(--color-muted)] hover:text-[var(--color-ink)]"
      >
        <ChevronLeft size={16} /> Back
      </button>

      <div className="mb-6 flex items-center gap-3">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--color-accent-soft)] text-[var(--color-accent)]">
          <Sparkles size={20} />
        </div>
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Open a project</h1>
          <p className="text-sm text-[var(--color-muted)]">
            Browse to a repository folder and start the analysis.
          </p>
        </div>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault()
          if (manual.trim()) open.mutate(manual.trim())
        }}
        className="mb-4 flex gap-2"
      >
        <input
          value={manual}
          onChange={(e) => setManual(e.target.value)}
          placeholder="Paste an absolute path…"
          className="flex-1 rounded-xl border border-[var(--color-line)] bg-[var(--color-surface)] px-3.5 py-2.5 text-sm outline-none focus:border-[var(--color-accent)]"
        />
        <button
          type="submit"
          disabled={!manual.trim() || open.isPending}
          className="flex items-center gap-1.5 rounded-xl bg-[var(--color-accent)] px-4 py-2.5 text-sm font-medium text-white disabled:opacity-40"
        >
          <CornerDownLeft size={15} /> Open
        </button>
      </form>

      <Card className="overflow-hidden">
        <div className="flex items-center gap-2 border-b border-[var(--color-line)] px-4 py-3">
          <button
            onClick={() => setPath(listing?.parent ?? undefined)}
            disabled={listing?.parent === null}
            className="rounded-lg p-1.5 text-[var(--color-muted)] hover:bg-[var(--color-canvas)] disabled:opacity-30"
            title="Up one level"
          >
            <ChevronLeft size={16} />
          </button>
          <div className="flex min-w-0 flex-1 items-center gap-1.5 text-sm">
            <HardDrive size={14} className="shrink-0 text-[var(--color-muted)]" />
            <span className="truncate font-medium">{current || 'This PC'}</span>
          </div>
          {isFetching && <Spinner className="h-4 w-4 text-[var(--color-muted)]" />}
        </div>

        <div className="max-h-[42vh] overflow-y-auto p-2">
          {listing?.entries.length ? (
            listing.entries.map((entry) => (
              <div
                key={entry.path}
                className="group flex items-center gap-2.5 rounded-lg px-3 py-2 hover:bg-[var(--color-canvas)]"
              >
                <button
                  onClick={() => setPath(entry.path)}
                  className="flex flex-1 items-center gap-2.5 text-left"
                >
                  {entry.is_git_repo ? (
                    <FolderGit2 size={17} className="text-[var(--color-accent)]" />
                  ) : (
                    <Folder size={17} className="text-[var(--color-muted)]" />
                  )}
                  <span className="text-sm">{entry.name}</span>
                  {entry.is_git_repo && (
                    <span className="rounded bg-[var(--color-accent-soft)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--color-accent)]">
                      git
                    </span>
                  )}
                </button>
                <button
                  onClick={() => open.mutate(entry.path)}
                  disabled={open.isPending}
                  className="rounded-lg bg-[var(--color-accent)] px-3 py-1 text-xs font-medium text-white opacity-0 transition group-hover:opacity-100 disabled:opacity-40"
                >
                  Analyze
                </button>
              </div>
            ))
          ) : (
            <div className="px-3 py-8 text-center text-sm text-[var(--color-muted)]">
              {isFetching ? 'Loading…' : 'No subfolders here.'}
            </div>
          )}
        </div>

        {current && (
          <div className="flex items-center justify-between border-t border-[var(--color-line)] px-4 py-3">
            <span className="truncate text-xs text-[var(--color-muted)]">
              Analyze this folder
            </span>
            <button
              onClick={() => open.mutate(current)}
              disabled={open.isPending}
              className="flex items-center gap-1.5 rounded-xl bg-[var(--color-accent)] px-4 py-2 text-sm font-medium text-white disabled:opacity-40"
            >
              {open.isPending ? <Spinner className="h-4 w-4" /> : <Sparkles size={15} />}
              Analyze current folder
            </button>
          </div>
        )}
      </Card>

      {open.isError && (
        <p className="mt-3 text-sm text-rose-600">
          Could not open that folder. Make sure the path exists and is a directory.
        </p>
      )}
    </div>
  )
}
