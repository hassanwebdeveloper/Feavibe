import { useNavigate, useParams } from 'react-router-dom'
import { Layers } from 'lucide-react'
import type { FeatureCard as FeatureCardType } from '../lib/types'
import { Card, ComplexityBadge } from './ui'
import { FeatureDataChips } from './FeatureDataChips'

export default function FeatureCard({ feature }: { feature: FeatureCardType }) {
  const navigate = useNavigate()
  const { id } = useParams()

  return (
    <Card
      onClick={() => navigate(`/project/${id}/features/${feature.slug}`)}
      className="flex h-full flex-col p-5"
    >
      <div className="mb-2 flex items-start justify-between gap-2">
        <h3 className="font-semibold tracking-tight">{feature.name}</h3>
        <ComplexityBadge level={feature.complexity} />
      </div>
      <p className="line-clamp-3 flex-1 text-sm text-[var(--color-muted)]">
        {feature.description || 'A functional area of this project.'}
      </p>
      <div className="mt-4 flex flex-wrap items-center gap-2">
        <FeatureDataChips data={feature.data_info} filePaths={feature.file_paths} />
        {(feature.sub_feature_count ?? 0) > 0 && (
          <span className="inline-flex items-center gap-1 rounded-md bg-[var(--color-canvas)] px-2 py-0.5 text-xs text-[var(--color-muted)]">
            <Layers size={12} />
            {feature.sub_feature_count} sub-feature{feature.sub_feature_count === 1 ? '' : 's'}
          </span>
        )}
      </div>
    </Card>
  )
}
