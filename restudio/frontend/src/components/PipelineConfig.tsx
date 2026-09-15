import type { ParamSpec, PipelineConfig, ProvidersResponse, T2TNodeConfig, T2XOutputConfig } from '../types'

interface Props {
  providers: ProvidersResponse | null
  config: PipelineConfig
  onChange: (c: PipelineConfig) => void
}

function ParamField({
  spec,
  value,
  onChange,
}: {
  spec: ParamSpec
  value: any
  onChange: (v: any) => void
}) {
  const v = value === undefined ? spec.default : value

  if (spec.type === 'bool') {
    return (
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={Boolean(v)}
          onChange={(e) => onChange(e.target.checked)}
          className="h-4 w-4"
        />
        {spec.label || spec.name}
      </label>
    )
  }

  if (spec.type === 'enum' && spec.choices) {
    return (
      <label className="flex flex-col gap-1 text-sm">
        <span>{spec.label || spec.name}</span>
        <select
          value={v}
          onChange={(e) => onChange(e.target.value)}
          className="border rounded px-2 py-1"
        >
          {spec.choices.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
      </label>
    )
  }

  if (spec.type === 'prompt') {
    return (
      <label className="flex flex-col gap-1 text-sm">
        <span>{spec.label || spec.name}</span>
        <textarea
          value={v || ''}
          onChange={(e) => onChange(e.target.value)}
          rows={3}
          className="border rounded px-2 py-1 font-mono text-xs"
        />
      </label>
    )
  }

  return (
    <label className="flex flex-col gap-1 text-sm">
      <span>{spec.label || spec.name}</span>
      <input
        type={spec.type === 'float' || spec.type === 'int' ? 'number' : 'text'}
        value={v || ''}
        onChange={(e) => onChange(spec.type === 'int' ? parseInt(e.target.value) : spec.type === 'float' ? parseFloat(e.target.value) : e.target.value)}
        className="border rounded px-2 py-1"
      />
    </label>
  )
}

function ParamsForm({
  specs,
  params,
  onChange,
}: {
  specs: ParamSpec[]
  params: Record<string, any>
  onChange: (p: Record<string, any>) => void
}) {
  return (
    <div className="grid gap-3">
      {specs.map((spec) => (
        <ParamField
          key={spec.name}
          spec={spec}
          value={params[spec.name]}
          onChange={(val) => onChange({ ...params, [spec.name]: val })}
        />
      ))}
    </div>
  )
}

function tagsFromString(value: string): string[] | undefined {
  const tags = value.split(',').map((t) => t.trim()).filter(Boolean)
  return tags.length > 0 ? tags : undefined
}

function tagsToString(tags: string[] | null | undefined): string {
  return tags?.join(', ') || ''
}

export default function PipelineConfig({ providers, config, onChange }: Props) {
  if (!providers) return <p>Loading providers...</p>

  const x2tSchema = providers.schemas.x2t[config.x2t.provider] || []

  const updateX2T = (patch: Partial<PipelineConfig['x2t']>) =>
    onChange({ ...config, x2t: { ...config.x2t, ...patch } })

  const updateT2T = (nodes: T2TNodeConfig[]) => onChange({ ...config, t2t: nodes })

  const updateT2X = (outputs: T2XOutputConfig[]) => onChange({ ...config, t2x: outputs })

  const addT2TNode = () => {
    const provider = providers.providers.t2t[0] || 'llm'
    updateT2T([
      ...config.t2t,
      {
        id: `node_${config.t2t.length + 1}`,
        enabled: true,
        provider,
        prompt: '',
        review: false,
        params: {},
      },
    ])
  }

  const addT2XOutput = () => {
    const fmt = providers.providers.t2x[0] || 'subtitle'
    updateT2X([
      ...config.t2x,
      {
        format: fmt,
        enabled: true,
        provider: fmt,
        prompt: '',
        params: {},
      },
    ])
  }

  return (
    <div className="space-y-6">
      {/* X2T */}
      <section className="bg-white rounded-lg border p-4">
        <h3 className="font-semibold mb-3">Stage 1: X2T (media → text)</h3>
        <div className="space-y-3">
          <label className="flex flex-col gap-1 text-sm">
            Provider
            <select
              value={config.x2t.provider}
              onChange={(e) => updateX2T({ provider: e.target.value, params: {} })}
              className="border rounded px-2 py-1"
            >
              {providers.providers.x2t.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </label>
          <ParamsForm
            specs={x2tSchema}
            params={config.x2t.params}
            onChange={(p) => updateX2T({ params: p })}
          />
        </div>
      </section>

      {/* T2T */}
      <section className="bg-white rounded-lg border p-4">
        <div className="flex items-center justify-between mb-3">
          <h3 className="font-semibold">Stage 2: T2T (text → text)</h3>
          <button
            onClick={addT2TNode}
            className="text-sm bg-indigo-600 text-white px-3 py-1 rounded hover:bg-indigo-700"
          >
            + Add node
          </button>
        </div>
        <div className="space-y-4">
          {config.t2t.map((node, idx) => {
            const schema = providers.schemas.t2t[node.provider] || []
            return (
              <div key={idx} className="border rounded p-3 space-y-3">
                <div className="flex items-center gap-2 flex-wrap">
                  <input
                    value={node.id}
                    onChange={(e) => {
                      const nodes = [...config.t2t]
                      nodes[idx].id = e.target.value
                      updateT2T(nodes)
                    }}
                    className="border rounded px-2 py-1 text-sm w-32"
                    placeholder="node id"
                  />
                  <select
                    value={node.provider}
                    onChange={(e) => {
                      const nodes = [...config.t2t]
                      nodes[idx].provider = e.target.value
                      nodes[idx].params = {}
                      updateT2T(nodes)
                    }}
                    className="border rounded px-2 py-1 text-sm"
                  >
                    {providers.providers.t2t.map((p) => (
                      <option key={p} value={p}>
                        {p}
                      </option>
                    ))}
                  </select>
                  <label className="flex items-center gap-1 text-sm">
                    <input
                      type="checkbox"
                      checked={node.review}
                      onChange={(e) => {
                        const nodes = [...config.t2t]
                        nodes[idx].review = e.target.checked
                        updateT2T(nodes)
                      }}
                    />
                    Review
                  </label>
                  <button
                    onClick={() => updateT2T(config.t2t.filter((_, i) => i !== idx))}
                    className="text-red-600 text-sm ml-auto"
                  >
                    Remove
                  </button>
                </div>
                <div className="flex items-center gap-2 flex-wrap">
                  <label className="flex items-center gap-1 text-sm">
                    <input
                      type="checkbox"
                      checked={node.enabled}
                      onChange={(e) => {
                        const nodes = [...config.t2t]
                        nodes[idx].enabled = e.target.checked
                        updateT2T(nodes)
                      }}
                    />
                    Enabled
                  </label>
                  <input
                    value={tagsToString(node.fork_to)}
                    onChange={(e) => {
                      const nodes = [...config.t2t]
                      nodes[idx].fork_to = tagsFromString(e.target.value)
                      updateT2T(nodes)
                    }}
                    placeholder="fork: my, th, es"
                    className="border rounded px-2 py-1 text-sm flex-1 min-w-[8rem]"
                  />
                  <input
                    value={tagsToString(node.merge_from)}
                    onChange={(e) => {
                      const nodes = [...config.t2t]
                      nodes[idx].merge_from = tagsFromString(e.target.value)
                      updateT2T(nodes)
                    }}
                    placeholder="merge: my, th, es"
                    className="border rounded px-2 py-1 text-sm flex-1 min-w-[8rem]"
                  />
                </div>
                <ParamsForm
                  specs={schema}
                  params={node.params}
                  onChange={(p) => {
                    const nodes = [...config.t2t]
                    nodes[idx].params = p
                    updateT2T(nodes)
                  }}
                />
              </div>
            )
          })}
        </div>
      </section>

      {/* T2X */}
      <section className="bg-white rounded-lg border p-4">
        <div className="flex items-center justify-between mb-3">
          <h3 className="font-semibold">Stage 3: T2X (text → media)</h3>
          <button
            onClick={addT2XOutput}
            className="text-sm bg-indigo-600 text-white px-3 py-1 rounded hover:bg-indigo-700"
          >
            + Add output
          </button>
        </div>
        <div className="space-y-4">
          {config.t2x.map((out, idx) => {
            const schema = providers.schemas.t2x[out.provider || out.format] || []
            return (
              <div key={idx} className="border rounded p-3 space-y-3">
                <div className="flex items-center gap-2 flex-wrap">
                  <input
                    value={out.format}
                    onChange={(e) => {
                      const outputs = [...config.t2x]
                      outputs[idx].format = e.target.value
                      updateT2X(outputs)
                    }}
                    className="border rounded px-2 py-1 text-sm w-40"
                    placeholder="format"
                  />
                  <select
                    value={out.provider || out.format}
                    onChange={(e) => {
                      const outputs = [...config.t2x]
                      outputs[idx].provider = e.target.value
                      outputs[idx].params = {}
                      updateT2X(outputs)
                    }}
                    className="border rounded px-2 py-1 text-sm"
                  >
                    {providers.providers.t2x.map((p) => (
                      <option key={p} value={p}>
                        {p}
                      </option>
                    ))}
                  </select>
                  <button
                    onClick={() => updateT2X(config.t2x.filter((_, i) => i !== idx))}
                    className="text-red-600 text-sm ml-auto"
                  >
                    Remove
                  </button>
                </div>
                <div className="flex items-center gap-2 flex-wrap">
                  <label className="flex items-center gap-1 text-sm">
                    <input
                      type="checkbox"
                      checked={out.enabled}
                      onChange={(e) => {
                        const outputs = [...config.t2x]
                        outputs[idx].enabled = e.target.checked
                        updateT2X(outputs)
                      }}
                    />
                    Enabled
                  </label>
                  <input
                    value={out.variant || ''}
                    onChange={(e) => {
                      const outputs = [...config.t2x]
                      outputs[idx].variant = e.target.value || null
                      updateT2X(outputs)
                    }}
                    placeholder="variant"
                    className="border rounded px-2 py-1 text-sm w-24"
                  />
                  <input
                    value={out.target_lang || ''}
                    onChange={(e) => {
                      const outputs = [...config.t2x]
                      outputs[idx].target_lang = e.target.value || null
                      updateT2X(outputs)
                    }}
                    placeholder="target lang"
                    className="border rounded px-2 py-1 text-sm w-24"
                  />
                </div>
                <ParamsForm
                  specs={schema}
                  params={out.params}
                  onChange={(p) => {
                    const outputs = [...config.t2x]
                    outputs[idx].params = p
                    updateT2X(outputs)
                  }}
                />
              </div>
            )
          })}
        </div>
      </section>

      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={config.pause_after_x2t}
          onChange={(e) => onChange({ ...config, pause_after_x2t: e.target.checked })}
        />
        Pause after X2T for proofreading
      </label>
    </div>
  )
}
