import { useRun } from '../context/RunContext'
import type { PipelineConfig } from '../types'
import { useEffect, useMemo, useRef } from 'react'

interface Props {
  config: PipelineConfig
}

const STAGE_LABELS: Record<string, string> = {
  x2t: 'Rerun X2T',
  t2t: 'Rerun T2T',
  t2x: 'Rerun T2X',
}

export default function RunPanel({ config }: Props) {
  const { state, connect, resume, rerun, cancel, clear } = useRun()
  const { events, running, paused, error, outputs } = state
  const bottomRef = useRef<HTMLDivElement>(null)

  // D7: sum the LLM usage reported in stage_done events (per t2t node).
  const llmStats = useMemo(() => {
    const total = { calls: 0, prompt_tokens: 0, completion_tokens: 0, total_tokens: 0 }
    let seen = false
    for (const e of events) {
      const s = e.data?.stats
      if (s && typeof s === 'object') {
        seen = true
        for (const k of Object.keys(total) as (keyof typeof total)[]) {
          total[k] += typeof s[k] === 'number' ? s[k] : 0
        }
      }
    }
    return seen ? total : null
  }, [events])

  // Auto-scroll log to bottom on new events
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [events.length])

  return (
    <div className="bg-white rounded-lg border p-4 space-y-3">
      <div className="flex items-center gap-3 flex-wrap">
        {/* Run button */}
        <button
          onClick={() => connect(config)}
          disabled={running}
          className="bg-green-600 text-white px-4 py-2 rounded hover:bg-green-700 disabled:opacity-50 text-sm font-medium"
        >
          {running ? 'Running...' : 'Run pipeline'}
        </button>

        {/* Resume button (visible when paused) */}
        {paused && (
          <button
            onClick={() => resume(config)}
            className="bg-indigo-600 text-white px-4 py-2 rounded hover:bg-indigo-700 text-sm font-medium"
          >
            Continue past pause
          </button>
        )}

        {/* Cancel button (visible while a run is active or paused) */}
        {(running || paused) && (
          <button
            onClick={() => cancel(config.project_id).catch(() => {})}
            className="bg-red-600 text-white px-4 py-2 rounded hover:bg-red-700 text-sm font-medium"
          >
            Cancel
          </button>
        )}

        {/* Status indicator */}
        {running && (
          <span className="text-sm text-indigo-600 animate-pulse font-medium">
            ● {state.currentStage?.toUpperCase() || 'Running'}
          </span>
        )}

        {error && <span className="text-sm text-red-600">⚠ {error}</span>}

        {/* D7: LLM cost observability — totals across all t2t nodes */}
        {llmStats && (
          <span
            className="text-xs text-gray-500 font-mono"
            title="LLM usage reported by t2t nodes during this run"
          >
            Σ {llmStats.calls} calls · {llmStats.total_tokens.toLocaleString()} tok
            ({llmStats.prompt_tokens.toLocaleString()} in /{' '}
            {llmStats.completion_tokens.toLocaleString()} out)
          </span>
        )}

        {/* Clear button (idle only) */}
        {!running && events.length > 0 && (
          <button
            onClick={clear}
            className="text-xs text-gray-500 hover:text-gray-700 ml-auto"
          >
            Clear log
          </button>
        )}
      </div>

      {/* Per-output status cards */}
      {config.t2x.filter((o) => o.enabled).length > 0 && (
        <div className="grid grid-cols-2 md:grid-cols-3 gap-2">
          {config.t2x.filter((o) => o.enabled).map((out) => {
            const s = outputs[out.format]
            return (
              <div
                key={out.format}
                className={`border rounded p-2 text-xs ${
                  s?.status === 'error'
                    ? 'bg-red-50 border-red-200'
                    : s?.status === 'ready'
                      ? 'bg-green-50 border-green-200'
                      : s?.status === 'running'
                        ? 'bg-blue-50 border-blue-200'
                        : 'bg-gray-50'
                }`}
              >
                <div className="font-medium truncate">{out.format}</div>
                <div className="text-gray-500">{s?.status || 'idle'}</div>
                {s?.error && (
                  <div className="text-red-600 text-[10px] truncate mt-0.5" title={s.error}>
                    {s.error}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}

      {/* Rerun buttons (idle only) */}
      {!running && (
        <div className="flex gap-2 flex-wrap">
          {['x2t', 't2t', 't2x'].map((stage) => (
            <button
              key={stage}
              onClick={() => rerun(config, stage)}
              className="text-xs border rounded px-2 py-1 hover:bg-gray-100 text-gray-600"
            >
              {STAGE_LABELS[stage]}
            </button>
          ))}
        </div>
      )}

      {/* Progress log */}
      {(events.length > 0 || running) && (
        <div className="h-48 overflow-auto border rounded p-2 bg-gray-50 text-xs space-y-0.5 font-mono">
          {events.map((e, i) => (
            <div key={i}>
              <span className="text-gray-400">[{e.type}]</span>{' '}
              {e.stage && (
                <span className="text-indigo-600">{e.stage.toUpperCase()}</span>
              )}{' '}
              {e.node_id && <span className="text-gray-400">({e.node_id})</span>}{' '}
              <span className="text-gray-700">{e.message}</span>
              {e.fraction !== undefined && (
                <span className="text-gray-400">
                  {' '}
                  {Math.round(e.fraction * 100)}%
                </span>
              )}
            </div>
          ))}
          <div ref={bottomRef} />
        </div>
      )}

      {/* Empty state */}
      {!running && events.length === 0 && (
        <p className="text-sm text-gray-400">
          Configure your pipeline above, then press "Run pipeline" to start processing.
        </p>
      )}
    </div>
  )
}
