import {esc} from './common.js'

// Only use the server's classification. Membership in the library implies no tier.
export const tierName = row => [1,2,3].includes(row?.trust?.tier) ? String(row.trust.tier) : 'none'

export function trustHTML(row) {
  const tier=tierName(row)
  const label=row?.trust?.label
  return `<span class="badge trust-tier trust-tier-${tier}">${esc(label||'未分级')}</span>`
}

export function assessmentHTML(answer) {
  const a=answer.assessment
  if(!a||answer.safety_stop)return ''
  const [main]=answer.sources||[]
  const cited=main&&(a.status==='guide'||a.status==='comparison')
  const basis=cited?trustHTML(main):main?'仅有相关线索':'暂无引用资料'
  const facts=[['判断依据',a.reason],['仪器型号',a.model],['实验条件',a.conditions],['复测情况',a.retest]]
  if(cited)facts.push(['来源分级',main.trust?.reason])
  return `<details class="trust-assessment">
    <summary><strong>${esc(a.label)}</strong> ${basis} <span class="muted small">查看依据</span></summary>
    <dl>${facts.filter(([,v])=>v).map(([k,v])=>`<div class="fact"><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>
    ${cited?'<p class="muted small">分级只说明资料来源。请核对本次实验条件，并用复测结果判断是否解决。</p>':''}
  </details>`
}
