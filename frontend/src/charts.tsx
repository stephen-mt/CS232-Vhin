import { useEffect, useRef } from 'react'
import type { Row } from './ui'
import * as echarts from 'echarts/core'
import {
  BarChart,
  LineChart,
  PieChart,
  ScatterChart,
} from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
echarts.use([
  BarChart,
  LineChart,
  PieChart,
  ScatterChart,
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
