import { useCallback, useEffect, useState } from 'react'
import type { VoiceAsset } from '../api/voices'
import { createVoice, deleteVoice, listVoices, updateVoice } from '../api/voices'

/* D2: Voice asset library — reusable voice-cloning references applied
   automatically by T2X outputs via params["voice_id"]. */

const EMPTY: VoiceAsset = {
  id: '',
  name: '',
  description: '',
  language: '',
  ref_audio_path: '',
  ref_text: '',
}

export default function VoiceAssetList() {
  const [voices, setVoices] = useState<VoiceAsset[]>([])
  const [form, setForm] = useState<VoiceAsset>(EMPTY)
  const [editingId, setEditingId] = useState<string | null>(null) // null = closed
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      const data = await listVoices()
      setVoices(data.voices)
    } catch {
      /* list is best-effort */
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const closeForms = () => {
    setCreating(false)
    setEditingId(null)
    setForm(EMPTY)
    setError('')
  }

  const handleSubmit = async () => {
    setError('')
    try {
      if (creating) {
        await createVoice(form)
      } else if (editingId) {
        const { id: _id, ...body } = form
        await updateVoice(editingId, body)
      }
      closeForms()
      load()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const handleDelete = async (id: string) => {
    await deleteVoice(id)
    load()
  }

  const startEdit = (v: VoiceAsset) => {
    setCreating(false)
    setEditingId(v.id)
    setForm(v)
    setError('')
  }

  const formOpen = creating || editingId !== null
  const valid = form.id.trim() !== '' && form.name.trim() !== '' && form.ref_audio_path.trim() !== ''

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="font-semibold text-lg">Voice Assets</h2>
        <button
          onClick={() => {
            setEditingId(null)
            setForm(EMPTY)
            setError('')
            setCreating(true)
          }}
          className="bg-indigo-600 text-white px-3 py-1.5 rounded text-sm hover:bg-indigo-700"
        >
          + New voice
        </button>
      </div>

      <p className="text-sm text-gray-500">
        Reusable reference recordings for voice-cloning TTS. Set a T2X output's{' '}
        <code className="font-mono text-xs bg-gray-100 px-1 rounded">voice_id</code> param to one of
        these ids and the pipeline applies it automatically.
      </p>

      {formOpen && (
        <div className="bg-white rounded-lg border p-4 space-y-3">
          <h3 className="font-semibold">{creating ? 'Create Voice Asset' : `Edit “${editingId}”`}</h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input
              value={form.id}
              onChange={(e) => setForm({ ...form, id: e.target.value })}
              placeholder="voice-id"
              disabled={!creating}
              className="border rounded px-2 py-1 text-sm disabled:bg-gray-100"
            />
            <input
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="Display name"
              className="border rounded px-2 py-1 text-sm"
            />
            <input
              value={form.language}
              onChange={(e) => setForm({ ...form, language: e.target.value })}
              placeholder="Language (e.g. en, zh)"
              className="border rounded px-2 py-1 text-sm"
            />
            <input
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              placeholder="Description"
              className="border rounded px-2 py-1 text-sm"
            />
            <input
              value={form.ref_audio_path}
              onChange={(e) => setForm({ ...form, ref_audio_path: e.target.value })}
              placeholder="/path/to/reference.wav"
              className="border rounded px-2 py-1 text-sm sm:col-span-2 font-mono"
            />
            <textarea
              value={form.ref_text}
              onChange={(e) => setForm({ ...form, ref_text: e.target.value })}
              placeholder="Transcript of the reference audio (improves cloning quality)"
              rows={2}
              className="border rounded px-2 py-1 text-sm sm:col-span-2"
            />
          </div>
          {error && <p className="text-sm text-red-600">{error}</p>}
          <div className="flex gap-2">
            <button
              onClick={closeForms}
              className="px-3 py-1.5 rounded text-sm border hover:bg-gray-50"
            >
              Cancel
            </button>
            <button
              onClick={handleSubmit}
              disabled={!valid}
              className="bg-indigo-600 text-white px-3 py-1.5 rounded text-sm hover:bg-indigo-700 disabled:opacity-50"
            >
              {creating ? 'Create' : 'Save'}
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
              <th className="py-2 px-3 font-medium">Language</th>
              <th className="py-2 px-3 font-medium">Reference audio</th>
              <th className="py-2 px-3 font-medium w-24" />
            </tr>
          </thead>
          <tbody>
            {voices.length === 0 && (
              <tr>
                <td colSpan={5} className="py-6 text-center text-gray-400">
                  No voice assets yet.
                </td>
              </tr>
            )}
            {voices.map((v) => (
              <tr key={v.id} className="border-b last:border-0 hover:bg-gray-50">
                <td className="py-2 px-3 font-mono text-xs">{v.id}</td>
                <td className="py-2 px-3">{v.name}</td>
                <td className="py-2 px-3 text-gray-500">{v.language || '-'}</td>
                <td className="py-2 px-3 font-mono text-xs text-gray-500 max-w-64 truncate" title={v.ref_audio_path}>
                  {v.ref_audio_path}
                </td>
                <td className="py-2 px-3 flex gap-2">
                  <button
                    onClick={() => startEdit(v)}
                    className="text-indigo-600 text-xs hover:underline"
                  >
                    Edit
                  </button>
                  <button
                    onClick={() => handleDelete(v.id)}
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
