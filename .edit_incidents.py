from pathlib import Path
p=Path('app/frontend/src/pages/Incidents.tsx');s=p.read_text()
s=s.replace('import {CloudRefresh}', 'import {measurementLabel, measurementValue, measurements, measurementGroups, evidenceLabel} from "../services/measurementLabels";\nimport ModelImpact from "../components/ModelImpact";\nimport {CloudRefresh}')
a=s.index('  const [extra,');b=s.index('  const all =',a)
s=s[:a]+'''  const [reviewStatus,setReviewStatus]=useState("");
  const pendingCount=(data?.pendingUpdates??[]).filter(i=>!['duplicate','rejected'].includes(i.evidenceStatus??'')).length;
  function clearFilters(){setState("All states");setKind("All record types");setSearch("");setFrom("");setTo("");setReviewStatus("");}
  useEffect(()=>{clearFilters();},[reviewing]);
'''+s[b:]
s=s.replace('    setParams({ ...(updates ? { tab: "updates" } : {}), ...(id ? { id } : {}) });','''    clearFilters();
    setParams(previous=>{const next=new URLSearchParams(previous);next.delete('id');next.delete('tab');if(updates)next.set('tab','updates');if(id)next.set('id',id);return next;});''')
s=s.replace('Object.entries(extra).every(([key,value])=>!value||filterValue(i,key)===value)',"(!reviewing || !reviewStatus || (i.evidenceStatus||'pending review')===reviewStatus)")
s=s.replace('[i.title, i.locality, i.district, i.inventory?.source, ...i.evidence.map((e) => e.publisher)]','[i.title, i.id, i.inventory?.sourceRecordId, i.locality, i.district, i.state]')
s=s.replace('<nav aria-label="Incident Monitor sections">','<nav className="incident-tabs" aria-label="Incident Monitor sections">')
s=s.replace('{data?.pendingUpdates?.length ?? 0}', '{pendingCount}')
s=s.replace('Historical inventory and reviewed additions. New inventory records are excluded from model training.','Historical inventory candidates and reviewed additions.')
a=s.index('        <span>\n          {reviewing ? "Latest reported');b=s.index('      <div className="filterbar incident-filters">',a)
s=s[:a]+'''        <span>Historical candidates <b>{data?.collectionSummary?.historicalCandidates??data?.incidents.filter(i=>i.kind!=="new-inventory").length??0}</b></span>
        <span>Pending review <b>{pendingCount}</b></span>
        <span>Approved additions <b>{data?.collectionSummary?.approvedIncidents??0}</b></span>
      </div>
'''+s[b:]
a=s.index("        {['year','month'");b=s.index('        <label>',a);s=s[:a]+s[b:]
s=s.replace('Find a report','Search reports').replace('placeholder="Locality, district or source"','placeholder="Title, record ID, locality, district or state"')
a=s.index('        <label>\n          Record type');b=s.index('      <DataGate>',a)
s=s[:a]+'''        {reviewing ? <label>Review status<select value={reviewStatus} onChange={e=>setReviewStatus(e.target.value)}><option value="">All review statuses</option>{[...new Set(all.map(i=>i.evidenceStatus||'pending review'))].map(status=><option key={status} value={status}>{evidenceLabel(status)}</option>)}</select></label> :
        <label>Record type<select value={kind} onChange={e=>setKind(e.target.value)}><option>All record types</option>{kinds.map(k=><option key={k} value={k}>{kindLabels[k]}</option>)}</select></label>}
        <fieldset className="incident-date-range"><legend>Record date range</legend><label>From<input type="date" value={from} max={to||undefined} onChange={e=>setFrom(e.target.value)}/></label><label>Through<input type="date" value={to} min={from||undefined} onChange={e=>setTo(e.target.value)}/></label></fieldset>
        <button type="button" onClick={clearFilters}>Clear filters</button>
      </div>
      {!isDemo&&<ModelImpact/>}
'''+s[b:]
s=s.replace('                    setExtra({});','                    setReviewStatus("");')
s=s.replace('onClick={() => setParams({ ...(reviewing ? { tab: "updates" } : {}), id: i.id })}',"onClick={() => setParams(previous=>{const next=new URLSearchParams(previous);next.set('id',i.id);return next;})}")
s=s.replace('<article className="incident-detail">','<article key={selected.id} className="incident-detail" aria-label="Selected incident details">')
s=s.replace('<p>{selected.description}</p>','''<p>{selected.description}</p>
              <p>{[selected.locality,selected.district,selected.state].filter(Boolean).join(', ')}</p>
              {reviewing&&<p className="verification-note">{!selected.coordinates&&'Verified coordinates are required. '}{!selected.occurredAt&&'Occurrence date is unresolved. '}Review source evidence and distinctness before approval.</p>}''')
s=s.replace("r.id+' ('+r.reason+')'","r.id+' ('+evidenceLabel(r.reason)+')'")
s=s.replace('''                <div>
                  <dt>First seen / last updated</dt>
                  <dd>Not connected</dd>
                </div>
''','')
s=s.replace('selected.inventory?.modelUseStatus.replaceAll("_", " ")','selected.inventory?.modelUseStatus && evidenceLabel(selected.inventory.modelUseStatus)')
# Parenthesise optional expression before nullish coalescing.
s=s.replace('{selected.inventory?.modelUseStatus && evidenceLabel(selected.inventory.modelUseStatus) ??','{(selected.inventory?.modelUseStatus && evidenceLabel(selected.inventory.modelUseStatus)) ??')
s=s.replace('selected.inventory.curationStatus.replaceAll("_", " ")','evidenceLabel(selected.inventory.curationStatus)').replace('selected.inventory.coordinateStatus.replaceAll("_", " ")','evidenceLabel(selected.inventory.coordinateStatus)')
s=s.replace('<dd>{selected.precision}</dd>','<dd>{evidenceLabel(selected.coordinatePrecision||selected.precision)}{selected.uncertaintyMetres!=null&&` · uncertainty ${selected.uncertaintyMetres} m`}</dd>')
s=s.replace('<div><dt>Source record</dt>', '<div><dt>Source</dt><dd>{selected.inventory.source}</dd></div><div><dt>Source record</dt>')
a=s.index('\nfunction incidentFilter(');s=s[:a]+'''
export function IncidentEnvironment({record}:{record:Incident}){
  const [assessment,setAssessment]=useState<Record<string,string|number|null>>(),[error,setError]=useState('');
  const approved=record.kind==='new-inventory';
  const env=record.enrichment;
  useEffect(()=>{setAssessment(undefined);setError('');if(!approved||!record.coordinates)return;
    const controller=new AbortController();
    apiGet<Record<string,string|number|null>>('/api/incident-updates/'+encodeURIComponent(record.id)+'/assessment',controller.signal).then(value=>{if(!controller.signal.aborted)setAssessment(value);}).catch(()=>{if(!controller.signal.aborted)setError('Saved assessment matching is unavailable in this view.');});
    return()=>controller.abort();},[record.id,approved,record.coordinates]);
  if(!approved&&!Object.keys(env?.features??{}).length)return null;
  return <section className="incident-environment" aria-label="Incident environmental information">
    {env&&<><h3>Incident-point environment</h3><p>{evidenceLabel(env.status)}{env.compatibility&&' · '+evidenceLabel(env.compatibility)}{env.completeness!=null&&` · ${(env.completeness*100).toFixed(0)}% complete`}</p>
      {env.observationEndExclusive&&<p className="microcopy">Pre-event observations end before {env.observationEndExclusive}. {env.sampling}</p>}
      {!!env.missingFeatures?.length&&<p>Missing measurements: {env.missingFeatures.map(measurementLabel).join(', ')}</p>}
      {!!env.outOfRangeFeatures?.length&&<p>Outside development ranges: {env.outOfRangeFeatures.map(measurementLabel).join(', ')}</p>}
      {env.lastError&&<details><summary>Extraction limitation</summary><p>{env.lastError}</p></details>}
      {measurementGroups.map(group=>{const entries=Object.entries(env.features??{}).filter(([name])=>measurements[name]?.group===group);return entries.length>0&&<details key={group}><summary>{group} measurements and sources</summary><table><thead><tr><th>Measurement</th><th>Value</th><th>Source / period</th></tr></thead><tbody>{entries.map(([name,f])=><tr key={name}><td>{measurementLabel(name)}</td><td>{measurementValue(f.value)}</td><td>{f.source} · {f.sourceVersion}<br/>{Object.values(f.window??{}).join(' to ')}</td></tr>)}</tbody></table></details>;})}
    </>}
    {approved&&(assessment||error)&&<details><summary>Saved assessment comparison</summary>{assessment&&<><p>National assessment-cell measurements are separate from incident-point observations.</p><dl className="details-list">{Object.entries({status:'Support status',assessmentDate:'Assessment date',ageDays:'Age (days)',ageLimitation:'Age limitation',monitoring:'Monitoring timing',modelVersion:'Model version',category:'Susceptibility',margin:'SVM margin',inputCutoff:'Input cutoff',assessmentCompletedAt:'Completed at'}).filter(([key])=>assessment[key]!=null).map(([key,label])=><div key={key}><dt>{label}</dt><dd>{evidenceLabel(String(assessment[key]))}</dd></div>)}</dl>{assessment.explorerUrl&&<a href={String(assessment.explorerUrl)}>Open matching assessment in Explorer</a>}<p className="microcopy">The decision margin is not a calibrated probability.</p></>}{error&&<p>{error}</p>}</details>}
  </section>;
}
'''
p.write_text(s,encoding='utf-8')
