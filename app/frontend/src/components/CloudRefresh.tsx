import {useEffect,useState} from "react";
import {useData} from "../app/DataProvider";

const origin=(import.meta.env.VITE_REFRESH_WORKER_URL??"https://landslide-collector-test.limtzejiun.workers.dev").replace(/\/$/,"");
type Job={kind:string;state:string;updated:string;detail:string};
type Status={jobs:Job[];success:{kind:string;at:string}[]};
type Publication={slot:string;published:string;manifest:Record<string,string>};
type Lead={id:string;title:string;source:string;url:string;report_date:string|null};
const names:Record<string,string>={susceptibility:"Static susceptibility manifest validation",environment_source:"NASA granule check",earth_engine_catalog:"Earth Engine collection dates",incidents:"GDELT news leads",incidents_coolr:"NASA COOLR reports",python:"Environmental data publication",python_dispatch:"Hosted Python dispatch"};
const local=(at:string)=>new Date(at).toLocaleString("en-MY",{timeZone:"Asia/Kuala_Lumpur"});
export function CloudRefresh({incidents=false,assessmentDate,research=false}:{incidents?:boolean;assessmentDate?:string;research?:boolean}){
  const {data:dashboard}=useData();
  const [status,setStatus]=useState<Status>(),[publication,setPublication]=useState<Publication>(),[leads,setLeads]=useState<Lead[]>([]),[error,setError]=useState("");
  useEffect(()=>{
    const controller=new AbortController();
    async function read(path:string){
      const r=await fetch(origin+path,{signal:AbortSignal.any([controller.signal,AbortSignal.timeout(15000)]),cache:"no-store"});
      if(!r.ok)throw Error();return r.json();
    }
    async function load(){
      try{setStatus(await read("/api/refresh-status"));if(incidents)setLeads((await read("/api/reports")).records);else setPublication(await read("/api/publication"));setError("")}
      catch{if(!controller.signal.aborted)setError("Cloud refresh status unavailable.")}
    }
    void load();return ()=>{controller.abort()};
  },[incidents,dashboard]);
  return <details className="state-board"><summary>{incidents?"Cloud incident feeds":"Cloud data refresh"}</summary>{error&&<p role="status">{error}</p>}
    {!incidents&&publication&&<p>Environmental snapshot published {local(publication.published)} MYT. It contains environmental observations and display maps, not new susceptibility predictions.</p>}
    {!incidents&&assessmentDate&&<p>Displayed susceptibility: {assessmentDate} {research?"temporal research":"static"} assessment. Environmental publication and susceptibility generation have separate completion times.</p>}
    {Object.entries(names).filter(([k])=>incidents?k.startsWith("incidents"):!k.startsWith("incidents")).map(([k,label])=>{
      const job=status?.jobs.find(j=>j.kind===k),at=status?.success.find(j=>j.kind===k)?.at;
      return <p key={k}>{label} · {job?.state??"pending"}{job?.updated&&" · last attempt "+local(job.updated)+" MYT"}{at&&" · last success "+local(at)+" MYT"}{job?.detail?.startsWith("Bootstrap")&&" · initial cache upload"}{job?.detail?.includes('"stale"')&&" · optional component stale"}</p>
    })}
    {incidents&&<><p>Feed reports await review before inclusion in the inventory.</p>{leads.map(l=><p key={l.id}>{l.source} · {l.report_date??"date unavailable"} · <a href={l.url} rel="noreferrer" target="_blank">{l.title}</a></p>)}</>}
  </details>;
}
