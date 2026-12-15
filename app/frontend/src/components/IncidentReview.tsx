import {measurementLabel, measurementValue, measurements, measurementGroups, evidenceLabel} from "../services/measurementLabels";
import { useState, useEffect, useId, useRef, type FormEvent } from "react";
import { approveIncident, apiGet, apiGetShared } from "../services/api";
import type { Incident } from "../types";

export default function IncidentReview({ record, onApproved }: {
  record: Incident;
  onApproved: () => void;
}) {
  const approved=record.kind==='new-inventory';
  const title = approved ? "Edit review information" : "Complete occurrence review";
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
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
      dialog.current?.close();
      onApproved();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Review could not be saved.");
    } finally {
      submitting.current=false;
      setSaving(false);
    }
  }
  return (
    <div className="occurrence-review">
      <button type="button" aria-haspopup="dialog" onClick={() => {
        setError("");
        dialog.current?.showModal();
      }}>{title}</button>
      <dialog
        ref={dialog}
        className="occurrence-review-dialog"
        aria-labelledby={titleId}
        onCancel={event => { if (submitting.current) event.preventDefault(); }}
        onClose={event => event.currentTarget.querySelector("form")?.reset()}
      >
        <form className="filterbar incident-review" onSubmit={submit}>
          <header className="occurrence-review-header">
            <div><h3 id={titleId}>{title}</h3><p>{record.title}</p></div>
            <button type="button" aria-label="Close review" disabled={saving} onClick={() => dialog.current?.close()}>×</button>
          </header>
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
          <div className="occurrence-review-actions">
            <button type="button" disabled={saving} onClick={() => dialog.current?.close()}>Cancel</button>
            <button type="submit" disabled={saving}>{saving ? "Saving review…" : approved?"Save review corrections":"Add to New inventory"}</button>
          </div>
        </form>
      </dialog>
    </div>
  );
}

export function EvidenceDecision({record,onSaved}:{record:Incident;onSaved:()=>void}){
  const [error,setError]=useState(''),[saving,setSaving]=useState(false);
  async function submit(event:FormEvent<HTMLFormElement>){event.preventDefault();const form=new FormData(event.currentTarget);setSaving(true);setError('');
    try{await approveIncident(record.id,{status:form.get('status'),notes:form.get('notes')},'decision',String(form.get('token')||''));onSaved();}
    catch(e){setError(e instanceof Error?e.message:'Decision could not be saved');}finally{setSaving(false);}}
  return <form className="filterbar incident-review" onSubmit={submit}><h3>Evidence disposition</h3><label>Status<select name="status">{['pending review','partially verified','insufficient location information','duplicate','rejected'].map(s=><option key={s}>{s}</option>)}</select></label><label>Review notes<textarea name="notes" required maxLength={2000}/></label><label>Reviewer token (remote review)<input name="token" type="password" autoComplete="off"/></label><button disabled={saving}>Save evidence decision</button>{error&&<p role="alert">{error}</p>}</form>;
}

const measurementUnits: Record<string, string> = {
  degrees: '°', '1/m': 'm⁻¹', 'g/cm3': 'g/cm³', 'm3/m3': 'm³/m³', km2: 'km²',
};

function observationDate(value: string) {
  if (!/^\d{4}-\d{2}-\d{2}T00:00:00(?:\.000)?Z$/.test(value)) return value;
  return new Intl.DateTimeFormat('en-GB', {
    day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC',
  }).format(new Date(value)) + ' UTC';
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
  const unavailable=record.assessmentAvailability?.reason??'Historical susceptibility comparison is unavailable.';
  useEffect(()=>{setAssessment(undefined);setError('');if(!canAssess)return;
    let active=true;
    apiGetShared<Record<string,string|number|null>>('/api/incident-updates/'+encodeURIComponent(record.id)+'/assessment',assessmentKey).then(value=>{if(active)setAssessment(value);}).catch(()=>{if(active)setError('Historical susceptibility comparison is unavailable in this view.');});
    return()=>{active=false;};},[record.id,canAssess,assessmentKey]);
  if(!approved&&!Object.keys(env?.features??{}).length)return null;
  return <section className="incident-environment" aria-label="Incident environmental information">
    {env&&<><h3>Incident-point environment</h3>
      {approved&&<div className="review-confirmed"><h4>Reviewer-confirmed information</h4><p>Occurrence: {record.occurredAt??'Not confirmed'} ({record.datePrecision??'precision unknown'}). Location: {record.coordinatePrecision==='confirmed_point'?'Confirmed point':'Not confirmed as an exact point'}. Uncertainty: {record.uncertaintyMetres==null?'Not documented':record.uncertaintyMetres+' m'}.</p>
        {requirements.length>0?<><p>Verification still needed:</p><ul>{requirements.map(reason=><li key={reason}>{reason}</li>)}</ul></>:<p>Verification requirements met. Environmental retrieval is queued automatically when review corrections are saved.</p>}
      </div>}
      <h4>Automatically extracted measurements</h4>
      <p role="status">{env.lastError==='EARTH_ENGINE_PROJECT is not configured for enrichment'?'Environmental retrieval is waiting for the backend Earth Engine project configuration.':env.status==='awaiting verified coordinates/date'&&requirements.length?'Waiting for the verification above.':environmentalStatus[env.status]??'Environmental measurements are not yet available'} &middot; {completeNames.length}/{env.featureOrder?.length??26} predictors available.</p>
      <progress aria-label="Environmental predictors available" max={env.featureOrder?.length??26} value={completeNames.length}/>
      {env.observationEndExclusive&&<p className="microcopy">Observation cutoff: before {observationDate(env.observationEndExclusive)}. These measurements describe the reviewed location.</p>}
      {!!env.outOfRangeFeatures?.length&&<p>Outside model support: {env.outOfRangeFeatures.map(measurementLabel).join(', ')}.</p>}
      <details><summary>Environmental measurements ({completeNames.length}/{env.featureOrder?.length??26})</summary>
        {measurementGroups.map(group => {
          const entries = completeNames.filter(name => measurements[name]?.group === group);
          if (!entries.length) return null;
          return <section className="incident-measurement-group" key={group}>
            <h4>{group === 'Hydrological' ? 'Hydrology' : group === 'Meteorological' ? 'Weather' : group}</h4>
            <dl className="incident-measurements">
              {entries.map(name => {
                const feature = env.features![name];
                const label = measurementLabel(name).replace(/ \((?:m|°|m⁻¹|%|g\/cm³|km²|m³\/m³|mm)\)$/, '');
                const unit = measurementUnits[feature.unit] ?? feature.unit;
                const {start, endExclusive, referencePeriod} = feature.window ?? {};
                const version = feature.sourceVersion;
                const source = version && version !== 'antecedent' && !feature.source.includes(version) && version !== referencePeriod
                  ? `${feature.source} · ${version}` : feature.source;
                const period = start && endExclusive
                  ? `${observationDate(start)} to before ${observationDate(endExclusive)}`
                  : referencePeriod && !source.includes(referencePeriod) ? referencePeriod : '';
                return <div className="incident-measurement" key={name}>
                  <dt>{label}</dt>
                  <dd>
                    <strong>{measurementValue(feature.value)} {unit || '(unit unavailable)'}</strong>
                    <small>{source}{period && <><br />{period}</>}</small>
                  </dd>
                </div>;
              })}
            </dl>
          </section>;
        })}
        {!completeNames.length&&<p>No environmental measurements have been retrieved yet.</p>}
        {!!missingNames.length&&<><h4>Missing predictors</h4><ul>{missingNames.map(name=><li key={name}>{measurementLabel(name)}: {env.features?.[name]?.missingReason??(['queued','extracting','running'].includes(env.status)?'Retrieval pending.':requirements.length?'Awaiting verification.':env.lastError??'No valid sample is available.')}</li>)}</ul></>}
        {env.errors&&Object.keys(env.errors).length>0&&<><h4>Source limitations</h4>{Object.entries(env.errors).map(([source,reason])=><p key={source}>{source}: {reason}</p>)}</>}
      </details>
      {env.lastError&&<details><summary>Why retrieval could not finish</summary><p>{env.lastError}</p></details>}
    </>}
    {approved&&<details><summary>Historical Susceptibility Comparison</summary>
      <p>Uses an existing historical grid-cell assessment; it does not retrain the model. This is separate from incident-point environmental enrichment and the development comparisons in Model Impact Analysis.</p>
      {!canAssess?<p>{unavailable}</p>:error?<p role="status">{error}</p>:!assessment?<p role="status">Loading historical comparison...</p>:<>
        {assessment.reason&&<p>{String(assessment.reason)}</p>}
        <dl className="details-list">
          <div><dt>Historical susceptibility</dt><dd>{assessment.status==='supported'&&assessment.category?String(assessment.category):'Not assessed'}</dd></div>
          <div><dt>SVM margin</dt><dd>{assessment.status==='supported'&&typeof assessment.margin==='number'&&Number.isFinite(assessment.margin)?assessment.margin.toFixed(4):'Unavailable'}</dd></div>
          <div><dt>Assessment date</dt><dd>{assessment.assessmentDate??'Unavailable'}</dd></div>
          <div><dt>Actual occurrence date</dt><dd>{record.occurredAt??'Not confirmed'}</dd></div>
          <div><dt>Prediction-support status</dt><dd>{assessment.status?evidenceLabel(String(assessment.status)):'Unavailable'}</dd></div>
          <div><dt>Assessment age at occurrence</dt><dd>{typeof assessment.ageDays==='number'?assessment.ageDays+' days':'Unavailable'}</dd></div>
        </dl>
        {(assessment.ageLimitation||(typeof assessment.ageDays==='number'&&assessment.ageDays>7))&&<p role="status">Outdated assessment: more than seven days before the occurrence. It may not represent conditions near the event.</p>}
        {assessment.monitoring==='retrospective reconstruction'&&<p>This assessment was generated after the occurrence. It is a retrospective reconstruction, not evidence of a successful advance prediction.</p>}
        {assessment.assessmentDate&&assessment.monitoring!=='prospective monitoring'&&assessment.monitoring!=='retrospective reconstruction'&&<p>Availability before the occurrence is unconfirmed; this comparison does not establish an advance prediction.</p>}
        <details><summary>Model and assessment details</summary><dl className="details-list">{Object.entries({modelVersion:'Model version',inputCutoff:'Input cutoff (exclusive)',assessmentCompletedAt:'Assessment generated at',monitoring:'Monitoring classification',datePrecision:'Temporal interpretation',cellId:'Grid cell',tileId:'Map tile'}).filter(([key])=>assessment[key]!=null).map(([key,label])=><div key={key}><dt>{label}</dt><dd>{evidenceLabel(String(assessment[key]))}</dd></div>)}</dl></details>
        {assessment.explorerUrl&&<a href={String(assessment.explorerUrl)}>Open historical assessment in Explorer</a>}
      </>}
      <p className="microcopy">The SVM margin is relative susceptibility, not a calibrated probability. Assessment selection retains the pre-occurrence rules; post-occurrence environmental conditions cannot demonstrate a successful historical prediction.</p>
    </details>}

  </section>;
}
