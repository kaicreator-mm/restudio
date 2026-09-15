import { useCallback, useEffect, useMemo, useState } from 'react'
import type { SegmentData, TranscriptData } from '../types'
import { getStage, updateSegmentsBatch, upsertTerm, getProjectGlossaryTerms } from '../api'
import { formatTimestamp } from '../utils/format'

interface Props {
  projectId: string
  pausedStage: 'x2t' | 't2t'
  glossaryId: string | null
  onContinue: () => void
  visible: boolean
}

/** A single editable segment row. */
function SegmentRow({
  seg,
  selected,
  onToggleSelect,
  onChange,
  onGlossaryWriteback,
}: {
  seg: SegmentData
  selected: boolean
  onToggleSelect: (id: string) => void
  onChange: (id: string, text: string) => void
  onGlossaryWriteback: (id: string, src: string, tgt: string) => void
}) {
  const [glossarySrc, setGlossarySrc] = useState('')
  const [glossaryTgt, setGlossaryTgt] = useState('')

  const hasTiming = seg.start_ms !== null && seg.end_ms !== null

  return (
    <div className={`border rounded p-3 space-y-2 ${selected ? 'bg-indigo-50 border-indigo-300' : 'bg-gray-50'}`}>
      <div className="flex items-center gap-2 text-xs text-gray-500">
        <input
          type="checkbox"
          checked={selected}
          onChange={() => onToggleSelect(seg.id)}
          className="h-3 w-3"
        />
        {hasTiming && (
          <span className="font-mono">
            {formatTimestamp(seg.start_ms!)} → {formatTimestamp(seg.end_ms!)}
          </span>
        )}
        {seg.speaker_id && (
          <span className="px-1.5 py-0.5 rounded bg-indigo-100 text-indigo-700 font-medium">
            {seg.speaker_id}
          </span>
        )}
        {seg.meta?.emotion && (
          <span className="text-gray-400">[{seg.meta.emotion}]</span>
        )}
        {/* C2: automatic quality score from the quality_judge node */}
        {seg.meta?.quality_score?.overall !== undefined && (
          <span
            title={[
              `fidelity: ${seg.meta.quality_score.fidelity}`,
              `fluency: ${seg.meta.quality_score.fluency}`,
              `term_consistency: ${seg.meta.quality_score.term_consistency}`,
              ...(seg.meta.quality_issues?.length
                ? ['issues:', ...seg.meta.quality_issues.map((i: string) => `  - ${i}`)]
                : []),
            ].join('\n')}
            className={`px-1.5 py-0.5 rounded font-medium ${
              seg.meta.quality_score.overall < 3
                ? 'bg-red-100 text-red-700'
                : seg.meta.quality_score.overall < 4
                  ? 'bg-amber-100 text-amber-700'
                  : 'bg-green-100 text-green-700'
            }`}
          >
            ★ {seg.meta.quality_score.overall}
          </span>
        )}
        {/* D6: translated text estimated to overflow its time slot */}
        {seg.meta?.length_overflow && (
          <span
            title={
              `Estimated spoken time ${seg.meta.length_overflow.est_ms}ms exceeds the ` +
              `${seg.meta.length_overflow.slot_ms}ms slot. Consider shortening this line ` +
              'or enabling duration_constraint.'
            }
            className="px-1.5 py-0.5 rounded bg-orange-100 text-orange-700 font-medium"
          >
            ⏱ {Math.round((seg.meta.length_overflow.est_ms / seg.meta.length_overflow.slot_ms) * 100)}%
          </span>
        )}
      </div>

      <textarea
        value={seg.text}
        onChange={(e) => onChange(seg.id, e.target.value)}
        rows={2}
        className="w-full border rounded px-2 py-1 text-sm resize-y"
      />

      {/* Source text read-only (for T2T stage) */}
      {seg.meta?.source_text && (
        <p className="text-xs text-gray-400 italic">
          Source: {seg.meta.source_text}
        </p>
      )}

      {/* Glossary writeback */}
      <details className="text-xs">
        <summary className="text-indigo-600 cursor-pointer hover:underline">
          + Add to glossary
        </summary>
        <div className="flex gap-2 mt-2">
          <input
            value={glossarySrc}
            onChange={(e) => setGlossarySrc(e.target.value)}
            placeholder="source term"
            className="border rounded px-2 py-1 flex-1 text-xs"
          />
          <input
            value={glossaryTgt}
            onChange={(e) => setGlossaryTgt(e.target.value)}
            placeholder="target term"
            className="border rounded px-2 py-1 flex-1 text-xs"
          />
          <button
            onClick={() => {
              if (glossarySrc.trim() && glossaryTgt.trim()) {
                onGlossaryWriteback(seg.id, glossarySrc.trim(), glossaryTgt.trim())
                setGlossarySrc('')
                setGlossaryTgt('')
              }
            }}
            disabled={!glossarySrc.trim() || !glossaryTgt.trim()}
            className="bg-indigo-600 text-white px-2 py-1 rounded text-xs hover:bg-indigo-700 disabled:opacity-50"
          >
            Write
          </button>
        </div>
      </details>
    </div>
  )
}

export default function ProofreadPanel({
  projectId,
  pausedStage,
  glossaryId,
  onContinue,
  visible,
}: Props) {
  const [transcript, setTranscript] = useState<TranscriptData | null>(null)
  const [edits, setEdits] = useState<Record<string, string>>({})
  const [saving, setSaving] = useState(false)
  const [search, setSearch] = useState('')
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set())
  const [glossaryTerms, setGlossaryTerms] = useState<Record<string, string>>({})
  const [lowestFirst, setLowestFirst] = useState(false)

  const load = useCallback(async () => {
    try {
      const data = await getStage(projectId, pausedStage)
      setTranscript(data)
      setEdits({})
      setSelectedIds(new Set())
    } catch {
      // server may not be running
    }
  }, [projectId, pausedStage])

  // Fetch glossary terms for reference.
  useEffect(() => {
    if (!visible || !projectId) return
    getProjectGlossaryTerms(projectId).then((d) => setGlossaryTerms(d.terms)).catch(() => {})
  }, [visible, projectId])

  useEffect(() => {
    if (visible) load()
  }, [visible, load])

  // Derived values — computed unconditionally (hooks must run every render).
  const segments = useMemo(() => transcript?.segments ?? [], [transcript])

  // Filter by search text.
  const filteredSegments = useMemo(() => {
    let list = segments
    if (search.trim()) {
      const lower = search.toLowerCase()
      list = segments.filter(
        (s) =>
          s.text.toLowerCase().includes(lower) ||
          (s.meta?.source_text || '').toLowerCase().includes(lower) ||
          s.id.toLowerCase().includes(lower),
      )
    }
    if (lowestFirst) {
      // Scored segments first (worst on top), unscored keep their order after.
      const score = (s: SegmentData) => s.meta?.quality_score?.overall
      list = [...list].sort((a, b) => {
        const sa = score(a)
        const sb = score(b)
        if (sa === undefined && sb === undefined) return 0
        if (sa === undefined) return 1
        if (sb === undefined) return -1
        return sa - sb
      })
    }
    return list
  }, [segments, search, lowestFirst])

  const editedCount = Object.keys(edits).length

  if (!visible || !transcript) return null

  const handleTextChange = (id: string, text: string) => {
    setEdits((prev) => ({ ...prev, [id]: text }))
  }

  const handleGlossaryWriteback = async (_segId: string, src: string, tgt: string) => {
    if (glossaryId) {
      await upsertTerm(glossaryId, { source: src, target: tgt }).catch(() => {})
    }
    // Update local cache so the new term appears in the reference panel.
    setGlossaryTerms((prev) => ({ ...prev, [src]: tgt }))
  }

  const handleSaveAll = async () => {
    if (Object.keys(edits).length === 0) return
    setSaving(true)
    try {
      await updateSegmentsBatch(projectId, pausedStage, {
        segments: Object.entries(edits).map(([id, text]) => ({ id, text })),
      })
      setEdits({})
      await load()
    } catch {
      // keep unsaved edits
    } finally {
      setSaving(false)
    }
  }

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const toggleSelectAll = () => {
    if (selectedIds.size === filteredSegments.length) {
      setSelectedIds(new Set())
    } else {
      setSelectedIds(new Set(filteredSegments.map((s) => s.id)))
    }
  }

  return (
    <div className="bg-white rounded-lg border p-4 space-y-4">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div>
          <h3 className="font-semibold">
            Proofread: Stage {pausedStage.toUpperCase()}
          </h3>
          <p className="text-sm text-gray-500">
            {filteredSegments.length} of {segments.length} segments
            {editedCount > 0 && ` · ${editedCount} edited`}
            {selectedIds.size > 0 && ` · ${selectedIds.size} selected`}
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={handleSaveAll}
            disabled={saving || editedCount === 0}
            className="bg-indigo-600 text-white px-3 py-1.5 rounded text-sm hover:bg-indigo-700 disabled:opacity-50"
          >
            {saving ? 'Saving...' : `Save${editedCount > 0 ? ` (${editedCount})` : ''}`}
          </button>
          <button
            onClick={onContinue}
            className="bg-green-600 text-white px-3 py-1.5 rounded text-sm hover:bg-green-700"
          >
            Continue →
          </button>
        </div>
      </div>

      {/* Search + bulk select */}
      <div className="flex items-center gap-2 flex-wrap">
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search segments..."
          className="border rounded px-2 py-1 text-sm flex-1 min-w-[12rem]"
        />
        <label className="flex items-center gap-1 text-xs text-gray-500">
          <input
            type="checkbox"
            checked={filteredSegments.length > 0 && selectedIds.size === filteredSegments.length}
            onChange={toggleSelectAll}
            className="h-3 w-3"
          />
          Select all visible
        </label>
        <label className="flex items-center gap-1 text-xs text-gray-500">
          <input
            type="checkbox"
            checked={lowestFirst}
            onChange={(e) => setLowestFirst(e.target.checked)}
            className="h-3 w-3"
          />
          Lowest score first
        </label>
      </div>

      {/* Glossary terms reference */}
      {Object.keys(glossaryTerms).length > 0 && (
        <details className="text-xs">
          <summary className="text-indigo-600 cursor-pointer hover:underline">
            Glossary terms ({Object.keys(glossaryTerms).length})
          </summary>
          <div className="flex flex-wrap gap-1 mt-2 max-h-24 overflow-y-auto">
            {Object.entries(glossaryTerms).map(([src, tgt]) => (
              <span
                key={src}
                className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-700 border"
              >
                {src} → {tgt}
              </span>
            ))}
          </div>
        </details>
      )}

      {/* Segment list */}
      <div className="max-h-96 overflow-y-auto space-y-2">
        {filteredSegments.map((seg) => {
          const text = edits[seg.id] ?? seg.text
          return (
            <SegmentRow
              key={seg.id}
              seg={{ ...seg, text }}
              selected={selectedIds.has(seg.id)}
              onToggleSelect={toggleSelect}
              onChange={handleTextChange}
              onGlossaryWriteback={handleGlossaryWriteback}
            />
          )
        })}
        {filteredSegments.length === 0 && search && (
          <p className="text-sm text-gray-400 text-center py-4">No segments match "{search}"</p>
        )}
      </div>
    </div>
  )
}
