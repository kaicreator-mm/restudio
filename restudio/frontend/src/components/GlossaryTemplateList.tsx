import { useCallback, useEffect, useState } from 'react'
import type { GlossaryTemplate } from '../types'
import {
  createGlossary,
  deleteGlossary,
  listGlossaries,
} from '../api/glossaryTemplates'
import GlossaryEditor from './GlossaryEditor'

export default function GlossaryTemplateList() {
  const [glossaries, setGlossaries] = useState<GlossaryTemplate[]>([])
  const [editingId, setEditingId] = useState<string | null>(null)
  const [creating, setCreating] = useState(false)
  const [newId, setNewId] = useState('')
  const [newName, setNewName] = useState('')
  const [newSourceLang, setNewSourceLang] = useState('')
  const [newTargetLang, setNewTargetLang] = useState('')

  const load = useCallback(async () => {
    const data = await listGlossaries()
    setGlossaries(data.glossaries)
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const handleCreate = async () => {
    if (!newId.trim() || !newName.trim()) return
    await createGlossary({
      glossary_id: newId.trim(),
      name: newName.trim(),
      source_lang: newSourceLang.trim(),
      target_lang: newTargetLang.trim(),
    })
    setNewId('')
    setNewName('')
    setNewSourceLang('')
    setNewTargetLang('')
    setCreating(false)
    load()
  }

  const handleDelete = async (id: string) => {
    await deleteGlossary(id)
    load()
  }

  const selected = glossaries.find((g) => g.id === editingId)

  if (selected) {
    return (
      <div className="space-y-3">
        <button
          onClick={() => setEditingId(null)}
          className="text-sm text-indigo-600 hover:underline"
        >
          ← Back to glossaries
        </button>
        <GlossaryEditor glossary={selected} />
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="font-semibold text-lg">Glossary Templates</h2>
        <button
          onClick={() => setCreating(true)}
          className="bg-indigo-600 text-white px-3 py-1.5 rounded text-sm hover:bg-indigo-700"
        >
          + New glossary
        </button>
      </div>

      {creating && (
        <div className="bg-white rounded-lg border p-4 space-y-3">
          <h3 className="font-semibold">Create Glossary Template</h3>
          <div className="grid grid-cols-2 gap-3">
            <input
              value={newId}
              onChange={(e) => setNewId(e.target.value)}
              placeholder="glossary-id"
              className="border rounded px-2 py-1 text-sm"
            />
            <input
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="Display name"
              className="border rounded px-2 py-1 text-sm"
            />
            <input
              value={newSourceLang}
              onChange={(e) => setNewSourceLang(e.target.value)}
              placeholder="Source lang (e.g. en)"
              className="border rounded px-2 py-1 text-sm"
            />
            <input
              value={newTargetLang}
              onChange={(e) => setNewTargetLang(e.target.value)}
              placeholder="Target lang (e.g. zh-CN)"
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
              <th className="py-2 px-3 font-medium">Lang pair</th>
              <th className="py-2 px-3 font-medium w-24" />
            </tr>
          </thead>
          <tbody>
            {glossaries.map((g) => (
              <tr key={g.id} className="border-b last:border-0 hover:bg-gray-50">
                <td className="py-2 px-3 font-mono text-xs">{g.id}</td>
                <td className="py-2 px-3">{g.name}</td>
                <td className="py-2 px-3 text-gray-500">
                  {g.source_lang} → {g.target_lang}
                </td>
                <td className="py-2 px-3 flex gap-2">
                  <button
                    onClick={() => setEditingId(g.id)}
                    className="text-indigo-600 text-xs hover:underline"
                  >
                    Edit
                  </button>
                  <button
                    onClick={() => handleDelete(g.id)}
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
