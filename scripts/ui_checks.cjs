const assert=require('node:assert/strict'), path=require('node:path'), fs=require('node:fs'), vm=require('node:vm');
const root=path.resolve(__dirname,'../backend/app');
let calls=0;
const context={window:{},fetch:async url=>{calls++;return {ok:true,json:async()=>({url})}}};
for(const [name,template] of [['player','watch'],['admin_analytics','admin_analytics']]){
 const html=fs.readFileSync(path.join(root,'templates',template+'.html'),'utf8');
 assert(html.indexOf(name+'_core.js')>=0 && html.indexOf(name+'.js')>html.indexOf(name+'_core.js'));
 for(const suffix of ['_core','']){
 const code=fs.readFileSync(path.join(root,'static/js',name+suffix+'.js'),'utf8');
 const script=new vm.Script(code);
 if(suffix)script.runInNewContext(context);
 }
}
const p=context.window.ABVplayer,a=context.window.ABVadmin_analytics;
assert.equal(p.qualityTier({width:3840,height:1600}),2160);
assert.equal(p.getForwardBuffer({currentTime:4,buffered:{length:1,start:()=>2,end:()=>10}}),6);
assert.equal(a.size(1048576),'1 MB');
(async()=>{
 const results=await Promise.all(['a','a','b'].map(k=>a.analyticsFetch(k)));
 assert.equal(calls,2);assert.equal((await results[1].json()).url,'a');
 await a.analyticsFetch('a');assert.equal(calls,3);
 console.log('Player and analytics checks passed');
})().catch(e=>{console.error(e);process.exitCode=1});

(async function checkUiModules(){
 const modulePath = page => require('node:url').pathToFileURL(path.resolve(__dirname,'../ui-src',page));
 const files=await import(modulePath('admin_upload/filenames.mjs'));
 assert.equal(files.detectEpisodeNumber('S02E014.mkv'),14);
 assert.equal(files.detectEpisodeNumber('الحلقة ٣٥.mp4'),35);
 assert.equal(files.detectEpisodeNumber('show.mkv'),null);
 assert(files.naturalCompare('item2','item10')<0);
 const archive=await import(modulePath('admin_ready_import/archive.mjs'));
 assert.equal(await archive.fileCrc(new Blob(['123456789']),()=>{}),0xcbf43926);
 assert.equal(archive.zipEnd(1,40,100).length,22);
 const format=await import(modulePath('admin_videos/formatting.mjs'));
 assert.equal(format.formatBytes(1024),'1.00 KB');
 global.window={AVi18n:{t:x=>x}};
 const drive=await import(modulePath('drive/items.mjs'));
 assert.equal(drive.normalizeItem({type:'موسم',id:4}).type,'season');
 assert.equal(drive.normalizeItem(null),null);
 console.log('Upload, archive, library and formatting checks passed');
})().catch(e=>{console.error(e);process.exitCode=1});
