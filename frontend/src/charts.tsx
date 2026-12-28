import { Select } from './Select'
import { useEffect, useRef, useState } from 'react'
import type { Row } from './ui'
import * as echarts from 'echarts/core'
import {
  BarChart,
  LineChart,
  PieChart,
  ScatterChart,
  GraphChart,
} from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
echarts.use([
  BarChart,
  LineChart,
  PieChart,
  ScatterChart,
  GraphChart,
  GridComponent,
  TooltipComponent,
  CanvasRenderer,
])
export function Chart({ spec }: { spec: Row }) {
  const el = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!el.current || !spec || spec.kind === 'table' || spec.kind === 'kpi')
      return
    const c = echarts.init(el.current),
      v = spec.values || []
    const option: any = {
      animation: false,
      tooltip: {
        trigger: spec.kind === 'pie' || spec.kind === 'donut' ? 'item' : 'axis',
      },
      color: ['#376f9b', '#b9503b', '#4a8b78', '#9470b5', '#b58a43'],
      grid: { left: 70, right: 20, top: 25, bottom: 45 },
      textStyle: { fontFamily: 'DM Sans Variable, sans-serif' },
    }
    if (['pie', 'donut'].includes(spec.kind)) {
      option.series = [
        {
          type: 'pie',
          radius: spec.kind === 'donut' ? ['40%', '70%'] : '68%',
          data: v.map((x: any) => ({ name: x.label, value: x.value })),
        },
      ]
    } else if (spec.kind === 'scatter') {
      option.xAxis = { type: 'value', name: spec.x }
      option.yAxis = { type: 'value', name: spec.y }
      option.series = [
        { type: 'scatter', data: v.map((x: any) => [x.label, x.value]) },
      ]
    } else {
      option.xAxis = {
        type: 'category',
        data: v.map((x: any) => x.label),
        axisLabel: { overflow: 'truncate', width: 100 },
      }
      option.yAxis = { type: 'value' }
      option.series = [
        {
          type: spec.kind,
          data: v.map((x: any) => x.value),
          barMaxWidth: 48,
          smooth: false,
        },
      ]
    }
    c.setOption(option)
    const ro = new ResizeObserver(() => c.resize())
    ro.observe(el.current)
    return () => {
      ro.disconnect()
      c.dispose()
    }
  }, [spec])
  if (spec.kind === 'kpi')
    return (
      <div className="kpi">
        <small>{spec.y}</small>
        <strong>{Number(spec.values[0]?.value).toLocaleString()}</strong>
      </div>
    )
  return <div className="chart" ref={el} />
}
export function Graph({
  graph,
  select,
}: {
  graph: Row
  select: (id: string) => void
}) {
  const nodes: Row[] = graph.nodes || [],
    edges: Row[] = graph.edges || []
  const [focus, setFocus] = useState(''),
    [showAll, setShowAll] = useState(false)
  const id = nodes.some((n) => n.id === focus)
    ? focus
    : nodes.find((n) => n.node_type !== 'dataset')?.id
  const el = useRef<HTMLDivElement>(null)
  const connected = edges.filter(
    (e) => e.source_id === id || e.target_id === id,
  )
  const ids = new Set([
    id,
    ...connected.flatMap((e) => [e.source_id, e.target_id]),
  ])
  const visible = (showAll ? nodes : nodes.filter((n) => ids.has(n.id))).slice(
    0,
    80,
  )
  const visibleIds = new Set(visible.map((n) => n.id))
  const links = edges.filter(
    (e) => visibleIds.has(e.source_id) && visibleIds.has(e.target_id),
  )
  useEffect(() => {
    if (!el.current || !visible.length) return
    const c = echarts.init(el.current)
    const color = (v: Row) =>
      v.node_type === 'dataset'
        ? '#54759a'
        : v.status === 'certified'
          ? '#238779'
          : v.status === 'learned'
            ? '#db9c4e'
            : '#9aa9b2'
    c.setOption({
      animation: false,
      tooltip: {
        formatter: (x: any) =>
          x.dataType === 'edge' ? x.data.kind : x.data.name,
      },
      series: [
        {
          type: 'graph',
          layout: showAll ? 'force' : 'circular',
          roam: true,
          draggable: true,
          force: { repulsion: 240, edgeLength: [70, 160] },
          data: visible.map((v) => ({
            id: v.id,
            name: v.title,
            value: v.status,
            symbolSize: v.id === id ? 36 : 23,
            itemStyle: { color: color(v), borderColor: '#fff', borderWidth: 2 },
            label: {
              show: true,
              fontSize: 11,
              color: '#29414b',
              formatter: () =>
                v.title.length > 29 ? v.title.slice(0, 27) + '…' : v.title,
            },
          })),
          links: links.map((e) => ({
            source: e.source_id,
            target: e.target_id,
            kind: e.kind,
            lineStyle: {
              color: e.status === 'certified' ? '#699b94' : '#b7c2c9',
              type: e.status === 'certified' ? 'solid' : 'dashed',
              curveness: 0.05,
            },
          })),
          label: { show: true, position: 'bottom' },
          edgeLabel: {
            show: !showAll,
            fontSize: 10,
            formatter: (x: any) => x.data.kind,
          },
          emphasis: { focus: 'adjacency' },
          lineStyle: { opacity: 0.8, width: 1.4 },
        },
      ],
    })
    c.on('click', (x: any) => {
      if (
        x.dataType === 'node' &&
        nodes.find((n) => n.id === x.data.id)?.node_type !== 'dataset'
      ) {
        setFocus(x.data.id)
        select(x.data.id)
      }
    })
    const ro = new ResizeObserver(() => c.resize())
    ro.observe(el.current)
    return () => {
      ro.disconnect()
      c.dispose()
    }
  }, [graph, id, showAll])
  return (
    <div className="graph-explorer">
      <div className="row wrap">
        <label className="grow">
          Focused knowledge
          <Select
            searchable
            aria-label="Focused knowledge"
            value={id || ''}
            onChange={(e) => {
              setFocus(e.target.value)
              setShowAll(false)
            }}
          >
            {nodes
              .filter((n) => n.node_type !== 'dataset')
              .map((n) => (
                <option value={n.id} key={n.id}>
                  {n.title}
                </option>
              ))}
          </Select>
        </label>
        <label className="inline-check">
          <input
            type="checkbox"
            checked={showAll}
            onChange={(e) => setShowAll(e.target.checked)}
          />{' '}
          All nodes
        </label>
      </div>
      <div
        className="graph-stage"
        ref={el}
        aria-label="Ontology relationship graph"
      />
      <div className="row wrap">
        <small>
          {visible.length} nodes · {links.length} relationships
          {showAll && nodes.length > 80 ? ' · limited to 80' : ''}
        </small>
        <small>
          <span className="graph-dot certified-dot" /> Certified
        </small>
        <small>
          <span className="graph-dot learned-dot" /> Learned
        </small>
        <small>
          <span className="graph-dot dataset-dot" /> Dataset
        </small>
      </div>
      {!showAll && connected.length > 0 && (
        <details>
          <summary>Relationship list</summary>
          {connected.map((e) => (
            <div key={e.id} className="row wrap">
              <small>{e.kind}</small>
              <button
                onClick={() => {
                  const other = e.source_id === id ? e.target_id : e.source_id
                  if (
                    nodes.find((n) => n.id === other)?.node_type !== 'dataset'
                  ) {
                    setFocus(other)
                    select(other)
                  }
                }}
                disabled={
                  nodes.find(
                    (n) =>
                      n.id === (e.source_id === id ? e.target_id : e.source_id),
                  )?.node_type === 'dataset'
                }
              >
                {
                  nodes.find(
                    (n) =>
                      n.id === (e.source_id === id ? e.target_id : e.source_id),
                  )?.title
                }
              </button>
            </div>
          ))}
        </details>
      )}
    </div>
  )
}
