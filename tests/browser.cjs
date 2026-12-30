// Optional UI checks: run against a disposable loopback server with Playwright installed.
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const base='http://127.0.0.1:'+Number(process.env.FIXIN_TEST_PORT||18937)
const shots=process.env.FIXIN_TEST_SCREENSHOTS
async function run(){
  const browser=await chromium.launch({headless:true})
  try{
    for(const width of [1400,390]){
      const page=await browser.newPage({viewport:{width,height:900}})
      const errors=[], sent=[]
      page.setDefaultTimeout(7000)
      page.on('pageerror',e=>errors.push(e.message))
      page.on('console',e=>{if(e.type()==='error')errors.push(e.text())})
      page.on('request',r=>{
        if(r.url().endsWith('/api/ask'))sent.push(r.postDataJSON())
        if(/^https?:/.test(r.url()) && !r.url().startsWith(base+'/'))errors.push('Unexpected external request')
      })
      const at=selector=>page.locator(selector)
      const shot=async name=>{
        if(shots)await page.screenshot({path:shots+'/'+name+width+'.png',fullPage:true})
        assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'horizontal overflow '+name)
      }
      try{
        await page.goto(base)
        await at('[data-add=demo]').waitFor()
        await shot('home')
        await at('[data-add=demo]').click()
        await at('[data-confirm]').waitFor()
        assert(await at('[type=submit]').isDisabled())
        assert.match(await at('.fx-review textarea').inputValue(),/1000|1 kHz/)
        await shot('sample')
        await at('[data-confirm]').click()
        await at('[type=submit]').click()
        await at('[data-answer=yes]').click()
        await at('[data-answer=high]').click()
        await at('.guide').waitFor()
        assert.equal(sent.length,3)
        assert(sent.every(q=>q.observations.length===1&&q.allow_external===false))
        assert.match(await at('.report').innerText(),/合成示例/)
        assert.match(await at('.guide').innerText(),/4 Vpp/)
        const download=page.waitForEvent('download')
        await at('#save-report').click()
        const file=await download
        assert.match(require('node:fs').readFileSync(await file.path(),'utf8'),/合成示例/)
        await shot('report')
        await at('#edit').click()
        await at('[data-remove="0"]').click()
        await at('[data-add=voice]').click()
        await at('.in-voice textarea').fill('the generator shows two volts')
        await at('[data-review]').click()
        await at('[data-confirm]').click()
        await at('[data-remove="0"]').click()
        await at('#in-data').setInputFiles({name:'meter.csv',mimeType:'text/csv',buffer:Buffer.from('time_s,v_V\n0,1\n1,2\n2,3\n3,4\n4,3\n5,2\n')})
        await at('[data-confirm]').click()
        await at('[data-edit="0"]').click()
        await at('.fx-review textarea').fill('冒烟 <script>throw Error()</script>')
        await at('[data-confirm]').click()
        await at('[type=submit]').click()
        await at('.refer').waitFor()
        assert.match(await at('.refer').innerText(),/现场|安全/)
        assert.deepEqual(errors,[])
        console.log(width,'px OK')
      }catch(e){
        console.error(errors, (await page.locator('body').innerText()).slice(0,1000))
        throw e
      }finally{await page.close()}
    }
  }finally{await browser.close()}
}
run().catch(e=>{console.error(e); process.exitCode=1})
