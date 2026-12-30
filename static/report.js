import {esc,icon} from './common.js'

const sections=[
  ['observations','已确认的观察'],
  ['warnings','注意事项'],
  ['causes','可能原因'],
  ['missing','待确认条件'],
  ['checks','排查步骤'],
  ['verification','复测方法']
]
const present=report=>sections.filter(([key])=>report?.[key]?.length)

export function reportCard(report){
  if(!report)return ''
  return `<section class="card report">
    <div class="split"><h2>排查记录</h2>
      <button class="plain" id="save-report">${icon('paper')} 保存文本</button></div>
    <p class="muted small">只保存文字、已确认的摘要和出处。分享前请检查实验数据。</p>
    <dl>${present(report).map(([key,title])=>`<div class="fact"><dt>${title}</dt>
      <dd>${report[key].map(esc).join('<br>')}</dd></div>`).join('')}</dl>
  </section>`
}

// The file is created only on the local device at the user's request.
export function saveReport(q,notes,answer){
  const lines=[
    'Fixin · 排查记录',new Date().toISOString(),q.model||'型号未指定',q.question,
    q.context,...notes,'',answer.title,answer.body,
    ...present(answer.report).flatMap(([key,title])=>['',title,...answer.report[key]]),
    '',answer.kind==='guide'?'回答依据':'对照线索（不能据此确认原因）',
    ...answer.sources.flatMap(row=>[row.title,row.conditions,row.evidence,
      [row.source_title,row.page].filter(Boolean).join(' '),row.source_url,''])
  ]
  const url=URL.createObjectURL(new Blob([lines.join('\n')],{type:'text/plain;charset=utf-8'}))
  const link=document.createElement('a')
  link.href=url
  link.download='Fixin-report.txt'
  link.click()
  setTimeout(()=>URL.revokeObjectURL(url),10000)
}
