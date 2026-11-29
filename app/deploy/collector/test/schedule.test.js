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
   return {bind(...values){args=values;return this},
    run(){return {meta:{changes:Number(stmt.run(...args).changes)}}},
    first(key){const row=stmt.get(...args);return key?row?.[key]:row}};
  },
  batch(stmts){db.exec("BEGIN");try{const r=stmts.map(s=>s.run());db.exec("COMMIT");return r}catch(e){db.exec("ROLLBACK");throw e}}
 };
 return {db,binding};
}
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
