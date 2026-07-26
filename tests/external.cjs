const port=process.env.AERO_PORT||'18764';
const {chromium}=require('../viewer/node_modules/playwright-core'),{spawn}=require('node:child_process');
(async()=>{const b=await chromium.launch({channel:'msedge',headless:true,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
try{const p=await b.newPage({viewport:{width:1480,height:940}});p.on('pageerror',e=>console.log(e.message));
await p.goto('http://127.0.0.1:'+port+'/');await p.frameLocator('iframe').locator('canvas').waitFor({timeout:15000});await p.waitForTimeout(1000);
const child=spawn((process.env.AERO_V2?' .venv-v2'.trim():'.venv-aero')+'\\Scripts\\python.exe',['-u','-m','tests.mcp_accept'],{windowsHide:true,env:{...process.env,AERO_PORT:port,AERO_NO_WORKER:'1',PYTHONPATH:''},stdio:'inherit'});
const code=await new Promise(r=>child.on('exit',r));process.exitCode=code;
await p.screenshot({path:'work/mcp-test.png'});
}finally{await b.close()}})()