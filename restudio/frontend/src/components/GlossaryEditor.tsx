import { useEffect, useState } from 'react'
import type { GlossaryTemplate } from '../types'
import { getGlossary, updateGlossary, upsertTerm as upsertGlossaryTerm, deleteTerm as deleteGlossaryTerm } from '../api/glossaryTemplates'

interface Props {
  glossary: GlossaryTemplate
}

export default function GlossaryEditor({ glossary }: Props) {
  const [terms, setTerms] = useState<{ source: string; target: string; updated_at?: string }[]>([])
  const [source, setSource] = useState('')
  const [target, setTarget] = useState('')
  const [meta, setMeta] = useState<GlossaryTemplate>(glossary)
  const [dirty, setDirty] = useState(false)

  const load = async () => {
    const data = await getGlossary(glossary.id)
    setTerms(data.terms || [])
    if (data.glossary) setMeta(data.glossary)
  }

  useEffect(() => {
    load()
  }, [glossary.id])

  const saveMeta = async () => {
    await updateGlossary(glossary.id, {
      name: meta.name,
      description: meta.description,
      source_lang: meta.source_lang,
      target_lang: meta.target_lang,
    })
    setDirty(false)
  }

  const saveTerm = async () => {
    if (!source.trim() || !target.trim()) return
    await upsertGlossaryTerm(glossary.id, { source: source.trim(), target: target.trim() })
    setSource('')
    setTarget('')
    load()
  }

  const removeTerm = async (src: string) => {
    await deleteGlossaryTerm(glossary.id, src)
    load()
  }

  return (
    <div className="bg-white rounded-lg border p-4 space-y-4">
      <div className="space-y-3">
        <div className="grid grid-cols-2 gap-3">
          <label className="flex flex-col gap-1 text-sm">
            <span className="text-gray-500">Name</span>
            <input
              value={meta.name}
              onChange={(e) => { setMeta({ ...meta, name: e.target.value }); setDirty(true) }}
              className="border rounded px-2 py-1 text-sm"
            />
          </label>
          <label className="flex flex-col gap-1 text-sm">
            <span className="text-gray-500">Description</span>
            <input
              value={meta.description}
              onChange={(e) => { setMeta({ ...meta, description: e.target.value }); setDirty(true) }}
              className="border rounded px-2 py-1 text-sm"
            />
          </label>
          <label className="flex flex-col gap-1 text-sm">
            <span className="text-gray-500">Source language</span>
            <input
              value={meta.source_lang}
              onChange={(e) => { setMeta({ ...meta, source_lang: e.target.value }); setDirty(true) }}
              className="border rounded px-2 py-1 text-sm"
            />
          </label>
          <label className="flex flex-col gap-1 text-sm">
            <span className="text-gray-500">Target language</span>
            <input
              value={meta.target_lang}
              onChange={(e) => { setMeta({ ...meta, target_lang: e.target.value }); setDirty(true) }}
              className="border rounded px-2 py-1 text-sm"
            />
          </label>
        </div>

        {dirty && (
          <button
            onClick={saveMeta}
            className="bg-indigo-600 text-white px-3 py-1.5 rounded text-sm hover:bg-indigo-700"
          >
            Save metadata
          </button>
        )}
      </div>

      <hr className="border-gray-100" />

      <h3 className="font-semibold">Terms</h3>
      <div className="flex gap-2">
        <input
          value={source}
          onChange={(e) => setSource(e.target.value)}
          placeholder="source term"
          className="border rounded px-2 py-1 text-sm flex-1"
        />
        <input
          value={target}
          onChange={(e) => setTarget(e.target.value)}
          placeholder="target term"
          className="border rounded px-2 py-1 text-sm flex-1"
        />
        <button
          onClick={saveTerm}
          className="bg-indigo-600 text-white px-3 py-1 rounded text-sm hover:bg-indigo-700"
        >
          Add
        </button>
      </div>

      <table className="w-full text-sm">
        <thead>
          <tr className="border-b">
            <th className="text-left py-1">Source</th>
            <th className="text-left py-1">Target</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {terms.map((t) => (
            <tr key={t.source} className="border-b last:border-0">
              <td className="py-1">{t.source}</td>
              <td className="py-1">{t.target}</td>
              <td className="py-1 text-right">
                <button
                  onClick={() => removeTerm(t.source)}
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
  )
}
