import {useEffect,useState,useRef} from 'react';
import {apiBase,apiGetShared} from '../services/api';
import {useData} from '../app/DataProvider';

type Status={status:string;reason:string;eligibleCount:number;method:string;incidents:{id:string;title:string;eligible:boolean;reasons:string[]}[]};
type Result={status:string;reason?:string;requestId?:string;cached?:boolean;aggregation?:string;addedLandslides?:number;addedBackgrounds?:number;evaluationRows?:number;original?:Record<string,number>;expanded?:Record<string,number>;change?:Record<string,number>;folds?:Result[];fold?:number;limitations?:string};
const labels:Record<string,string>={rocAuc:'ROC-AUC',averagePrecision:'Average precision',accuracy:'Accuracy',precision:'Precision',recall:'Recall',f1:'F1-score',balancedAccuracy:'Balanced accuracy'};
function conciseReason(reason:string){
  const labels:Record<string,string>={
    'Awaiting approved incident verification':'Approval required',
    'Distinct occurrence and duplicate screening required':'Duplicate screening incomplete',
    'Confirmed coordinates with uncertainty at most 100 m required':'Confirmed point (≤100 m uncertainty) required',
    'National and state location verification required':'Location verification incomplete',
    'Potential historical duplicate requires resolution':'Potential historical duplicate',
    'Verified day and matching pre-event measurements required':'Date and pre-event measurements must match',
    'Verified occurrence date required':'Verified occurrence date required',
    'Enrichment provenance does not match the approved point and frozen contract':'Environmental provenance mismatch',
    'Complete ordered 26-feature enrichment required':'26-feature enrichment incomplete',
    'Missing or invalid environmental predictors':'Missing or invalid measurements',
    'Outside frozen development support limits':'Outside model support limits',
  };
  return labels[reason]??reason;
}
export function ImpactResult({result}:{result:Result}){
  return <div role="status"><p>{result.status}{result.cached?' · saved request':''}{result.reason?' · '+result.reason:''}</p>{result.original&&result.expanded&&result.change&&<>
    <p>{result.addedLandslides} added landslides · {result.addedBackgrounds} added backgrounds · {result.evaluationRows} evaluation observations. {result.aggregation}</p>
    <table><thead><tr><th>Metric</th><th>Original</th><th>Expanded</th><th>Absolute change</th></tr></thead><tbody>{Object.entries(labels).map(([key,label])=>{const delta=result.change![key];return <tr key={key}><th>{label}</th><td>{result.original![key].toFixed(4)}</td><td>{result.expanded![key].toFixed(4)}</td><td>{delta>0?'+':''}{delta.toFixed(4)} · {Math.abs(delta)<1e-12?'Unchanged':delta>0?'Improvement':'Deterioration'}</td></tr>;})}</tbody></table>
    {result.folds&&<details><summary>Geographic fold results</summary>{result.folds.map(f=><section key={f.fold}><h4>Fold {f.fold}</h4><ImpactResult result={{...f,status:'Paired fold'}}/></section>)}</details>}
    {result.limitations&&<p className="microcopy">{result.limitations}</p>}
  </>}</div>;
}
export default function ModelImpact(){
  const {data}=useData();
  const revision=data?JSON.stringify(data.incidents.filter(i=>i.kind==='new-inventory')):null;
  const running=useRef(false);
  const [status,setStatus]=useState<Status>(),[ids,setIds]=useState<string[]>([]),[result,setResult]=useState<Result>(),[error,setError]=useState(''),[busy,setBusy]=useState(false),[token,setToken]=useState('');
  useEffect(()=>{if(revision===null)return;let active=true;setStatus(undefined);setError('');apiGetShared<Status>('/api/model-impact',revision).then(value=>{if(active){setStatus(value);setIds(previous=>previous.filter(id=>value.incidents.some(i=>i.id===id&&i.eligible)));}}).catch(e=>{if(active)setError(e.message);});return()=>{active=false;};},[revision]);
  async function compare(){if(running.current||!ids.length||!status)return;running.current=true;setBusy(true);setError('');try{
    const response=await fetch(apiBase+'/api/model-impact',{method:'POST',headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},body:JSON.stringify({incident_ids:ids})});
    const value=await response.json();if(!response.ok)throw new Error(typeof value.detail==='string'?value.detail:'Comparison request failed');setResult(value);
  }catch(e){setError(e instanceof Error?e.message:'Comparison unavailable');}finally{running.current=false;setBusy(false);}}
  return <details className="model-impact"><summary>Model Impact Analysis <span>{status?status.eligibleCount+' eligible additions':error?'Eligibility unavailable':'Checking eligibility'}</span></summary>
    <p>Compare development performance with selected approved additions. The frozen model remains unchanged.</p>
    {status&&<p>{status.eligibleCount?'Eligible additions ready for comparison checks.':status.incidents.length?'No additions currently meet all requirements.':'No approved additions yet.'}</p>}
    <h4>Approved incidents</h4>
    {status?.incidents.map(i=><label className="check-row" key={i.id}><input type="checkbox" disabled={!i.eligible||busy} checked={ids.includes(i.id)} onChange={e=>setIds(e.target.checked?[...ids,i.id]:ids.filter(id=>id!==i.id))}/><span>{i.title} <small>{i.eligible?'Eligible':'Not eligible'}</small>{i.reasons.length>0&&<small> · {i.reasons.map(conciseReason).join('; ')}</small>}</span></label>)}
    <details><summary>How the comparison works</summary><p>{status?.method}</p><p>Selected additions must pass coordinate, date, duplicate and predictor checks, followed by geographic separation and matched-background checks. The completed independent held-out dataset is excluded. National scores and publication restrictions remain unchanged.</p></details>
    {!!status?.eligibleCount&&<label>Reviewer token (remote access only)<input type="password" autoComplete="off" value={token} onChange={e=>setToken(e.target.value)}/></label>}
    <button type="button" disabled={!status||!ids.length||busy} onClick={compare}>{busy?'Evaluating selected additions…':'Run controlled comparison'}</button>
    {error&&<p role="alert">{error}</p>}{result&&<ImpactResult result={result}/>}
  </details>;
}
