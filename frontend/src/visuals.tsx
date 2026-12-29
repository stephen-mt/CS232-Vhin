import React, { lazy, Suspense, useEffect, useState } from 'react'
import { Database, FileText } from 'lucide-react'
import { api } from './api'
import { Badge, type Row } from './ui'

const LazyChart = lazy(() =>
  import('./charts').then((m) => ({ default: m.Chart })),
)
const LazyGraph = lazy(() =>
  import('./charts').then((m) => ({ default: m.Graph })),
)

export function Chart({ spec }: { spec: Row }) {
  return (
    <Suspense
      fallback={
        <div className="chart muted" role="status">
          Loading chart…
        </div>
      }
    >
      <LazyChart spec={spec} />
    </Suspense>
  )
}

export function Graph(props: { graph: Row; select: (id: string) => void }) {
  return (
    <Suspense
      fallback={
        <div className="graph-stage muted" role="status">
          Loading relationships…
        </div>
      }
    >
      <LazyGraph {...props} />
    </Suspense>
  )
}

export function Evidence({ id }: { id: string }) {
  const [e, setE] = useState<Row | null>(null),
    [err, setErr] = useState('')
  useEffect(() => {
    let active = true
    setE(null)
    setErr('')
    api('/evidence/' + id)
      .then((value) => {
        if (active) setE(value)
      })
      .catch((x) => {
        if (active) setErr(x.message)
      })
    return () => {
      active = false
    }
  }, [id])
  if (err) return <div className="error">{err}</div>
  if (!e) return <div className="muted">Loading evidence…</div>
  const [x0, y0, x1, y1] = e.bbox || [0, 0, 0, 0]
  return (
    <div className="evidence">
      <div className="eyebrow">
        {e.filename} · Page {e.page_num}
      </div>
      <div className="pageimg">
        <img
          src={'/api/evidence/' + id + '/image/page'}
          alt={'Source page ' + e.page_num}
        />
        <div
          className="bounding"
          style={{
            left: x0 * 100 + '%',
            top: y0 * 100 + '%',
            width: (x1 - x0) * 100 + '%',
            height: (y1 - y0) * 100 + '%',
          }}
        />
      </div>
      {e.crop_image_path && (
        <img
          className="crop"
          src={'/api/evidence/' + id + '/image/crop'}
          alt="Extracted evidence crop"
        />
      )}
      <small>
        {e.element_type} ·{' '}
        {e.vision_enriched ? 'Vision enriched' : 'Original extraction'}
      </small>
      <pre>{e.table_markdown || e.summary || e.raw_text}</pre>
    </div>
  )
}
export function KnowledgeCard({
  item,
  onEvidence,
  showTitle = true,
  simple = false,
}: {
  item: Row
  onEvidence: (s: string) => void
  showTitle?: boolean
  simple?: boolean
}) {
  return (
    <article className="knowledge-card">
      {!simple && (
        <div className="row">
          <Badge status={item.status} />
          <small>
            v{item.version}
            {item.source_kind ? ' · ' + item.source_kind : ''}
          </small>
        </div>
      )}
      {simple && (
        <small>
          {item.status === 'certified'
            ? 'Reviewed definition'
            : item.status === 'deprecated' || item.status === 'stale'
              ? 'Outdated source'
              : 'Source observation'}
        </small>
      )}
      {showTitle && <h4>{item.title}</h4>}
      <p>{item.body}</p>
      {item.source_stale && (
        <p className="notice">
          Supporting evidence has been superseded. Review the source before
          relying on this definition.
        </p>
      )}
      {item.current_status && (
        <small>Current status: {item.current_status}</small>
      )}
      {item.conflicts?.length > 0 && (
        <div className="lab-alert">
          <div>
            <strong>Conflicting certified definitions</strong>
            <p>{item.conflicts.flatMap((c: Row) => c.item_ids).join(', ')}</p>
          </div>
        </div>
      )}
      {(item.valid_from || item.valid_to) && (
        <small>
          Valid {item.valid_from || 'from initial publication'} →{' '}
          {item.valid_to || 'open'}
        </small>
      )}
      {item.assets?.length > 0 && (
        <small>
          <Database size={12} /> {item.assets.join(', ')}
        </small>
      )}
      {item.source_ref && (
        <details>
          <summary>{simple ? 'Source details' : 'Provenance'}</summary>
          <small>
            {item.source_ref}{' '}
            {!simple &&
              item.source_version &&
              ' · ' + item.source_version.slice(0, 12)}
          </small>
          {item.learning_source && (
            <>
              <pre>{item.learning_source.quote}</pre>
              <details>
                <summary>Original source</summary>
                <pre>{item.learning_source.source_text}</pre>
              </details>
            </>
          )}
        </details>
      )}
      {!simple && item.score_breakdown && (
        <details>
          <summary>
            Ranking details ·{' '}
            {item.score_breakdown.final_ontorank_score == null
              ? 'Governed resolution'
              : Number(item.score_breakdown.final_ontorank_score).toFixed(3)}
          </summary>
          <dl>
            {Object.entries(item.score_breakdown).map(([k, v]) => (
              <React.Fragment key={k}>
                <dt>{k.replaceAll('_', ' ')}</dt>
                <dd>{v === null ? '—' : Number(v).toFixed(4)}</dd>
              </React.Fragment>
            ))}
          </dl>
        </details>
      )}
      {item.evidence?.map((e: Row) => (
        <button className="link" key={e.id} onClick={() => onEvidence(e.id)}>
          <FileText size={13} /> {e.filename} · p.{e.page_num}
        </button>
      ))}
    </article>
  )
}
