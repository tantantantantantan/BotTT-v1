// node sales/ads/render.cjs  -> 1080x1350 PNG files for Facebook
const {chromium}=require('playwright'),path=require('path');
(async()=>{const b=await chromium.launch();
for(const n of process.argv[2]?process.argv.slice(2):['ticket','automation','clip','clip-styles','clip-cost']){const p=await b.newPage({viewport:{width:1080,height:1350}});
await p.goto('file://'+path.join(__dirname,n+'.html'));await p.evaluate(()=>document.fonts.ready);
await p.screenshot({path:path.join(__dirname,n+'.png')})}
await b.close()})()
