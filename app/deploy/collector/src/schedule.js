import coverage from './assessment.json' with {type:'json'};

const sixHours=21600000;
export async function scheduledJobs(time,env,collect) {
 const slot=new Date(Math.floor(time/sixHours)*sixHours).toISOString();
 await env.DB.prepare(`UPDATE refresh_jobs SET state='failed' WHERE kind='python_dispatch' AND slot=? AND state='success'
   AND updated<? AND NOT EXISTS (SELECT 1 FROM refresh_jobs p WHERE p.kind='python' AND p.slot=? AND
   (p.state='success' OR (p.state='running' AND p.started>?)))`).bind(slot,new Date(Date.now()-30*60000).toISOString(),slot,new Date(Date.now()-95*60000).toISOString()).run();
 const tasks={
  susceptibility:async()=>{
   const c=coverage;
   if(c.modelSha.slice(0,12)!==c.modelVersion || c.tiles.some(t=>!/^\w{64}$/.test(t.digest)) || c.tiles.reduce((a,t)=>a+t.scored,0)!==c.scoredCells || c.plannedCells!==c.unprocessedCells+c.processedCells || c.scoredCells+c.unscoredProcessedCells!==c.processedCells)throw Error('Assessment manifest counts disagree');
   return {assessmentDate:c.assessmentDate,modelVersion:c.modelVersion,scored:c.scoredCells,planned:c.plannedCells,coverageSha256:c.coverageDigest,scope:'published national overview manifest'};
  },
  environment_source:async()=>{
   const query=new URLSearchParams({short_name:'GPM_3IMERGHHL',version:'07',page_size:'1','sort_key':'-start_date'});
   const r=await fetch('https://cmr.earthdata.nasa.gov/search/granules.json?'+query,{signal:AbortSignal.timeout(20000)});
   if(!r.ok)throw Error('NASA CMR HTTP '+r.status);
   const g=(await r.json()).feed?.entry?.[0];
   if(!g?.time_start||!g.producer_granule_id)throw Error('Missing NASA granule provenance');
   return {source:'NASA CMR IMERG Late V07',sourceTime:g.time_start,granule:g.producer_granule_id,scope:'catalogue metadata only'};
  },
  earth_engine_catalog:async()=>{
   const dates={};
   for(const asset of ['NASA_GPM_L3_IMERG_V07','ECMWF_ERA5_LAND_DAILY_AGGR','ECMWF_ERA5_LAND_HOURLY','GOOGLE_DYNAMICWORLD_V1']){
    const url='https://storage.googleapis.com/earthengine-stac/catalog/'+asset.split('_')[0]+'/'+asset+'.json';
    const r=await fetch(url,{signal:AbortSignal.timeout(15000)});
    if(!r.ok)throw Error(asset+' HTTP '+r.status);
    const info=await r.json(),time=info.extent?.temporal?.interval?.[0]?.[1];
    if(!Number.isFinite(Date.parse(time)))throw Error(asset+' lacks an end timestamp');
    dates[asset]={source:info.id,through:time};
   }
   return {scope:'published collection bounds',dates};
  },
  incidents:async()=>{
   const r=await collect({...env,ENABLE_COOLR:"false"});
   if(r.checks.some(c=>c.status==='error')||!r.checks.some(c=>c.status==='ok'))throw Error(JSON.stringify(r.checks));
   return r;
  }
 };
 if(env.ENABLE_COOLR==='true')tasks.incidents_coolr=async()=>{
   const result=await collect({...env,ENABLE_GDELT:'false'});
   if(!result.checks.some(c=>c.source==='COOLR'&&c.status==='ok'))throw Error(JSON.stringify(result.checks));
   return result;
 };
 if(env.GITHUB_DISPATCH_TOKEN)tasks.python_dispatch=async()=>{
   const last=await env.DB.prepare("SELECT state,detail FROM refresh_jobs WHERE kind='python' ORDER BY slot DESC LIMIT 1").first();
   if(last?.state==='failed' && last.detail?.startsWith('configuration-blocked:') && env.RETRY_BLOCKED_CONFIGURATION!=='true'){
     return {slot,status:'configuration-blocked',detail:'Repair configuration, then set RETRY_BLOCKED_CONFIGURATION=true for a retry'};
   }
   const r=await fetch('https://api.github.com/repos/'+env.GITHUB_REPO+'/actions/workflows/environment-refresh.yml/dispatches',{
     method:'POST',headers:{Authorization:'Bearer '+env.GITHUB_DISPATCH_TOKEN,'User-Agent':'cerun-refresh','Content-Type':'application/json'},
     body:JSON.stringify({ref:env.GITHUB_REF||'main',inputs:{slot}})});
   if(!r.ok)throw Error('GitHub dispatch HTTP '+r.status);
   return {slot,status:'dispatch accepted'};
 };
 for(const [kind,run] of Object.entries(tasks)){
   const at=new Date().toISOString(),owner=crypto.randomUUID(),expired=new Date(Date.now()-300000).toISOString();
   const claim=await env.DB.prepare(`INSERT INTO refresh_jobs VALUES(?,?,'running',?,?,?,1,NULL)
    ON CONFLICT(kind,slot) DO UPDATE SET owner=excluded.owner,started=excluded.started,updated=excluded.updated,state='running',attempts=attempts+1
    WHERE (refresh_jobs.state='failed' AND refresh_jobs.attempts<3) OR (refresh_jobs.state='running' AND refresh_jobs.updated<? AND refresh_jobs.attempts<3)`).bind(kind,slot,owner,at,at,expired).run();
   if(!claim.meta.changes)continue;
   let state='success',detail;
   try{detail=JSON.stringify(await run())}catch(e){state='failed';detail=String(e).slice(0,1000)}
   const end=new Date().toISOString();
   await env.DB.batch([
     env.DB.prepare('UPDATE refresh_jobs SET state=?,detail=?,updated=? WHERE kind=? AND slot=? AND owner=?').bind(state,detail,end,kind,slot,owner),
     env.DB.prepare('INSERT INTO refresh_events(kind,slot,at,state,detail) VALUES(?,?,?,?,?)').bind(kind,slot,end,state,detail)
   ]);
 }
}
