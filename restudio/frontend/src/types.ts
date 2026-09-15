export interface ParamSpec {
  name: string
  type: string
  default: any
  label?: string
  required?: boolean
  choices?: string[]
}

export interface ProviderSchema {
  x2t: Record<string, ParamSpec[]>
  t2t: Record<string, ParamSpec[]>
  t2x: Record<string, ParamSpec[]>
}

export interface ProvidersResponse {
  providers: { x2t: string[]; t2t: string[]; t2x: string[] }
  schemas: ProviderSchema
}

export interface InputSpec {
  type: 'video' | 'audio' | 'text' | 'image'
  path: string
}

export interface X2TConfig {
  enabled: boolean
  provider: string
  params: Record<string, any>
}

export interface T2TNodeConfig {
  id: string
  enabled: boolean
  provider: string
  prompt?: string | null
  review: boolean
  fork_to?: string[] | null
  merge_from?: string[] | null
  params: Record<string, any>
}

export interface T2XOutputConfig {
  format: string
  enabled: boolean
  provider?: string | null
  prompt?: string | null
  variant?: string | null
  target_lang?: string | null
  params: Record<string, any>
}

export interface PipelineConfig {
  project_id: string
  input: InputSpec
  glossary_id?: string | null
  x2t: X2TConfig
  t2t: T2TNodeConfig[]
  pause_after_x2t: boolean
  t2x: T2XOutputConfig[]
}

export interface PipelineTemplate {
  id: string
  name: string
  description: string
  x2t: X2TConfig
  t2t: T2TNodeConfig[]
  pause_after_x2t: boolean
  t2x: T2XOutputConfig[]
  created_at: string
  updated_at: string
}

export interface GlossaryTemplate {
  id: string
  name: string
  description: string
  source_lang: string
  target_lang: string
  created_at: string
  updated_at: string
}

// -----------------------------------------------------------------------
// WebSocket events (from pipeline/events.py)
// -----------------------------------------------------------------------

export interface ProgressEvent {
  type: 'stage_start' | 'stage_done' | 'progress' | 'paused'
    | 'review_required' | 'output_ready' | 'done' | 'error' | 'cancelled'
    | 'run_info'
  stage?: 'x2t' | 't2t' | 't2x'
  node_id?: string
  message?: string
  fraction?: number
  run_id?: string
  status?: string
  data?: { artifact?: string } & Record<string, any>
}

// -----------------------------------------------------------------------
// REST response types
// -----------------------------------------------------------------------

export interface ProjectMeta {
  id: string
  name: string
  status: string
  created_at: string
}

export interface ArtifactMeta {
  path: string
  created_at: string
}

export interface ProjectDetail {
  project: ProjectMeta
  config: PipelineConfig | null
  artifacts: Record<string, ArtifactMeta>
}

export interface ProjectStatus {
  project_id: string
  name: string
  status: string
  stages_completed: string[]
  current_stage: string
  artifacts: Record<string, ArtifactMeta>
  config: PipelineConfig | null
}

export interface SegmentData {
  id: string
  text: string
  start_ms: number | null
  end_ms: number | null
  speaker_id: string | null
  meta: Record<string, any>
}

export interface TranscriptData {
  source_kind: string
  segments: SegmentData[]
  meta: Record<string, any>
}

export interface GlossaryTerm {
  source: string
  target: string
  updated_at?: string
}

// -----------------------------------------------------------------------
// Request body types
// -----------------------------------------------------------------------

export interface CreateProjectBody {
  project_id: string
  name: string
  pipeline_template_id?: string | null
  glossary_template_id?: string | null
  input_type?: string
  input_path?: string
}

export interface CreatePipelineTemplateBody {
  id: string
  name: string
  description?: string
}

export interface UpdateGlossaryBody {
  name: string
  description?: string
  source_lang?: string
  target_lang?: string
}

export interface ProofreadSegmentBody {
  text?: string | null
  meta?: Record<string, any> | null
  glossary_source?: string | null
  glossary_target?: string | null
}

export interface BulkSegmentUpdate {
  id: string
  text?: string | null
  meta?: Record<string, any> | null
}

export interface BulkSegmentUpdateBody {
  segments: BulkSegmentUpdate[]
}

export interface UpsertTermBody {
  source: string
  target: string
}

export interface WSStartMessage {
  config: PipelineConfig
  start_stage?: string | null
  resume_past_pause?: boolean
}

export interface WSAttachMessage {
  attach: string  // project_id whose active/paused run to subscribe to
}

// -----------------------------------------------------------------------
// vNext product-level types
// -----------------------------------------------------------------------
export interface HumanIntent {
  purpose?: string | null
  audience?: string | null
  usage_context?: string | null
  desired_language?: string | null
  direction?: string | null
  freeform_notes?: string | null
  certainty: number
  confirmed_fields: string[]
}

export interface TargetXProposal {
  id: string
  target_type: string
  title: string
  rationale: string
  score: number
  expected_value?: string | null
  estimated_effort: 'low' | 'medium' | 'high'
  required_confirmations: string[]
}

export interface TargetDesignSession {
  id: string
  project_id: string
  source_summary: Record<string, any>
  intent: HumanIntent
  proposals: TargetXProposal[]
  selected_proposal_ids: string[]
  specs: Record<string, any>[]
  unresolved_questions: string[]
  conversation: { role: string; content: string }[]
  revision: number
  updated_at: string
}

export interface TargetSelectionResult {
  spec: Record<string, any>
  plan: Record<string, any>
  pipeline: PipelineConfig
}

export interface EvidencePackage {
  project_id: string
  accepted: boolean
  status: string
  checks: Record<string, boolean>
  review_open_count: number
  artifacts: Record<string, any>
  provenance: Record<string, any>[]
  generated_at: string
}
