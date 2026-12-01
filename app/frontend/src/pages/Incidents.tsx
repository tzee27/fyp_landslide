import {CloudRefresh} from "../components/CloudRefresh";
import { useEffect, useMemo, useState } from "react";
import {apiGet} from "../services/api";
import type {Incident} from "../types";
import { useSearchParams } from "react-router-dom";
import { ArrowUpRight, RefreshCw } from "lucide-react";
import { isDemo, useData } from "../app/DataProvider";
import { PageHeader, DemoNote, DataGate } from "../components/Common";
import { kindLabels } from "../mocks/data";
import TerrainMap from "../components/TerrainMap";
import IncidentReview, {EvidenceDecision} from "../components/IncidentReview";
import { occurrenceNewestFirst } from "../services/incidentDates";
export default function Incidents() {
  const { data, refresh, loading } = useData();
  const [params, setParams] = useSearchParams();
  const reviewing = !isDemo && params.get("tab") === "updates";
  const [state, setState] = useState("All states"),
    [kind, setKind] = useState("All record types"),
    [search, setSearch] = useState(""),
    [from, setFrom] = useState(""),
    [to, setTo] = useState("");
  const [extra,setExtra]=useState<Record<string,string>>({});
  const [matches,setMatches]=useState<Record<string,Record<string,string|number|null>>>({});
  useEffect(()=>{if(isDemo)return;const controller=new AbortController();apiGet<typeof matches>('/api/incident-assessments',controller.signal).then(setMatches).catch(()=>{});return()=>controller.abort();},[data]);
  const filterValue=(i:Incident,key:string)=>['category','support','monitoring'].includes(key)?String(matches[i.id]?.[key==='support'?'status':key]||'Not matched'):incidentFilter(i,key);
  const all = useMemo(
    () => [...((reviewing ? data?.pendingUpdates : data?.incidents) ?? [])].sort(occurrenceNewestFirst),
    [data, reviewing],
  );
  function showSection(updates: boolean, id?: string) {
    setState("All states");
    setKind("All record types");
    setSearch("");
    setFrom("");
    setTo("");
    setParams({ ...(updates ? { tab: "updates" } : {}), ...(id ? { id } : {}) });
  }
  const kinds = [...new Set(all.map((i) => i.kind))];
  const filtered = all.filter(
    (i) => {
      const date = i.occurredAt ?? i.reportedAt ?? "";
      return (
        (state === "All states" || i.state === state) &&
        (kind === "All record types" || i.kind === kind) &&
        (!from || date >= from) &&
        (!to || (date !== "" && date <= to)) &&
        Object.entries(extra).every(([key,value])=>!value||filterValue(i,key)===value) &&
        [i.title, i.locality, i.district, i.inventory?.source, ...i.evidence.map((e) => e.publisher)]
          .join(" ")
          .toLowerCase()
          .includes(search.toLowerCase())
      );
    },
  );
  const selected =
    filtered.find((i) => i.id === params.get("id")) ?? filtered[0];
  return (
    <div className="page">
      <PageHeader
        number="04"
        title="Incident Monitor"
        description="Occurrences, reports and evidence. A distinction that matters."
      />
      <div className="filterbar incident-toolbar">
        {!isDemo && <nav aria-label="Incident Monitor sections">
        <button type="button" aria-pressed={!reviewing} onClick={() => showSection(false)}>Report Notebook</button>
        <button type="button" aria-pressed={reviewing} onClick={() => showSection(true)}>
          Updates to review ({data?.pendingUpdates?.length ?? 0})
        </button>
        </nav>}
        <button className="incident-reload" onClick={refresh} disabled={loading}>
          <RefreshCw size={14} /> Reload data
        </button>
      </div>
      <DemoNote>
        {isDemo
          ? "Demonstration notebook with synthetic records."
          : reviewing
            ? "Sourced landslide leads awaiting occurrence, location and duplicate review."
            : "Historical inventory and reviewed additions. New inventory records are excluded from model training."}
      </DemoNote>
      <div className="collector-strip">
        <span>
          Last collection attempt <b>{data?.collectionUpdatedAt
            ? new Date(data.collectionUpdatedAt).toLocaleString("en-MY", { timeZone: "Asia/Kuala_Lumpur" })
            : "Not available"}</b>
        </span>
        <span>
          {reviewing ? "Latest reported occurrence" : "Latest occurrence date"} <b>{all[0]?.occurredAt ?? "Not available"}</b>
        </span>
        <span>
          Duplicate screening <b>{isDemo ? "Demo" : "Curated review status"}</b>
        </span>
        <span>
          {isDemo ? "Demo records" : reviewing ? "Pending updates" : "Notebook records"} <b>{all.length}</b>
        </span>
      </div>
      <div className="filterbar incident-filters">
        {['year','month','district','source','review','precision','enrichment','compatibility','category','support','monitoring'].map(key=><label key={key}>{key}<select value={extra[key]||''} onChange={e=>setExtra({...extra,[key]:e.target.value})}><option value="">All</option>{[...new Set(all.map(i=>filterValue(i,key)).filter(Boolean))].sort().map(value=><option key={value}>{value}</option>)}</select></label>)}
        <label>
          Find a report
          <input
            placeholder="Locality, district or source"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>
        <label>
          State
          <select value={state} onChange={(e) => setState(e.target.value)}>
            <option>All states</option>
            {[...new Set(all.map((i) => i.state))].map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
        <label>
          Record type
          <select value={kind} onChange={(e) => setKind(e.target.value)}>
            <option>All record types</option>
            {kinds.map((key) => (
              <option value={key} key={key}>
                {kindLabels[key]}
              </option>
            ))}
          </select>
        </label>
        <label>
          Record date from
          <input
            type="date"
            value={from}
            onChange={(e) => setFrom(e.target.value)}
          />
        </label>
        <label>
          Record date to
          <input
            type="date"
            value={to}
            onChange={(e) => setTo(e.target.value)}
          />
        </label>
      </div>
      <DataGate>
        <div className="incidents-grid">
          <section className="incident-list">
            <div className="list-heading">
              <span className="eyebrow">{reviewing ? "UPDATES TO REVIEW" : "REPORT NOTEBOOK"}</span>
              <span>{filtered.length} records · Newest occurrence first</span>
            </div>
            {filtered.length === 0 ? (
              <div className="empty">
                <h3>No matching reports</h3>
                <p>Try a broader date range or another location.</p>
                <button
                  onClick={() => {
                    setState("All states");
                    setKind("All record types");
                    setSearch("");
                    setFrom("");
                    setTo("");
                    setExtra({});
                  }}
                >
                  Clear filters
                </button>
              </div>
            ) : (
              filtered.map((i) => (
                <button
                  className={
                    "incident-item " + (selected?.id === i.id ? "selected" : "")
                  }
                  onClick={() => setParams({ ...(reviewing ? { tab: "updates" } : {}), id: i.id })}
                  key={i.id}
                >
                  <div className="incident-item-meta">
                    <span className={"record-symbol " + i.kind} />
                    <span>{kindLabels[i.kind]}</span>
                    <time>{i.occurredAt ?? i.reportedAt ?? "Date unavailable"}</time>
                  </div>
                  <h3>{i.title}</h3>
                  <p>
                    {i.district}, {i.state}
                  </p>
                  <small>
                    {i.evidence.length} evidence references{" "}
                    <span>{i.inventory?.source ?? i.evidence[0]?.publisher ?? "Demo record"}</span>
                  </small>
                </button>
              ))
            )}
          </section>
          {selected && (
            <article className="incident-detail">
              <span className="eyebrow">
                RECORD / {selected.id.toUpperCase()}
              </span>
              <h2>{selected.title}</h2>
              <div className="tag-row">
                <span className="tag">{kindLabels[selected.kind]}</span>
                {selected.demo && <span className="tag sand">Demonstration</span>}
                {reviewing && selected.verificationStatus && (
                  <span className="tag sand">{selected.verificationStatus === "VERIFIED"
                    ? "Two-source match · awaiting inventory review"
                    : selected.verificationStatus === "PARTIALLY_VERIFIED" ? "Partially verified" : "Pending review"}</span>
                )}
              </div>
              <p>{selected.description}</p>
              <IncidentEnvironment key={selected.id} record={selected}/>
              {!!selected.historicalDuplicateCandidates?.length&&<p>Possible historical duplicates: {selected.historicalDuplicateCandidates.map(r=>r.id+' ('+r.reason+')').join('; ')}. Review before approving a distinct occurrence.</p>}
              {selected.sourceImage && (
                <figure className="incident-source-image" key={selected.sourceImage.url}>
                  <a href={selected.sourceImage.articleUrl} target="_blank" rel="noreferrer">
                    <img src={selected.sourceImage.url} alt={selected.sourceImage.credit}
                      onError={(event) => { const figure = event.currentTarget.closest("figure"); if (figure) figure.hidden = true; }} />
                  </a>
                  <figcaption>{selected.sourceImage.credit}</figcaption>
                </figure>
              )}
              {selected.locator && <TerrainMap
                key={selected.id}
                compact
                incidents={[selected]}
                showZones={false}
                place={{
                  center: selected.locator,
                  zoom: selected.coordinates ? 9 : 8,
                }}
              />}
              <p className="microcopy">
                {selected.demo
                  ? "Demonstration marker. Area locators are approximate."
                  : selected.coordinates
                    ? selected.kind === "new-inventory" ? "Reviewer-supplied location." : "Candidate coordinate from the curated inventory."
                    : selected.locator ? "Source-reported location, unreviewed; the area marker does not establish a precise occurrence point." : "A displayable candidate point is unavailable."}
              </p>
              <dl className="details-list">
                <div>
                  <dt>Reported date</dt>
                  <dd>{selected.reportedAt ?? "Not available"}</dd>
                </div>
                <div>
                  <dt>{reviewing ? "Occurrence date as reported" : "Occurrence date"}</dt>
                  <dd>
                    {selected.occurredAt
                      ? selected.occurredAt + (selected.inventory ? " · " + selected.inventory.datePrecision : "")
                      : selected.inventory?.originalDateValue
                        ? selected.inventory.originalDateValue + " · " + selected.inventory.datePrecision
                        : "Not available"}
                  </dd>
                </div>
                <div>
                  <dt>Location precision</dt>
                  <dd>{selected.precision}</dd>
                </div>
                <div>
                  <dt>Candidate coordinates</dt>
                  <dd>
                    {selected.coordinates
                      ? selected.coordinates.join(", ")
                      : "Not available"}
                  </dd>
                </div>
                <div>
                  <dt>Reported impacts</dt>
                  <dd>{selected.impacts}</dd>
                </div>
                <div>
                  <dt>First seen / last updated</dt>
                  <dd>Not connected</dd>
                </div>
                <div>
                  <dt>Research model-use status</dt>
                  <dd>{selected.inventory?.modelUseStatus.replaceAll("_", " ") ?? (selected.demo ? "Demonstration data" : "Excluded from model training")}</dd>
                </div>
                {selected.inventory && <>
                  <div><dt>Source record</dt><dd>{selected.inventory.sourceRecordId}</dd></div>
                  <div><dt>Curation status</dt><dd>{selected.inventory.curationStatus.replaceAll("_", " ")}</dd></div>
                  <div><dt>Coordinate status</dt><dd>{selected.inventory.coordinateStatus.replaceAll("_", " ")}</dd></div>
                  <div><dt>Verified unique event</dt><dd>{selected.inventory.verifiedUniqueEvent ? "Yes" : "No"}</dd></div>
                </>}
              </dl>
              <h3 className="evidence-heading">Evidence & related coverage</h3>
              {selected.evidence.length ? (
                selected.evidence.map((e, i) => (
                  <div className="evidence" key={i}>
                    <div>
                      <strong>{e.publisher}</strong>
                      <span>{e.classification}</span>
                    </div>
                    <p>{e.title}</p>
                    {e.url ? (
                      <a href={e.url} target="_blank" rel="noreferrer">
                        Original report <ArrowUpRight size={13} />
                      </a>
                    ) : (
                      <small>Original article URL awaiting verification</small>
                    )}
                  </div>
                ))
              ) : (
                <p className="muted">
                  No article references are attached to this record.
                </p>
              )}
              {selected.reviewNotes && <p><strong>Review notes</strong> {selected.reviewNotes}</p>}
              {reviewing && <IncidentReview key={selected.id} record={selected} onApproved={() => {
                refresh();
                showSection(false, selected.id);
              }} />}
              {reviewing&&<EvidenceDecision key={'decision-'+selected.id} record={selected} onSaved={refresh}/>}
            </article>
          )}
        </div>
      </DataGate>
      {!isDemo && <CloudRefresh incidents/>}
      {!isDemo&&data?.collectionSummary&&<section className="state-board"><h3>Collection coverage</h3><p>{data.collectionSummary.historicalCandidates} original candidates; {data.collectionSummary.storedArticles??0} stored articles; {data.collectionSummary.distinctCandidates??0} distinct new candidates; {data.collectionSummary.pendingReview} pending review; {data.collectionSummary.approvedIncidents} approved additions.</p><p>{data.collectionSummary.completeEnrichment} complete enrichments; {data.collectionSummary.partialOrFailedEnrichment} partial or failed. Articles are not occurrence counts.</p><p>Search range: {data.collectionSummary.range?.start||'Not recorded'} through {data.collectionSummary.range?.end||'Not recorded'}. Last successful discovery: {data.collectionSummary.lastSuccessfulRefresh||'Not recorded'}.</p>{data.collectionSummary.backfill&&<details><summary>Backfill coverage and limitations</summary><p>{data.collectionSummary.backfill.attemptedSearches}/{data.collectionSummary.backfill.plannedSearches} search jobs attempted. {data.collectionSummary.queuedUrls??0} URLs queued. This is not a complete national incident census.</p><ul>{data.collectionSummary.backfill.failedSearches.map(s=><li key={s}>{s}: unavailable</li>)}{data.collectionSummary.backfill.unprocessedSearches.map(s=><li key={s}>{s}: not yet processed</li>)}</ul></details>}</section>}
    </div>
  );
}

function incidentFilter(i:Incident,key:string){
  const day=i.occurredAt||'';
  return ({year:day.slice(0,4),month:day.slice(5,7),district:i.district,source:i.inventory?.source||i.evidence[0]?.publisher||'',
    review:i.evidenceStatus||i.verificationStatus||'historical curation',precision:i.coordinatePrecision||i.precision,
    enrichment:i.enrichment?.status||'not requested',compatibility:i.enrichment?.compatibility||'monitoring only'} as Record<string,string>)[key]||'';
}

function IncidentEnvironment({record}:{record:Incident}){
  const [assessment,setAssessment]=useState<Record<string,string|number|null>>(),[error,setError]=useState('');
  useEffect(()=>{if(record.kind!=='new-inventory')return;const controller=new AbortController();
    apiGet<Record<string,string|number|null>>('/api/incident-updates/'+encodeURIComponent(record.id)+'/assessment',controller.signal).then(setAssessment).catch(()=>{if(!controller.signal.aborted)setError('Assessment matching requires the restricted research preview.');});return()=>controller.abort();},[record.id,record.kind]);
  const env=record.enrichment;
  return <section><h3>Environmental and assessment monitoring</h3><p>Evidence: {record.evidenceStatus||record.inventory?.curationStatus||'Pending review'}. Enrichment: {env?.status||'Not requested'}.</p>
    {env?.compatibility&&<p>Compatibility: {env.compatibility}. Completeness: {((env.completeness||0)*100).toFixed(1)}%. {env.sampling}</p>}
    {env?.observationEndExclusive&&<p>Pre-event observation cutoff (exclusive): {env.observationEndExclusive}. Current conditions are not mixed with these values.</p>}
    {!!env?.missingFeatures?.length&&<p>Missing: {env.missingFeatures.join(', ')}</p>}{!!env?.outOfRangeFeatures?.length&&<p>Outside development ranges: {env.outOfRangeFeatures.join(', ')}</p>}
    {env?.lastError&&<p>{env.lastError}</p>}
    {env?.features&&<details><summary>Pre-event environmental values and sources</summary><table><thead><tr><th>Feature</th><th>Value</th><th>Source / period</th></tr></thead><tbody>{Object.entries(env.features).map(([name,f])=><tr key={name}><td>{name}</td><td>{f.value===null?'Unavailable':f.value.toPrecision(5)} {f.unit}</td><td>{f.source} · {f.sourceVersion}<br/>{Object.values(f.window).join(' to ')}</td></tr>)}</tbody></table></details>}
    {assessment&&<><dl className="details-list">{['status','assessmentDate','ageDays','ageLimitation','monitoring','modelVersion','category','margin','inputCutoff','assessmentCompletedAt'].map(key=><div key={key}><dt>{key}</dt><dd>{assessment[key]??'Unavailable'}</dd></div>)}</dl>{assessment.explorerUrl&&<a href={String(assessment.explorerUrl)}>Open matching assessment in Explorer</a>}<p>A supported decision margin is not a calibrated probability. Moderate denotes the presentation band near the decision boundary.</p></>}
    {error&&<p>{error}</p>}<p>Approved incidents remain excluded from frozen model training. Adding an incident does not alter its grid-cell susceptibility.</p>
  </section>;
}
