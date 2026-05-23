// Exercise only the generated local viewer in an isolated browser profile.
import {chromium} from 'playwright-core';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import http from 'node:http';
import {once} from 'node:events';
import {createHash} from 'node:crypto';
const target=process.argv[2]||'../results/cayman-qv8oi07i/Cayman.html',base='test-output/';
fs.mkdirSync(base,{recursive:true});
const file=fs.readFileSync(target);
const server=http.createServer((req,res)=>{
  if(req.url!='/'){res.writeHead(204);res.end();return}
  res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'});res.end(file);
});
server.listen(0,'127.0.0.1');await once(server,'listening');
let b;
try{
  b=await chromium.launch({channel:'msedge',headless:true,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
  const page=await b.newPage({viewport:{width:1440,height:900},acceptDownloads:true});
  const errors=[];
  page.on('pageerror',e=>{console.log(e.message);errors.push(e.message)});
  page.on('console',m=>{if(m.type()==='error'){console.log(m.text().slice(0,280));errors.push(m.text())}});
  await page.goto('http://127.0.0.1:'+server.address().port);
  await page.waitForSelector('#stage canvas',{timeout:12000});
  await page.waitForSelector('#status',{state:'hidden',timeout:5000});
  await page.waitForTimeout(450);
  assert.equal(await page.locator('[data-mode]').count(),2);
  assert.equal(await page.locator('[data-mode="cp"].active').count(),1);
  assert.equal(await page.locator('[data-mode="car"]').count(),0);
  await page.locator('#motion').uncheck();
  await page.waitForTimeout(120);
  await page.waitForTimeout(700);
  async function snap(name){
    const p=await page.screenshot({path:base+name+'.png',timeout:25000});
    return createHash('sha256').update(p).digest('hex')
  }
  const first=await snap('home');
  await page.mouse.move(550,401);await page.mouse.down();await page.mouse.move(790,481,{steps:9});await page.mouse.up();
  await page.waitForTimeout(450);
  const rotated=await snap('rotated');assert.notEqual(first,rotated);
  await page.mouse.wheel(0,-120);await page.waitForTimeout(300);
  assert.notEqual(rotated,await snap('zoom'));
  await page.locator('.views [data-view=home]').click();
  await page.locator('[data-mode=cp]').click();
  await page.locator('#flow').uncheck();
  await page.locator('#lowFlow').uncheck();
  await page.mouse.move(517,446);await page.waitForTimeout(600);
  console.log('probe',await page.locator('#tip').textContent());
  await snap('cp');
  await page.locator('[data-mode=mesh]').click();
  await page.locator('.views [data-view=base]').click();
  assert(await page.locator('#lowFlow').isChecked());
  assert(!(await page.locator('#flow').isChecked()));
  await page.waitForTimeout(300);await snap('base');
  await page.locator('[data-mode=cp]').click();
  await page.waitForTimeout(300);await snap('low');
  await page.locator('#stations button').first().click();
  assert((await page.locator('#position').textContent()).includes('-1.8'));
  await page.locator('#stations button').nth(3).click();
  await page.waitForSelector('#stationGuide:not([hidden])',{timeout:5000});
  await snap('station');
  await page.locator('.views [data-view=side]').click();
  await page.waitForTimeout(350);await snap('side');
  await page.locator('.views [data-view=home]').click();
  await page.locator('#measure').check();
  await page.waitForTimeout(300);await snap('measure');
  const download=page.waitForEvent('download',{timeout:12000});await page.locator('#save').click();
  console.log('PNG', (await download).suggestedFilename());
  await page.locator('#measure').uncheck();
  await page.locator('#flow').check();
  await page.locator('#lowFlow').check();
  await page.locator('[data-mode="mesh"]').click();await page.waitForTimeout(300);await snap('mesh');
  await page.locator('[data-mode="cp"]').click();
  await page.locator('aside [data-dialog="details"]').click();
  assert(await page.locator('#dialog[open]').isVisible());await page.locator('#close').click();
  await page.setViewportSize({width:393,height:852});
  await page.locator('.views [data-view=home]').click();
  await page.waitForTimeout(400);await snap('mobile');
  assert.equal(await page.evaluate(()=>document.body.scrollWidth<=innerWidth),true);
  await page.locator('header [data-dialog="files"]').click();
  assert(await page.locator('#dialog[open]').isVisible());
  await page.locator('#close').click();
  await page.close();
  const cpu=await b.newPage({viewport:{width:1200,height:800}});
  cpu.on('pageerror',e=>errors.push(e.message));
  await cpu.addInitScript(()=>{
    const original=HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext=function(type,...options){
      return type==='webgl2'?null:original.call(this,type,...options)
    }
  });
  await cpu.goto('http://127.0.0.1:'+server.address().port);
  await cpu.waitForSelector('#status',{state:'hidden',timeout:8000});
  await cpu.waitForTimeout(400);
  assert((await cpu.locator('#caption').textContent()).includes('CPU')||(await cpu.locator('#caption').textContent()).includes('软件渲染'));
  const buffer=await cpu.screenshot({path:base+'software.png'});
  await cpu.mouse.move(490,382);await cpu.mouse.down();await cpu.mouse.move(620,442,{steps:4});await cpu.mouse.up();
  await cpu.waitForTimeout(350);
  assert(!buffer.equals(await cpu.screenshot()));
  await cpu.locator('[data-mode="mesh"]').click();await cpu.locator('.views [data-view="base"]').click();
  await cpu.waitForTimeout(450);await cpu.screenshot({path:base+'software-base.png'});
  assert.equal(await cpu.locator('[data-mode="mesh"].active').count(),1);
  assert(await cpu.locator('#lowFlow').isChecked());
  console.log('OK software mode and mouse drag');
  assert.deepEqual(errors,[]);console.log('OK interaction, field view, camera, download, mobile');
}finally{if(b)await b.close();server.close()}
