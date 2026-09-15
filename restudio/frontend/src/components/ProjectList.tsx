import { useCallback, useEffect, useState } from 'react'
import type { ProjectMeta } from '../types'
import { deleteProject, listProjects } from '../api'

interface Props {
  onSelect: (id: string) => void
  onCreate: () => void
  refreshKey: number
  selectedId: string | null
}

export default function ProjectList({ onSelect, onCreate, refreshKey, selectedId }: Props) {
  const [projects, setProjects] = useState<ProjectMeta[]>([])
  const [deleting, setDeleting] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      const data = await listProjects()
      setProjects(data.projects)
    } catch {
      // silently fail; server may not be running
    }
  }, [])

  useEffect(() => {
    load()
  }, [load, refreshKey])

  const handleDelete = async (id: string) => {
    try {
      await deleteProject(id)
      setProjects((prev) => prev.filter((p) => p.id !== id))
      setDeleting(null)
    } catch {
      // keep the dialog open
    }
  }

  if (projects.length === 0) {
    return (
      <div className="text-center py-16 text-gray-500 space-y-3">
        <p className="text-lg">No projects yet</p>
        <p className="text-sm">Create one to get started.</p>
        <button
          onClick={onCreate}
          className="inline-block bg-indigo-600 text-white px-4 py-2 rounded hover:bg-indigo-700"
        >
          + New Project
        </button>
      </div>
    )
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="font-semibold text-lg">Projects</h2>
        <button
          onClick={onCreate}
          className="bg-indigo-600 text-white px-3 py-1.5 rounded text-sm hover:bg-indigo-700"
        >
          + New Project
        </button>
      </div>

      <div className="bg-white rounded-lg border overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b bg-gray-50 text-left">
              <th className="py-2 px-3 font-medium">Name</th>
              <th className="py-2 px-3 font-medium">Status</th>
              <th className="py-2 px-3 font-medium">Created</th>
              <th className="py-2 px-3 font-medium w-16" />
            </tr>
          </thead>
          <tbody>
            {projects.map((p) => (
              <tr
                key={p.id}
                onClick={() => onSelect(p.id)}
                className={`border-b last:border-0 cursor-pointer hover:bg-indigo-50 transition-colors ${
                  p.id === selectedId ? 'bg-indigo-50 ring-1 ring-indigo-200' : ''
                }`}
              >
                <td className="py-2 px-3 font-medium">{p.name}</td>
                <td className="py-2 px-3">
                  <span className="text-xs px-2 py-0.5 rounded-full bg-gray-100 text-gray-600">
                    {p.status}
                  </span>
                </td>
                <td className="py-2 px-3 text-gray-500 text-xs">
                  {p.created_at ? p.created_at.slice(0, 10) : '-'}
                </td>
                <td className="py-2 px-3">
                  <button
                    onClick={(e) => {
                      e.stopPropagation()
                      setDeleting(p.id)
                    }}
                    className="text-red-600 text-xs hover:underline"
                  >
                    Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Delete confirmation modal */}
      {deleting && (
        <ConfirmDialog
          open
          title="Delete project"
          message={`Are you sure you want to delete "${deleting}"? This removes all stage data and artifacts permanently.`}
          confirmLabel="Delete"
          variant="danger"
          onConfirm={() => handleDelete(deleting)}
          onCancel={() => setDeleting(null)}
        />
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Inline ConfirmDialog — simple enough to live here
// ---------------------------------------------------------------------------

function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel = 'OK',
  variant = 'default',
  onConfirm,
  onCancel,
}: {
  open: boolean
  title: string
  message: string
  confirmLabel?: string
  variant?: 'danger' | 'default'
  onConfirm: () => void
  onCancel: () => void
}) {
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30">
      <div className="bg-white rounded-lg shadow-xl max-w-sm w-full p-5 space-y-4">
        <h3 className="font-semibold">{title}</h3>
        <p className="text-sm text-gray-600">{message}</p>
        <div className="flex justify-end gap-2">
          <button
            onClick={onCancel}
            className="px-3 py-1.5 rounded text-sm border hover:bg-gray-50"
          >
            Cancel
          </button>
          <button
            onClick={onConfirm}
            className={`px-3 py-1.5 rounded text-sm text-white ${
              variant === 'danger'
                ? 'bg-red-600 hover:bg-red-700'
                : 'bg-indigo-600 hover:bg-indigo-700'
            }`}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  )
}
