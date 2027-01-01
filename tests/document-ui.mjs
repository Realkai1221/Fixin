import test from 'node:test'
import assert from 'node:assert/strict'
import {docFold,docKindOptions,docRequest,docStatus} from '../static/document-utils.js'
import {renderDocuments} from '../static/documents.js'

test('guests and members cannot initialize the engineer file desk', t=>{
  const fetch=t.mock.method(globalThis,'fetch',()=>{throw new Error('Unexpected request')})
  for(const user of [null,{role:'user'}]){
    const el={}
    renderDocuments(el,{user})
    assert.match(el.innerHTML,/仅工程师和管理员/)
  }
  assert.equal(fetch.mock.callCount(),0)
})

test('archive search sends private keywords in an uncached same-origin POST', async t=>{
  const data={q:'私有合成关键词',instrument:'scope'}
  const fetch=t.mock.method(globalThis,'fetch',async()=>Response.json({documents:[]}))
  assert.deepEqual(await docRequest('/api/documents/search',{data}),{documents:[]})
  const [path,options]=fetch.mock.calls[0].arguments
  assert.equal(path,'/api/documents/search')
  assert.equal(options.method,'POST')
  assert.equal(options.cache,'no-store')
  assert.equal(options.mode,'same-origin')
  assert.equal(options.redirect,'error')
  assert.deepEqual(JSON.parse(options.body),data)
})

test('a duplicate upload exposes a review link without replaying multipart data', async t=>{
  const form=new FormData()
  form.set('file',new Blob(['synthetic']),'example.txt')
  const fetch=t.mock.method(globalThis,'fetch',async()=>
    Response.json({detail:'相同文件已归档',id:'example'},{status:409}))
  await assert.rejects(docRequest('/api/documents',{data:form}),{status:409,id:'example'})
  assert.equal(fetch.mock.callCount(),1)
  const [,options]=fetch.mock.calls[0].arguments
  assert.equal(options.body,form)
  assert.equal(options.headers,undefined)
  assert.equal(options.redirect,'error')
})

test('validation internals and unrecognized values cannot become UI markup', async t=>{
  const text='<b>private</b>'
  t.mock.method(globalThis,'fetch',async()=>Response.json({detail:[{input:text}]},{status:422}))
  await assert.rejects(docRequest('/api/documents'),e=>e.status===422&&!e.message.includes(text))
  assert.ok(!docStatus(text).includes(text))
  assert.ok(!docKindOptions(text).includes(text))
})

test('literal manual searches preserve offsets for symbols and Unicode case folding', ()=>{
  const raw='校验 × 10，İ · 🔬 V.PP  [1]'
  for(const term of ['V.PP','[1]','🔬']){
    const offset=docFold(raw).indexOf(docFold(term))
    assert.equal(raw.slice(offset,offset+term.length),term)
  }
})
