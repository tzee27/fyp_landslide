import {useEffect,useState} from "react";
import {useData} from "../app/DataProvider";
import {cleanArticleUrl} from "../services/api";

const origin=(import.meta.env.VITE_REFRESH_WORKER_URL??"https://landslide-collector-test.limtzejiun.workers.dev").replace(/\/$/,"");
type Job={kind:string;state:string;updated:string;detail:string};
type Status={jobs:Job[];success:{kind:string;at:string}[]};
type Publication={slot:string;published:string;manifest:Record<string,string>};
type Lead={id:string;title:string;source:string;url:string;report_date:string|null};
const names:Record<string,string>={susceptibility:"Static susceptibility manifest validation",environment_source:"NASA granule check",earth_engine_catalog:"Earth Engine collection dates",incidents:"GDELT news leads",incidents_coolr:"NASA COOLR reports",python:"Environmental data publication",python_dispatch:"Hosted Python dispatch"};
const local=(at:string)=>new Date(at).toLocaleString("en-MY",{timeZone:"Asia/Kuala_Lumpur"});
type EnvironmentalStatus={region:string;sources:{product:string;latest:Record<string,string>;sourceTimestamp:string}[];refreshedAt?:string;lastRefresh?:string|null;refreshMode?:string;refresh?:{state:string;updated:string;detail:string}|null};
const readable=(stamp:string|undefined|null,observation=false)=>!stamp?'Unavailable':new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'short',year:'numeric',...(stamp.length>10?{hour:'2-digit',minute:'2-digit',second:'2-digit'}:{}),timeZone:observation?'UTC':'Asia/Kuala_Lumpur'}).format(new Date(stamp))+(observation?' UTC':' MYT');
export function CloudRefresh({incidents=false,assessmentDate,research=false,environmental}:{incidents?:boolean;assessmentDate?:string;research?:boolean;environmental?:EnvironmentalStatus}){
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
  if(environmental){
    const jobs=status?.jobs.filter(j=>!j.kind.startsWith('incidents'))??[];
    const failures=jobs.filter(j=>/fail|error|blocked|stale/i.test(j.state)||j.detail?.includes('"stale"'));
    const newer=publication&&environmental.lastRefresh&&Date.parse(publication.published)>Date.parse(environmental.lastRefresh);
    return <section className="state-board environmental-status" aria-label="Environmental Data Status"><h2>Environmental Data Status</h2>
      <dl className="environmental-status-grid">
        <div><dt>Source</dt><dd>{environmental.sources.length?environmental.sources.map(s=><p key={s.product}>{s.product}</p>):'Unavailable'}</dd></div>
        <div><dt>Latest complete observation in {environmental.region}</dt><dd>{environmental.sources.length?environmental.sources.map(s=><p key={s.product}>{environmental.sources.length>1&&s.product+': '}{readable(s.latest[environmental.region],true)}</p>):'Unavailable'}</dd></div>
        <div><dt>Latest source timestamp</dt><dd>{environmental.sources.length?environmental.sources.map(s=><p key={s.product}>{environmental.sources.length>1&&s.product+': '}{readable(s.sourceTimestamp,true)}</p>):'Unavailable'}</dd></div>
        <div><dt>Last cloud synchronization</dt><dd>{environmental.refreshMode==='cloud'?readable(environmental.lastRefresh):'Local refresh mode'}</dd></div>
        <div><dt>Local cache updated</dt><dd>{readable(environmental.refreshedAt)}</dd></div>
        <div><dt>Synchronization status</dt><dd>{environmental.refresh?.state??'Unavailable'}{newer&&' — newer cloud snapshot awaiting synchronization'}</dd></div>
      </dl>
      {environmental.refresh?.detail&&environmental.refresh.detail!=='Published snapshot'&&<p role="status">{environmental.refresh.detail}</p>}
      {error&&<p role="status">{error}</p>}
      {failures.map(j=><p role="status" key={j.kind}>{names[j.kind]??j.kind}: {j.state}{j.detail?.includes('"stale"')?' — optional component stale':''}. See automatic refresh details.</p>)}
      <p className="microcopy">Environmental observations and display maps only; synchronization does not generate or publish susceptibility assessments.</p>
      <details><summary>Automatic refresh details</summary>
        {environmental.refresh&&<p>Local synchronization check: {readable(environmental.refresh.updated)}.</p>}
        {environmental.refreshMode!=='cloud'&&<p>Last successful local refresh: {readable(environmental.lastRefresh)}.</p>}
        {Object.entries(names).filter(([k])=>!k.startsWith('incidents')).map(([key,label])=>{const job=jobs.find(j=>j.kind===key),success=status?.success.find(j=>j.kind===key);return <div className="refresh-job" key={key}><h3>{label}</h3><p>{job?.state??'Unavailable'} · Last attempt: {readable(job?.updated)} · Last success: {readable(success?.at)}</p>{job?.detail&&<p>{job.detail}</p>}</div>;})}
      </details>
    </section>;
  }
  return <details className="state-board"><summary>{incidents?"Cloud incident feeds":"Cloud data refresh"}</summary>{error&&<p role="status">{error}</p>}
    {!incidents&&publication&&<p>Environmental snapshot published {local(publication.published)} MYT. It contains environmental observations and display maps, not new susceptibility predictions.</p>}
    {!incidents&&assessmentDate&&<p>Displayed susceptibility: {assessmentDate} {research?"temporal research":"static"} assessment. Environmental publication and susceptibility generation have separate completion times.</p>}
    {Object.entries(names).filter(([k])=>incidents?k.startsWith("incidents"):!k.startsWith("incidents")).map(([k,label])=>{
      const job=status?.jobs.find(j=>j.kind===k),at=status?.success.find(j=>j.kind===k)?.at;
      return <p key={k}>{label} · {job?.state??"pending"}{job?.updated&&" · last attempt "+local(job.updated)+" MYT"}{at&&" · last success "+local(at)+" MYT"}{job?.detail?.startsWith("Bootstrap")&&" · initial cache upload"}{job?.detail?.includes('"stale"')&&" · optional component stale"}</p>
    })}
    {incidents&&<><p>Feed reports await review before inclusion in the inventory.</p>{leads.map(l=><p key={l.id}>{l.source} · {l.report_date??"date unavailable"} · <a href={cleanArticleUrl(l.url)} rel="noreferrer" target="_blank">{l.title}</a></p>)}</>}
  </details>;
}
