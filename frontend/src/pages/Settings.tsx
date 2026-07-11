import { useEffect, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Save, RefreshCw, Check, Trash2 } from 'lucide-react'
import { api } from '../lib/api'
import { Card, Spinner, PageHeader, SectionTitle } from '../components/ui'

function linesToList(text: string): string[] {
  return text
    .split(/[\n,]/)
    .map((s) => s.trim())
    .filter(Boolean)
}

export default function Settings() {
  const { id } = useParams()
  const projectId = Number(id)
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const { data: project } = useQuery({
    queryKey: ['project', projectId],
    queryFn: () => api.getProject(projectId),
  })
  const { data: settings, isLoading } = useQuery({
    queryKey: ['settings', projectId],
    queryFn: () => api.getSettings(projectId),
  })

  const [name, setName] = useState('')
  const [ignoreFolders, setIgnoreFolders] = useState('')
  const [excludedFiles, setExcludedFiles] = useState('')

  useEffect(() => {
    if (settings) {
      setName(settings.display_name ?? project?.name ?? '')
      setIgnoreFolders((settings.ignore_folders ?? []).join('\n'))
      setExcludedFiles((settings.excluded_files ?? []).join('\n'))
    }
  }, [settings, project?.name])

  const save = useMutation({
    mutationFn: () =>
      api.updateSettings(projectId, {
        display_name: name || null,
        ignore_folders: linesToList(ignoreFolders),
        excluded_files: linesToList(excludedFiles),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['project', projectId] })
      queryClient.invalidateQueries({ queryKey: ['settings', projectId] })
    },
  })

  const regenerate = useMutation({
    mutationFn: () => api.regenerateProject(projectId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['project', projectId] })
      queryClient.invalidateQueries({ queryKey: ['dashboard', projectId] })
      queryClient.invalidateQueries({ queryKey: ['features', projectId] })
      queryClient.invalidateQueries({ queryKey: ['status', projectId] })
      navigate(`/project/${projectId}/analyzing`)
    },
  })

  const remove = useMutation({
    mutationFn: () => api.deleteProject(projectId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['projects'] })
      navigate('/')
    },
  })

  if (isLoading) {
    return (
      <div className="flex h-[40vh] items-center justify-center">
        <Spinner className="h-6 w-6 text-[var(--color-muted)]" />
      </div>
    )
  }

  return (
    <div className="max-w-2xl">
      <PageHeader title="Settings" subtitle="Project-specific preferences (remembered automatically)." />

      <Card className="mb-6 p-6">
        <label className="mb-1.5 block text-sm font-medium">Project name</label>
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="w-full rounded-xl border border-[var(--color-line)] px-3.5 py-2.5 text-sm outline-none focus:border-[var(--color-accent)]"
        />
        <div className="mt-3 text-xs text-[var(--color-muted)]">Path: {project?.path}</div>
      </Card>

      <Card className="mb-6 p-6">
        <SectionTitle title="Analysis scope" subtitle="Folders and files to skip when analyzing." />
        <label className="mb-1.5 block text-sm font-medium">Ignore folders</label>
        <textarea
          value={ignoreFolders}
          onChange={(e) => setIgnoreFolders(e.target.value)}
          rows={4}
          placeholder={'One per line, e.g.\nmigrations\nfixtures'}
          className="w-full resize-none rounded-xl border border-[var(--color-line)] px-3.5 py-2.5 font-mono text-sm outline-none focus:border-[var(--color-accent)]"
        />
        <label className="mb-1.5 mt-4 block text-sm font-medium">Excluded files</label>
        <textarea
          value={excludedFiles}
          onChange={(e) => setExcludedFiles(e.target.value)}
          rows={4}
          placeholder={'Glob patterns, e.g.\n*.generated.ts\n*.snap'}
          className="w-full resize-none rounded-xl border border-[var(--color-line)] px-3.5 py-2.5 font-mono text-sm outline-none focus:border-[var(--color-accent)]"
        />
      </Card>

      <div className="flex items-center gap-2">
        <button
          onClick={() => save.mutate()}
          disabled={save.isPending}
          className="flex items-center gap-1.5 rounded-xl bg-[var(--color-accent)] px-4 py-2.5 text-sm font-medium text-white disabled:opacity-40"
        >
          {save.isSuccess && !save.isPending ? <Check size={15} /> : <Save size={15} />}
          {save.isSuccess && !save.isPending ? 'Saved' : 'Save settings'}
        </button>
      </div>

      <Card className="mt-10 border-rose-200 p-6">
        <SectionTitle
          title="Danger zone"
          subtitle="Regenerate wipes all analysis data and re-runs high-level features, then drills sub-features in the background. You stay in the project while this runs."
        />
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => {
              if (
                window.confirm(
                  'Regenerate all project data? This clears features, stats, and search index, then re-analyzes the repository.',
                )
              ) {
                regenerate.mutate()
              }
            }}
            disabled={regenerate.isPending}
            className="flex items-center gap-1.5 rounded-xl border border-[var(--color-line)] px-4 py-2.5 text-sm font-medium disabled:opacity-40"
          >
            <RefreshCw size={15} /> Regenerate all data
          </button>
          <button
            onClick={() => {
              if (
                window.confirm(
                  `Delete "${project?.name ?? 'this project'}" from Feavibe? This cannot be undone.`,
                )
              ) {
                remove.mutate()
              }
            }}
            disabled={remove.isPending}
            className="flex items-center gap-1.5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm font-medium text-rose-700 disabled:opacity-40"
          >
            <Trash2 size={15} /> Delete project
          </button>
        </div>
      </Card>
    </div>
  )
}
