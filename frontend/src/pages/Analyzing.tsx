import { useEffect } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation } from '@tanstack/react-query'
import { motion } from 'framer-motion'
import { Sparkles, AlertTriangle } from 'lucide-react'
import { api } from '../lib/api'
import { ProgressBar } from '../components/ui'
import { isBackgroundDrillStep, shouldEnterProject } from '../lib/analysisStatus'

export default function Analyzing() {
  const { id } = useParams()
  const projectId = Number(id)
  const navigate = useNavigate()

  const { data: status } = useQuery({
    queryKey: ['status', projectId],
    queryFn: () => api.analysisStatus(projectId),
    refetchInterval: (query) => {
      const s = query.state.data?.status
      return s === 'completed' || s === 'failed' ? false : 1200
    },
  })

  const retry = useMutation({
    mutationFn: () => api.regenerateProject(projectId),
  })

  const failed = status?.status === 'failed'
  const step = status?.step ?? ''
  const drillPhase =
    status?.status === 'running' && isBackgroundDrillStep(step)
  const canEnterProject = shouldEnterProject(status?.status, step)

  useEffect(() => {
    if (!status || failed) return
    if (shouldEnterProject(status.status, status.step)) {
      const t = setTimeout(() => navigate(`/project/${projectId}/dashboard`), 400)
      return () => clearTimeout(t)
    }
  }, [status, failed, projectId, navigate])

  return (
    <div className="flex min-h-screen flex-col items-center justify-center px-6">
      <div className="w-full max-w-md text-center">
        <motion.div
          animate={failed ? {} : { scale: [1, 1.08, 1] }}
          transition={{ repeat: Infinity, duration: 1.8, ease: 'easeInOut' }}
          className={`mx-auto mb-6 flex h-16 w-16 items-center justify-center rounded-2xl ${
            failed ? 'bg-rose-50 text-rose-600' : 'bg-[var(--color-accent-soft)] text-[var(--color-accent)]'
          }`}
        >
          {failed ? <AlertTriangle size={28} /> : <Sparkles size={28} />}
        </motion.div>

        {failed ? (
          <>
            <h1 className="text-xl font-semibold tracking-tight">Analysis failed</h1>
            <p className="mt-2 text-sm text-[var(--color-muted)]">
              {status?.error?.split('\n')[0] || 'Something went wrong while analyzing this project.'}
            </p>
            <div className="mt-6 flex justify-center gap-2">
              <button
                onClick={() => retry.mutate()}
                className="rounded-xl bg-[var(--color-accent)] px-4 py-2 text-sm font-medium text-white"
              >
                Try again
              </button>
              <button
                onClick={() => navigate('/')}
                className="rounded-xl border border-[var(--color-line)] px-4 py-2 text-sm font-medium"
              >
                Back
              </button>
            </div>
          </>
        ) : (
          <>
            <h1 className="text-xl font-semibold tracking-tight">
              {drillPhase ? 'Opening your project' : 'Analyzing your project'}
            </h1>
            <p className="mt-2 text-sm text-[var(--color-muted)]">
              {drillPhase
                ? 'High-level features are ready. Sub-features will drill down in the background.'
                : 'Feavibe is reading the code, detecting features, and building explanations.'}
            </p>
            <div className="mt-8">
              <ProgressBar value={drillPhase ? 100 : (status?.progress ?? 3)} />
              <div className="mt-3 flex items-center justify-between text-sm">
                <span className="text-[var(--color-muted)]">
                  {drillPhase
                    ? 'High-level analysis complete'
                    : (status?.step ?? 'Starting…')}
                </span>
                {!drillPhase && (
                  <span className="font-medium tabular-nums">{status?.progress ?? 0}%</span>
                )}
              </div>
            </div>
            {canEnterProject && (
              <button
                type="button"
                onClick={() => navigate(`/project/${projectId}/dashboard`)}
                className="mt-6 text-sm font-medium text-[var(--color-accent)] hover:underline"
              >
                Go to dashboard now
              </button>
            )}
          </>
        )}
      </div>
    </div>
  )
}
