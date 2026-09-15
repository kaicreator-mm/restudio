import { useCallback, useEffect, useState } from 'react'
import type { PipelineTemplate } from '../types'
import {
  createPipelineTemplate,
  deletePipelineTemplate,
  listPipelineTemplates,
} from '../api/pipelineTemplates'
import PipelineTemplateEditor from './PipelineTemplateEditor'

export default function PipelineTemplateList() {
  const [templates, setTemplates] = useState<PipelineTemplate[]>([])
  const [editing, setEditing] = useState<PipelineTemplate | null>(null)
  const [creating, setCreating] = useState(false)
  const [newId, setNewId] = useState('')
  const [newName, setNewName] = useState('')

  const load = useCallback(async () => {
    const data = await listPipelineTemplates()
    setTemplates(data.templates as PipelineTemplate[])
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const handleCreate = async () => {
    if (!newId.trim() || !newName.trim()) return
    await createPipelineTemplate({ id: newId.trim(), name: newName.trim() })
    setNewId('')
    setNewName('')
    setCreating(false)
    load()
  }

  const handleDelete = async (id: string) => {
    await deletePipelineTemplate(id)
    load()
  }

  if (editing) {
    return (
      <div className="space-y-3">
        <button
          onClick={() => setEditing(null)}
          className="text-sm text-indigo-600 hover:underline"
        >
          ← Back to templates
        </button>
        <PipelineTemplateEditor template={editing} onSaved={load} />
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="font-semibold text-lg">Pipeline Templates</h2>
        <button
          onClick={() => setCreating(true)}
          className="bg-indigo-600 text-white px-3 py-1.5 rounded text-sm hover:bg-indigo-700"
        >
          + New template
        </button>
      </div>

      {creating && (
        <div className="bg-white rounded-lg border p-4 space-y-3">
          <h3 className="font-semibold">Create Pipeline Template</h3>
          <div className="grid grid-cols-2 gap-3">
            <input
              value={newId}
              onChange={(e) => setNewId(e.target.value)}
              placeholder="template-id"
              className="border rounded px-2 py-1 text-sm"
            />
            <input
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="Display name"
              className="border rounded px-2 py-1 text-sm"
            />
          </div>
          <div className="flex gap-2">
            <button
              onClick={() => setCreating(false)}
              className="px-3 py-1.5 rounded text-sm border hover:bg-gray-50"
            >
              Cancel
            </button>
            <button
              onClick={handleCreate}
              disabled={!newId.trim() || !newName.trim()}
              className="bg-indigo-600 text-white px-3 py-1.5 rounded text-sm hover:bg-indigo-700 disabled:opacity-50"
            >
              Create
            </button>
          </div>
        </div>
      )}

      <div className="bg-white rounded-lg border overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b bg-gray-50 text-left">
              <th className="py-2 px-3 font-medium">ID</th>
              <th className="py-2 px-3 font-medium">Name</th>
              <th className="py-2 px-3 font-medium">Description</th>
              <th className="py-2 px-3 font-medium w-24" />
            </tr>
          </thead>
          <tbody>
            {templates.map((t) => (
              <tr key={t.id} className="border-b last:border-0 hover:bg-gray-50">
                <td className="py-2 px-3 font-mono text-xs">{t.id}</td>
                <td className="py-2 px-3">{t.name}</td>
                <td className="py-2 px-3 text-gray-500">{t.description || '-'}</td>
                <td className="py-2 px-3 flex gap-2">
                  <button
                    onClick={() => setEditing(t)}
                    className="text-indigo-600 text-xs hover:underline"
                  >
                    Edit
                  </button>
                  <button
                    onClick={() => handleDelete(t.id)}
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
    </div>
  )
}
