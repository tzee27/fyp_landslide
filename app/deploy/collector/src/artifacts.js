const reply=(data,status=200)=>Response.json(data,{status,headers:{'Access-Control-Allow-Origin':'*','Cache-Control':'no-store'}});
const hex=bytes=>Array.from(new Uint8Array(bytes),n=>n.toString(16).padStart(2,'0')).join('');
const digestPattern=/^[a-f0-9]{64}$/;
export async function artifacts(req,env,path){
 const db=env.DB;
 if(path==='/api/publication'){
   const row=await db.prepare('SELECT slot,published,manifest FROM publications ORDER BY slot DESC LIMIT 1').first();
   return reply(row?{...row,manifest:JSON.parse(row.manifest)}:null);
 }
 const hash=path.split('/').at(-1);
 if(path.startsWith('/api/blob/') && digestPattern.test(hash)){
   const bytes=await db.prepare('SELECT data FROM artifact_blobs WHERE digest=?').bind(hash).first('data');
   const content=(bytes ? new Uint8Array(bytes) : null) || (env.MAPS && (await env.MAPS.get(hash))?.body);
   return content?new Response(content,{headers:{'Access-Control-Allow-Origin':'*','Content-Type':'application/octet-stream','Cache-Control':'public,max-age=31536000,immutable'}}):reply(null,404);
 }
 if(!path.startsWith('/internal/'))return null;
 if(!env.PUBLISH_TOKEN||req.headers.get('Authorization')!=='Bearer '+env.PUBLISH_TOKEN)return reply(null,401);
 const owner=req.headers.get('X-Run'),slot=req.headers.get('X-Slot');
 if(!owner||!slot||!/^\d{4}-\d\d-\d\dT(00|06|12|18):00:00\.000Z$/.test(slot))return reply(null,400);
 const at=new Date().toISOString();
 if(path==='/internal/claim'&&req.method==='POST'){
   const result=await db.prepare(`INSERT INTO refresh_jobs VALUES('python',?,'running',?,?,?,1,NULL)
     ON CONFLICT(kind,slot) DO UPDATE SET state='running',owner=excluded.owner,started=excluded.started,updated=excluded.updated,attempts=attempts+1
     WHERE state='failed' OR (state='running' AND started<?)`).bind(slot,owner,at,at,new Date(Date.now()-95*60000).toISOString()).run();
   return reply({claimed:!!result.meta.changes});
 }
 const job=await db.prepare("SELECT owner FROM refresh_jobs WHERE kind='python' AND slot=? AND state='running'").bind(slot).first();
 if(job?.owner!==owner)return reply(null,409);
 if(path.startsWith('/internal/blob/')&&digestPattern.test(hash)&&req.method==='PUT'){
   const body=await req.arrayBuffer();
   if(hex(await crypto.subtle.digest('SHA-256',body))!==hash)return reply(null,400);
   if(body.byteLength<900000)await db.prepare('INSERT OR IGNORE INTO artifact_blobs VALUES(?,?)').bind(hash,body).run();
   else if(env.MAPS){
     await env.MAPS.put(hash,body);
     await db.prepare('INSERT OR IGNORE INTO large_artifacts VALUES(?)').bind(hash).run();
   }
   else return reply({error:'Compressed artifact needs MAPS R2 binding'},413);
   return reply({stored:true});
 }
 if(path==='/internal/finish'&&req.method==='POST'){
   const {manifest,parent,error,seed}=await req.json();
   if(!error && (!manifest?.['observations.json']||!manifest?.['source-availability.json']||Object.values(manifest).some(h=>!digestPattern.test(h))))return reply(null,400);
   if(!error){
     const missing=await db.prepare(`SELECT value FROM json_each(?) f WHERE NOT EXISTS
       (SELECT 1 FROM artifact_blobs WHERE digest=f.value) AND NOT EXISTS
       (SELECT 1 FROM large_artifacts WHERE digest=f.value) LIMIT 1`).bind(JSON.stringify(manifest)).first();
     if(missing)return reply({error:'Referenced artifact has not been uploaded'},422);
   }
   const state=error?'failed':'success',detail=error?String(error).slice(0,300):seed?'Bootstrap of existing processed files':'Validated snapshot published';
   const queries=[];
   if(!error)queries.push(db.prepare(`INSERT INTO publications SELECT ?,?,? WHERE
     COALESCE((SELECT max(slot) FROM publications),'')=? AND ?>COALESCE((SELECT max(slot) FROM publications),'')
     AND EXISTS(SELECT 1 FROM refresh_jobs WHERE kind='python' AND slot=? AND owner=? AND state='running')`).bind(slot,at,JSON.stringify(manifest),parent||'',slot,slot,owner));
   queries.push(db.prepare(`UPDATE refresh_jobs SET state=?,updated=?,detail=? WHERE kind='python' AND owner=? AND slot=? AND state='running'
      AND (?='failed' OR EXISTS(SELECT 1 FROM publications WHERE slot=? AND published=?))`).bind(state,at,detail,owner,slot,state,slot,at),
    db.prepare(`INSERT INTO refresh_events(kind,slot,at,state,detail) SELECT kind,slot,updated,state,detail FROM refresh_jobs
      WHERE kind='python' AND slot=? AND owner=? AND updated=?`).bind(slot,owner,at));
   const changes=await db.batch(queries);
   if(!changes[0].meta.changes)return reply({error:'Publication advanced; restart from latest snapshot'},409);
   return reply({state});
 }
 return reply(null,404);
}
