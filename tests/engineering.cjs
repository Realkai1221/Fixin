// Run through scripts/check_web.py only. These accounts belong to a disposable database.
const {chromium}=require('playwright')
const {randomUUID}=require('node:crypto')
const assert=require('node:assert/strict')
const port=Number(process.env.FIXIN_TEST_PORT)
assert(Number.isInteger(port)&&port>0&&port<=65535&&port!==8877)
const base='http://127.0.0.1:'+port
const screens=process.env.FIXIN_TEST_SCREENSHOTS
const model='培训光谱仪 FX-TRAIN-24'
const problem='练习报告中没有显示分组名称，如何恢复？'
const solution='在演示报告中选回练习分组并保存模板。'
const restricted='PRIVATE_DISCUSSION'
const feedback='自助复测后，三次导出都显示了分组名称。'
const errors=[]

async function open(browser,width){
  const page=await browser.newPage({viewport:{width,height:900}})
  page.setDefaultTimeout(7000)
  page.on('pageerror',e=>errors.push(e.message))
  page.on('response',r=>{if(r.status()>=400)errors.push([r.status(),r.url()])})
  await page.route('**/*',route=>{
    const url=route.request().url()
    // Model a browser that still has the old pre-portal front end cached.
    if(url.startsWith(base+'/static/')&&/\.(js|css)(\?|$)/.test(url)){
      errors.push('Requested an unversioned stylesheet or module')
      return route.abort()
    }
    if(url.startsWith(base+'/')&&!url.includes(restricted))return route.continue()
    errors.push('Unexpected request')
    return route.abort()
  })
  return page
}
async function view(page,name) {
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'overflow at '+name)
  if(screens){
    await page.locator('#toast').waitFor({state:'hidden'})
    await page.screenshot({path:screens+'/'+name+'.png'})
  }
}
async function library(page){
  const {records}=await (await page.request.get(base+'/api/library')).json()
  assert(!JSON.stringify(records).includes(restricted),'private customer text entered library')
  return records.filter(r=>r.kind==='approved')
}
async function fileAndLink(page){
  const at=selector=>page.locator(selector)
  const fields=async (selector,values)=>{
    for(const [key,val] of Object.entries(values))await at(selector+' [name='+key+']').fill(val)
  }
  await at('.cd-links [href="#documents"]').click()
  await at('[data-doc-upload]').click()
  const download=page.waitForEvent('download')
  await at('[href="/examples/training-manual.md"]').click()
  const sample=await download
  const buffer=require('node:fs').readFileSync(await sample.path())
  assert(buffer.toString().includes(model))
  await at('#doc-upload [name=file]').setInputFiles({name:sample.suggestedFilename(),mimeType:'text/markdown',buffer})
  await at('#doc-upload [name=instrument]').selectOption('custom')
  await at('#doc-upload [name=model]').fill(model)
  await at('#doc-upload [name=authorized]').check()
  await at('[data-doc-submit]').click()
  await at('[data-doc-preview]').click()
  await page.waitForFunction(()=>document.querySelector('#doc-text')?.value.includes('显示分组名称'))
  const conditions='仅限虚构的教学模板'
  const answer='核对练习分组及显示选项，将模板保存为练习副本。'
  await fields('#doc-edit',{title:'演示报告手册',conditions})
  await at('[data-doc-add]').click()
  await fields('[data-highlight]',{question:problem,answer,page:'第 2 节'})
  await at('[data-doc-save]').click()
  await at('[data-doc-message]').filter({hasText:'草稿已保存'}).waitFor()
  await at('[data-doc-authorize]').check()
  await at('[data-doc-approve]').click()
  await at('[data-doc-reason]').waitFor()
  await page.evaluate(()=>window.scrollTo(0,0))
  await view(page,'manual-review')
  await at('nav a[href="#curator"]').click()
  await at('[data-create]').click()
  await at('.ce-draft [name=instrument]').selectOption('custom')
  await fields('.ce-draft',{title:'演示报告手册的在线版本',url:'https://example.org/training',
    model,conditions,question:problem,answer,evidence:'与上传手册同源的演示说明，未实机验证。'})
  assert.equal(await at('.ce-draft [name=origin]').inputValue(),'web')
  await at('.ce-editor [data-save]').click()
  await at('.ce-editor [data-action=approve]').click()
  await at('.ce-confirm input[type=checkbox]').check()
  await at('.ce-confirm [type=submit]').click()
  await at('.ce-editor [data-action=withdraw]').waitFor()
  await at('.ce-back').click()
  const query={instrument:'custom',model,question:problem}
  const leads=await (await page.request.post(base+'/api/ask',{data:query})).json()
  assert.equal(leads.kind,'refer')
  assert.deepEqual(leads.sources.map(r=>r.kind).sort(),['curated','document'])
}
async function run(){
  const browser=await chromium.launch()
  const admin=await open(browser,1400)
  const client=await open(browser,390)
  const a=sel=>admin.locator(sel)
  const c=sel=>client.locator(sel)
  try{
    assert.equal((await (await admin.request.get(base+'/api/me')).json()).needs_setup,true)
    await admin.goto(base+'/engineer')
    await a('#main .empty button').click()
    await a('#auth [name=name]').fill('演示管理员')
    await a('#auth [name=password]').fill(randomUUID())
    await a('#auth .primary').click()
    await a('.cd-desk').waitFor()
    await view(admin,'engineer-empty')
    await admin.goto(base+'/')
    await a('#ask').waitFor()
    const portal=admin.getByRole('navigation').getByRole('link',{name:'工程师后台',exact:true})
    for(const width of [320,390,780,781,892,980,981,1400]){
      await admin.setViewportSize({width,height:800})
      assert(await portal.isVisible(),String(width))
      assert(await portal.evaluate(el=>{
        const rect=el.getBoundingClientRect()
        return rect.x>=0&&rect.right<=innerWidth&&rect.y>=0&&rect.bottom<=innerHeight
          &&el.scrollWidth<=el.clientWidth&&document.documentElement.scrollWidth<=innerWidth
      }), 'Portal link cropped at '+width)
      if(width===892)await view(admin,'portal-navigation')
    }
    await admin.setViewportSize({width:892,height:800})
    await portal.click()
    await a('.cd-desk').waitFor()
    await view(admin,'portal-workspace')
    await admin.setViewportSize({width:1400,height:900})
    // Browser history must not silently discard an engineer's pending edits.
    await a('[data-create]').click()
    await a('.ce-draft [name=title]').fill('尚未归档的教学资料')
    admin.once('dialog',dialog=>dialog.dismiss())
    await a('nav [href="#library"]').click()
    await admin.waitForURL(base+'/#curator')
    assert.equal(await a('.ce-draft [name=title]').inputValue(),'尚未归档的教学资料')
    admin.once('dialog',dialog=>dialog.accept())
    await a('.ce-back').click()
    await fileAndLink(admin)
    await a('.cd-desk [href="#tickets/new"]').click()
    const field=name=>a('#submitTicket [name='+name+']')
    await field('instrument').selectOption('custom')
    for(const [key,value] of Object.entries({model,question:problem,context:'培训模式，使用演示模板',
      solution,evidence:'两次重新打开，分组标签均出现。',customer_feedback:restricted,transcript:restricted})){
      await field(key).fill(value)
    }
    assert(!await field('share').isChecked())
    await field('share').check()
    await a('#submitTicket [type=submit]').click()
    await a('#ticket-review').waitFor()
    assert.equal((await library(admin)).length,0)
    assert.equal(await a('#ticket-review [name=customer_feedback]').inputValue(),restricted)
    await a('#ticket-review [value=approve]').click()
    await a('[data-publication]').waitFor()
    assert.equal((await library(admin)).length,1)
    assert.equal((await library(client)).length,0)
    const registered=await client.request.post(base+'/api/register',{data:{name:'演示用户',password:randomUUID()}})
    assert.equal((await registered.json()).user.role,'user')
    await client.goto(base+'/#curator')
    await c('#main .empty').waitFor()
    assert.equal(await c('nav a[href="#curator"]').count(),0)
    await client.goto(base+'/engineer')
    await c('#main .empty').waitFor()
    assert.equal(await c('nav a[href="#curator"]').count(),0)
    assert.equal(await c('[data-create]').count(),0)
    await c('nav a[href="#help"]').click()
    await c('#ask [name=instrument]').selectOption('custom')
    assert.equal(await c('#models option').first().getAttribute('value'),model)
    await c('#ask [name=model]').fill(model)
    await c('#ask [name=question]').fill(problem)
    await c('#ask [name=context]').fill(restricted)
    await c('#ask [type=submit]').click()
    await c('.response.guide').waitFor()
    assert((await c('.response').innerText()).includes(solution))
    await c('[name=outcome][value=solved]').check()
    const fb=name=>c('.fb-capture [name='+name+']')
    await fb('context').fill('培训模式，练习分组')
    await fb('solution').fill('重新在培训模板中设置分组。')
    await fb('evidence').fill(feedback)
    assert(!await fb('share').isChecked())
    await fb('share').check()
    await view(client,'self-service')
    await c('.fb-capture [type=submit]').click()
    await c('.fb-capture [role=status] strong').waitFor()
    await c('.fb-capture button').click()
    assert.equal(await c('#submitTicket [name=context]').inputValue(),'培训模式，练习分组')
    assert.equal(await c('#submitTicket [name=transcript]').inputValue(),'')
    await c('#close').click()
    await a('nav a[href="#curator"]').click()
    await a('[data-solved]').click()
    await a('[data-fb-rows] summary').click()
    assert((await a('[data-fb-rows]').innerText()).includes(feedback))
    await a('[data-fb-action]').click()
    await a('[data-fb-rows] a[href^="#tickets/"]').click()
    await a('#ticket-review').waitFor()
    assert.equal(await a('#ticket-review [name=evidence]').inputValue(),feedback)
    assert.equal((await library(client)).length,1)
    await a('.ticket-library > summary').click()
    await a('.ticket-library input').fill(model)
    await a('.ticket-library [type=submit]').click()
    await a('.ticket-library .record summary').first().click()
    await a('.ticket-library .record-body > button').first().click()
    const reply=a('#ticket-note [name=message]')
    await admin.waitForFunction(()=>document.querySelector('#ticket-note [name=message]').value.includes('参考出处'))
    assert((await reply.inputValue()).includes(problem))
    assert(!(await reply.inputValue()).includes(solution))
    await reply.fill('已核对，感谢提供复测记录。\n'+await reply.inputValue())
    await a('#ticket-note button').click()
    await a('.ticket-timeline .ticket-text').waitFor()
    await a('#ticket-review [value=approve]').click()
    await a('[data-publication]').waitFor()
    assert.equal((await library(client)).length,2)
    await c('nav a[href="#tickets"]').click()
    await c('#my-feedback summary').click()
    await c('[data-fb-rows] summary').click()
    client.once('dialog',dialog=>dialog.accept())
    await c('[data-fb-action]').click()
    await c('[data-fb-rows]').getByText('已撤销共享授权',{exact:true}).first().waitFor()
    assert.equal((await library(client)).length,1)
    await a('nav a[href="#curator"]').click()
    await a('.cd-desk').waitFor()
    await admin.reload()
    await a('[data-group=tickets]').click()
    await a('.cd-row').first().waitFor()
    assert.deepEqual((await a('.cd-row .cd-kind').allTextContents()).sort(),['工程师代录','自助解决'].sort())
    await view(admin,'engineer-desk')
    await a('.cd-filters [name=kind]').selectOption('self')
    assert.equal(await a('.cd-row').count(),1)
    await a('.cd-filters [name=kind]').selectOption('')
    await admin.setViewportSize({width:360,height:800})
    await view(admin,'engineer-compact')
    assert.deepEqual(errors,[])
    console.log('Engineer entry, review, self-service resolution, citations and withdrawal OK')
  }catch(e){
    console.error('Page errors',errors)
    for(const page of [admin,client]){
      console.error(page.url(),await page.locator('[role=alert]:visible').allTextContents())
    }
    throw e
  }finally{await browser.close()}
}
run().catch(error=>{console.error(error);process.exitCode=1})
