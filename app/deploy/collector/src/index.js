import {artifacts} from './artifacts.js';
import {scheduledJobs} from './schedule.js';
import {collectConfigured} from './sources.js';
import {sha,fingerprint,possibleOverlap} from './core.js';
const iso=()=>new Date().toISOString();
const response=(data,status=200)=>Response.json(data,{status,headers:{'Access-Control-Allow-Origin':'*','Cache-Control':'no-store'}});
async function updateRecord(db,r){
 const id=await sha(r.source+':'+r.source_id),content=await fingerprint(r),at=iso();
 const prev=await db.prepare('SELECT content_hash FROM reports WHERE id = ?').bind(id).first();
 if(!prev){
  await db.prepare(`INSERT INTO reports (id,source,source_id,url,title,description,report_date,occurrence_date,locality,state,latitude,longitude,location_precision,verification_status,ml_eligible,is_mock,content_hash,first_seen,last_seen) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)`).bind(id,r.source,r.source_id,r.url,r.title,r.description,r.report_date,r.occurrence_date,r.locality,r.state,r.latitude,r.longitude,r.location_precision,r.verification_status,0,r.mock,content,at,at).run();
  return 'added';
 }
 if(prev.content_hash!==content){
  await db.prepare(`UPDATE reports SET url=?,title=?,description=?,report_date=?,occurrence_date=?,locality=?,state=?,latitude=?,longitude=?,location_precision=?,verification_status=?,content_hash=?,last_seen=?,update_count=update_count+1 WHERE id=?`).bind(r.url,r.title,r.description,r.report_date,r.occurrence_date,r.locality,r.state,r.latitude,r.longitude,r.location_precision,r.verification_status,content,at,id).run();
  await db.prepare('INSERT INTO report_changes (report_id,old_hash,new_hash,changed_at) VALUES (?,?,?,?)').bind(id,prev.content_hash,content,at).run();
  return 'updated';
 }
 await db.prepare('UPDATE reports SET last_seen=? WHERE id=?').bind(at,id).run();return 'unchanged';
}
export async function runPipeline(env){
 const id=crypto.randomUUID(),start=iso(),mode=env.MOCK_MODE==='false'?'REAL_LEADS':'MOCK';
 await env.DB.prepare('INSERT INTO run_logs (run_id,started_at,mode) VALUES (?,?,?)').bind(id,start,mode).run();
 try{
  const {records,checks}=await collectConfigured(env);
  const stats={fetched:records.length,added:0,updated:0,unchanged:0};
  for(const r of records){stats[await updateRecord(env.DB,r)]++;}
  await env.DB.prepare('UPDATE run_logs SET finished_at=?,fetched=?,added=?,updated=?,unchanged=? WHERE run_id=?').bind(iso(),stats.fetched,stats.added,stats.updated,stats.unchanged,id).run();
  return {run_id:id,mode,...stats,checks};
 }catch(e){await env.DB.prepare('UPDATE run_logs SET finished_at=?,error=? WHERE run_id=?').bind(iso(),String(e).slice(0,400),id).run();throw e;}
}
export default {
 async fetch(request,env){
  const u=new URL(request.url);
  if(!env.DB)return response({error:'D1 binding DB not configured'},500);
  const artifact=await artifacts(request,env,u.pathname); if(artifact)return artifact;
  if(u.pathname==='/api/refresh-status')return response({jobs:(await env.DB.prepare('SELECT * FROM refresh_jobs ORDER BY slot DESC LIMIT 30').all()).results,success:(await env.DB.prepare("SELECT kind,MAX(at) AS at FROM refresh_events WHERE state='success' GROUP BY kind").all()).results});
  if(u.pathname==='/health')return response({ok:true,mode:env.MOCK_MODE==='false'?'real':'mock',cron_enabled:env.ENABLE_CRON==='true'});
  if(u.pathname==='/api/reports'&&request.method==='GET'){
   const isMock=u.searchParams.get('include_test')==='1',filter=isMock?'':'WHERE is_mock=0';
   const rs=await env.DB.prepare(`SELECT id,source,source_id,url,title,report_date,occurrence_date,locality,state,latitude,longitude,location_precision,verification_status,is_mock,first_seen,last_seen,update_count FROM reports ${filter} ORDER BY last_seen DESC LIMIT 200`).all();
   return response({count:rs.results.length,records:rs.results});
  }
  if(u.pathname==='/api/overlaps'&&request.method==='GET'){
   const mockFilter=u.searchParams.get('include_test')==='1'?'':'WHERE is_mock=0';
   const rs=await env.DB.prepare(`SELECT id,source,source_id,report_date,occurrence_date,locality,state FROM reports ${mockFilter} ORDER BY report_date DESC LIMIT 100`).all();
   const candidates=[];for(let i=0;i<rs.results.length;i++)for(let j=i+1;j<rs.results.length;j++){
    const a=rs.results[i],b=rs.results[j],flag=possibleOverlap(a,b);if(flag)candidates.push({first_id:a.id,second_id:b.id,flag});if(candidates.length>=100)break;
   }
   return response({count:candidates.length,candidates});
  }
  if(u.pathname==='/api/runs'&&request.method==='GET'){
   const rs=await env.DB.prepare('SELECT * FROM run_logs ORDER BY started_at DESC LIMIT 15').all();return response(rs.results);
  }
  if(u.pathname==='/admin/run'&&request.method==='POST'){
   if(!env.ADMIN_TOKEN || request.headers.get('Authorization')!==`Bearer ${env.ADMIN_TOKEN}`)return response({error:'unauthorized'},401);
   try{return response(await runPipeline(env));}catch(e){return response({error:String(e)},500);}
  }
  return response({message:'Landslide Cloudflare TEST collector',routes:['GET /health','GET /api/reports','GET /api/overlaps','GET /api/runs','POST /admin/run (token)']},404);
 },
 async scheduled(event,env,ctx){
  if(env.ENABLE_CRON!=='true'){console.log('Cron disabled by ENABLE_CRON');return;}
  ctx.waitUntil(scheduledJobs(event.scheduledTime,env,runPipeline));
 }
};