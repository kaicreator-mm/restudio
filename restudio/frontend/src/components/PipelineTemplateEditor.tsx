import { useEffect, useState } from 'react'
import type { PipelineTemplate, ProvidersResponse } from '../types'
import { getPipelineTemplate, updatePipelineTemplate } from '../api/pipelineTemplates'
import { getProviders } from '../api/providers'
import PipelineConfig from './PipelineConfig'

interface Props {
  template: PipelineTemplate
  onSaved: () => void
}

export default function PipelineTemplateEditor({ template, onSaved }: Props) {
  const [draft, setDraft] = useState<PipelineTemplate>(template)
  const [providers, setProviders] = useState<ProvidersResponse | null>(null)

  useEffect(() => {
    getProviders().then(setProviders).catch(() => {})
  }, [])

  useEffect(() => {
    getPipelineTemplate(template.id)
      .then((data) => setDraft(data.template))
      .catch(() => {})
  }, [template.id])

  const handleSave = async () => {
    await updatePipelineTemplate(draft)
    onSaved()
  }

  // Reuse PipelineConfig by treating the template like a PipelineConfig with
  // dummy input/glossary_id fields.
  const dummyConfig = {
    project_id: template.id,
    input: { type: 'video' as const, path: '' },
    glossary_id: null,
    x2t: draft.x2t,
    t2t: draft.t2t,
    pause_after_x2t: draft.pause_after_x2t,
    t2x: draft.t2x,
  }

  return (
    <div className="bg-white rounded-lg border p-4 space-y-4">
      <div className="flex items-center justify-between">
        <div className="space-y-1">
          <input
            value={draft.name}
            onChange={(e) => setDraft({ ...draft, name: e.target.value })}
            className="font-semibold text-lg border-b border-transparent hover:border-gray-300 focus:border-indigo-500 outline-none bg-transparent"
          />
          <input
            value={draft.description}
            onChange={(e) => setDraft({ ...draft, description: e.target.value })}
            placeholder="Description..."
            className="text-sm text-gray-500 w-full border-b border-transparent hover:border-gray-300 focus:border-indigo-500 outline-none bg-transparent"
          />
        </div>
        <button
          onClick={handleSave}
          className="bg-indigo-600 text-white px-4 py-2 rounded text-sm hover:bg-indigo-700"
        >
          Save template
        </button>
      </div>

      <PipelineConfig
        providers={providers}
        config={dummyConfig}
        onChange={(cfg) =>
          setDraft({
            ...draft,
            x2t: cfg.x2t,
            t2t: cfg.t2t,
            pause_after_x2t: cfg.pause_after_x2t,
            t2x: cfg.t2x,
          })
        }
      />
    </div>
  )
}
