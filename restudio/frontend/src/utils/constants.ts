import type { PipelineConfig } from '../types'

export const STAGES = ['x2t', 't2t', 't2x'] as const

export const EVENT_LABELS: Record<string, string> = {
  stage_start: 'Stage started',
  stage_done: 'Stage completed',
  progress: 'Progress',
  paused: 'Paused for review',
  review_required: 'Review required',
  output_ready: 'Output ready',
  done: 'Finished',
  error: 'Error',
}

export const STAGE_LABELS: Record<string, string> = {
  x2t: 'X2T (media → text)',
  t2t: 'T2T (text → text)',
  t2x: 'T2X (text → media)',
}

export function defaultConfig(projectId: string): PipelineConfig {
  return {
    project_id: projectId,
    input: { type: 'video', path: '' },
    glossary_id: null,
    x2t: { enabled: true, provider: 'faster_whisper', params: {} },
    t2t: [
      {
        id: 'translate',
        enabled: true,
        provider: 'llm',
        prompt: 'Translate faithfully and naturally.',
        review: false,
        params: { target_lang: 'zh-CN' },
      },
    ],
    pause_after_x2t: true,
    t2x: [
      { format: 'bilingual_srt', enabled: true, provider: 'subtitle', params: { bilingual: true } },
      { format: 'ass_karaoke', enabled: true, provider: 'ass_karaoke', params: { bilingual: true, karaoke: true } },
      { format: 'blog_markdown', enabled: true, provider: 'blog_llm', params: { format: 'blog' } },
    ],
  }
}
