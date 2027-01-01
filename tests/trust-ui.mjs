import test from 'node:test'
import assert from 'node:assert/strict'
import {assessmentHTML,trustHTML} from '../static/trust.js'
import {record,renderLibrary,tag} from '../static/library.js'

const paper={kind:'curated',origin:'paper',instrument:'scope',title:'幅度对照',model:'TBS',
  source_title:'研究组 · 2026',source_url:'https://example.org/a?b=1&c=2',page:'图 2',question:'幅度差异？',
  trust:{tier:2,label:'二级 · 文献线索',reason:'请核对原文',retest:'复测情况待核实'}}
const doc={kind:'document',origin:'note',instrument:'scope',title:'文件中的记录',source_title:'检测记录',
  trust:{tier:null,label:'未分级 · 补充资料'}}

test('assessment distinguishes the cited source from the current experiment and leads',()=>{
  const assessment={status:'comparison',label:'仅供对照',model:'系列相符',conditions:'需比对设置',retest:'本次未验证'}
  const html=assessmentHTML({assessment,sources:[paper]})
  for(const text of ['仅供对照','二级 · 文献线索','系列相符','需比对设置','本次未验证','请核对原文'])assert.ok(html.includes(text))
  assessment.status='refer'
  assessment.label='需要工程师核实'
  const refer=assessmentHTML({assessment,sources:[paper]})
  assert.match(refer,/仅有相关线索/)
  assert.doesNotMatch(refer,/二级/)
  assert.match(assessmentHTML({assessment,sources:[]}),/暂无引用资料/)
  assert.equal(assessmentHTML({assessment,safety_stop:true}),'')
  assert.equal(assessmentHTML({}),'')
  assert.match(trustHTML({kind:'approved'}),/未分级/)
})

test('records preserve attribution and local PDF navigation without exposing archive links',()=>{
  const html=record(paper,true)
  assert.match(html,/文献 · 研究组 · 2026 · 图 2/)
  assert.match(html,/复测情况待核实/)
  assert.match(html,/查看原文 · example.org/)
  assert.match(html,/rel="noopener noreferrer" href="https:\/\/example.org\/a\?b=1&amp;c=2"/)
  assert.match(record({kind:'manual',instrument:'scope',local_pdf:true,pdf_page:7}),/href="\/manuals\/scope.pdf#page=7"/)
  assert.match(record(doc),/笔记 · 检测记录/)
  assert.doesNotMatch(record({...doc,source_url:paper.source_url}),/href=/)
  assert.match(tag({kind:'reference',author_role:'manufacturer',trust:{tier:3}}),/厂商员工回复/)
  assert.match(tag({kind:'reference',author_role:'manufacturer',trust:{tier:1}}),/厂商发布/)
})

test('renderers escape text, restrict badge classes and reject unsafe links',()=>{
  const attack='<img src=x onerror="alert(0)">'
  const row={...paper,source_url:'javascript:alert(1)',comparison_url:'//example.org',
    media_url:'https://a:b@example.org',image:'https://example.org/a.png',title:attack,
    trust:{tier:3,label:attack,reason:attack,retest:attack}}
  assert.doesNotMatch(record(row),/href=|<img/)
  assert.doesNotMatch(record({...row,kind:'case'}),/href=|<img/)
  assert.match(record(row),/&lt;img/)
  assert.doesNotMatch(tag({kind:attack}),/onerror/)
  assert.doesNotMatch(assessmentHTML({assessment:{label:attack,reason:attack}}),/<img/)
})

test('tier filter combines with kind and search while retaining the local prefill action',async t=>{
  t.mock.method(globalThis,'fetch',async()=>({ok:true,json:async()=>({records:[paper,doc]})}))
  globalThis.document={createElement:()=>({})}
  t.after(()=>{delete globalThis.document})
  const buttons=[]
  const results={querySelectorAll(){
    buttons.length=0
    return Array.from(this.innerHTML.matchAll(/class="record-body"/g),()=>({
      querySelector:()=>({append:b=>buttons.push(b)})}))
  }}
  const nodes={'#kind':{value:'all'},'#results':results}
  const el={querySelector:key=>nodes[key]??={value:''}}
  let selected
  await renderLibrary(el,'',row=>{selected=row})
  assert.match(el.innerHTML,/来源分级/)
  assert.equal(buttons.length,1)
  assert.match(buttons[0].textContent,/仅本机/)
  buttons[0].onclick()
  assert.equal(selected,paper)
  nodes['#tier'].value='none'
  nodes['.searchbar'].oninput()
  assert.match(results.innerHTML,/文件中的记录/)
  assert.doesNotMatch(results.innerHTML,/幅度对照/)
  nodes['#kind'].value='curated'
  nodes['.searchbar'].oninput()
  assert.match(results.innerHTML,/没有符合条件/)
  nodes['#tier'].value='2'
  nodes['#term'].value='研究组 tbs'
  nodes['.searchbar'].oninput()
  assert.match(results.innerHTML,/幅度对照/)
})
