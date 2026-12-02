import {measurementLabel, measurementValue, measurements, measurementGroups, evidenceLabel} from "../services/measurementLabels";
import { useState, useEffect, useRef, type FormEvent } from "react";
import { approveIncident, apiGet, apiGetShared } from "../services/api";
import type { Incident } from "../types";

export default function IncidentReview({ record, onApproved }: {
  record: Incident;
  onApproved: () => void;
}) {
  const approved=record.kind==='new-inventory';
  const [editing,setEditing]=useState(false);
  const submitting=useRef(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if(submitting.current)return;
    submitting.current=true;
    const form = new FormData(event.currentTarget);
    setSaving(true);
    setError("");
    try {
      await approveIncident(record.id, {
        occurrence_date: form.get("date"),
        longitude: Number(form.get("lng")),
        latitude: Number(form.get("lat")),
        location_evidence: form.get("evidence"),
        review_notes: form.get("notes"),
        distinct_occurrence_reviewed: form.has("distinct"),
        coordinate_precision:form.get("precision"),
        date_precision:form.get("date_precision"),
        reviewed_state:form.get("reviewed_state")||null,
        uncertainty_m:form.get("uncertainty") ? Number(form.get("uncertainty")) : null,
      },"review",String(form.get("reviewer_token")||""),approved?"PUT":"POST");
      setEditing(false);
      onApproved();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Review could not be saved.");
    } finally {
      submitting.current=false;
      setSaving(false);
    }
  }
  if(approved&&!editing)return <button type="button" onClick={()=>setEditing(true)}>Edit review information</button>;
  return (
    <form className="filterbar incident-review" onSubmit={submit}>
      <h3>{approved?"Edit review information":"Complete occurrence review"}</h3>
      <label>Reviewer token (required for remote review)<input type="password" name="reviewer_token" autoComplete="off" /></label>
      <label>Occurrence date<input type="date" name="date" defaultValue={record.occurredAt??undefined} max={record.reportedAt ?? undefined} required /></label>
      <label>Longitude<input type="number" name="lng" defaultValue={record.coordinates?.[0]} step="any" min="-180" max="180" required /></label>
      <label>Latitude<input type="number" name="lat" defaultValue={record.coordinates?.[1]} step="any" min="-90" max="90" required /></label>
      <label>Location evidence URL<input type="url" name="evidence" defaultValue={record.evidence.find(e=>e.classification==='Review evidence')?.url} required /></label>
      <label>Reviewed state (if correcting the report)<input name="reviewed_state" defaultValue={approved?record.state:undefined} placeholder={record.state} /></label>
      <label>Coordinate precision<select name="precision" defaultValue={record.coordinatePrecision??"approximate_locality"}><option value="unconfirmed">Unconfirmed</option><option value="approximate_locality">Approximate locality (monitoring only)</option><option value="confirmed_point">Confirmed occurrence point</option><option value="ambiguous">Ambiguous location</option></select></label>
      <label>Location uncertainty radius (metres)<input type="number" name="uncertainty" defaultValue={record.uncertaintyMetres??undefined} min="0" step="any" /></label>
      <label>Date precision<select name="date_precision" defaultValue={record.datePrecision??'day'}><option value="day">Confirmed day</option><option value="month">Month only</option><option value="year">Year only</option><option value="unresolved">Unresolved</option></select></label>
      <p>Automatic enrichment requires a confirmed occurrence point, day-level date and documented uncertainty of at most 100 m. Approval alone does not make a record model-ready.</p>
      <label>Review notes<textarea name="notes" defaultValue={record.reviewNotes} maxLength={2000} required /></label>
      <label className="review-confirmation"><input type="checkbox" name="distinct" defaultChecked={record.distinctOccurrenceReviewed??false} required /> I checked the source evidence and confirmed this is a distinct occurrence.</label>
      {error && <p role="alert">{error}</p>}
      <button type="submit" disabled={saving}>{saving ? "Saving review…" : approved?"Save review corrections":"Add to New inventory"}</button>
      {approved&&<button type="button" disabled={saving} onClick={()=>setEditing(false)}>Cancel</button>}
    </form>
  );
}

export function EvidenceDecision({record,onSaved}:{record:Incident;onSaved:()=>void}){
  const [error,setError]=useState(''),[saving,setSaving]=useState(false);
  async function submit(event:FormEvent<HTMLFormElement>){event.preventDefault();const form=new FormData(event.currentTarget);setSaving(true);setError('');
    try{await approveIncident(record.id,{status:form.get('status'),notes:form.get('notes')},'decision',String(form.get('token')||''));onSaved();}
    catch(e){setError(e instanceof Error?e.message:'Decision could not be saved');}finally{setSaving(false);}}
  return <form className="filterbar incident-review" onSubmit={submit}><h3>Evidence disposition</h3><label>Status<select name="status">{['pending review','partially verified','insufficient location information','duplicate','rejected'].map(s=><option key={s}>{s}</option>)}</select></label><label>Review notes<textarea name="notes" required maxLength={2000}/></label><label>Reviewer token (remote review)<input name="token" type="password" autoComplete="off"/></label><button disabled={saving}>Save evidence decision</button>{error&&<p role="alert">{error}</p>}</form>;
}

export function IncidentEnvironment({record}:{record:Incident}){
  const [assessment,setAssessment]=useState<Record<string,string|number|null>>(),[error,setError]=useState('');
  const approved=record.kind==='new-inventory';
  const env=record.enrichment;
  const environmentalStatus:Record<string,string>={complete:'Environmental measurements ready',queued:'Waiting to retrieve environmental measurements',running:'Retrieving environmental measurements',extracting:'Retrieving environmental measurements',partial:'Some environmental measurements are missing',failed:'Environmental measurements could not be retrieved','source unavailable':'An environmental source is unavailable','awaiting verified coordinates/date':'Confirm the location and occurrence date to retrieve measurements'};
  const predictorNames=env?.featureOrder??Object.keys(env?.features??{});
  const completeNames=predictorNames.filter(name=>typeof env?.features?.[name]?.value==='number'&&Number.isFinite(env.features[name].value));
  const missingNames=predictorNames.filter(name=>!completeNames.includes(name));
  const requirements=env?.verificationRequirements??[
    ...(record.coordinatePrecision!=='confirmed_point'?['Confirm the exact occurrence coordinates.']:[]),
    ...(record.datePrecision!=='day'?['Confirm the exact occurrence day.']:[]),
    ...(record.uncertaintyMetres==null?['Document coordinate uncertainty in metres.']:record.uncertaintyMetres>100?['Coordinate uncertainty must be at most 100 metres.']:[]),
    ...(!record.distinctOccurrenceReviewed?['Confirm the occurrence is distinct after duplicate review.']:[]),
  ];
  const canAssess=approved&&record.assessmentAvailability?.available===true&&!!record.coordinates&&!!record.occurredAt;
  const assessmentKey=JSON.stringify([record.coordinates,record.occurredAt,record.approvedAt]);
  const unavailable=record.assessmentAvailability?.reason??'Saved assessment comparison is unavailable.';
  useEffect(()=>{setAssessment(undefined);setError('');if(!canAssess)return;
    let active=true;
    apiGetShared<Record<string,string|number|null>>('/api/incident-updates/'+encodeURIComponent(record.id)+'/assessment',assessmentKey).then(value=>{if(active)setAssessment(value);}).catch(()=>{if(active)setError('Saved assessment comparison is unavailable in this view.');});
    return()=>{active=false;};},[record.id,canAssess,assessmentKey]);
  if(!approved&&!Object.keys(env?.features??{}).length)return null;
  return <section className="incident-environment" aria-label="Incident environmental information">
    {approved&&!canAssess&&<details><summary>Saved assessment comparison</summary><p>{unavailable}</p></details>}
    {assessment?.reason&&<p className="microcopy">{String(assessment.reason)}</p>}
    {env&&<><h3>Incident-point environment</h3>
      {approved&&<div className="review-confirmed"><h4>Reviewer-confirmed information</h4><p>Occurrence: {record.occurredAt??'Not confirmed'} ({record.datePrecision??'precision unknown'}). Location: {record.coordinatePrecision==='confirmed_point'?'Confirmed point':'Not confirmed as an exact point'}. Uncertainty: {record.uncertaintyMetres==null?'Not documented':record.uncertaintyMetres+' m'}.</p>
        {requirements.length>0?<><p>Verification still needed:</p><ul>{requirements.map(reason=><li key={reason}>{reason}</li>)}</ul></>:<p>Verification requirements met. Environmental retrieval is queued automatically when review corrections are saved.</p>}
      </div>}
      <h4>Automatically extracted measurements</h4>
      <p role="status">{env.lastError==='EARTH_ENGINE_PROJECT is not configured for enrichment'?'Environmental retrieval is waiting for the backend Earth Engine project configuration.':env.status==='awaiting verified coordinates/date'&&requirements.length?'Waiting for the verification above.':environmentalStatus[env.status]??'Environmental measurements are not yet available'} &middot; {completeNames.length}/{env.featureOrder?.length??26} predictors available.</p>
      <progress aria-label="Environmental predictors available" max={env.featureOrder?.length??26} value={completeNames.length}/>
      {env.observationEndExclusive&&<p className="microcopy">Only pre-occurrence observations are used, ending before {env.observationEndExclusive}. These measurements do not confirm the incident location.</p>}
      {!!env.outOfRangeFeatures?.length&&<p>Outside model support: {env.outOfRangeFeatures.map(measurementLabel).join(', ')}.</p>}
      <details><summary>Environmental measurements ({completeNames.length}/{env.featureOrder?.length??26})</summary>
        {measurementGroups.map(group=>{const entries=completeNames.filter(name=>measurements[name]?.group===group);return entries.length>0&&<div key={group}><h4>{group==='Hydrological'?'Hydrology':group==='Meteorological'?'Weather':group}</h4><table><thead><tr><th>Measurement</th><th>Value</th><th>Source / period</th></tr></thead><tbody>{entries.map(name=>{const f=env.features![name];return <tr key={name}><td>{measurementLabel(name)}</td><td>{measurementValue(f.value)} {f.unit}</td><td>{f.source} &middot; {f.sourceVersion}<br/>{Object.values(f.window??{}).join(' to ')}</td></tr>;})}</tbody></table></div>;})}
        {!completeNames.length&&<p>No environmental measurements have been retrieved yet.</p>}
        {!!missingNames.length&&<><h4>Missing predictors</h4><ul>{missingNames.map(name=><li key={name}>{measurementLabel(name)}: {env.features?.[name]?.missingReason??(['queued','extracting','running'].includes(env.status)?'Retrieval pending.':requirements.length?'Awaiting verification.':env.lastError??'No valid sample is available.')}</li>)}</ul></>}
        {env.errors&&Object.keys(env.errors).length>0&&<><h4>Source limitations</h4>{Object.entries(env.errors).map(([source,reason])=><p key={source}>{source}: {reason}</p>)}</>}
      </details>
      {env.lastError&&<details><summary>Why retrieval could not finish</summary><p>{env.lastError}</p></details>}
    </>}
    {approved&&(assessment||error)&&<details><summary>Saved assessment comparison</summary>{assessment&&<><p>National assessment-cell measurements are separate from incident-point observations.</p><dl className="details-list">{Object.entries({status:'Support status',assessmentDate:'Assessment date',ageDays:'Age (days)',ageLimitation:'Age limitation',monitoring:'Monitoring timing',modelVersion:'Model version',category:'Susceptibility',margin:'SVM margin',inputCutoff:'Input cutoff',assessmentCompletedAt:'Completed at'}).filter(([key])=>assessment[key]!=null).map(([key,label])=><div key={key}><dt>{label}</dt><dd>{evidenceLabel(String(assessment[key]))}</dd></div>)}</dl>{assessment.explorerUrl&&<a href={String(assessment.explorerUrl)}>Open matching assessment in Explorer</a>}<p className="microcopy">The decision margin is not a calibrated probability.</p></>}{error&&<p>{error}</p>}</details>}
  </section>;
}
