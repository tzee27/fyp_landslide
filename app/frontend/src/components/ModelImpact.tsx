import {useEffect, useRef, useState} from 'react';
import {apiBase, apiGetShared} from '../services/api';
import {useData} from '../app/DataProvider';

const labels = {
  rocAuc: 'ROC-AUC',
  averagePrecision: 'Average precision',
  accuracy: 'Accuracy',
  precision: 'Precision',
  recall: 'Recall',
  f1: 'F1-score',
  balancedAccuracy: 'Balanced accuracy',
};
type Metric = keyof typeof labels;
type Scores = Record<Metric, number>;
type Result = {
  status: string;
  reason?: string;
  cached?: boolean;
  completedAt?: string;
  aggregation?: string;
  addedLandslides?: number;
  addedBackgrounds?: number;
  evaluationRows?: number;
  original?: Scores;
  expanded?: Scores;
  change?: Scores;
  folds?: Result[];
  fold?: number;
  limitations?: string;
  selectedIncidents?: {id: string; title: string}[];
};
type Status = {
  eligibleCount: number;
  method: string;
  incidents: {id: string; title: string; eligible: boolean; reasons: string[]}[];
  latestCompleted?: Result | null;
};

const metrics = Object.keys(labels) as Metric[];
const previewMetrics: Metric[] = ['rocAuc', 'averagePrecision', 'f1', 'balancedAccuracy'];
const changeFormat = new Intl.NumberFormat('en', {
  signDisplay: 'exceptZero', minimumFractionDigits: 4, maximumFractionDigits: 4,
});

function MetricChange({value, showStatus = false}: {value: number; showStatus?: boolean}) {
  const direction = value > 0 ? 'up' : value < 0 ? 'down' : 'flat';
  const status = {up: 'Improved', flat: 'Unchanged', down: 'Declined'}[direction];
  return <span className={`impact-change impact-change--${direction}`}>
    <span>{changeFormat.format(value * 100)} pp</span>
    {showStatus && <span className="impact-change-status">· {status}</span>}
  </span>;
}

function conciseReason(reason: string) {
  const reasons: Record<string, string> = {
    'Awaiting approved incident verification': 'Approval required',
    'Distinct occurrence and duplicate screening required': 'Duplicate screening incomplete',
    'Confirmed coordinates with uncertainty at most 100 m required': 'Confirmed point with at most 100 m uncertainty required',
    'National and state location verification required': 'Location verification incomplete',
    'Potential historical duplicate requires resolution': 'Potential historical duplicate',
    'Verified day and matching pre-event measurements required': 'Date and pre-event measurements must match',
    'Verified occurrence date required': 'Verified occurrence date required',
    'Enrichment provenance does not match the approved point and frozen contract': 'Environmental provenance mismatch',
    'Complete ordered 26-feature enrichment required': '26-feature enrichment incomplete',
    'Missing or invalid environmental predictors': 'Missing or invalid measurements',
    'Outside frozen development support limits': 'Outside model support limits',
  };
  return reasons[reason] ?? reason;
}

function ImpactResult({result}: {result: Result}) {
  const {original, expanded, change} = result;
  if (!original || !expanded || !change) return null;

  return <>
    <p className="impact-context">
      {result.addedLandslides} added landslide observations · {result.addedBackgrounds} matched backgrounds · {result.evaluationRows} evaluation observations
    </p>
    <div className="table-scroll">
      <table>
        <thead><tr><th scope="col">Metric</th><th scope="col">Original</th><th scope="col">Expanded</th><th scope="col">Change</th></tr></thead>
        <tbody>{metrics.map(key => <tr key={key}>
          <th scope="row">{labels[key]}</th>
          <td>{original[key].toFixed(6)}</td>
          <td>{expanded[key].toFixed(6)}</td>
          <td><MetricChange value={change[key]} showStatus /></td>
        </tr>)}</tbody>
      </table>
    </div>
    {result.folds && <details className="impact-secondary">
      <summary>Geographic fold results</summary>
      {result.folds.map(fold => <section key={fold.fold}><h4>Fold {fold.fold}</h4><ImpactResult result={fold} /></section>)}
    </details>}
  </>;
}

export default function ModelImpact() {
  const {data} = useData();
  const revision = data ? JSON.stringify(data.incidents.filter(i => i.kind === 'new-inventory')) : null;
  const running = useRef(false);
  const [status, setStatus] = useState<Status>();
  const [ids, setIds] = useState<string[]>([]);
  const [result, setResult] = useState<Result>();
  const [statusError, setStatusError] = useState('');
  const [runMessage, setRunMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [token, setToken] = useState('');

  useEffect(() => {
    if (revision === null) return;
    let active = true;
    setStatusError('');
    apiGetShared<Status>('/api/model-impact', revision).then(value => {
      if (!active) return;
      setStatus(value);
      setIds(previous => previous.filter(id => value.incidents.some(i => i.id === id && i.eligible)));
    }).catch(error => {
      if (active) setStatusError(error.message);
    });
    return () => { active = false; };
  }, [revision]);

  async function compare() {
    if (running.current || !ids.length || !status || statusError) return;
    running.current = true;
    setBusy(true);
    setRunMessage('');
    try {
      const response = await fetch(apiBase + '/api/model-impact', {
        method: 'POST',
        headers: {'Content-Type': 'application/json', ...(token ? {Authorization: 'Bearer ' + token} : {})},
        body: JSON.stringify({incident_ids: ids}),
      });
      const value = await response.json();
      if (!response.ok) throw new Error(typeof value.detail === 'string' ? value.detail : 'Comparison request failed.');
      if (value.status !== 'complete') {
        setRunMessage(value.reason ?? 'The comparison has yet to complete.');
        return;
      }
      const selectedIncidents = status.incidents.filter(incident => ids.includes(incident.id));
      setResult({...value, selectedIncidents});
      setRunMessage(value.cached ? 'Saved comparison loaded.' : 'Comparison complete.');
    } catch (error) {
      setRunMessage(error instanceof Error ? error.message : 'Comparison unavailable.');
    } finally {
      running.current = false;
      setBusy(false);
    }
  }

  const saved = status?.latestCompleted;
  const latest = result && (result.completedAt ?? '') >= (saved?.completedAt ?? '') ? result : saved;
  const changes = latest?.change;
  const selectedTitles = latest?.selectedIncidents?.map(incident => incident.title).join(' · ');

  return <section className="model-impact" aria-labelledby="model-impact-heading">
    <header className="impact-heading">
      <h3 id="model-impact-heading">Model Impact Analysis</h3>
      <span>{statusError ? 'Eligibility unavailable' : !status ? 'Checking eligibility…'
        : `${status.eligibleCount} eligible ${status.eligibleCount === 1 ? 'addition' : 'additions'}`}</span>
    </header>
    {changes ? <>
      <p className="impact-context">Latest completed comparison · Change in development scores</p>
      <dl className="impact-metrics">
        {previewMetrics.map(key => <div key={key}><dt>{labels[key]}</dt><dd><MetricChange value={changes[key]} /></dd></div>)}
      </dl>
      {selectedTitles && <p className="impact-context">{selectedTitles}</p>}
      <p className="impact-context">pp = percentage points. Positive values indicate higher scores in the expanded dataset.</p>
    </> : <p role="status">{statusError ? 'Saved comparison unavailable.' : status
      ? 'No completed comparison yet. Run a comparison to see how the selected additions affect development scores.'
      : 'Loading saved comparison…'}</p>}

    <details className="impact-disclosure">
      <summary>{changes ? 'View full results and compare incidents' : 'Open comparison controls'}</summary>
      {latest && <section className="impact-results">
        <h4>Original vs expanded results</h4>
        <p>{latest.aggregation}. This comparison uses development folds. The independent held-out results are reported separately.</p>
        <ImpactResult result={latest} />
      </section>}
      <section className="impact-controls">
        <h4>Approved incidents</h4>
        {statusError && <p role="alert">{statusError}</p>}
        {status?.incidents.length === 0 && <p>No approved additions yet.</p>}
        {status?.incidents.map(incident => <label className="check-row" key={incident.id}>
          <input type="checkbox" disabled={!incident.eligible || busy} checked={ids.includes(incident.id)}
            onChange={event => setIds(event.target.checked ? [...ids, incident.id] : ids.filter(id => id !== incident.id))} />
          <span>{incident.title} <small>{incident.eligible ? 'Eligible' : 'Ineligible'}</small>
            {incident.reasons.length > 0 && <small> · {incident.reasons.map(conciseReason).join(' · ')}</small>}
          </span>
        </label>)}
        <div className="impact-actions">
          {!!status?.eligibleCount && <label>Reviewer token (remote access only)
            <input type="password" autoComplete="off" value={token} onChange={event => setToken(event.target.value)} />
          </label>}
          <button type="button" disabled={!status || !!statusError || !ids.length || busy} onClick={compare}>
            {busy ? 'Evaluating selected additions…' : 'Run controlled comparison'}
          </button>
        </div>
        {runMessage && <p role="status">{runMessage}</p>}
        <details className="impact-secondary"><summary>How the comparison works</summary>
          {status?.method && <p>{status.method}</p>}
          <p>Selected additions must pass coordinate, date, duplicate and predictor checks, followed by geographic separation and matched-background checks.</p>
        </details>
      </section>
    </details>
  </section>;
}
