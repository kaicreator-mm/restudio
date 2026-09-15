import { useEffect, useState } from 'react'
import type { GlossaryTemplate, PipelineTemplate } from '../types'
import { listGlossaries } from '../api/glossaryTemplates'
import { listPipelineTemplates } from '../api/pipelineTemplates'

interface Props {
  open: boolean
  onClose: () => void
  onCreated: (id: string) => void
}

export default function CreateProjectDialog({ open, onClose, onCreated }: Props) {
  const [projectId, setProjectId] = useState('')
  const [name, setName] = useState('')
  const [inputType, setInputType] = useState('video')
  const [inputPath, setInputPath] = useState('')
  const [pipelineId, setPipelineId] = useState('')
  const [glossaryId, setGlossaryId] = useState('')
  const [pipelines, setPipelines] = useState<PipelineTemplate[]>([])
  const [glossaries, setGlossaries] = useState<GlossaryTemplate[]>([])
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!open) return
    listPipelineTemplates().then((d) => setPipelines(d.templates as PipelineTemplate[])).catch(() => {})
    listGlossaries().then((d) => setGlossaries(d.glossaries)).catch(() => {})
  }, [open])

  if (!open) return null

  const handleCreate = async () => {
    if (!projectId.trim() || !name.trim()) return
    setSaving(true)
    try {
      const res = await fetch('/api/projects', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          project_id: projectId.trim(),
          name: name.trim(),
          pipeline_template_id: pipelineId || null,
          glossary_template_id: glossaryId || null,
          input_type: inputType,
          input_path: inputPath.trim(),
        }),
      })
      if (!res.ok) throw new Error(await res.text())
      onCreated(projectId.trim())
      setProjectId('')
      setName('')
      setInputPath('')
      setPipelineId('')
      setGlossaryId('')
    } catch {
      // keep open
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30">
      <div className="bg-white rounded-lg shadow-xl max-w-lg w-full p-5 space-y-4">
        <h3 className="font-semibold">New Project</h3>

        <div className="grid grid-cols-2 gap-3">
          <label className="flex flex-col gap-1 text-sm">
            <span className="text-gray-600">Project ID</span>
            <input
              value={projectId}
              onChange={(e) => setProjectId(e.target.value)}
              className="border rounded px-2 py-1.5 text-sm"
              placeholder="my-project"
              autoFocus
            />
          </label>
          <label className="flex flex-col gap-1 text-sm">
            <span className="text-gray-600">Name</span>
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="border rounded px-2 py-1.5 text-sm"
              placeholder="My Project"
            />
          </label>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <label className="flex flex-col gap-1 text-sm">
            <span className="text-gray-600">Pipeline template</span>
            <select
              value={pipelineId}
              onChange={(e) => setPipelineId(e.target.value)}
              className="border rounded px-2 py-1.5 text-sm"
            >
              <option value="">— none —</option>
              {pipelines.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-sm">
            <span className="text-gray-600">Glossary template</span>
            <select
              value={glossaryId}
              onChange={(e) => setGlossaryId(e.target.value)}
              className="border rounded px-2 py-1.5 text-sm"
            >
              <option value="">— none —</option>
              {glossaries.map((g) => (
                <option key={g.id} value={g.id}>
                  {g.name} ({g.source_lang} → {g.target_lang})
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <label className="flex flex-col gap-1 text-sm">
            <span className="text-gray-600">Input type</span>
            <select
              value={inputType}
              onChange={(e) => setInputType(e.target.value)}
              className="border rounded px-2 py-1.5 text-sm"
            >
              <option value="video">video</option>
              <option value="audio">audio</option>
              <option value="text">text</option>
              <option value="image">image</option>
            </select>
          </label>
          <label className="flex flex-col gap-1 text-sm">
            <span className="text-gray-600">Input path</span>
            <div
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault()
                const file = e.dataTransfer.files?.[0]
                const path = (file as any)?.path || e.dataTransfer.getData('text')
                if (path) setInputPath(path)
              }}
              className="border border-dashed rounded px-3 py-2 text-sm space-y-2 hover:bg-gray-50"
            >
              <input
                value={inputPath}
                onChange={(e) => setInputPath(e.target.value)}
                className="w-full border rounded px-2 py-1.5"
                placeholder="/path/to/source or drop a file here"
              />
              <p className="text-xs text-gray-400">Drag and drop a file, or type the absolute path.</p>
            </div>
          </label>
        </div>

        <div className="flex justify-end gap-2">
          <button
            onClick={onClose}
            className="px-3 py-1.5 rounded text-sm border hover:bg-gray-50"
          >
            Cancel
          </button>
          <button
            onClick={handleCreate}
            disabled={saving || !projectId.trim() || !name.trim()}
            className="bg-indigo-600 text-white px-4 py-1.5 rounded text-sm hover:bg-indigo-700 disabled:opacity-50"
          >
            {saving ? 'Creating...' : 'Create'}
          </button>
        </div>
      </div>
    </div>
  )
}
