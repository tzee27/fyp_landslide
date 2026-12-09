import {evidenceLabel} from "../services/measurementLabels";
import {cleanArticleUrl} from '../services/api';
import ModelImpact from "../components/ModelImpact";
import {CloudRefresh} from "../components/CloudRefresh";
import { useEffect, useMemo, useRef, useState } from "react";

import type {Incident} from "../types";
import { useSearchParams } from "react-router-dom";
import { ArrowUpRight, RefreshCw, Search, X } from "lucide-react";
import { isDemo, useData } from "../app/DataProvider";
import { PageHeader, DemoNote, DataGate } from "../components/Common";
import { kindLabels } from "../mocks/data";
import TerrainMap from "../components/TerrainMap";
import IncidentReview, {EvidenceDecision, IncidentEnvironment} from "../components/IncidentReview";
import { occurrenceNewestFirst } from "../services/incidentDates";

const recordsPerPage = 8;

function incidentDate(value?: string | null) {
  if (!value) return 'Unresolved';
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return value;
  const date = new Date(value+'T00:00:00Z');
  return Number.isNaN(date.valueOf()) ? value : date.toLocaleDateString('en-GB', {day:'numeric', month:'short', year:'numeric', timeZone:'UTC'});
}

function visiblePageNumbers(current: number, total: number) {
  if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1);
  const firstInterior = Math.max(2, Math.min(current - 1, total - 3));
  return [1, firstInterior, firstInterior + 1, firstInterior + 2, total];
}

export default function Incidents() {
  const { data, refreshIncidents:refresh, incidentsLoading:loading, incidentsError } = useData();
  const [params, setParams] = useSearchParams();
  const listHeading = useRef<HTMLDivElement>(null);
  const searchInput = useRef<HTMLInputElement>(null);
  const reviewing = !isDemo && params.get("tab") === "updates";
  const [state, setState] = useState("All states"),
    [search, setSearch] = useState(""),
    [from, setFrom] = useState(""),
    [to, setTo] = useState("");
  const actionablePending=useMemo(()=>(data?.pendingUpdates??[]).filter(i=>!['duplicate','rejected','approved'].includes(i.evidenceStatus??'')),[data?.pendingUpdates]);
  const pendingCount=actionablePending.length;
  function resetFilters(){setState("All states");setSearch("");setFrom("");setTo("");}
  useEffect(()=>{resetFilters();},[reviewing]);
  const all = useMemo(
    () => [...((reviewing ? actionablePending : data?.incidents) ?? [])].sort(occurrenceNewestFirst),
    [data?.incidents, actionablePending, reviewing],
  );
  function showSection(updates: boolean, id?: string) {
    resetFilters();
    setParams(previous=>{const next=new URLSearchParams(previous);next.delete('id');next.delete('tab');next.delete('page');if(updates)next.set('tab','updates');if(id)next.set('id',id);return next;});
  }
  function resetPage() {
    if (!params.has("page") && !params.has("id")) return;
    setParams(previous => {
      const next = new URLSearchParams(previous);
      next.delete("page");
      next.delete("id");
      return next;
    }, { replace: true });
  }
  function clearFilters() { resetFilters(); resetPage(); }
  const filtered = all.filter(
    (i) => {
      const date = i.occurredAt ?? i.reportedAt ?? "";
      return (
        (state === "All states" || i.state === state) &&
        (!from || date >= from) &&
        (!to || (date !== "" && date <= to)) &&
        [i.title, i.id, i.inventory?.sourceRecordId, i.locality, i.district, i.state]
          .join(" ")
          .toLowerCase()
          .includes(search.toLowerCase())
      );
    },
  );
  const totalPages = Math.max(1, Math.ceil(filtered.length / recordsPerPage));
  const requestedPage = Number(params.get("page"));
  const selectedIndex = filtered.findIndex(record => record.id === params.get("id"));
  const page = selectedIndex >= 0 ? Math.floor(selectedIndex / recordsPerPage) + 1
    : Number.isSafeInteger(requestedPage) ? Math.max(1, Math.min(requestedPage, totalPages)) : 1;
  const pageStart = (page - 1) * recordsPerPage;
  const pageRecords = filtered.slice(pageStart, pageStart + recordsPerPage);
  const selected = selectedIndex >= 0 ? filtered[selectedIndex] : pageRecords[0];
  const pageNumbers = visiblePageNumbers(page, totalPages);

  function goToPage(nextPage: number) {
    setParams(previous => {
      const next = new URLSearchParams(previous);
      next.delete("id");
      if (nextPage === 1) next.delete("page");
      else next.set("page", String(nextPage));
      return next;
    });
    if (listHeading.current && listHeading.current.getBoundingClientRect().top < 0) {
      listHeading.current.scrollIntoView({ block: "start" });
    }
  }
  return (
    <div className="page">
      <PageHeader
        number="04"
        title="Incident Monitor"
        description="Occurrences, reports and evidence. A distinction that matters."
      />
      <div className="filterbar incident-toolbar">
        {!isDemo && <nav className="incident-tabs" aria-label="Incident Monitor sections">
        <button type="button" aria-pressed={!reviewing} onClick={() => showSection(false)}>Report Notebook</button>
        <button type="button" aria-pressed={reviewing} onClick={() => showSection(true)}>
          Updates to review ({pendingCount})
        </button>
        </nav>}
        <button className="incident-reload" onClick={refresh} disabled={loading}>
          <RefreshCw size={14} aria-hidden="true" /> {loading ? "Reloading…" : "Reload data"}
        </button>
      </div>
      {incidentsError&&<p role="status">{incidentsError}{data ? ' Showing the last loaded records.' : ''}</p>}
      <DemoNote>
        {isDemo
          ? "Demonstration notebook with synthetic records."
          : reviewing
            ? "Sourced landslide leads awaiting occurrence, location and duplicate review."
            : "Historical inventory candidates and reviewed additions."}
      </DemoNote>
      <div className="collector-strip">
        <span>
          Last collection attempt <b>{data?.collectionUpdatedAt
            ? new Date(data.collectionUpdatedAt).toLocaleString("en-MY", { timeZone: "Asia/Kuala_Lumpur" })
            : "Not available"}</b>
        </span>
        <span>Historical candidates <b>{data?.collectionSummary?.historicalCandidates??data?.incidents.filter(i=>i.kind!=="new-inventory").length??0}</b></span>
        <span>Pending review <b>{pendingCount}</b></span>
        <span>Approved additions <b>{data?.collectionSummary?.approvedIncidents??0}</b></span>
      </div>
      <div className="filterbar incident-filters">
        <div className="incident-search">
          <label htmlFor="incident-search">Search reports</label>
          <div className="incident-search-input">
            <Search size={18} aria-hidden="true" />
            <input
              id="incident-search"
              ref={searchInput}
              placeholder="Title, record ID, locality, district or state"
              value={search}
              onChange={(e) => { setSearch(e.target.value); resetPage(); }}
            />
            {search && <button className="incident-search-clear" type="button" aria-label="Clear search" title="Clear search" onClick={() => {
              setSearch("");
              resetPage();
              searchInput.current?.focus();
            }}><X size={18} aria-hidden="true" /></button>}
          </div>
        </div>
        <label>
          State
          <select value={state} onChange={(e) => { setState(e.target.value); resetPage(); }}>
            <option>All states</option>
            {[...new Set(all.map((i) => i.state))].map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
        <label>Date from<input type="date" value={from} max={to||undefined} onChange={e=>{setFrom(e.target.value);resetPage();}}/></label>
        <label>Date to<input type="date" value={to} min={from||undefined} onChange={e=>{setTo(e.target.value);resetPage();}}/></label>
        <button type="button" onClick={clearFilters}>Clear filters</button>
      </div>
      {!isDemo&&<ModelImpact/>}
      <DataGate>
        <div className="incidents-grid">
          <section className="incident-list">
            <div className="list-heading" ref={listHeading}>
              <span className="eyebrow">{reviewing ? "UPDATES TO REVIEW" : "REPORT NOTEBOOK"}</span>
              <span aria-live="polite">{pageRecords.length ? `${pageStart + 1}–${pageStart + pageRecords.length} of ${filtered.length} records` : "0 records"} &middot; Newest occurrence first</span>
            </div>
            {filtered.length === 0 ? (
              <div className="empty">
                <h3>No matching reports</h3>
                <p>Try a broader date range or another location.</p>
                <button
                  onClick={clearFilters}
                >
                  Clear filters
                </button>
              </div>
            ) : (
              pageRecords.map((i) => (
                <button
                  className={
                    "incident-item " + (selected?.id === i.id ? "selected" : "")
                  }
                  onClick={() => setParams(previous=>{const next=new URLSearchParams(previous);next.set('id',i.id);return next;})}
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
            {totalPages > 1 && <nav className="incident-pagination" aria-label="Inventory pagination">
              <button type="button" disabled={page === 1} onClick={() => goToPage(page - 1)}>Previous</button>
              <div className="incident-page-numbers">
                {pageNumbers.map((number, index) => <span key={number}>
                  {index > 0 && number - pageNumbers[index - 1] > 1 && <span className="page-ellipsis" aria-hidden="true">&hellip;</span>}
                  <button type="button" aria-label={`Page ${number}`} aria-current={number === page ? "page" : undefined}
                    onClick={() => goToPage(number)}>{number}</button>
                </span>)}
              </div>
              <button type="button" disabled={page === totalPages} onClick={() => goToPage(page + 1)}>Next</button>
            </nav>}
          </section>
          {selected && (
            <article key={selected.id} className="incident-detail" aria-label="Selected incident details">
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
              <dl className="incident-facts">
                <div><dt>Occurrence date{reviewing ? ' (reported)' : ''}</dt><dd>{incidentDate(selected.occurredAt || selected.inventory?.originalDateValue)}{selected.inventory?.datePrecision && <> · {selected.inventory.datePrecision}</>}</dd></div>
                <div><dt>Report date</dt><dd>{incidentDate(selected.reportedAt)}</dd></div>
                <div><dt>Location</dt><dd>{[...new Set([selected.locality,selected.district,selected.state].filter(value=>value && !/^unknown\b/i.test(value)))].join(', ') || 'Unresolved'}</dd></div>
                <div><dt>Reported impacts</dt><dd>{selected.impacts || 'Unspecified'}</dd></div>
              </dl>
              <section className="incident-detail-section"><h3>Report summary</h3><p>{selected.description}</p></section>
              {reviewing&&<section className="incident-review-checks"><h3>Review checks</h3><ul>
                {!selected.coordinates&&<li>Confirm the occurrence coordinates.</li>}
                {!selected.occurredAt&&<li>Verify the occurrence date.</li>}
                <li>Check the source evidence and confirm this is a distinct occurrence.</li>
              </ul></section>}
              <section className="incident-detail-section">
              <h3>Evidence and related coverage</h3>
              {selected.sourceImage && <details className="incident-detail-disclosure"><summary>Publisher image</summary>
                <figure className="incident-source-image" key={selected.sourceImage.url}>
                  <a href={cleanArticleUrl(selected.sourceImage.articleUrl)} target="_blank" rel="noreferrer">
                    <img src={selected.sourceImage.url} alt={selected.sourceImage.credit} loading="lazy" decoding="async"
                      onError={(event) => { event.currentTarget.hidden=true;const fallback=event.currentTarget.closest('figure')?.querySelector<HTMLElement>('[data-image-unavailable]');if(fallback)fallback.hidden=false; }} />
                  </a>
                  <figcaption>{selected.sourceImage.credit}</figcaption>
                  <p data-image-unavailable hidden>Publisher image unavailable. Stored report details and evidence remain available below.</p>
                </figure>
              </details>}
              {!!selected.historicalDuplicateCandidates?.length&&<details className="incident-detail-disclosure"><summary>Possible historical matches ({selected.historicalDuplicateCandidates.length})</summary><ul>{selected.historicalDuplicateCandidates.map((r,i)=><li key={r.id+'-'+i}>{r.id} · {evidenceLabel(r.reason)}</li>)}</ul></details>}
              {selected.evidence.length ? (
                selected.evidence.map((e, i) => (
                  <div className="evidence" key={i}>
                    <div>
                      <strong>{e.publisher}</strong>
                      <span>{e.classification}</span>
                    </div>
                    <p>{e.title}</p>
                    {e.url ? (
                      <a href={cleanArticleUrl(e.url)} target="_blank" rel="noreferrer">
                        Original report <ArrowUpRight size={13} />
                      </a>
                    ) : (
                      <small>Original article URL awaiting verification</small>
                    )}
                    <a href={'https://www.google.com/search?q='+encodeURIComponent(e.title+(e.publisher==='Bernama'?' site:bernama.com':''))} target="_blank" rel="noreferrer">Search report title <ArrowUpRight size={13}/></a>
                    {e.urlStatus==='unavailable'&&<small>Publisher could not be reached when checked. Use the title search if the report link fails.</small>}
                    {(e.originalUrl||e.url)&&(e.originalUrl||e.url)!==cleanArticleUrl(e.url||'')&&<details><summary>Original evidence URL</summary><code>{e.originalUrl||e.url}</code></details>}
                  </div>
                ))
              ) : (
                <p className="muted">
                  No article references are attached to this record.
                </p>
              )}
              </section>
              <details className="incident-detail-disclosure"><summary>Location and inventory details</summary>
              {selected.locator && <TerrainMap
                key={'map-'+selected.id}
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
                  <dt>Location precision</dt>
                  <dd>{evidenceLabel(selected.coordinatePrecision||selected.precision)}{selected.uncertaintyMetres!=null&&` · uncertainty ${selected.uncertaintyMetres} m`}</dd>
                </div>
                <div>
                  <dt>Candidate coordinates</dt>
                  <dd>
                    {selected.coordinates
                      ? `${selected.coordinates[1].toFixed(5)}° N, ${selected.coordinates[0].toFixed(5)}° E`
                      : "Not available"}
                  </dd>
                </div>
                <div>
                  <dt>Research model-use status</dt>
                  <dd>{(selected.inventory?.modelUseStatus && evidenceLabel(selected.inventory.modelUseStatus)) ?? (selected.demo ? "Demonstration data" : "Excluded from model training")}</dd>
                </div>
                {selected.inventory && <>
                  <div><dt>Source</dt><dd>{selected.inventory.source}</dd></div><div><dt>Source record</dt><dd>{selected.inventory.sourceRecordId}</dd></div>
                  <div><dt>Curation status</dt><dd>{evidenceLabel(selected.inventory.curationStatus)}</dd></div>
                  <div><dt>Coordinate status</dt><dd>{evidenceLabel(selected.inventory.coordinateStatus)}</dd></div>
                  <div><dt>Verified unique event</dt><dd>{selected.inventory.verifiedUniqueEvent ? "Yes" : "No"}</dd></div>
                </>}
              </dl>
              </details>
              {selected.reviewNotes && <section className="incident-detail-section"><h3>Review notes</h3><p>{selected.reviewNotes}</p></section>}
              <IncidentEnvironment key={'environment-'+selected.id} record={selected}/>
              {(reviewing||selected.kind==='new-inventory') && <IncidentReview key={'review-'+selected.id} record={selected} onApproved={() => {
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

