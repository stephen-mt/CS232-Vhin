import { useEffect, useRef, useState } from 'react'
import { FileText, Upload, Download, RefreshCw, Files, Eye, X, ArrowRight } from 'lucide-react'
import { api } from './api'
import { Select } from './Select'
import {
  Badge,
  Empty,
  ErrorMessage,
  Heading,
  Spinner,
  FilterInput,
  Tabs,
  fmt,
  bytes,
  type Row,
} from './ui'
import { processingOptions, type ProcessingMethod } from './methods'
import { VolumeInbox } from './Volume'
import { Extraction } from './Extraction'
import { Classification } from './Classification'

export function Documents({
  docs,
  refresh,
  inspect,
  health,
  navigate,
  askAgent,
  openDataset,
  askDocument,
}: {
  docs: Row[]
  refresh: () => Promise<void>
  inspect: (id: string) => void
  health: Row
  navigate: (id: string) => void
  askAgent: () => void
  askDocument: (id:string) => void
  openDataset: (table:string) => void
}) {
  const [initialExtraction,setInitialExtraction]=useState<{ids:string[];label:string}|null>(null)
  const [view, setView] = useState('library'),
    [methodInfo, setMethodInfo] = useState<ProcessingMethod[]>([]),
    [methodError, setMethodError] = useState(''),
    [methodRevision, setMethodRevision] = useState(0),
    [exporting, setExporting] = useState(false)
  useEffect(() => {
    let active = true
    api<ProcessingMethod[]>('/processing/methods')
      .then((methods) => {
        if (active) {
          setMethodInfo(methods)
          setMethodError('')
        }
      })
      .catch((e) => {
        if (active) {
          setMethodInfo([])
          setMethodError(e.message)
        }
      })
    return () => {
      active = false
    }
  }, [health.providers?.vision, health.ready, methodRevision])

  const [upload, setUpload] = useState(false),
    [file, setFile] = useState<File | null>(null),
    [strategy, setStrategy] = useState('layout')
  const [busy, setBusy] = useState(false),
    [notice, setNotice] = useState(''),
    [error, setError] = useState(''),
    [selected, setSelected] = useState(''),
    [regions, setRegions] = useState<Row[]>([]),
    [filter, setFilter] = useState(''),
    [loading, setLoading] = useState(false),
    [page, setPage] = useState(''),
    [regionType, setRegionType] = useState('')
  const [reprocessMethod,setReprocessMethod]=useState('layout'),[showVersions,setShowVersions]=useState(false)
  const current = docs.find((d) => d.id === selected),
    request = useRef(0)
  const status = current?.status
  useEffect(()=>{if(current)setReprocessMethod(current.strategy)},[current?.id])
  async function revise(activate:boolean){
    if(!current||busy)return;setBusy(true);setError('');setNotice('')
    try{const r=await api('/documents/'+current.id+(activate?'/activate':'/reprocess'),activate?{}:{strategy:reprocessMethod});await refresh();if(!activate){setSelected(r.id);setShowVersions(true)}setNotice(activate?'Active version updated. Existing citations are preserved.':'Processing queued. Activate the new version after inspecting its evidence.')}catch(e:any){setError(e.message)}finally{setBusy(false)}
  }
  useEffect(() => {
    const seq = ++request.current
    setRegions([])
    setPage('')
    setRegionType('')
    if (!selected || status !== 'ready') {
      setLoading(false)
      return
    }
    setLoading(true)
    api<Row[]>('/documents/' + selected + '/evidence')
      .then((rows) => {
        if (seq === request.current) setRegions(rows)
      })
      .catch((e) => {
        if (seq === request.current) setError(e.message)
      })
      .finally(() => {
        if (seq === request.current) setLoading(false)
      })
    return () => {
      request.current++
    }
  }, [selected, status])
  const options = processingOptions(methodInfo, file?.name)
  const canProcess = options.some((o) => o.value === strategy && !o.disabled)
  const fileError = file
    ? file.size === 0
      ? 'The file is empty.'
      : file.size > 20 * 1024 * 1024
        ? 'File exceeds 20 MiB.'
        : !/\.(pdf|png|jpe?g)$/i.test(file.name)
          ? 'Choose a PDF, PNG or JPEG.'
          : ''
    : ''
  function closeUpload() {
    setUpload(false)
    setFile(null)
  }
  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (!file || fileError || busy || !canProcess) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const f = new FormData()
      f.append('file', file)
      f.append('strategy', strategy)
      const result = await api('/documents', f)
      closeUpload()
      setSelected(result.id)
      setNotice(
        result.duplicate
          ? 'This processing version already exists. Its current status is shown in the library.'
          : 'Document queued for processing.',
      )
      await refresh()
    } catch (e: any) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }
  const filtered = docs.filter(d=>showVersions||d.active||d.status!=='ready'||d.id===selected||!docs.some(x=>x.sha256===d.sha256&&x.active&&x.created_at>=d.created_at)).filter((d) => (d.filename+' '+(d.classification?.label||'')).toLowerCase().includes(filter.toLowerCase()))
  const displayed = regions.filter(
    (r) => (!page || String(r.page_num) === page) && (!regionType || r.element_type === regionType),
  )
  return (
    <>
      <Heading
        title="Documents"
        description="Manage source files, processing methods and extracted evidence."
        action={
          <button
            className="primary"
            disabled={busy}
            onClick={() => {
              setView('library')
              if (upload) closeUpload()
              else setUpload(true)
            }}
          >
            <Upload size={16} /> Upload document
          </button>
        }
      />
      <Tabs
        label="Document workspace"
        value={view}
        onChange={(v) => {
          if (!busy) {
            setView(v)
            setInitialExtraction(null)
            closeUpload()
            setError('')
            setNotice('')
          }
        }}
        tabs={[
          { id: 'library', label: 'Library' },
          { id: 'volume', label: 'Volume inbox' },
          { id: 'classify', label: 'Classify' },
          { id: 'extract', label: 'Extract data' },
          { id: 'methods', label: 'Processing methods' },
        ]}
      />
      {health.ingestion?.state && health.ingestion.state !== 'online' && (
        <p className="notice">
          The ingestion worker is not responding. Files remain staged or queued; start or restart
          the ingest-worker service to resume processing.
        </p>
      )}
      {(view === 'methods' || upload) && methodError && (
        <div className="notice">
          Could not load processing methods.{' '}
          <button onClick={() => setMethodRevision((v) => v + 1)}>Retry</button>
        </div>
      )}
      {view === 'classify' ? (
        <Classification docs={docs} health={health} inspect={inspect} refresh={refresh} extract={(ids,label)=>{setInitialExtraction({ids,label});setView('extract')}}/>
      ) : view === 'extract' ? (
        <Extraction
          docs={docs}
          initial={initialExtraction}
          health={health}
          inspect={inspect}
          openDataset={openDataset}
          refresh={refresh}
        />
      ) : view === 'volume' ? (
        <VolumeInbox
          docs={docs}
          onQueued={(id) => {
            setSelected(id)
            setView('library')
            closeUpload()
            void refresh()
          }}
          askAgent={askAgent}
          chatAvailable={!!health.providers?.chat}
        />
      ) : view === 'methods' ? (
        <section className="panel">
          <div className="toolbar">
            <h2>Processing methods</h2>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Method</th>
                  <th>Transformation</th>
                  <th>Execution</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {methodInfo.map((m) => (
                  <tr key={m.value}>
                    <td>
                      <strong>{m.label}</strong>
                    </td>
                    <td>{m.description}</td>
                    <td>{m.compute === 'gemini' ? 'Gemini + local' : 'Local CPU'}</td>
                    <td>
                      <Badge value={m.available ? 'configured' : 'unavailable'} />
                      {m.unavailable_reason && <small>{m.unavailable_reason}</small>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="notice">
            Processing methods create evidence; retrieval strategies rank that evidence
            independently. No method is chosen automatically unless you ask the Data Agent.
          </p>
        </section>
      ) : (
        <>
          {upload && (
            <form className="panel upload-panel" onSubmit={submit}>
              <div className="actions">
                <h2>New document</h2>
                <button
                  className="iconbtn"
                  style={{ marginLeft: 'auto' }}
                  type="button"
                  aria-label="Close upload"
                  disabled={busy}
                  onClick={closeUpload}
                >
                  <X size={18} />
                </button>
              </div>
              <label className="upload-preview">
                Source file
                <input
                  required
                  disabled={busy}
                  type="file"
                  accept=".pdf,.png,.jpg,.jpeg"
                  onChange={(e) => {
                    const f = e.target.files?.[0] || null
                    setFile(f)
                    if (f && !f.name.toLowerCase().endsWith('.pdf') && strategy === 'pdf_text')
                      setStrategy('layout')
                  }}
                />
                <small>PDF, PNG or JPEG · up to 20 MiB</small>
                {fileError && <small className="error-text">{fileError}</small>}
              </label>
              <label>
                Processing method
                <Select
                  aria-label="Processing method"
                  disabled={busy || !options.length}
                  value={strategy}
                  options={options}
                  rich
                  onChange={(e) => setStrategy(e.target.value)}
                />
              </label>
              <div className="actions">
                <button type="button" disabled={busy} onClick={closeUpload}>
                  Cancel
                </button>
                <button className="primary" disabled={!file || !!fileError || busy || !canProcess}>
                  {busy ? 'Uploading…' : 'Process document'}
                </button>
              </div>
            </form>
          )}
          <ErrorMessage message={error} />
          {notice && (
            <p className="notice" role="status">
              {notice}
            </p>
          )}
          <section className="panel">
            <div className="toolbar">
              <h2>
                Library <span className="muted">{docs.filter(d=>d.active).length} active sources</span>
              </h2>
              <label className="checkbox"><input type="checkbox" checked={showVersions} onChange={e=>setShowVersions(e.target.checked)}/> Previous versions</label>
              <FilterInput
                label="Filter documents"
                placeholder="Filter by name or type"
                value={filter}
                onChange={setFilter}
              />
              <button
                className="iconbtn"
                aria-label="Refresh documents"
                title="Refresh documents"
                onClick={refresh}
              >
                <RefreshCw size={16} />
              </button>
            </div>
            {!docs.length ? (
              <Empty
                icon={<Files size={24} />}
                title="Add your first document"
                action={
                  <button className="primary" onClick={() => setUpload(true)}>
                    <Upload size={15} /> Upload document
                  </button>
                }
              >
                Upload an image or PDF to build your searchable evidence library.
              </Empty>
            ) : !filtered.length ? (
              <Empty title="No matching documents">Try a different filename.</Empty>
            ) : (
              <div className="table-wrap">
                <table className="library-table">
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Document type</th>
                      <th>Processing</th>
                      <th>Status</th>
                      <th>Pages</th>
                      <th>Evidence</th>
                      <th aria-label="Actions" />
                    </tr>
                  </thead>
                  <tbody>
                    {filtered.map((d) => (
                      <tr key={d.id} className={selected === d.id ? 'selected' : ''}>
                        <td>
                          <button className="link-button" onClick={() => setSelected(d.id)}>
                            <FileText size={17} />
                            {d.filename}
                          </button>
                          <small>{d.active?'Active · ':'Version · '}{d.strategy} v{d.generation||1}</small>
                        </td>
                        <td>{d.classification?.label?.replaceAll("_"," ")|| (d.classification?"Unknown":"—")}</td>
                        <td>
                          {methodInfo.find((p) => p.value === d.strategy)?.label || d.strategy}
                        </td>
                        <td>
                          <Badge
                            value={
                              d.processing?.quality === 'partial' && d.status === 'ready'
                                ? 'partial'
                                : d.status
                            }
                          />
                          {d.status === 'processing' && (
                            <small>
                              {d.stage} · {d.progress}%
                            </small>
                          )}
                          {d.error && <small className="error-text">{d.error}</small>}
                        </td>
                        <td>{fmt(d.pages)}</td>
                        <td>{fmt(d.evidence_count)}</td>
                        <td>
                          <div className="actions">
                            <a
                              title="Download original"
                              aria-label={'Download ' + d.filename}
                              href={'/api/documents/' + d.id + '/source'}
                            >
                              <Download size={16} />
                            </a>
                            {d.status === 'failed' && (
                              <button
                                onClick={async () => {
                                  try {
                                    await api('/documents/' + d.id + '/retry', {})
                                    await refresh()
                                  } catch (e: any) {
                                    setError(e.message)
                                  }
                                }}
                              >
                                Retry
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
          {current && (
            <section className="panel document-detail">
              <div className="document-detail-head">
                <FileText size={22} />
                <div>
                  <h2>{current.filename}</h2>
                  <small>{methodInfo.find((p) => p.value === current.strategy)?.label}</small>
                </div>
                <Badge value={current.processing?.quality==='partial'&&current.status==='ready'?'partial':current.status} />
                <button
                  className="iconbtn"
                  aria-label="Close document details"
                  onClick={() => setSelected('')}
                >
                  <X size={17} />
                </button>
              </div>
              <div className="version-actions">
                <div><strong>{current.active?'Active processing version':'Alternative processing version'} · v{current.generation||1}</strong><small>Search and new Agent turns use active versions by default. Earlier versions remain available.</small></div>
                <div className="actions wrap">{current.status==='ready'&&<><button disabled={busy} onClick={()=>askDocument(current.id)}>Ask about this document <ArrowRight size={15}/></button>{!current.active&&<button className="primary" disabled={busy} onClick={()=>revise(true)}>Make active</button>}</>}</div>
                {['ready','failed'].includes(current.status)&&<details><summary>Reprocess source</summary><div className="actions wrap"><Select aria-label="New processing method" value={reprocessMethod} options={processingOptions(methodInfo,current.filename)} onChange={e=>setReprocessMethod(e.target.value)}/><button disabled={busy||!processingOptions(methodInfo,current.filename).some(o=>o.value===reprocessMethod&&!o.disabled)} onClick={()=>revise(false)}>Create new version</button></div><small>Original source and previous evidence will be retained.</small></details>}
              </div>
              <div className="document-meta">
                <span>
                  <strong>{fmt(current.pages)}</strong> pages
                </span>
                <span>
                  <strong>{fmt(current.evidence_count)}</strong> evidence items
                </span>
                {current.processing && (
                  <>
                    <span>
                      <strong>{fmt(current.processing.elapsed_seconds)} s</strong> processing
                    </span>
                    <span>
                      <strong>{bytes(current.processing.asset_bytes)}</strong> assets
                    </span>
                  </>
                )}
              </div>
              {current.status === 'ready' && (
                <details className="processing-details">
                  <summary>Extraction details</summary>
                  <dl className="meta-grid">
                    <div>
                      <dt>Parser</dt>
                      <dd>
                        {current.processing?.parser ||
                          (current.strategy === 'raster'
                            ? 'PyMuPDF / Pillow'
                            : current.strategy === 'pdf_text'
                              ? 'PyMuPDF'
                              : 'Docling')}
                      </dd>
                    </div>
                    <div>
                      <dt>OCR</dt>
                      <dd>{current.processing?.ocr_mode || 'Not recorded'}</dd>
                    </div>
                    <div>
                      <dt>Text regions</dt>
                      <dd>
                        {loading
                          ? '…'
                          : regions.filter((r) => r.raw_text && r.element_type !== 'table').length}
                      </dd>
                    </div>
                    <div>
                      <dt>Structured tables</dt>
                      <dd>{loading ? '…' : regions.filter((r) => r.table_markdown).length}</dd>
                    </div>
                    <div>
                      <dt>Visual crops</dt>
                      <dd>{loading ? '…' : regions.filter((r) => r.crop_image_path).length}</dd>
                    </div>
                    <div>
                      <dt>Vision descriptions</dt>
                      <dd>{loading ? '…' : regions.filter((r) => r.vision_enriched).length}</dd>
                    </div>
                    {current.processing?.markdown_export?.bundle_bytes != null && (
                      <div>
                        <dt>Markdown bundle</dt>
                        <dd>{bytes(current.processing.markdown_export.bundle_bytes)}</dd>
                      </div>
                    )}
                  </dl>
                </details>
              )}
              {current.status === 'ready' && (
                <div className="document-export">
                  <div>
                    <strong>Markdown bundle</strong>
                    <small>
                      {current.processing?.markdown_export?.status === 'ready'
                        ? current.processing.markdown_export.path
                        : ['failed', 'incomplete', 'missing'].includes(
                              current.processing?.markdown_export?.status,
                            )
                          ? 'Bundle is missing, changed or incomplete. Repair without reprocessing; previous files are preserved.'
                          : 'Export is available after processing.'}
                    </small>
                  </div>
                  <div className="actions">
                    {current.processing?.markdown_export?.status === 'ready' && (
                      <a
                        className="subtle-link"
                        href={'/api/documents/' + current.id + '/markdown'}
                      >
                        <Download size={15} /> Markdown
                      </a>
                    )}
                    <button
                      disabled={exporting}
                      onClick={async () => {
                        setExporting(true)
                        setError('')
                        try {
                          await api('/documents/' + current.id + '/markdown', {})
                          await refresh()
                        } catch (e: any) {
                          setError(e.message)
                        } finally {
                          setExporting(false)
                        }
                      }}
                    >
                      {exporting
                        ? 'Exporting…'
                        : current.processing?.markdown_export?.status === 'ready'
                          ? 'Check export'
                          : ['failed', 'incomplete', 'missing'].includes(
                                current.processing?.markdown_export?.status,
                              )
                            ? 'Repair bundle'
                            : 'Export Markdown'}
                    </button>
                  </div>
                </div>
              )}
              {current.processing?.quality === 'partial' && (
                <p className="notice">
                  Some regions could not be extracted or enriched. Available evidence remains
                  inspectable.
                </p>
              )}
              {current.status === 'ready' && (
                <div className="fields" style={{ padding: '0 16px' }}>
                  <label>
                    Page
                    <Select
                      aria-label="Filter page"
                      value={page}
                      options={[
                        { value: '', label: 'All pages' },
                        ...Array.from(new Set(regions.map((r) => r.page_num)))
                          .sort((a, b) => a - b)
                          .map((n) => ({ value: String(n), label: 'Page ' + n })),
                      ]}
                      onChange={(e) => setPage(e.target.value)}
                    />
                  </label>
                  <label>
                    Evidence type
                    <Select
                      aria-label="Evidence type"
                      value={regionType}
                      options={[
                        { value: '', label: 'All types' },
                        ...Array.from(new Set(regions.map((r) => r.element_type)))
                          .sort()
                          .map((t) => ({ value: t, label: t.replaceAll('_', ' ') })),
                      ]}
                      onChange={(e) => setRegionType(e.target.value)}
                    />
                  </label>
                  <div className="actions">
                    <button onClick={() => navigate('search')}>
                      Search library <ArrowRight size={15} />
                    </button>
                  </div>
                </div>
              )}
              {loading ? (
                <Spinner label="Loading evidence…" />
              ) : !displayed.length ? (
                <Empty
                  title={
                    current.status === 'ready' ? 'No evidence in this view' : 'Waiting for evidence'
                  }
                >
                  {current.status === 'failed'
                    ? 'Retry processing from the library.'
                    : current.status === 'ready'
                      ? 'Change the page or type filter.'
                      : 'Evidence appears when processing finishes.'}
                </Empty>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Page</th>
                        <th>Type</th>
                        <th>Content</th>
                        <th aria-label="Inspect" />
                      </tr>
                    </thead>
                    <tbody>
                      {displayed.map((r) => (
                        <tr key={r.id}>
                          <td>{r.page_num}</td>
                          <td>{r.element_type.replaceAll('_', ' ')}</td>
                          <td className="snippet">
                            {r.table_markdown || r.summary || r.raw_text || 'Original page image'}
                          </td>
                          <td>
                            <button onClick={() => inspect(r.id)}>
                              <Eye size={15} /> Inspect
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}
        </>
      )}
    </>
  )
}
