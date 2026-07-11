import { useMemo, useState } from 'react'
import { ChevronRight, FileText, Folder, FolderOpen } from 'lucide-react'
import { filterFilePaths } from '../lib/filePaths'
import { buildFileTree, countLeafFiles, type FileTreeNode } from '../lib/fileTree'
import { Card } from './ui'
import { cn } from '../lib/cn'

function TreeNode({
  node,
  depth,
  defaultOpen,
}: {
  node: FileTreeNode
  depth: number
  defaultOpen: boolean
}) {
  const isFile = node.path !== null
  const [open, setOpen] = useState(defaultOpen || depth < 2)

  if (isFile) {
    return (
      <div
        className="flex items-center gap-1.5 py-1 text-sm"
        style={{ paddingLeft: depth * 14 + 4 }}
        title={node.path ?? undefined}
      >
        <FileText size={14} className="shrink-0 text-[var(--color-muted)]" />
        <span className="truncate font-mono text-[13px]">{node.name}</span>
      </div>
    )
  }

  const FolderIcon = open ? FolderOpen : Folder
  const leafCount = countLeafFiles(node)

  return (
    <div>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center gap-1.5 rounded-md py-1 text-left text-sm hover:bg-[var(--color-canvas)]"
        style={{ paddingLeft: depth * 14 + 4 }}
      >
        <ChevronRight
          size={14}
          className={cn(
            'shrink-0 text-[var(--color-muted)] transition-transform',
            open && 'rotate-90',
          )}
        />
        <FolderIcon size={14} className="shrink-0 text-[var(--color-muted)]" />
        <span className="truncate font-medium">{node.name}</span>
        {leafCount > 0 && (
          <span className="ml-auto shrink-0 pr-2 text-xs text-[var(--color-muted)]">
            {leafCount}
          </span>
        )}
      </button>
      {open &&
        node.children.map((child) => (
          <TreeNode
            key={`${child.path ?? child.name}-${depth}`}
            node={child}
            depth={depth + 1}
            defaultOpen={defaultOpen}
          />
        ))}
    </div>
  )
}

export function FileTree({ paths }: { paths: string[] }) {
  const files = useMemo(() => filterFilePaths(paths), [paths])
  const tree = useMemo(() => buildFileTree(files), [files])

  if (!files.length) {
    return (
      <p className="text-sm text-[var(--color-muted)]">No files mapped to this feature.</p>
    )
  }

  return (
    <Card className="max-h-[28rem] overflow-auto p-2">
      {tree.map((node) => (
        <TreeNode key={node.name} node={node} depth={0} defaultOpen />
      ))}
    </Card>
  )
}
