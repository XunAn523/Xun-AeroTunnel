const {chromium}=require('../viewer/node_modules/playwright-core'),assert=require('node:assert/strict');
(async()=>{
const b=await chromium.launch({channel:'msedge',headless:true,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
const p=await b.newPage({viewport:{width:1440,height:910}}),err=[],key='测试'+Date.now().toString().slice(-6);
const snap=name=>p.screenshot({path:'work/v2/'+name+'.png',fullPage:true}),wait=n=>p.waitForTimeout(n),click=t=>p.locator(t).first().click(),text=t=>p.getByText(t,{exact:true}).first().click(),edit=async name=>{await p.fill('#editName',name);await click('#confirmEdit');await wait(380)};
p.on('pageerror',e=>{err.push(e.message);console.error(e.message)});p.on('response',r=>{if(r.status()>=400)console.error(r.status(),r.url())});
p.setDefaultTimeout(12000);
try{
await p.goto('http://127.0.0.1:'+(process.env.AERO_PORT||18766)+'/');await wait(2900);await snap('home');
await p.waitForSelector('#chat .welcome');await p.waitForSelector('#viewer iframe');
const frame=await p.locator('#viewer iframe').first().elementHandle();
for(let [width,target] of [[390,390],[1024,717],[1440,1008]]){
 await p.setViewportSize({width,height:910});await wait(300);
 if(width<=970)await click('#toggleChat');
 let before=await p.locator('#viewer').boundingBox();await click('#historyToggle');await wait(300);
 let after=await p.locator('#viewer').boundingBox();console.log(width,before.width,after.width,await p.evaluate(()=>document.body.scrollWidth));assert.equal(before.width,after.width);
 assert.ok(Math.abs(target-after.width)<1);assert.equal(await p.evaluate(()=>document.body.scrollWidth),width);
 assert.ok(await frame.evaluate(e=>e.isConnected));await snap('hist'+width);
 if(width===1024)await click('#mobileBack');else await click('#historyToggle');
 assert.deepEqual(await p.locator('#viewer').boundingBox(),before);
 if(width<=970)await click('#mobileBack')
}
if(process.argv.includes('--read')){
 await click('#historyToggle');await p.waitForSelector('.chatRow .rowMain');
 const first=await p.locator('.chatRow').first().getAttribute('data-chat-id');
 const title=await p.locator('.chatRow .truncate').first().textContent();
 await p.fill('#chatSearch',title);await p.waitForSelector('#historyRows .chatRow[data-chat-id="'+first+'"]');
 await p.waitForFunction(()=>document.querySelector('#historyRows .groupTitle').textContent==='搜索结果');
 await click('#historyRows .chatRow[data-chat-id="'+first+'"] .rowMain');await wait(1800);await p.waitForSelector('#chat .turn');await p.waitForSelector('#library .chosen');await snap('actualChat');assert.deepEqual(err,[]);console.log('PASS read-only');return
}
await click('#historyToggle');await click('#newFolder');await edit(key);await p.locator('.folderRow').filter({hasText:key}).waitFor();
await click('#newChat');await wait(400);await p.fill('#sentence','单尾翼相对原车下压力和阻力是多少？');await click('#submit');
await p.waitForSelector('#chat .turn');await p.waitForSelector('#chat .sourceLink');await snap('facts');
assert.match(await p.innerText('#chat'),/173.51/);assert.equal(await p.innerText('#folderLabel'),key);
await click('#renameCurrent');await edit('测试尾翼 '+key);await p.reload();await p.waitForSelector('#chat .turn');
assert.equal(await p.innerText('#chatTitle'),'测试尾翼 '+key);
await p.waitForSelector('#library');await p.fill('#chatSearch',key);await wait(450);
await click('.chatRow .more');await click('#rowMenu [title="置顶"]');await wait(400);await snap('folder');
await click('.chatRow .more');await click('#rowMenu [title="归档"]');await wait(300);await click('#archived');await wait(350);
await click('.chatRow .more');await click('#rowMenu [title="恢复"]');await wait(400);await click('#recent');await wait(380);await p.fill('#chatSearch',key);await wait(420);
await click('.chatRow .rowMain');await wait(350);await p.fill('#sentence','那前轴和后轴呢？');await click('#submit');
await p.waitForFunction(()=>document.querySelectorAll('#chat .turn').length===2);await snap('continued');
await p.fill('#chatSearch','');await p.locator('.folderRow').filter({hasText:key}).locator('.more').click();await click('#rowMenu [title="重命名文件夹"]');await edit(key+'B');
await p.locator('.folderRow').filter({hasText:key+'B'}).locator('.more').click();await click('#rowMenu [title="解散文件夹"]');await click('#confirmEdit');await wait(600);
await click('#historyToggle');assert.equal(await p.innerText('#folderLabel'),'未分类');
await click('#attach');await click('#sourcesToggle');await p.setInputFiles('#upload',{name:key+'.md',mimeType:'text/markdown',buffer:Buffer.from('# 短翼样本\n试验代号晨星银杏，使用下压力正值向下的约定。')});
await wait(3300);await p.fill('#kbSearch','晨星银杏');await p.press('#kbSearch','Enter');await wait(1800);await snap('lookup');await text('查看出处');await wait(400);assert.match(await p.innerText('#editor'),/晨星银杏/);
assert.deepEqual(err,[]);console.log('PASS',key)
}catch(e){await snap('failed');console.log(await p.locator('#modal').innerText());throw e}finally{await b.close()}
})()