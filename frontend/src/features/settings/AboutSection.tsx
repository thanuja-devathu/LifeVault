import pkg from '../../../package.json'
import { useQuery } from '@tanstack/react-query'
import { Badge } from '../../components/common/FileBadges'
import { Button } from '../../components/common/Button'
import { Card } from '../../components/common/Form'
import { ErrorState, SkeletonRows } from '../../components/feedback/feedback'
import { useDependencyHealth, queryKeys } from '../../hooks/queries'
import { settingsApi } from '../../services/endpoints'
import type { ComponentStatus } from '../../types/api'
import {
  COMPONENT_LABELS,
  COMPONENT_ORDER,
  componentFacts,
  needsOllamaSetup,
  readOllama,
  type OllamaInfo,
} from './dependency-info'
import s from './settings.module.css'

const STATUS_TONE = { ok: 'success', error: 'danger', disabled: 'muted' } as const
const STATUS_TEXT = { ok: 'OK', error: 'Error', disabled: 'Disabled' } as const

function StatusBadge({ status }: { status: ComponentStatus['status'] }) {
  return <Badge tone={STATUS_TONE[status]}>{STATUS_TEXT[status]}</Badge>
}

function OllamaPanel({
  info: ollamaInfo,
  fallbackModel,
}: {
  info: OllamaInfo
  fallbackModel: string
}) {
  const model = ollamaInfo.model ?? fallbackModel
  return (
    <Card className={s.panel}>
      <div className={s.headRow}>
        <h2 className={s.panelTitle}>Ollama (AI answers)</h2>
        <StatusBadge status={ollamaInfo.status} />
      </div>
      <p className="muted" style={{ margin: 0 }}>
        Ollama only powers the “Ask” answers. Search works without it.
      </p>
      <dl className={s.kv}>
        <div>
          <dt>Reachable</dt>
          <dd>{ollamaInfo.reachable ? 'Yes' : 'No'}</dd>
        </div>
        <div>
          <dt>Base URL</dt>
          <dd className={s.mono}>{ollamaInfo.baseUrl ?? '—'}</dd>
        </div>
        <div>
          <dt>Configured model</dt>
          <dd className={s.mono}>{model || '—'}</dd>
        </div>
        <div>
          <dt>Model installed</dt>
          <dd>{ollamaInfo.modelInstalled ? 'Yes' : 'No'}</dd>
        </div>
      </dl>
      {ollamaInfo.detail && <p className={s.depDetail}>{ollamaInfo.detail}</p>}
      <div>
        <div className={s.settingLabel}>Installed models</div>
        {ollamaInfo.installedModels.length > 0 ? (
          <ul className={s.licenses}>
            {ollamaInfo.installedModels.map((installedModel) => (
              <li key={installedModel} className={s.mono}>
                {installedModel}
              </li>
            ))}
          </ul>
        ) : (
          <div className={s.settingHint}>None found.</div>
        )}
      </div>
      {needsOllamaSetup(ollamaInfo) && (
        <div className={s.setup} role="note" aria-label="Ollama setup instructions">
          <strong>Set up Ollama</strong>
          {!ollamaInfo.reachable && (
            <>
              <span>Start the Ollama service:</span>
              <code className={s.code}>ollama serve</code>
            </>
          )}
          {!ollamaInfo.modelInstalled && (
            <>
              <span>Download the configured model:</span>
              <code className={s.code}>ollama pull {model || '<model>'}</code>
            </>
          )}
          <span>Then press Refresh above to check again.</span>
        </div>
      )}
    </Card>
  )
}

export function AboutSection() {
  const about = useQuery({ queryKey: queryKeys.about, queryFn: settingsApi.about })
  const health = useDependencyHealth()

  const components = health.data?.components ?? {}
  const names = [
    ...COMPONENT_ORDER.filter((componentName) => componentName in components),
    ...Object.keys(components).filter(
      (componentName) => !(COMPONENT_ORDER as readonly string[]).includes(componentName),
    ),
  ]
  const ollama = readOllama(components.ollama)

  return (
    <div className={s.stack}>
      <Card className={s.panel}>
        <h2 className={s.panelTitle}>About</h2>
        {about.isPending ? (
          <SkeletonRows rows={2} height={32} />
        ) : about.isError ? (
          <ErrorState
            error={about.error}
            title="Could not load application info"
            onRetry={() => about.refetch()}
          />
        ) : (
          <dl className={s.kv}>
            <div>
              <dt>Application</dt>
              <dd>{about.data.app_name}</dd>
            </div>
            <div>
              <dt>Backend version</dt>
              <dd>{about.data.version}</dd>
            </div>
            <div>
              <dt>Frontend version</dt>
              <dd>{pkg.version}</dd>
            </div>
            <div>
              <dt>Python</dt>
              <dd>{about.data.python_version}</dd>
            </div>
            <div>
              <dt>Platform</dt>
              <dd>{about.data.platform}</dd>
            </div>
            <div>
              <dt>SQLite</dt>
              <dd>{about.data.sqlite_version}</dd>
            </div>
            <div>
              <dt>Embedding model</dt>
              <dd className={s.mono}>{about.data.embedding_model_id}</dd>
            </div>
          </dl>
        )}
      </Card>

      <Card className={s.panel}>
        <div className={s.headRow}>
          <h2 className={s.panelTitle}>Local services</h2>
          <Button
            variant="secondary"
            size="sm"
            loading={health.isFetching}
            onClick={() => void health.refetch()}
          >
            Refresh
          </Button>
        </div>
        {health.isPending ? (
          <SkeletonRows rows={4} height={36} />
        ) : health.isError ? (
          <ErrorState error={health.error} title="Could not check services" />
        ) : (
          <>
            <div className={s.summary}>
              <Badge tone={health.data.search_ready ? 'success' : 'danger'}>
                Search {health.data.search_ready ? 'ready' : 'not ready'}
              </Badge>
              <Badge tone={health.data.qa_ready ? 'success' : 'warning'}>
                AI answers {health.data.qa_ready ? 'ready' : 'not ready'}
              </Badge>
            </div>
            <ul className={s.depList}>
              {names.map((name) => {
                const component = components[name]
                if (!component) return null
                const facts = componentFacts(name, component)
                return (
                  <li key={name} className={s.depRow}>
                    <div style={{ minWidth: 0 }}>
                      <div className={s.depName}>{COMPONENT_LABELS[name] ?? name}</div>
                      {component.detail && <div className={s.depDetail}>{component.detail}</div>}
                      {facts.length > 0 && <div className={s.depDetail}>{facts.join(' · ')}</div>}
                    </div>
                    <StatusBadge status={component.status} />
                  </li>
                )
              })}
            </ul>
          </>
        )}
      </Card>

      {ollama && <OllamaPanel info={ollama} fallbackModel={about.data?.ollama_model ?? ''} />}

      {about.data && about.data.licenses.length > 0 && (
        <Card className={s.panel}>
          <h2 className={s.panelTitle}>Licenses &amp; third-party notices</h2>
          <ul className={s.licenses}>
            {about.data.licenses.map((license) => (
              <li key={license.name}>
                {license.url ? (
                  <a href={license.url} target="_blank" rel="noreferrer noopener">
                    {license.name}
                  </a>
                ) : (
                  license.name
                )}{' '}
                — {license.license}
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  )
}
