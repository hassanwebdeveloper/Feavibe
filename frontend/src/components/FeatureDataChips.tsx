import type { LucideIcon } from 'lucide-react'
import { Cog, Database, FileCode2, LayoutTemplate, Route } from 'lucide-react'
import type { FeatureDataInfo } from '../lib/types'
import { filePathCount } from '../lib/filePaths'
import { cn } from '../lib/cn'

type ChipItem = {
  key: string
  label: string
  count: number
  icon: LucideIcon
}

function buildItems(
  data: FeatureDataInfo | undefined,
  fileCount?: number,
  filePaths?: string[],
): ChipItem[] {
  const d = data ?? { api_count: 0, service_count: 0, model_count: 0, page_count: 0 }
  const items: ChipItem[] = [
    { key: 'apis', label: 'APIs', count: d.api_count, icon: Route },
    { key: 'services', label: 'Services', count: d.service_count, icon: Cog },
    { key: 'models', label: 'Database', count: d.model_count, icon: Database },
    { key: 'pages', label: 'Frontend', count: d.page_count, icon: LayoutTemplate },
  ]
  const files =
    filePaths != null && filePaths.length > 0
      ? filePathCount(filePaths)
      : fileCount != null
        ? fileCount
        : 0
  if (files > 0) {
    items.push({ key: 'files', label: 'Files', count: files, icon: FileCode2 })
  }
  return items.filter((i) => i.count > 0)
}

export function FeatureDataChips({
  data,
  fileCount,
  filePaths,
  size = 'sm',
  className,
}: {
  data?: FeatureDataInfo
  fileCount?: number
  filePaths?: string[]
  size?: 'sm' | 'xs'
  className?: string
}) {
  const items = buildItems(data, fileCount, filePaths)
  if (!items.length) return null

  return (
    <div className={cn('flex flex-wrap gap-1.5', className)}>
      {items.map(({ key, label, count, icon: Icon }) => (
        <span
          key={key}
          className={cn(
            'inline-flex items-center gap-1 rounded-md bg-[var(--color-canvas)] text-[var(--color-muted)]',
            size === 'xs' ? 'px-1.5 py-0.5 text-[10px]' : 'px-2 py-0.5 text-xs',
          )}
          title={`${count} ${label.toLowerCase()}`}
        >
          <Icon size={size === 'xs' ? 11 : 12} className="shrink-0" />
          <span className="tabular-nums">{count}</span>
          <span className={size === 'xs' ? 'hidden sm:inline' : ''}>{label}</span>
        </span>
      ))}
    </div>
  )
}

export function hasFeatureData(
  data?: FeatureDataInfo,
  fileCount?: number,
  filePaths?: string[],
): boolean {
  return buildItems(data, fileCount, filePaths).length > 0
}
