import type { ArtifactMeta } from '../types'
import { artifactDownloadUrl } from '../api'
import { formatLabel, timeAgo } from '../utils/format'

interface Props {
  projectId: string
  artifacts: Record<string, ArtifactMeta>
}

const FORMAT_ICONS: Record<string, string> = {
  dubbed_video: '🎬',
  bilingual_srt: '📝',
  blog_markdown: '📄',
  show_notes: '📋',
  highlights: '⭐',
  mock_txt: '📃',
  chapters_txt: '📑',
}

export default function ArtifactList({ projectId, artifacts }: Props) {
  const formats = Object.entries(artifacts)
  if (formats.length === 0) return null

  return (
    <div className="bg-white rounded-lg border p-4 space-y-3">
      <h3 className="font-semibold">Outputs</h3>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {formats.map(([format, meta]) => {
          const icon = FORMAT_ICONS[format] || '📦'
          const label = formatLabel(format)
          return (
            <div
              key={format}
              className="border rounded p-3 flex items-center gap-3 hover:border-indigo-300 transition-colors"
            >
              <span className="text-2xl">{icon}</span>
              <div className="flex-1 min-w-0">
                <p className="font-medium text-sm truncate">{label}</p>
                <p className="text-xs text-gray-500">
                  {meta.created_at ? timeAgo(meta.created_at) : 'unknown'}
                </p>
              </div>
              <a
                href={artifactDownloadUrl(projectId, format)}
                download
                className="shrink-0 bg-indigo-600 text-white px-3 py-1 rounded text-xs hover:bg-indigo-700"
              >
                Download
              </a>
            </div>
          )
        })}
      </div>
    </div>
  )
}
