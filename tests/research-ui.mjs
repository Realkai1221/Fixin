// Tiny DOM and transport doubles. No browser permissions or network required.
import {test,afterEach} from 'node:test'
import assert from 'node:assert/strict'
import {renderResearch} from '../static/research.js'

const originalFetch=globalThis.fetch
afterEach(()=>{globalThis.fetch=originalFetch;delete globalThis.Option})
const settle=()=>new Promise(resolve=>setImmediate(resolve))
const answer={origin:'paper',tier:2,title:'<img src=x>',url:'https://doi.org/example',year:'2024',authors:'A & B'}

async function panel(response,role='engineer'){
  const calls=[],nodes={}
  const node=name=>nodes[name]??=Object.assign(new EventTarget(),{
    value:'',maxLength:160,replaceChildren(){this.innerHTML=''},remove(){this.parentElement=null},
    fire(name){this.dispatchEvent(new Event(name))}
  })
  const root={querySelector:node,querySelectorAll:()=>[],remove(){this.parentElement=null}}
  const host=root.parentElement={firstElementChild:root}
  const {query,provider,consent}=node('form').elements={query:node('query'),provider:node('provider'),consent:node('consent')}
  const sources=['one','two'].map(id=>({id,kind:'paper',name:id,domain:'example.test',available:true}))
  globalThis.Option=class {}
  globalThis.fetch=async(path,options)=>{
    if(path==='/api/research/providers')return Response.json({providers:sources})
    calls.push({path,body:JSON.parse(options.body),signal:options.signal})
    return response
  }
  const dispose=renderResearch(host,{question:{instrument:'scope',model:'private',question:'omitted-question'},user:()=>({role}),onSave(){},onTicket(){}})
  await settle()
  const type=value=>{query.value=value;query.fire('input')}
  const allow=()=>{consent.checked=true;consent.fire('change')}
  const send=()=>node('form').fire('submit')
  return {calls,dispose,node,query,provider,consent,type,allow,send}
}

test('only explicitly approved keywords leave the panel, once per approval',async()=>{
  const ui=await panel(Response.json({results:[answer,{...answer,url:'javascript:bad'}]}))
  assert.equal(ui.query.value,'')
  for(const q of ['private@example.test','S/N: ABC','serial number T034','序列号 T034','https://example.test']){
    ui.type(q)
    assert.equal(ui.consent.disabled,true)
  }
  for(const q of ['serial port','S/N ratio']){
    ui.type(q)
    assert.equal(ui.consent.disabled,false)
  }
  ui.type('probe')
  ui.send()
  ui.allow()
  ui.type('   probe calibration   ')
  assert.equal(ui.consent.checked,false)
  ui.allow()
  ui.provider.value='two'
  ui.provider.fire('change')
  ui.send()
  assert.equal(ui.calls.length,0)
  ui.allow()
  ui.send()
  ui.send()
  await settle()
  assert.equal(ui.calls.length,1)
  assert.equal(ui.calls[0].path,'/api/research')
  assert.deepEqual(ui.calls[0].body,{query:'probe calibration',provider:'two',kind:'paper',consent:true})
  assert.equal(ui.consent.checked,false)
  const html=ui.node('.fx-results').innerHTML
  assert.match(html,/&lt;img src=x&gt;/)
  assert.match(html,/A &amp; B/)
  assert.doesNotMatch(html,/javascript:|private|omitted-question/)
  assert.match(html,/data-save/)
  assert.match(html,/noopener noreferrer/)
  ui.dispose()
})

test('display-only results cannot be attached to tickets or saved',async()=>{
  const ui=await panel(Response.json({results:[{...answer,display_only:true}]}))
  ui.type('probe')
  ui.allow()
  ui.send()
  await settle()
  assert.match(ui.node('.fx-results').innerHTML,/仅限本次查看/)
  assert.doesNotMatch(ui.node('.fx-results').innerHTML,/data-ticket|data-save/)
  ui.dispose()
})

test('disposing a panel aborts the search and ignores late replies',async()=>{
  let resolve
  const late=new Promise(done=>{resolve=done})
  const ui=await panel(late)
  ui.type('probe')
  ui.allow()
  ui.send()
  ui.dispose()
  assert.equal(ui.calls[0].signal.aborted,true)
  resolve(Response.json({results:[answer]}))
  await settle()
  assert.equal(ui.node('.fx-results').innerHTML,'')
})

test('regular users get attribution and ticket handoff without engineering actions',async()=>{
  const ui=await panel(Response.json({results:[answer]}),'user')
  ui.type('probe')
  ui.allow()
  ui.send()
  await settle()
  const html=ui.node('.fx-results').innerHTML
  assert.match(html,/one · 2024/)
  assert.match(html,/data-ticket/)
  assert.doesNotMatch(html,/data-save/)
  ui.dispose()
})
