import { useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { api } from '../lib/api'
import { Card, Spinner, PageHeader } from '../components/ui'
import ArchitectureDiagram from '../components/ArchitectureDiagram'

export default function Architecture() {
  const { id } = useParams()
  const projectId = Number(id)

  const { data, isLoading } = useQuery({
    queryKey: ['dashboard', projectId],
    queryFn: () => api.dashboard(projectId),
  })

  return (
    <div>
      <PageHeader
        title="Architecture"
        subtitle="How is this project organized? A high-level view, no implementation details."
      />
      {isLoading ? (
        <div className="flex h-[40vh] items-center justify-center">
          <Spinner className="h-6 w-6 text-[var(--color-muted)]" />
        </div>
      ) : (
        <Card className="mx-auto max-w-xl p-8">
          <ArchitectureDiagram layers={data?.architecture.layers ?? []} />
        </Card>
      )}
    </div>
  )
}
