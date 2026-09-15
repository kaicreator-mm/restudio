import { createContext, useCallback, useContext, useReducer, useRef } from 'react'
import type { PipelineConfig, ProgressEvent } from '../types'
import type { WSStartMessage } from '../types'
import { cancelProjectRun, rerunStage } from '../api/projects'

// ---------------------------------------------------------------------------
// State
// ---------------------------------------------------------------------------

export interface OutputStatus {
  artifact?: string
  error?: string
  status: 'idle' | 'running' | 'ready' | 'error'
}

interface RunState {
  events: ProgressEvent[]
  running: boolean
  paused: boolean
  pausedStage: 'x2t' | 't2t' | null
  currentStage: 'x2t' | 't2t' | 't2x' | null
  /** RunManager run_id of the run we are (or were last) subscribed to. */
  runId: string | null
  /** format -> status, populated from output_ready / error events */
  outputs: Record<string, OutputStatus>
  error: string | null
}

const initialState: RunState = {
  events: [],
  running: false,
  paused: false,
  pausedStage: null,
  currentStage: null,
  runId: null,
  outputs: {},
  error: null,
}

// ---------------------------------------------------------------------------
// Actions
// ---------------------------------------------------------------------------

type RunAction =
  | { type: 'CONNECT' }
  | { type: 'RESUME' }
  | { type: 'EVENT'; event: ProgressEvent }
  | { type: 'DISCONNECT'; error?: string }
  | { type: 'CLEAR' }

function reducer(state: RunState, action: RunAction): RunState {
  switch (action.type) {
    case 'CONNECT':
      return { ...initialState, running: true }

    case 'RESUME':
      return { ...initialState, running: true, currentStage: state.currentStage }

    case 'EVENT': {
      const ev = action.event

      // Subscription handshake — not a progress event, keep the log clean.
      if (ev.type === 'run_info') {
        return { ...state, runId: ev.run_id || null }
      }

      const updates: Partial<RunState> = {
        events: [...state.events, ev],
      }

      // Stage tracking
      if (ev.type === 'stage_start' && ev.stage) {
        updates.currentStage = ev.stage
        if (ev.stage === 't2x') {
          const next: Record<string, OutputStatus> = {}
          for (const [k] of Object.entries(state.outputs)) {
            next[k] = { status: 'running' }
          }
          updates.outputs = next
        }
      }

      // Pause detection
      if (ev.type === 'paused') {
        updates.paused = true
        updates.pausedStage = (ev.stage as 'x2t' | 't2t') || null
      }
      if (ev.type === 'review_required') {
        updates.paused = true
        updates.pausedStage = 't2t'
      }

      // Output accumulation
      if (ev.type === 'output_ready' && ev.node_id) {
        updates.outputs = {
          ...state.outputs,
          [ev.node_id]: {
            status: 'ready',
            artifact: ev.data?.artifact,
          },
        }
      }
      if (ev.type === 'error' && ev.node_id) {
        updates.outputs = {
          ...state.outputs,
          [ev.node_id]: {
            status: 'error',
            error: ev.message || 'Unknown error',
          },
        }
      }

      // Terminal states (done / cancelled / run-level error)
      if (ev.type === 'done' || ev.type === 'cancelled' || (ev.type === 'error' && !ev.node_id)) {
        updates.running = false
        updates.paused = false
        if (ev.type === 'error') updates.error = ev.message || 'Unknown error'
      }

      return { ...state, ...updates }
    }

    case 'DISCONNECT':
      // The socket closing does NOT mean the run died (B3): the server closes
      // after the event stream ends — including for paused runs. Keep events,
      // outputs and pause state so a replayed/finished run stays visible.
      return {
        ...state,
        running: false,
        error: action.error || state.error,
      }

    case 'CLEAR':
      return { ...initialState }

    default:
      return state
  }
}

// ---------------------------------------------------------------------------
// Context
// ---------------------------------------------------------------------------

interface RunContextValue {
  state: RunState
  connect: (config: PipelineConfig) => void
  resume: (config: PipelineConfig) => void
  rerun: (config: PipelineConfig, startStage: string) => void
  /** Subscribe to the project's active/paused run (replay + live). */
  attach: (projectId: string) => void
  /** Request cancellation of the project's active run. */
  cancel: (projectId: string) => Promise<void>
  clear: () => void
}

const RunContext = createContext<RunContextValue | null>(null)

export function RunProvider({ children }: { children: React.ReactNode }) {
  const [state, dispatch] = useReducer(reducer, initialState)
  const wsRef = useRef<WebSocket | null>(null)
  const configRef = useRef<PipelineConfig | null>(null)

  const closeWs = useCallback(() => {
    wsRef.current?.close()
    wsRef.current = null
  }, [])

  const openWs = useCallback(
    (payload: WSStartMessage | { attach: string }) => {
      closeWs()
      const ws = new WebSocket('/ws/run')
      wsRef.current = ws

      ws.onopen = () => {
        ws.send(JSON.stringify(payload))
      }

      ws.onmessage = (e) => {
        const event: ProgressEvent = JSON.parse(e.data as string)
        dispatch({ type: 'EVENT', event })
      }

      ws.onclose = () => {
        dispatch({ type: 'DISCONNECT' })
      }

      ws.onerror = () => {
        dispatch({ type: 'DISCONNECT', error: 'WebSocket connection failed' })
      }
    },
    [closeWs],
  )

  const connect = useCallback(
    (config: PipelineConfig) => {
      configRef.current = config
      dispatch({ type: 'CONNECT' })
      openWs({ config, resume_past_pause: false })
    },
    [openWs],
  )

  const resume = useCallback(
    (config: PipelineConfig) => {
      configRef.current = config
      dispatch({ type: 'RESUME' })
      openWs({ config, resume_past_pause: true })
    },
    [openWs],
  )

  const rerun = useCallback(
    async (config: PipelineConfig, startStage: string) => {
      await rerunStage(config.project_id, startStage)
      configRef.current = config
      dispatch({ type: 'CONNECT' })
      openWs({ config, resume_past_pause: false, start_stage: startStage })
    },
    [openWs],
  )

  const attach = useCallback(
    (projectId: string) => {
      dispatch({ type: 'CONNECT' })
      openWs({ attach: projectId })
    },
    [openWs],
  )

  const cancel = useCallback(async (projectId: string) => {
    await cancelProjectRun(projectId)
    // The 'cancelled' event arrives over the open WebSocket.
  }, [])

  const clear = useCallback(() => {
    closeWs()
    dispatch({ type: 'CLEAR' })
  }, [closeWs])

  return (
    <RunContext.Provider value={{ state, connect, resume, rerun, attach, cancel, clear }}>
      {children}
    </RunContext.Provider>
  )
}

export function useRun(): RunContextValue {
  const ctx = useContext(RunContext)
  if (!ctx) throw new Error('useRun must be used within <RunProvider>')
  return ctx
}
