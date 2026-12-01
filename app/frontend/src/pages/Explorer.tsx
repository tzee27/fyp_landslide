import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  Layers, Moon, Sun,
  Search,
  SlidersHorizontal,
  X,
  ArrowUpRight,
} from "lucide-react";
import TerrainMap, { type MapViewport, type Selection, type EnvironmentalLayer } from "../components/TerrainMap";
import { PageHeader, DemoNote, DataGate } from "../components/Common";
import { places, categoryScale, kindLabels } from "../mocks/data";
import { isDemo, useData } from "../app/DataProvider";
import { apiGet } from "../services/api";
import type { StaticAssessment } from "../types";
import { useNationalAssessment } from "../hooks/useNationalAssessment";
import { moderateMargin, susceptibilityColors, susceptibilityLevel } from "../services/susceptibilityDisplay";
import { CloudRefresh } from "../components/CloudRefresh";

import { environmentLayers } from "../services/environmentLayers";

import {imageUrl,names,palettes,useCoverCatalog,usePreview} from "../services/coverCatalog";
import {useMapDates, type MapDates} from "../hooks/useMapDates";
import coverClasses from "../services/landCoverClasses.json";

import {nearbyEnvironment} from "../services/nearbyEnvironment";

function Measurements({values}:{values:Record<string,unknown>}){
  return <dl className="details-list">{Object.entries(values).filter(([,v])=>
    typeof v==="number"?Number.isFinite(v):typeof v==="string" && v.trim().length>0
  ).map(([name,v])=>{
    const label=name.replaceAll("_"," ");
    const cover=name==="landcover_pre_event_class"?coverClasses.find(c=>c.code===Number(v)):undefined;
    return <div key={name}><dt>{label}</dt><dd>{cover?.name ?? (typeof v==="number"?v.toLocaleString("en-MY",{maximumSignificantDigits:5}):String(v))}</dd></div>;
  })}</dl>;
}
export default function Explorer() {
  const { data } = useData();

  const params=new URLSearchParams(location.search);
  const [enabled,setEnabled]=useState<string[]>(params.get("factor")?[params.get("factor")!]:[]);
  const referenceField=enabled.at(-1);
  const [dates,setDates]=useState<Record<string,string>>({[params.get("factor")??""]:params.get("date")??""});
  const mapDates=useMapDates();
  const [renderedMaps,setRenderedMaps]=useState<MapDates>({});
  const dateFor=(key:string)=>dates[key]||Object.keys(mapDates[key]??{}).sort().at(-1)||"";
  const dynamic=referenceField?mapDates[referenceField]:undefined;
  const mapMeta=referenceField?Object.values(renderedMaps[referenceField]??{})[0]:undefined;
  const {years,errors:coverErrors}=useCoverCatalog();
  const product=years.dynamic.length?"dynamic":"glc";
  const latest=years[product].at(-1);
  const cover=usePreview(product,enabled.includes("cover")?latest:undefined,"Whole Malaysia");
  const [national, setNational] = useState(!isDemo);
  const [viewport, setViewport] = useState<MapViewport | null>(null);
  const [nationalCell, setNationalCell] = useState<StaticAssessment["features"][number] | null>(null);
  const [basemap, setBasemap] = useState("Light"),
    [opacity, setOpacity] = useState(0.65),
    [zones, setZones] = useState(isDemo),
    [records, setRecords] = useState(true),
    [panel, setPanel] = useState(true),
    [place, setPlace] = useState(places[0]),
    [selection, setSelection] = useState<Selection | null>(null),
    [search, setSearch] = useState("");
  const [opacities,setOpacities]=useState<Record<string,number>>({});
  const slider=(key:string,label:string)=><label className="range-label">Opacity <span>{Math.round((opacities[key]??(key==="inventory"?1:.85))*100)}%</span><input aria-label={label+" opacity"} type="range" min="0" max="1" step=".05" value={opacities[key]??(key==="inventory"?1:.85)} onChange={e=>setOpacities({...opacities,[key]:Number(e.target.value)})}/></label>;
  const dynamicNames:Record<string,string>={rainfall:"Rainfall",moisture:"Surface soil moisture",runoff:"Surface runoff"};
  const available=isDemo?[]:[...environmentLayers,...Object.keys(mapDates).map(key=>{
    const shown=Object.entries(renderedMaps[key]??{})[0];
    const meta=shown?.[1];
    return ({
    key,name:dynamicNames[key],group:"Dynamic conditions",range:"0–"+(meta?.maximum??"")+"+",unit:meta?.unit??"",
    source:[meta?.source,shown?shown[0]+" UTC":"Loading validated raster pair",...(meta?.status??[]),meta?.refresh?.state,meta?.generatedAt?"Raster generated "+meta.generatedAt:undefined].filter(Boolean).join(" · "),
    colors:meta?.colors.join(",")??"",description:"Daily regional grid at approximately 10 km. Darker colours indicate higher values."
  })})];
  const chosen=available.find(l=>l.key===referenceField);
  const themeLabel=basemap==="Light"?"Switch to dark basemap":"Switch to light basemap";
  const locations = useMemo(() => {
    const choices = new Map(places.map((place) => [place.name, place]));
    for (const record of data?.incidents ?? []) {
      if (!record.coordinates || record.demo) continue;
      for (const name of [record.state, `${record.district}, ${record.state}`, `${record.locality}, ${record.state}`]) {
        if (!name || name.toLowerCase().includes("unknown") || choices.has(name)) continue;
        choices.set(name, { name, center: record.coordinates, zoom: name === record.state ? 8 : 10 });
      }
    }
    return [...choices.values()];
  }, [data?.incidents]);
  const searchResults = search.trim()
    ? locations.filter((p) => p.name.toLowerCase().includes(search.trim().toLowerCase())).slice(0, 8)
    : [];
  const researchParams = new URLSearchParams(window.location.search);
  const researchEnabled = import.meta.env.DEV && !isDemo;
  const researchPreview = researchEnabled && researchParams.get("preview") === "temporal";
  const requestedDate = researchParams.get("assessment") ?? "";
  const researchDate = /^\d{4}-\d{2}-\d{2}$/.test(requestedDate) ? requestedDate : "";
  const [researchOptions, setResearchOptions] = useState<string[]>([]);
  useEffect(() => {
    if (!researchEnabled) return;
    const controller = new AbortController();
    void Promise.allSettled(["latest", "2023-01-01"].map(async (option) => {
      await apiGet(`/api/national-static/10000/coverage?preview=true${option === "latest" ? "" : `&assessment=${option}`}`, controller.signal);
      return option;
    })).then(results => {
      if (!controller.signal.aborted) setResearchOptions(results.flatMap(r => r.status === "fulfilled" ? [r.value] : []));
    });
    return () => controller.abort();
  }, [researchEnabled]);
  const nationwide = useNationalAssessment(!isDemo, national, viewport, researchPreview, researchDate);
  const assessment = nationwide.assessment;
  const [nearby,setNearby]=useState<Awaited<ReturnType<typeof nearbyEnvironment>>>();
  const [sampleError,setSampleError]=useState(false);
  const [cellError,setCellError]=useState(false);
  const selectedCellId = selection?.assessmentCellId;
  const selectedTile = selection?.tileId;
  useEffect(() => {
    setNationalCell(null);
    setCellError(false);
    if (!national || !selectedCellId || !selectedTile) return;
    const controller = new AbortController();
    apiGet<StaticAssessment["features"][number]>(
      `/api/national-static/${nationwide.resolution}/tiles/${selectedTile}/cells/${selectedCellId}${researchPreview ? `?preview=true&assessment=${assessment?.assessment.assessmentDate ?? researchDate}&model_version=${assessment?.assessment.modelVersion ?? ""}` : ""}`, controller.signal,
    ).then(result=>{if(!controller.signal.aborted)setNationalCell(result)}).catch(()=>{if(!controller.signal.aborted)setCellError(true)});
    return () => controller.abort();
  }, [national, selectedCellId, selectedTile, nationwide.resolution, researchPreview, researchDate, assessment?.assessment.assessmentDate, assessment?.assessment.modelVersion]);
  const cell = national && nationalCell?.id === selectedCellId ? nationalCell : null;
  useEffect(()=>{
    let current=true;
    setNearby(undefined);
    setSampleError(false);
    if(selection && !isDemo && (!national || !selectedCellId || cellError)){
      nearbyEnvironment(selection.coordinates).then(result=>{if(current)setNearby(result)})
        .catch(()=>{if(current)setSampleError(true)});
    }
    return ()=>{current=false};
  },[selection,national,selectedCellId,cellError]);
  const showsAssessment = national;
  const hasScores = Boolean(showsAssessment && assessment?.assessment.scoredCells);
  return (
    <div className="page explorer-page">
      <PageHeader
        number="02"
        title="Susceptibility Explorer"
        description="A spatial perspective on Malaysia’s terrain. Explore, inspect and question."
      />
      <DemoNote>
        {isDemo
          ? "Coloured rectangles show synthetic demonstration patches. Hollow circles indicate approximate area locators."
          : hasScores ? "The map displays relative SVM margins. These are not calibrated probabilities."
            : !showsAssessment ? "Points show historical inventory candidates."
            : "Model-generated susceptibility is unavailable."}
      </DemoNote>
      {!isDemo && <CloudRefresh assessmentDate={assessment?.assessment.assessmentDate} research={researchPreview}/>}
      <DataGate>
        <div className="map-toolbar">
          <div className="location-search">
            <Search size={16} />
            <input
              aria-label="Search Malaysian locations"
              placeholder="Find a state, district or locality…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            {search && (
              <div className="search-results">
                  {searchResults.map((p) => (
                    <button
                      key={p.name}
                      onClick={() => {
                        setPlace(p);
                        setSelection({ coordinates: p.center });
                        setSearch("");
                      }}
                    >
                      {p.name}
                    </button>
                  ))}
                {!searchResults.length && <p>No matches in the curated location index.</p>}
              </div>
            )}
          </div>

          <button onClick={() => setPlace({ ...places[0] })}>Reset view</button>
          <button
            className={panel ? "active" : ""}
            aria-expanded={panel}
            onClick={() => setPanel(!panel)}
          >
            <Layers size={16} /> Layers
          </button>
        </div>
        <div className="explorer-workspace">
          <button className="map-theme-toggle" aria-label={themeLabel} title={themeLabel} onClick={()=>setBasemap(basemap==="Light"?"Dark":"Light")}>{basemap==="Light"?<Moon size={17}/>:<Sun size={17}/>}</button>
          <TerrainMap
            incidents={data?.incidents ?? []}
            basemap={basemap}
            opacity={opacity}
            showZones={zones}
            showRecords={records}
            place={place}
            onSelect={setSelection}
            assessment={showsAssessment ? assessment : null}
            onViewport={setViewport}
            inventoryOpacity={opacities.inventory??1}
            onEnvironmentalReady={layers=>{
              const next:MapDates={};
              for(const {field,version} of layers){
                const match=/^(rainfall|moisture|runoff)-(\d{4}-\d{2}-\d{2})$/.exec(field);
                if(match){const [,key,day]=match;const meta=mapDates[key]?.[day];if(meta?.version===version)next[key]={[day]:meta};}
              }
              setRenderedMaps(old=>JSON.stringify(old)===JSON.stringify(next)?old:next);
            }}
            environmentalLayers={enabled.flatMap<EnvironmentalLayer>(key=>{
              if(!available.some(l=>l.key===key))return [];
              const opacity=opacities[key]??.85;
              if(key==="cover")return cover?.meta&&latest?[{field:key,opacity,image:imageUrl(product,latest,"Whole Malaysia"),coordinates:cover.meta.coordinates}]:[];
              if(mapDates[key]&&!mapDates[key][dateFor(key)])return [];
              return [{field:mapDates[key]?key+"-"+dateFor(key):key,opacity,version:mapDates[key]?.[dateFor(key)]?.version}];
            })}
          />
          {panel && (
            <aside className="layer-panel">
              <div className="panel-title">
                <h3>
                  <SlidersHorizontal size={14} /> Map layers
                </h3>
                <button
                  className="icon-button"
                  aria-label="Close layer panel"
                  onClick={() => setPanel(false)}
                >
                  <X size={15} />
                </button>
              </div>
              <h4>Model assessment</h4>
              {(researchOptions.length > 0 || researchPreview) && <label>Assessment
                <select value={researchPreview ? researchDate || "latest" : "static"} onChange={event => {
                  const url = new URL(window.location.href);
                  url.searchParams.delete("preview");
                  url.searchParams.delete("assessment");
                  if (event.target.value !== "static") url.searchParams.set("preview", "temporal");
                  if (event.target.value === "2023-01-01") url.searchParams.set("assessment", event.target.value);
                  window.location.assign(url.href);
                }}>
                  <option value="static">Static susceptibility</option>
                  {researchOptions.includes("2023-01-01") && <option value="2023-01-01">Historical temporal susceptibility</option>}
                  {researchOptions.includes("latest") && <option value="latest">Latest temporal susceptibility</option>}
                </select>
              </label>}
              <label className="check-row">
                <input
                  type="checkbox"
                  checked={isDemo ? zones : national}
                  disabled={!isDemo && !nationwide.available}
                  onChange={(e) => {
                    if (isDemo) setZones(e.target.checked);
                    else setNational(e.target.checked);
                    setSelection(null);
                  }}
                />
                {isDemo ? "Synthetic patches" : "Malaysia susceptibility"}
              </label>
              {(isDemo?zones:national)&&<label className="range-label">
                Opacity <span>{Math.round(opacity * 100)}%</span>
                <input
                  aria-label="Susceptibility opacity"
                  disabled={isDemo ? !zones : !national || !nationwide.available}
                  type="range"
                  min="0"
                  max="1"
                  step=".05"
                  value={opacity}
                  onChange={(e) => setOpacity(+e.target.value)}
                />
              </label>}
              <h4>Historical landslides</h4>
              <label className="check-row">
                <input
                  type="checkbox"
                  checked={records}
                  onChange={(e) => setRecords(e.target.checked)}
                />
                {isDemo ? "Demonstration records" : "Malaysia inventory (historical candidates)"}
              </label>
              {records&&slider("inventory","Inventory")}
              {available.length>0 && <h4>Environmental overlays</h4>}
              {[...new Set(available.map(l=>l.group))].map(group=><details key={group} open={available.some(l=>l.group===group&&enabled.includes(l.key))||undefined}><summary>{group}</summary>{available.filter(l=>l.group===group).map(l=><div key={l.key}>
                <label className="check-row"><input type="checkbox" checked={enabled.includes(l.key)} onChange={e=>{setEnabled(e.target.checked?[...enabled,l.key]:enabled.filter(k=>k!==l.key));setSelection(null)}}/>{l.name}</label>
                {enabled.includes(l.key)&&<>{slider(l.key,l.name)}{mapDates[l.key]&&<label>Observation date (UTC)<select value={dates[l.key]??""} onChange={e=>setDates({...dates,[l.key]:e.target.value})}><option value="">Latest available</option>{Object.keys(mapDates[l.key]).sort().reverse().map(day=><option key={day} value={day}>{day}</option>)}</select></label>}</>}</div>)}</details>)}
            </aside>
          )}
          {selection && (
            <aside className="inspection-panel">
              <div className="panel-title">
                <span className="eyebrow">LOCATION INSPECTION</span>
                <button
                  className="icon-button"
                  aria-label="Close location details"
                  onClick={() => setSelection(null)}
                >
                  <X size={16} />
                </button>
              </div>
              <h2>{selection.incident?.title ?? (selection.clusterCount ? selection.clusterCount+" inventory records" : cell ? "Assessment cell" : "Selected location")}</h2>
              <p className="coordinates">
                {selection.coordinates[1].toFixed(5)}° N,{" "}
                {selection.coordinates[0].toFixed(5)}° E
              </p>
              {selection.incident && <p><span className="tag">{kindLabels[selection.incident.kind]}</span> <Link className="text-link" to={"/incidents?id="+selection.incident.id}>Read record and evidence ↗</Link></p>}
              {cell ? <>
                <p>{cell.properties.score!==null ? susceptibilityLevel(cell.properties.score)+" · SVM margin "+cell.properties.score.toFixed(4) : "supportStatus" in cell.properties && cell.properties.supportStatus === "severe_ood" ? "Not assessed · environmental predictors exceed the model’s development support limits." : "Not assessed · incomplete environmental predictors."}</p>
                {cell.properties.score===null && cell.properties.missing.length>0 && <p className="microcopy">Inputs preventing a score · {cell.properties.missing.map(name=>name.replaceAll("_"," ")).join(", ")}</p>}
                <small>Assessment cell sample · {assessment?.assessment.assessmentDate ?? "January 2023"}</small>
                <Measurements values={cell.properties.environment}/>
              </> : isDemo ? selection.category && <p>Synthetic susceptibility · {selection.category}</p>
              : national && selectedCellId && !cellError ? <p role="status">Loading assessment cell…</p>
              : nearby ? <><p>Nearby environmental sample · {nearby.distance.toLocaleString("en-MY",{maximumSignificantDigits:2})} km from selection</p>
                <small>January 2023 assessment grid · measurements at the sample location</small>
                <Measurements values={nearby.values}/>
              </> : <p role="status">{sampleError?"Environmental samples could not be loaded.":nearby===undefined?"Checking environmental coverage…":"No published environmental sample within the supported Malaysian land area at this location."}</p>}
            </aside>
          )}
          {chosen && <details key={chosen.key} open className="environment-legend"><summary>{chosen.group} · {chosen.name}</summary>
            {dynamic && !mapMeta?<p>No spatial export for this UTC day.</p>:<>{chosen.key==="cover"?<details><summary>Class colours</summary>{palettes[product].map(c=><div key={c.code} className="cover-class"><i style={{background:c.color}}/>{c.code} · {c.name}</div>)}</details>:<><div className="layer-gradient" style={{background:"linear-gradient(to right,"+chosen.colors+")"}}/>
            <strong>{chosen.range} {chosen.unit}</strong></>}{chosen.key==="cover"?<><p>Latest available land cover provides context for the surrounding terrain. <Link to="/analytics?factor=cover">Compare years in Environmental Analytics.</Link></p><small>{latest?names[product]+" · "+latest.year+(latest.ytd?" year to date through "+latest.through:" annual reference"):"Checking processed maps…"}</small>{(cover?.error||coverErrors.dynamic)&&<p>{cover?.error||coverErrors.dynamic}</p>}</>:<><p>{chosen.description}</p><small>{chosen.source}</small></>}</>}
          </details>}
        </div>
        <div className="map-legend">
          <span className="eyebrow">
            {zones ? "SYNTHETIC SUSCEPTIBILITY" : isDemo ? "SYNTHETIC PATCHES HIDDEN" : hasScores ? "RELATIVE SUSCEPTIBILITY" : national ? "SUSCEPTIBILITY UNAVAILABLE" : "MAP LEGEND"}
          </span>
          {showsAssessment && assessment && (
            <>
              <div className="legend-scale">
                {Object.entries(susceptibilityColors)
                  .filter(([level]) => hasScores || level === "Unscored")
                  .map(([level, color]) => (
                    <div key={level}><span style={{ background: color }} />{researchPreview && level === "Unscored" ? "Not assessed" : level}</div>
                  ))}
              </div>
              <p className="legend-summary">
                {national && (nationwide.resolution === 500 ? "500 m detail · " : "10 km overview · ")}
                {assessment.assessment.scoredCells.toLocaleString("en-MY")} of {assessment.assessment.totalCells.toLocaleString("en-MY")} cells {researchPreview ? "supported" : "scored"} · {assessment.assessment.assessmentDate}
              </p>
              {researchPreview && <p className="legend-summary">Local temporal research preview · 26-feature model · national publication threshold unmet.</p>}
              {researchPreview && <p className="legend-summary">
                Model {assessment.assessment.modelVersion} · severe OOD {nationwide.displayedCoverage?.severeOODCells ?? "unavailable"} · incomplete {nationwide.displayedCoverage?.incompleteCells ?? "unavailable"} · not assessed {nationwide.displayedCoverage?.notAssessedCells ?? "unavailable"}.
                {" "}Susceptibility refresh: {nationwide.refreshStatus?.state ?? "not recorded"}.
                {nationwide.refreshStatus?.attemptedAt && <> Last attempt {new Date(nationwide.refreshStatus.attemptedAt).toLocaleString("en-MY", {timeZone: "Asia/Kuala_Lumpur"})} MYT.</>}
                {nationwide.refreshStatus?.lastSuccessfulGeneration && <> Last generation {new Date(nationwide.refreshStatus.lastSuccessfulGeneration).toLocaleString("en-MY", {timeZone: "Asia/Kuala_Lumpur"})} MYT.</>}
              </p>}
              {hasScores && <p className="legend-summary">Moderate means the model score is close to its cutoff of zero ({"\u2212"}{moderateMargin} to +{moderateMargin}). The score is a relative margin, not a probability.</p>}
            </>
          )}
          {zones && (
            <div className="legend-scale">
              {categoryScale.map((c) => (
                <div key={c.name}>
                  <span style={{ background: c.color }} />
                  {c.name}
                </div>
              ))}
            </div>
          )}
          {records && <div className="record-legend">
            <span>● {isDemo ? "Sample point" : "Candidate point"}</span>
            {isDemo && <span>◯ Approximate area</span>}
            <span>◉ Record cluster</span>
          </div>}
        </div>
        <div className="map-bottom">
          <span>
            Country outlines: Natural Earth · basemap attribution on map
          </span>
          <span>
            {isDemo ? "Demonstration fixtures" : "Curated historical inventory"} · {researchPreview ? "dated research assessments available through the assessment selector; national publication threshold unmet" : "temporal comparison unavailable because only one validated susceptibility snapshot is published"}
          </span>
        </div>
      </DataGate>
    </div>
  );
}
