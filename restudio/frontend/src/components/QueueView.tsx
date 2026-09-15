import { useCallback, useEffect, useState } from 'react'
import { cancelRun, getQueue, listRuns } from '../api/runs'
import type { RunInfo } from '../api/runs'

const STATUS_STYLES: Record<string, string> = {
  running: 'bg-green-100 text-green-700',
  queued: 'bg-blue-100 text-blue-700',
  paused: 'bg-amber-100 text-amber-700',
  completed: 'bg-gray-100 text-gray-600',
  failed: 'bg-red-100 text-red-700',
  cancelled: 'bg-gray-100 text-gray-400 line-through',
}

function StatusBadge({ status }: { status: string }) {
  return (
    <span className={`text-xs px-2 py-0.5 rounded-full ${STATUS_STYLES[status] || 'bg-gray-100 text-gray-600'}`}>
      {status}
    </span>
  )
}

function CancelButton({ runId, onDone }: { runId: string; onDone: () => void }) {
  return (
    <button
      onClick={async () => {
        await cancelRun(runId).catch(() => {})
        onDone()
      }}
      className="text-red-600 text-xs hover:underline"
    >
      Cancel
    </button>
  )
}

/** Batch queue view (D1): the active run, the FIFO line, and recent history. */
export default function QueueView({ onSelectProject }: { onSelectProject: (id: string) => void }) {
  const [active, setActive] = useState<RunInfo | null>(null)
  const [queued, setQueued] = useState<RunInfo[]>([])
  const [history, setHistory] = useState<RunInfo[]>([])
  const [refreshKey, setRefreshKey] = useState(0)

  const load = useCallback(async () => {
    try {
      const q = await getQueue()
      setActive(q.active)
      setQueued(q.queued)
      const runs = await listRuns()
      // History = everything not currently active/queued, most recent first.
      const live = new Set(
        [q.active, ...q.queued].filter(Boolean).map((r) => (r as RunInfo).run_id),
      )
      setHistory(runs.runs.filter((r) => !live.has(r.run_id)).slice(0, 20))
    } catch {
      // server may not be running
    }
  }, [])

  useEffect(() => {
    load()
    const timer = setInterval(load, 2000) // poll while the tab is open
    return () => clearInterval(timer)
  }, [load, refreshKey])

  const bump = () => setRefreshKey((k) => k + 1)

  return (
    <div className="space-y-6">
      <div>
        <h2 className="font-semibold text-lg mb-2">Queue</h2>
        <p className="text-sm text-gray-500 mb-3">
          Runs execute one at a time (FIFO). Cancelling a queued run removes it; cancelling the
          active run stops it at the next stage boundary.
        </p>

        <div className="bg-white rounded-lg border overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b bg-gray-50 text-left">
                <th className="py-2 px-3 font-medium">Run</th>
                <th className="py-2 px-3 font-medium">Project</th>
                <th className="py-2 px-3 font-medium">Status</th>
                <th className="py-2 px-3 font-medium w-16" />
              </tr>
            </thead>
            <tbody>
              {active && (
                <tr className="border-b bg-green-50/40">
                  <td className="py-2 px-3 font-mono text-xs">{active.run_id}</td>
                  <td className="py-2 px-3">
                    <button onClick={() => onSelectProject(active.project_id)} className="text-indigo-600 hover:underline">
                      {active.project_id}
                    </button>
                  </td>
                  <td className="py-2 px-3"><StatusBadge status={active.status} /></td>
                  <td className="py-2 px-3"><CancelButton runId={active.run_id} onDone={bump} /></td>
                </tr>
              )}
              {queued.map((r) => (
                <tr key={r.run_id} className="border-b last:border-0">
                  <td className="py-2 px-3 font-mono text-xs">{r.run_id}</td>
                  <td className="py-2 px-3">
                    <button onClick={() => onSelectProject(r.project_id)} className="text-indigo-600 hover:underline">
                      {r.project_id}
                    </button>
                  </td>
                  <td className="py-2 px-3"><StatusBadge status={r.status} /></td>
                  <td className="py-2 px-3"><CancelButton runId={r.run_id} onDone={bump} /></td>
                </tr>
              ))}
              {!active && queued.length === 0 && (
                <tr>
                  <td colSpan={4} className="py-6 text-center text-gray-400 text-sm">
                    Queue is empty — start a run from a project's Pipeline tab.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {history.length > 0 && (
        <div>
          <h3 className="font-medium text-sm text-gray-600 mb-2">Recent runs</h3>
          <div className="bg-white rounded-lg border overflow-hidden">
            <table className="w-full text-sm">
              <tbody>
                {history.map((r) => (
                  <tr key={r.run_id} className="border-b last:border-0">
                    <td className="py-1.5 px-3 font-mono text-xs text-gray-500">{r.run_id}</td>
                    <td className="py-1.5 px-3">
                      <button onClick={() => onSelectProject(r.project_id)} className="text-indigo-600 hover:underline">
                        {r.project_id}
                      </button>
                    </td>
                    <td className="py-1.5 px-3"><StatusBadge status={r.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
