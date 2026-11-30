import test from "node:test";
import assert from "node:assert/strict";
import {DatabaseSync} from "node:sqlite";
import {readFileSync} from "node:fs";
import {scheduledJobs} from "../src/schedule.js";
import {artifacts} from "../src/artifacts.js";

function database(){
 const db=new DatabaseSync(":memory:");
 db.exec(readFileSync(new URL("../schema.sql",import.meta.url),"utf8"));
 const binding={
  prepare(sql){
   const stmt=db.prepare(sql);let args=[];
   return {bind(...values){args=values.map(v=>v instanceof ArrayBuffer?new Uint8Array(v):v);return this},
    run(){return {meta:{changes:Number(stmt.run(...args).changes)}}},
    first(key){const row=stmt.get(...args);return key?row?.[key]:row}};
  },
  batch(stmts){db.exec("BEGIN");try{const r=stmts.map(s=>s.run());db.exec("COMMIT");return r}catch(e){db.exec("ROLLBACK");throw e}}
 };
 return {db,binding};
}

test("research manifests and blobs require authentication and are absent from public storage",async()=>{
 const {binding}=database(),env={DB:binding,RESEARCH_TOKEN:'private-fixture'};
 const body=new Uint8Array([1,2,3]);
 const digest=Buffer.from(await crypto.subtle.digest('SHA-256',body)).toString('hex');
 const call=(path,method='GET',data,authenticated=true)=>artifacts(new Request('https://test.invalid'+path,{method,headers:authenticated?{Authorization:'Bearer private-fixture'}:{},body:data}),env,path);
 assert.equal((await call('/research/latest','GET',undefined,false)).status,401);
 assert.equal((await call('/research/blob/'+digest,'PUT',body)).status,200);
 assert.equal((await call('/research/blob/'+digest,'GET',undefined,false)).status,401);
 assert.equal((await call('/api/blob/'+digest)).status,404);
 const manifest={'app/backend/temporal_data/2026-11-22-10000/coverage.json':[digest]};
 assert.equal((await call('/research/finish','POST',JSON.stringify({version:'b'.repeat(64),manifest}))).status,200);
 assert.deepEqual((await (await call('/research/latest')).json()).manifest,manifest);
 assert.equal((await call('/research/finish','POST',JSON.stringify({version:'c'.repeat(64),manifest,parent:'wrong'}))).status,409);
});
test("a duplicate cron delivery skips successes and retries a failed provider",async t=>{
 const {db,binding}=database();
 t.mock.method(globalThis,"fetch",async url=>Response.json(String(url).includes("nasa.gov")?{feed:{entry:[{time_start:"2026-11-28T00:00Z",producer_granule_id:"test"}]}}:{id:"test",extent:{temporal:{interval:[["2000","2026-11-28T00:00Z"]]}}}));
 let calls=0;const feed=async()=>({checks:[{status:++calls===1?"error":"ok"}]});
 for(let i=0;i<3;i++)await scheduledJobs(Date.UTC(2026,10,28,12),{DB:binding},feed);
 assert.equal(calls,2);
 assert.equal(db.prepare("SELECT attempts FROM refresh_jobs WHERE kind='susceptibility'").get().attempts,1);
 assert.deepEqual(db.prepare("SELECT state FROM refresh_events WHERE kind='incidents' ORDER BY id").all().map(r=>r.state),["failed","success"]);
});
test("publication rejects duplicate claims and leaves the previous release intact on parent conflict",async()=>{
 const {db,binding}=database(),env={DB:binding,PUBLISH_TOKEN:"fixture"};
 const call=(slot,path,body)=>artifacts(new Request("https://test.invalid"+path,{method:"POST",headers:{Authorization:"Bearer fixture","X-Run":"test","X-Slot":slot},body:body&&JSON.stringify(body)}),env,path);
 const one="2026-11-28T12:00:00.000Z",two="2026-11-28T18:00:00.000Z";
 for(const slot of [one,two]){
  assert.equal((await (await call(slot,"/internal/claim")).json()).claimed,true);
  assert.equal((await (await call(slot,"/internal/claim")).json()).claimed,false);
  const digest="a".repeat(64);
  db.prepare("INSERT OR IGNORE INTO artifact_blobs VALUES(?,?)").run(digest,new Uint8Array([1]));
  const r=await call(slot,"/internal/finish",{manifest:{"observations.json":digest,"source-availability.json":digest},parent:""});
  assert.equal(r.status,slot===one?200:409);
 }
 assert.equal(db.prepare("SELECT count(*) AS n FROM publications").get().n,1);
});
