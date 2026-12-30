import {esc} from './common.js'

// Both axes use linear coordinates. Show the exact input in the probe readout,
// keeping enough precision on the two end labels to distinguish small changes.
function axis(values) {
  const low = Math.min(...values), high = Math.max(...values)
  const format = (n, precision) => {
    const short = String(Number(n.toPrecision(precision)))
    return short.length > 9 || short.includes('Infinity') ? n.toExponential(precision - 1) : short
  }
  if (low === high) return {at: () => 50, ticks: [format(low, 4)]}
  let ticks
  for (let precision = 4; precision <= 17; precision++) {
    ticks = [low, high].map(n => format(n, precision))
    if (ticks[0] !== ticks[1]) break
  }
  const scale = Number.isFinite(high - low) ? 1 : 2
  const span = high / scale - low / scale
  return {at: n => (n / scale - low / scale) / span * 100, ticks}
}

const labels = ticks => ticks.map(t => `<span>${t}</span>`).join('')
const valid = plot => Array.isArray(plot?.points) && plot.points.length &&
  plot.points.every(p => Array.isArray(p) && Number.isFinite(p[0]) && Number.isFinite(p[1]))

export function mountChart(el, {chart, spectrum}) {
  el.replaceChildren()
  const plots = [chart, spectrum].filter(valid)
  if (!plots.length) return
  const names = plots.map(p => p === chart ? '测量曲线' : '频谱')
  el.innerHTML = `<figure class="fx-chart">
    <div class="fx-chart-head">
      ${plots.length > 1
        ? `<div role="group" aria-label="切换图表">${names.map(name => `<button type="button">${name}</button>`).join('')}</div>`
        : `<strong>${names[0]}</strong>`}
      <small></small>
    </div>
    <div class="fx-chart-content"></div>
  </figure>`
  const buttons = el.querySelectorAll('button')
  const content = el.querySelector('.fx-chart-content')

  function draw(index) {
    const {x, y, points} = plots[index]
    buttons.forEach((button, i) => button.setAttribute('aria-pressed', String(index === i)))
    const xAxis = axis(points.map(p => p[0])), yAxis = axis(points.map(p => p[1]))
    const coords = points.map(([a, b]) => [xAxis.at(a), 100 - yAxis.at(b)])
    // Do not imply a curve when multiple measurements share an x or the samples reverse.
    const ordered = points.every(([a], i) => !i || a > points[i-1][0]) ||
                    points.every(([a], i) => !i || a < points[i-1][0])
    el.querySelector('small').textContent = `${ordered ? '' : '散点 · '}展示 ${points.length} 点`
    content.innerHTML = `
      <div class="fx-chart-grid" aria-hidden="true">
        <div class="fx-chart-y">${labels(yAxis.ticks.reverse())}</div>
        <svg class="fx-chart-plot" width="100%" height="146">
          ${ordered ? `<svg viewBox="0 0 100 100" preserveAspectRatio="none" width="100%" height="100%">
            <polyline points="${coords.join(' ')}" fill="none" stroke="currentColor" stroke-width="1.7" vector-effect="non-scaling-stroke"/>
          </svg>` : ''}
          ${!ordered || points.length < 32 ? coords.map(([a,b]) => `<circle cx="${a}%" cy="${b}%" r="2.5" fill="currentColor"/>`).join('') : ''}
          <g stroke="#fbc77f" stroke-dasharray="3 3"><line y2="100%"/><line x2="100%"/></g>
          <circle class="probe" r="4" fill="#fbc77f" stroke="#123743" stroke-width="1.5"/>
        </svg>
        <div class="fx-chart-x">${labels(xAxis.ticks)}</div>
      </div>
      <div class="fx-chart-values" aria-hidden="true">
        <div><span>X · ${esc(x)}</span><b></b></div>
        <div><span>Y · ${esc(y)}</span><b></b></div>
      </div>
      <label>滑动或用方向键查看数据点
        <input type="range" min="0" max="${points.length - 1}" value="0" aria-label="${names[index]}数据点">
      </label>`
    const slider = content.querySelector('input')
    const graph = content.querySelector('.fx-chart-plot')
    const [vertical, horizontal] = graph.querySelectorAll('line')
    const marker = graph.querySelector('.probe')
    const values = content.querySelectorAll('b')
    function show(i) {
      const [a,b] = coords[i]
      marker.setAttribute('cx', a + '%')
      marker.setAttribute('cy', b + '%')
      for (const end of [1,2]) {
        vertical.setAttribute('x' + end, a + '%')
        horizontal.setAttribute('y' + end, b + '%')
      }
      const [vx, vy] = points[i]
      values[0].textContent = vx
      values[1].textContent = vy
      slider.value = i
      slider.setAttribute('aria-valuetext', `第 ${i+1} 点，X ${x} ${vx}，Y ${y} ${vy}`)
    }
    slider.oninput = () => show(slider.valueAsNumber)
    graph.onpointerdown = graph.onpointermove = e => {
      const {left,top,width,height} = graph.getBoundingClientRect()
      let best = Infinity, nearest = 0
      coords.forEach(([a,b], i) => {
        const dx = left + a * width / 100 - e.clientX, dy = top + b * height / 100 - e.clientY
        const distance = dx*dx + (ordered ? 0 : dy*dy)
        if (distance < best) { best = distance; nearest = i }
      })
      show(nearest)
    }
    show(0)
  }
  buttons.forEach((button, i) => { button.onclick = () => draw(i) })
  draw(0)
}
