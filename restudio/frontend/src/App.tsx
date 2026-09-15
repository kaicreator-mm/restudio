import { useCallback, useEffect, useState } from 'react'
import GlossaryEditor from './components/GlossaryEditor'
import GlossaryTemplateList from './components/GlossaryTemplateList'
import PipelineConfig from './components/PipelineConfig'
import PipelineTemplateList from './components/PipelineTemplateList'
import ProjectList from './components/ProjectList'
import QueueView from './components/QueueView'
import RunPanel from './components/RunPanel'
import VoiceAssetList from './components/VoiceAssetList'
import CreateProjectDialog from './components/CreateProjectDialog'
import ProofreadPanel from './components/ProofreadPanel'
import ArtifactList from './components/ArtifactList'
import ProductionWorkspace from './components/ProductionWorkspace'
import type { PipelineConfig as PipelineConfigType, ProvidersResponse, GlossaryTemplate } from './types'
import { getProject, getProviders, saveConfig } from './api'
import { useRun } from './context/RunContext'
import { defaultConfig } from './utils/constants'

type View = 'projects' | 'production' | 'pipeline' | 'glossary' | 'pipeline-templates' | 'glossary-templates' | 'queue' | 'voices'

export default function App() {
  // ---- navigation -----------------------------------------------------------
  const [view, setView] = useState<View>('projects')
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(null)

  // ---- data ----------------------------------------------------------------
  const [providers, setProviders] = useState<ProvidersResponse | null>(null)
  const [config, setConfig] = useState<PipelineConfigType | null>(null)
  const [glossaryId, setGlossaryId] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)
  const [showCreateDialog, setShowCreateDialog] = useState(false)
  const [editingGlossary, setEditingGlossary] = useState<GlossaryTemplate | null>(null)

  // ---- run context ----------------------------------------------------------
  const { state: runState, resume, attach } = useRun()

  // ---- load providers on mount ----------------------------------------------
  useEffect(() => {
    getProviders().then(setProviders).catch(() => {})
  }, [])

  // ---- load project config when selected ------------------------------------
  useEffect(() => {
    if (!selectedProjectId) {
      setConfig(null)
      return
    }
    getProject(selectedProjectId)
      .then((data) => {
        if (data.config) {
          setConfig({ ...data.config, project_id: selectedProjectId })
        } else {
          setConfig(defaultConfig(selectedProjectId))
        }
        setGlossaryId(data.config?.glossary_id || '')
        // B3: a project that is mid-run (or paused for review) — re-subscribe so
        // the UI replays the run's event log and continues receiving live events.
        const status = data.project.status
        if (status === 'running' || status === 'paused') {
          attach(selectedProjectId)
        }
      })
      .catch(() => {
        setConfig(defaultConfig(selectedProjectId))
      })
  }, [selectedProjectId, attach])

  // ---- actions --------------------------------------------------------------
  const handleSelectProject = useCallback((id: string) => {
    setSelectedProjectId(id)
    setView('production')
  }, [])

  const handleCreateProject = useCallback(
    (id: string) => {
      setShowCreateDialog(false)
      setRefreshKey((k) => k + 1)
      handleSelectProject(id)
    },
    [handleSelectProject],
  )

  const handleSaveProject = useCallback(async () => {
    if (!config || !config.project_id) return
    await saveConfig(config.project_id, {
      ...config,
      glossary_id: glossaryId || null,
    })
  }, [config, glossaryId])

  // ---- layout ----------------------------------------------------------------
  const tabs: { key: View; label: string }[] = [
    { key: 'projects', label: 'Projects' },
    { key: 'production', label: 'Production' },
    { key: 'pipeline', label: 'Advanced' },
    { key: 'queue', label: 'Queue' },
    { key: 'voices', label: 'Voices' },
    { key: 'pipeline-templates', label: 'Pipeline Templates' },
    { key: 'glossary-templates', label: 'Glossary Templates' },
  ]

  return (
    <div className="max-w-6xl mx-auto p-4 sm:p-6 space-y-6">
      {/* ---- header / tab bar ---- */}
      <header className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-1">
          <h1 className="text-xl font-bold text-indigo-700 mr-4">restudio</h1>
          <nav className="flex gap-1">
            {tabs.map((t) => (
              <button
                key={t.key}
                onClick={() => setView(t.key)}
                className={`px-3 py-1.5 rounded text-sm font-medium transition-colors ${
                  view === t.key
                    ? 'bg-indigo-100 text-indigo-700'
                    : 'text-gray-600 hover:bg-gray-100'
                }`}
              >
                {t.label}
              </button>
            ))}
          </nav>
        </div>

        {view === 'pipeline' && config && (
          <button
            onClick={handleSaveProject}
            className="bg-indigo-600 text-white px-4 py-2 rounded text-sm hover:bg-indigo-700 font-medium"
          >
            Save project
          </button>
        )}
      </header>

      {/* ---- Projects view ---- */}
      {view === 'projects' && (
        <ProjectList
          onSelect={handleSelectProject}
          onCreate={() => setShowCreateDialog(true)}
          refreshKey={refreshKey}
          selectedId={selectedProjectId}
        />
      )}

      {/* ---- Create dialog ---- */}
      <CreateProjectDialog
        open={showCreateDialog}
        onClose={() => setShowCreateDialog(false)}
        onCreated={handleCreateProject}
      />

      {/* ---- vNext Production workspace ---- */}
      {view === 'production' && selectedProjectId && (
        <ProductionWorkspace
          projectId={selectedProjectId}
          onCompiled={() => {
            getProject(selectedProjectId).then((data) => {
              if (data.config) setConfig({ ...data.config, project_id: selectedProjectId })
            }).catch(() => {})
          }}
        />
      )}
      {view === 'production' && !selectedProjectId && (
        <div className="text-center py-16 text-gray-500">Select a project to start collaborative Target-X design.</div>
      )}

      {/* ---- Pipeline view ---- */}
      {view === 'pipeline' && config && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left column: config + run + proofread + artifacts */}
          <div className="lg:col-span-2 space-y-6">
            {/* Input section */}
            <section className="bg-white rounded-lg border p-4">
              <h3 className="font-semibold mb-3">Input</h3>
              <div className="flex gap-2">
                <select
                  value={config.input.type}
                  onChange={(e) =>
                    setConfig({
                      ...config,
                      input: { ...config.input, type: e.target.value as any },
                    })
                  }
                  className="border rounded px-2 py-1 text-sm"
                >
                  <option value="video">video</option>
                  <option value="audio">audio</option>
                  <option value="text">text</option>
                </select>
                <input
                  value={config.input.path}
                  onChange={(e) =>
                    setConfig({
                      ...config,
                      input: { ...config.input, path: e.target.value },
                    })
                  }
                  className="border rounded px-2 py-1 flex-1 text-sm"
                  placeholder="/path/to/source"
                />
              </div>
            </section>

            {/* Pipeline config */}
            <PipelineConfig
              providers={providers}
              config={config}
              onChange={setConfig}
            />

            {/* Run panel */}
            <RunPanel config={config} />

            {/* Proofread panel (visible when paused) */}
            {(runState.paused && runState.pausedStage) && (
              <ProofreadPanel
                projectId={config.project_id}
                pausedStage={runState.pausedStage}
                glossaryId={glossaryId || config.glossary_id || null}
                onContinue={() => resume(config)}
                visible
              />
            )}

            {/* Artifact list (visible when outputs exist) */}
            {Object.keys(runState.outputs).length > 0 && (
              <ArtifactList
                projectId={config.project_id}
                artifacts={Object.fromEntries(
                  Object.entries(runState.outputs).map(([fmt, path]) => [
                    fmt,
                    { path: String(path), created_at: new Date().toISOString() },
                  ]),
                )}
              />
            )}
          </div>

          {/* Right column: glossary */}
          <div className="space-y-6">
            <section className="bg-white rounded-lg border p-4">
              <h3 className="font-semibold mb-3">Glossary ID</h3>
              <input
                value={glossaryId}
                onChange={(e) => setGlossaryId(e.target.value)}
                className="border rounded px-2 py-1 w-full text-sm"
                placeholder="glossary-id"
              />
            </section>
            {editingGlossary ? (
              <div className="space-y-2">
                <button
                  onClick={() => setEditingGlossary(null)}
                  className="text-sm text-indigo-600 hover:underline"
                >
                  ← Close glossary editor
                </button>
                <GlossaryEditor glossary={editingGlossary} />
              </div>
            ) : (
              <button
                onClick={() => {
                  if (glossaryId) {
                    setEditingGlossary({
                      id: glossaryId,
                      name: glossaryId,
                      description: '',
                      source_lang: '',
                      target_lang: '',
                      created_at: '',
                      updated_at: '',
                    })
                  }
                }}
                disabled={!glossaryId}
                className="w-full border rounded p-2 text-sm text-indigo-600 hover:bg-indigo-50 disabled:opacity-50"
              >
                Edit glossary metadata
              </button>
            )}
          </div>
        </div>
      )}

      {/* Pipeline view: no config loaded */}
      {view === 'pipeline' && !config && (
        <div className="text-center py-16 text-gray-500 space-y-3">
          <p className="text-lg">No project selected</p>
          <p className="text-sm">Go to the Projects tab and select or create a project.</p>
          <button
            onClick={() => setView('projects')}
            className="inline-block bg-indigo-600 text-white px-4 py-2 rounded hover:bg-indigo-700"
          >
            Browse projects
          </button>
        </div>
      )}

      {/* ---- Pipeline templates view ---- */}
      {view === 'pipeline-templates' && <PipelineTemplateList />}

      {/* ---- Queue view ---- */}
      {view === 'queue' && <QueueView onSelectProject={handleSelectProject} />}

      {/* ---- Voice assets view ---- */}
      {view === 'voices' && <VoiceAssetList />}

      {/* ---- Glossary templates view ---- */}
      {view === 'glossary-templates' && <GlossaryTemplateList />}
    </div>
  )
}
