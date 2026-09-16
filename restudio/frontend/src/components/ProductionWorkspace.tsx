import { useEffect, useMemo, useState } from 'react'
import { getEvidence, selectTarget, sendTargetChat, startTargetDesign } from '../api'
import type { EvidencePackage, TargetDesignSession } from '../types'

type Props = { projectId: string; onCompiled?: () => void }

export default function ProductionWorkspace({ projectId, onCompiled }: Props) {
  const [session, setSession] = useState<TargetDesignSession | null>(null)
  const [message, setMessage] = useState('')
  const [language, setLanguage] = useState('')
  const [busy, setBusy] = useState(false)
  const [evidence, setEvidence] = useState<EvidencePackage | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    setBusy(true)
    setError('')
    startTargetDesign(projectId)
      .then(setSession)
      .catch((e) => setError(String(e)))
      .finally(() => setBusy(false))
  }, [projectId])

  const certainty = useMemo(() => Math.round((session?.intent.certainty || 0) * 100), [session])

  async function sendChat() {
    if (!session || !message.trim()) return
    setBusy(true)
    setError('')
    try {
      setSession(await sendTargetChat(session.id, message.trim()))
      setMessage('')
    } catch (e) {
      setError(String(e))
    } finally {
      setBusy(false)
    }
  }

  async function choose(proposalId: string, needsLanguage: boolean) {
    if (!session) return
    if (needsLanguage && !language.trim()) {
      setError('This target needs an explicit target language. Restudio will not infer it from audience nationality.')
      return
    }
    setBusy(true)
    setError('')
    try {
      await selectTarget(session.id, proposalId, language.trim() || undefined)
      onCompiled?.()
      setEvidence(await getEvidence(projectId))
    } catch (e) {
      setError(String(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-5">
      <section className="bg-white border rounded-lg p-4 space-y-3">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold">Direction</h2>
            <p className="text-sm text-gray-600">Chat + structured choices turn a vague idea into a Target X contract.</p>
          </div>
          <span className="text-xs rounded bg-indigo-50 text-indigo-700 px-2 py-1">Intent completeness {certainty}%</span>
        </div>
        <div className="flex gap-2">
          <input
            className="border rounded px-3 py-2 flex-1 text-sm"
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') void sendChat() }}
            placeholder="例如：这个视频想给维修技师做培训，但还不知道输出什么"
          />
          <button disabled={busy} onClick={() => void sendChat()} className="px-4 py-2 rounded bg-indigo-600 text-white text-sm disabled:opacity-50">Send</button>
        </div>
        {session?.intent && (
          <div className="text-xs text-gray-600 grid sm:grid-cols-4 gap-2">
            <span>Purpose: {session.intent.purpose || '—'}</span>
            <span>Audience: {session.intent.audience || '—'}</span>
            <span>Context: {session.intent.usage_context || '—'}</span>
            <span>Language: {session.intent.desired_language || 'explicitly unset'}</span>
          </div>
        )}
        {(session?.unresolved_questions.length || 0) > 0 && (
          <div className="text-xs text-amber-800 bg-amber-50 border border-amber-100 rounded p-2">
            Still useful to confirm: {session?.unresolved_questions.join(' · ')}
          </div>
        )}
      </section>

      <section className="bg-white border rounded-lg p-4 space-y-3">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h3 className="font-semibold">Recommended Target X</h3>
            <p className="text-sm text-gray-500">Priority is a transparent heuristic, not model confidence. The human confirms the target.</p>
          </div>
          <input className="border rounded px-2 py-1 text-sm w-40" value={language} onChange={(e) => setLanguage(e.target.value)} placeholder="Target lang, e.g. my-MM" />
        </div>
        <div className="grid md:grid-cols-2 gap-3">
          {(session?.proposals || []).map((proposal) => (
            <article key={proposal.id} className={`border rounded p-3 space-y-2 ${proposal.available ? '' : 'opacity-60 bg-gray-50'}`}>
              <div className="flex justify-between gap-2">
                <strong className="text-sm">{proposal.title}</strong>
                <span className="text-xs text-gray-500">Priority {Math.round(proposal.score * 100)}%</span>
              </div>
              <p className="text-sm text-gray-600">{proposal.rationale}</p>
              {proposal.expected_value && <p className="text-xs text-gray-500">Expected value: {proposal.expected_value}</p>}
              {proposal.required_confirmations.length > 0 && <p className="text-xs text-amber-700">Confirm: {proposal.required_confirmations.join(', ')}</p>}
              {!proposal.available && proposal.unavailable_reason && <p className="text-xs text-gray-700">Not executable in this baseline: {proposal.unavailable_reason}</p>}
              <button
                disabled={busy || !proposal.available}
                onClick={() => void choose(proposal.id, proposal.required_confirmations.includes('target_language'))}
                className="text-sm text-indigo-700 hover:underline disabled:text-gray-400 disabled:no-underline"
              >
                {proposal.available ? 'Use this direction →' : 'Unavailable'}
              </button>
            </article>
          ))}
        </div>
      </section>

      {evidence && (
        <section className="bg-white border rounded-lg p-4 space-y-2">
          <h3 className="font-semibold">Evidence</h3>
          <p className="text-sm">Accepted: <strong>{evidence.accepted ? 'yes' : 'not yet'}</strong> · Runtime status: {evidence.status}</p>
          {evidence.required_outputs.length > 0 && <p className="text-xs text-gray-600">Required outputs: {evidence.required_outputs.join(', ')}</p>}
          <div className="text-xs text-gray-600">{Object.entries(evidence.checks).map(([key, value]) => <div key={key}>{value ? '✓' : '○'} {key}</div>)}</div>
          {evidence.acceptance_failures.length > 0 && (
            <div className="text-xs text-amber-800 bg-amber-50 border border-amber-100 rounded p-2">Blocking acceptance: {evidence.acceptance_failures.join(', ')}</div>
          )}
        </section>
      )}
      {error && <div className="text-sm text-red-700 bg-red-50 border border-red-100 rounded p-3">{error}</div>}
    </div>
  )
}
