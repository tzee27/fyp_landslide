import { useState, type FormEvent } from "react";
import { approveIncident } from "../services/api";
import type { Incident } from "../types";

export default function IncidentReview({ record, onApproved }: {
  record: Incident;
  onApproved: () => void;
}) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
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
        reviewed_state:form.get("reviewed_state")||null,
        uncertainty_m:form.get("uncertainty") ? Number(form.get("uncertainty")) : null,
      },"review",String(form.get("reviewer_token")||""));
      onApproved();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Review could not be saved.");
    } finally {
      setSaving(false);
    }
  }
  return (
    <form className="filterbar incident-review" onSubmit={submit}>
      <h3>Complete occurrence review</h3>
      <label>Reviewer token (required for remote review)<input type="password" name="reviewer_token" autoComplete="off" /></label>
      <label>Occurrence date<input type="date" name="date" max={record.reportedAt ?? undefined} required /></label>
      <label>Longitude<input type="number" name="lng" step="any" min="-180" max="180" required /></label>
      <label>Latitude<input type="number" name="lat" step="any" min="-90" max="90" required /></label>
      <label>Location evidence URL<input type="url" name="evidence" required /></label>
      <label>Reviewed state (if correcting the report)<input name="reviewed_state" placeholder={record.state} /></label>
      <label>Coordinate precision<select name="precision"><option value="approximate_locality">Approximate locality (monitoring only)</option><option value="confirmed_point">Confirmed occurrence point</option><option value="ambiguous">Ambiguous location</option></select></label>
      <label>Location uncertainty radius (metres)<input type="number" name="uncertainty" min="0" step="any" /></label>
      <p>Automatic enrichment requires a confirmed occurrence point, day-level date and documented uncertainty of at most 100 m. Approval alone does not make a record model-ready.</p>
      <label>Review notes<textarea name="notes" maxLength={2000} required /></label>
      <label className="review-confirmation"><input type="checkbox" name="distinct" required /> I checked the source evidence and confirmed this is a distinct occurrence.</label>
      {error && <p role="alert">{error}</p>}
      <button type="submit" disabled={saving}>{saving ? "Saving review…" : "Add to New inventory"}</button>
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
