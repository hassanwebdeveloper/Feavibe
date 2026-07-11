import { useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { api } from '../lib/api'
import { Spinner, EmptyState, PageHeader } from '../components/ui'
import FeatureCard from '../components/FeatureCard'

export default function Features() {
  const { id } = useParams()
  const projectId = Number(id)

  const { data: features, isLoading } = useQuery({
    queryKey: ['features', projectId],
    queryFn: () => api.features(projectId),
  })

  return (
    <div>
      <PageHeader
        title="Features"
        subtitle="Explore this project by business capability, not folders."
      />
      {isLoading ? (
        <div className="flex h-[40vh] items-center justify-center">
          <Spinner className="h-6 w-6 text-[var(--color-muted)]" />
        </div>
      ) : features && features.length > 0 ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {features.map((f) => (
            <FeatureCard key={f.slug} feature={f} />
          ))}
        </div>
      ) : (
        <EmptyState title="No features detected" hint="Try re-analyzing the project." />
      )}
    </div>
  )
}
