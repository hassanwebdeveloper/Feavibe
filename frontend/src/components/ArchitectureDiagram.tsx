import { ArrowDown, Layers } from 'lucide-react'
import type { ArchitectureLayer } from '../lib/types'
import { EmptyState } from './ui'

export default function ArchitectureDiagram({
  layers,
}: {
  layers: ArchitectureLayer[]
}) {
  const present = layers.filter((l) => l.present)

  if (present.length === 0) {
    return <EmptyState title="No architecture detected yet" />
  }

  return (
    <div className="flex flex-col items-center py-2">
      {present.map((layer, i) => (
        <div key={layer.key} className="flex w-full max-w-sm flex-col items-center">
          <div className="w-full rounded-xl border border-[var(--color-line)] bg-[var(--color-surface)] px-5 py-3.5 text-center shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
            <div className="flex items-center justify-center gap-2 font-medium">
              <Layers size={15} className="text-[var(--color-accent)]" />
              {layer.label}
            </div>
            {layer.detail && (
              <div className="mt-0.5 text-xs text-[var(--color-muted)]">{layer.detail}</div>
            )}
          </div>
          {i < present.length - 1 && (
            <ArrowDown size={18} className="my-1.5 text-[var(--color-muted)]" />
          )}
        </div>
      ))}
    </div>
  )
}
