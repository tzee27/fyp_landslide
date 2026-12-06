import {CloudRefresh} from "../components/CloudRefresh";
import {useEffect,useState} from "react";
import {Area,Bar,CartesianGrid,Cell,ComposedChart,Line,ResponsiveContainer,Tooltip,XAxis,YAxis} from "recharts";
import coverClasses from "../services/landCoverClasses.json";
import {Link} from "react-router-dom";
import {PageHeader} from "../components/Common";
import {LandCoverAnalytics} from "../components/LandCoverAnalytics";
import {apiBase,apiGet} from "../services/api";
import {useMapDates} from "../hooks/useMapDates";

const dynamic={
  rainfall:{name:"Rainfall",color:"#ae604a",meaning:"Rain entering the ground can increase pore pressure on a slope."},
  moisture:{name:"Soil moisture",color:"#357970",meaning:"Water content in the upper 7 cm describes how wet the surface soil was."},
  runoff:{name:"Surface runoff",color:"#577b99",meaning:"Surface flow can concentrate along drainage paths and contribute to erosion."}
};
type Factor=keyof typeof dynamic;
const references:Record<string,[string,string,string]>={
  elevation:["Elevation","m","SRTM elevation describes the terrain height at sampled locations."],
  slope:["Slope","\u00b0","Slope steepness influences the downslope component of gravity."],
  wetness:["Topographic Wetness Index (TWI)","index","This terrain index describes the tendency for water to accumulate."],
  soil:["Soil composition","%","Texture influences how readily water enters and drains through surface soil."],
  road:["Road distance","m","Pinned January 2022 nearest-line distance; not current road conditions."],
  waterway:["Waterway distance","m","Pinned January 2022 nearest-line distance."],
  ndvi:["Reference NDVI","index","Annual pre-reference vegetation composite."],
  landcover:["Land-cover composition","class code","GLC_FCS30D category counts at sampled points. Contextual information only, not a predictor of the final temporal model."]
};
type Source={product:string;unit:string;first:string;last:string;latest:Record<string,string>;sourceTimestamp:string;recentDays?:Record<string,{slots:number;exact:boolean}>};
type Catalog={refreshMode?:"cloud"|"local";regions:string[];sources:Record<string,Source>;refreshedAt:string;lastRefresh:string|null;refresh:{state:string;updated:string;detail:string}|null};
type Summary={value:number|null;min:number|null;max:number|null;count:number;expected:number;coverage:number|null;peakDate:string|null};
type Results={chart:(Summary&{date:string;through:string})[];resolution:string;summary:Summary;missing:string[];belowCoverage:number;uncached:number;comparison:(Summary&{name:string})[];previous:number|null;stages:string[];job:{state:string;cursor:string;detail:string}|null;refreshedAt:string};
type Range={start:string;end:string};
const root="/api/environmental-analytics";
const number=(v:number|null|undefined)=>v==null?"Unavailable":v.toLocaleString("en-MY",{maximumFractionDigits:4});
const offset=(day:string,n:number)=>new Date(Date.parse(day)+86400000*n).toISOString().slice(0,10);
const localTime=(stamp:string)=>new Date(stamp).toLocaleString("en-MY",{timeZone:"Asia/Kuala_Lumpur"});
const colors=["#6e8997","#b48352","#8b7c9b","#629290","#7887a6","#b27f72"];

export default function Analytics(){
  const [catalog,setCatalog]=useState<Catalog>(),[error,setError]=useState("");
  const [reference,setReference]=useState("elevation"),[showReference,setShowReference]=useState(false);
  const [sourceChoice,setSourceChoice]=useState("latest");
  const [choice,setChoice]=useState(new URLSearchParams(location.search).get("factor")==="cover"?"cover":"rainfall"),[region,setRegion]=useState("Whole Malaysia");
  useEffect(()=>{
    const c=new AbortController();
    const load=()=>apiGet<Catalog>(root+"/catalog",c.signal).then(x=>{setCatalog(x);setError("")}).catch(e=>{if(!c.signal.aborted)setError(e.message)});
    void load();const timer=setInterval(load,30000);
    return ()=>{c.abort();clearInterval(timer)};
  },[]);
  const hourlyKey=choice+"_hourly";
  const useHourly=Boolean(catalog?.sources[hourlyKey]) && (sourceChoice==="hourly" || (sourceChoice==="latest" && (catalog?.sources[hourlyKey]?.latest[region]??"")>(catalog?.sources[choice]?.latest[region]??"")));
  const series=useHourly?hourlyKey:choice;
  return <div className="page environmental-page"><PageHeader number="03" title="Environmental Analytics" description="Explore environmental conditions across Malaysia’s slopes."/>
    <div className="filterbar"><label>Environmental factor<select value={choice} onChange={e=>{setChoice(e.target.value);setSourceChoice("latest")}}>
      {Object.entries(dynamic).map(([k,d])=><option key={k} value={k}>{d.name}</option>)}<option value="cover">Land-cover composition and change</option>
      </select></label>
      <label>Geography<select value={region} onChange={e=>setRegion(e.target.value)}>{(catalog?.regions??[region]).map(s=><option key={s}>{s}</option>)}</select></label>
      {(choice==="moisture"||choice==="runoff")&&<label>Observation source<select value={sourceChoice} onChange={e=>setSourceChoice(e.target.value)}>
        <option value="latest">Latest eligible observations</option><option value="daily">ERA5-Land daily observations</option>
        {catalog?.sources[hourlyKey]&&<option value="hourly">ERA5-Land hourly-derived daily</option>}</select></label>}</div>
    {error && <p role="alert">{error}</p>}
    {choice==="cover"?<LandCoverAnalytics region={region}/>:catalog?<WeatherView key={series} series={series} factor={choice as Factor} region={region} catalog={catalog}/>:!error&&<p role="status">Loading source availability…</p>}
    <details className="state-board" onToggle={e=>setShowReference(e.currentTarget.open)}><summary>Static Reference</summary>{showReference && <><label>Reference factor <select value={reference} onChange={e=>setReference(e.target.value)}>{Object.entries(references).map(([key,[label]])=><option key={key} value={key}>{label}</option>)}</select></label><ReferenceView key={region+reference} region={region} factor={reference}/></>}</details>
    <CloudRefresh environmental={{region,sources:catalog?(choice==='cover'?Object.entries(catalog.sources).filter(([key])=>['rainfall','moisture','runoff'].includes(key)).map(([,source])=>source):catalog.sources[series]?[catalog.sources[series]]:[]):[],refreshedAt:catalog?.refreshedAt,lastRefresh:catalog?.lastRefresh,refreshMode:catalog?.refreshMode,refresh:catalog?.refresh}}/>
  </div>;
}

function WeatherView({factor,series,region,catalog}:{factor:Factor;series:string;region:string;catalog:Catalog}){
  const source=catalog.sources[series],info=dynamic[factor],latest=source.latest[region]??source.last;
  const [custom,setCustom]=useState<Range|null>(null);
  const start=custom?.start??latest,end=custom?.end??latest;
  const [draft,setDraft]=useState<Range>({start,end}),[result,setResult]=useState<Results>();
  const [error,setError]=useState(""),[retry,setRetry]=useState(0);
  const maps=useMapDates();
  useEffect(()=>setDraft({start,end}),[start,end]);
  useEffect(()=>{
    const c=new AbortController();
    let timer:ReturnType<typeof setTimeout>;
    const query=new URLSearchParams({factor:series,start,end});
    const read=()=>apiGet<Results>(root+"/range?"+query+"&region="+encodeURIComponent(region),c.signal);
    async function load(){
      try{
        let report=await read();
        if(c.signal.aborted)return;
        setResult(report);
        if(report.missing.length || report.comparison.some(row=>row.value===null)){
          const response=await fetch(apiBase+root+"/retrieve?"+query,{method:"POST",signal:c.signal});
          if(!response.ok)throw Error("Could not queue the selected dates.");
          report=await read();
        }
        while(!c.signal.aborted){
          setResult(report);
          if(report.job?.state!=="running" && report.job?.state!=="queued")break;
          await new Promise<void>(resolve=>{
            const done=()=>{clearTimeout(timer);c.signal.removeEventListener("abort",done);resolve()};
            timer=setTimeout(done,4000);c.signal.addEventListener("abort",done,{once:true});
          });
          if(!c.signal.aborted)report=await read();
        }
      }catch(e){if(!c.signal.aborted)setError(e instanceof Error?e.message:"Retrieval failed.")}
    }
    setError("");setResult(undefined);void load();
    return ()=>{c.abort();clearTimeout(timer)};
  },[series,region,start,end,retry,catalog.refreshedAt]);
    const pick=(months:number)=>{
    let first=offset(latest,-6);
    if(months){
      const after=new Date(offset(latest,1)),day=after.getUTCDate();
      after.setUTCDate(1);after.setUTCMonth(after.getUTCMonth()-months);
      const lastDay=new Date(Date.UTC(after.getUTCFullYear(),after.getUTCMonth()+1,0)).getUTCDate();
      after.setUTCDate(Math.min(day,lastDay));first=after.toISOString().slice(0,10);
    }
    setCustom({start:first<source.first?source.first:first,end:latest});
  };
  const sum=result?.summary,water=factor==="moisture",unit=source.unit;
  const measurementAxis = `${info.name} (${unit})`;
  const complete=result?.comparison.filter(x=>x.value!==null)??[];
  const missing=result?.comparison.filter(x=>x.value===null)??[];
  const job=result?.job;
  const direction=result?.chart.filter(x=>x.value!==null)??[];
  return <><form className="filterbar date-controls" onSubmit={e=>{e.preventDefault();setCustom({...draft})}}>
    <label>From date (UTC)<input required type="date" min={source.first} max={draft.end||source.last} value={draft.start} onChange={e=>setDraft({...draft,start:e.target.value})}/></label>
    <label>Through date (UTC)<input required type="date" min={draft.start||source.first} max={source.last} value={draft.end} onChange={e=>setDraft({...draft,end:e.target.value})}/></label>
    <button type="submit">Apply range</button><div className="range-presets">{[[0,"Past week"],[1,"Past month"],[12,"Past year"]].map(([n,label])=><button type="button" key={n} onClick={()=>pick(+n)}>{label}</button>)}</div></form>
    <p className="microcopy">Earliest source date · {source.first} UTC. Latest selectable day · {source.last} UTC. Historical days are retrieved on demand.</p>
    {factor==="rainfall" && source.recentDays && <details><summary>Recent IMERG coverage · latest eligible day in {region}: {source.latest[region]??"unavailable"}</summary>
      <p>Daily totals require 48 distinct half-hour slots from midnight through 23:30 UTC and at least 95% regional coverage.</p>
      <ul>{Object.entries(source.recentDays).reverse().map(([day,v])=><li key={day}>{day} UTC · {v.slots}/48 half-hours · {v.exact?"timestamp check passed":"incomplete or irregular"}</li>)}</ul></details>}
    {series.endsWith("_hourly")&&<details><summary>Recent ERA5-Land hourly coverage</summary>
      <ul>{Object.entries(source.recentDays??{}).reverse().map(([day,v])=><li key={day}>{day} UTC · {v.slots}/24 hourly records · {v.exact?"timestamp check passed":"incomplete or irregular"}</li>)}</ul></details>}
    {error&&<p role="alert">{error} <button onClick={()=>setRetry(n=>n+1)}>Retry</button></p>}
    {!result&&!error&&<p role="status">Checking cached observations…</p>}
    {result&&sum&&<>
    {job && ["running","queued","error"].includes(job.state)&&<p role="status">{job.detail||"Historical retrieval "+job.state+" · next UTC day "+job.cursor}{job.state==="error"&&<button onClick={()=>setRetry(n=>n+1)}>Retry retrieval</button>}</p>}
    <p className="microcopy">Latest complete observation in {region}: {source.latest[region]?new Date(source.latest[region]).toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'})+' UTC':'Unavailable'}{result.stages.length>0&&' - '+result.stages.join(', ')}</p>
    <div className="analysis-layout"><section><h2>{info.name} in {region}</h2><p>{source.product}{series.endsWith("_hourly") && (water?" · daily mean of 24 hourly observations":" · sum of 24 hourly increments ending 01:00 through the following 00:00 UTC")}</p><p>{start} — {end} UTC · {result.resolution} · {unit}</p>
      <div className="analysis-metrics"><div><small>{water?"Mean water content":"Cumulative depth"}</small><strong>{number(sum.value)} {sum.value!==null&&unit}</strong></div>
      {water&&<div><small>Daily minimum</small><strong>{number(sum.min)}</strong></div>}<div><small>Daily maximum</small><strong>{number(sum.max)} {sum.max!==null&&unit}</strong></div><div><small>Eligible days</small><strong>{sum.count} / {sum.expected}</strong></div></div>
      {result.chart.some(x=>x.value!==null)?<ResponsiveContainer width="100%" height={340}><ComposedChart data={result.chart} margin={{left:12,right:16,bottom:24}}>
        <CartesianGrid vertical={false} stroke="#dfded4" strokeDasharray="3 5"/>
        <XAxis dataKey="date" minTickGap={35} tick={{fontSize:12}} height={46} label={{value:"Observation period (UTC)",position:"insideBottom",offset:0}}/>
        <YAxis width={86} tick={{fontSize:12}} label={{value:measurementAxis,angle:-90,position:"insideLeft"}}/>
        <Tooltip labelFormatter={(label,items)=>String(label)+" – "+(items[0]?.payload.through??label)+" UTC"} formatter={v=>number(Number(v))+" "+unit}/>
        {water?<Line dataKey="value" name={info.name} stroke={info.color} strokeWidth={3} connectNulls={false} isAnimationActive={false}/>:factor==="runoff"&&result.chart.length>20?<Area dataKey="value" name={info.name} stroke={info.color} fill="#dce7ee" connectNulls={false}/>:<Bar dataKey="value" name={info.name} fill={info.color} maxBarSize={48}/>}</ComposedChart></ResponsiveContainer>:<p>{job?.state==="running"||job?.state==="queued"?"Retrieving observations for this range…":job?.state==="error"?"Retrieval failed. Retry to resume from the last saved batch.":"No eligible observations for this region and date range."}</p>}
      {result.missing.length>0&&<details><summary>{result.missing.length} incomplete or unavailable days</summary><p >{result.belowCoverage} days below 95% spatial coverage. {result.uncached} days without a processed daily observation.</p><p className="missing-dates">{result.missing.join(", ")}</p></details>}
      {series===factor&&start===end&&maps[factor]?.[end]&&<Link to={"/explorer?factor="+factor+"&date="+end}>View this observation on the map ↗</Link>}
    </section><aside><h2>Reading This View</h2><h3>Environmental interpretation</h3><p>{info.meaning}</p><h3>Calculation</h3><p>{water?"Mean volumetric water content · θ̄ = Σθd / n":"Accumulated area-weighted depth · D = ΣDd"}. Monthly and annual values require a complete calendar period. Other intervals require all selected days.</p>
      <h3>Summary</h3><p>{sum.value!==null && ((water?"Mean soil moisture":"Cumulative "+info.name.toLowerCase())+" in "+region+" was "+number(sum.value)+" "+unit+". ")}{water&&sum.min!==null&&"Minimum daily moisture was "+number(sum.min)+" "+unit+". "}{sum.count?("Highest eligible daily value was "+number(sum.max)+" "+unit+" on "+sum.peakDate+" UTC."):"No eligible observations in this range."}
      {result.previous!==null&&sum.value!==null&&" The preceding "+sum.expected+"-day period measured "+number(result.previous)+" "+unit+"."}
      {water&&direction.length>1&&" The last displayed value is "+(direction.at(-1)!.value!>direction[0].value!?"higher than":direction.at(-1)!.value!<direction[0].value!?"lower than":"equal to")+" the first."}</p>
      <h3>Data Quality</h3><p>{sum.count} of {sum.expected} UTC days eligible in {region}, {start} through {end}. {sum.coverage!==null&&"Lowest recorded spatial coverage: "+number(100*sum.coverage)+"%. "}{source.product} · {factor==="rainfall"?"0.1° half-hourly precipitation rates integrated to mm":"approximately 11 km daily land reanalysis"}. Each daily result requires at least 95% area coverage. Regional averages can conceal local variation.</p></aside></div>
      <details className="state-board"><summary>Compare states and territories</summary><p>Ranked by {water?"mean soil moisture":"cumulative depth"} over the same {sum.expected} days. Putrajaya has no separate GAUL 2015 region.</p>
      {complete.length>0&&<ResponsiveContainer width="100%" height={70+complete.length*34}><ComposedChart layout="vertical" data={complete} margin={{left:12,right:24,bottom:14}}>
        <XAxis type="number" height={46} label={{value:measurementAxis,position:"insideBottom",offset:0}}/>
        <YAxis dataKey="name" type="category" width={176} interval={0} tick={{fontSize:12}} label={{value:"State or territory",angle:-90,position:"insideLeft"}}/>
        <Tooltip formatter={(v,_name,item)=>number(Number(v))+" "+unit+" · minimum spatial coverage "+number(100*item.payload.coverage)+"%"}/>
        <Bar dataKey="value" name={info.name} maxBarSize={19}>{complete.map(r=><Cell key={r.name} fill={r.name===region?"#324e3d":colors[catalog.regions.indexOf(r.name)%colors.length]}/>)}</Bar></ComposedChart></ResponsiveContainer>}
        {missing.length>0&&<p>Incomplete regions · {missing.map(r=>r.name).join(", ")}</p>}</details>
</>}
  </>;
}

function ReferenceView({factor,region}:{factor:string;region:string}){
  const [result,setResult]=useState<{chart:Record<string,number|string>[];date:string;n:number;missing:number;total:number;coverage:number|null;category:string;source:string;referencePeriod:string;processedAt:string|null;nativeResolution:string;sampling:string;statistics:Record<string,number>|null}>(),[error,setError]=useState("");
  const [name,unit,meaning]=references[factor];
  useEffect(()=>{const c=new AbortController();apiGet<NonNullable<typeof result>>(root+"/reference-summary?"+new URLSearchParams({factor,region}),c.signal).then(setResult).catch(e=>{if(!c.signal.aborted)setError(e.message)});return ()=>c.abort()},[factor,region]);
  if(!result)return <p role="status">{error||"Loading reference samples…"}</p>;
  const soil=factor==='soil',landcover=factor==='landcover',distance=factor==='road'||factor==='waterway';
  const horizontal=soil||landcover||distance;
  const format=(value:number)=>value.toLocaleString('en-MY',{maximumFractionDigits:Math.abs(value)>0&&Math.abs(value)<0.01?8:factor==='ndvi'||factor==='wetness'?4:2});
  const chart=soil?['clay','sand','silt'].map((key,i)=>({label:key[0].toUpperCase()+key.slice(1),value:Number(result.chart[0]?.[key]),count:result.n,percent:0,color:['#985f45','#d7b56e','#749377'][i]})):
    result.chart.map(row=>{
      const count=Number(row.count),percent=100*count/result.n;
      const category=landcover?coverClasses.find(c=>c.code===Number(row.label)):undefined;
      const lower=typeof row.lower==='number'?row.lower:undefined,upper=typeof row.upper==='number'?row.upper:undefined;
      const label=landcover?(category?.name??'Class '+row.label):lower!==undefined&&upper!==undefined?format(lower)+' - '+format(upper):lower!==undefined?'At least '+format(lower):upper!==undefined?'Below '+format(upper):String(row.label).replace(/-?\d+(?:\.\d+)?e[+-]?\d+/gi,n=>format(Number(n)));
      return {label,value:landcover?percent:count,count,percent,color:category?.color??(factor==='ndvi'?'#629290':'#b28058')};
    });
  const chartNote=soil?'Mean clay, sand and silt percentages':landcover?'Share of valid sampled points by land-cover class':distance?'Sample frequency by distance band':factor==='slope'?'Sample frequency by slope interval':'Distribution of valid sample points';
  const valueTitle=soil?'Mean soil fraction (%)':landcover?'Valid sample points (%)':'Sample count';
  const categoryTitle=soil?'Soil fraction':landcover?'GLC_FCS30D class':distance?'Distance band (m)':factor==='slope'?'Slope interval (degrees)':name+' ('+unit+')';
  const shortLabel=(value:string)=>value.length>25?value.slice(0,23)+'...':value;
  return <div className="analysis-layout reference-layout"><section><h2>{name} in {region}</h2>
    <p>{result.referencePeriod} &middot; {unit}</p><p className="microcopy">Fixed reference data &middot; assessment baseline {result.date}. Not updated by the latest-observation controls above.</p>
    {factor==='landcover'&&<p className="microcopy">Context only - excluded from the final temporal model predictors.</p>}
    <h3 className="reference-chart-title">{chartNote}</h3>
    {!result.n?<p>No measured samples in this geography.</p>:<ResponsiveContainer width="100%" height={horizontal?Math.max(360,chart.length*36+80):360}>
      <ComposedChart layout={horizontal?'vertical':'horizontal'} data={chart} barCategoryGap={horizontal||factor==='slope'?'18%':1} margin={{top:12,right:20,bottom:40,left:12}}>
        <CartesianGrid vertical={horizontal} horizontal={!horizontal} stroke="#dfded4"/>
        <XAxis type={horizontal?'number':'category'} dataKey={horizontal?undefined:'label'} domain={horizontal&&(soil||landcover)?[0,100]:undefined} allowDecimals={soil||landcover} tickFormatter={horizontal?v=>format(Number(v)):undefined} minTickGap={28} tick={{fontSize:12}} label={{value:horizontal?valueTitle:categoryTitle,position:'bottom',offset:18}}/>
        <YAxis type={horizontal?'category':'number'} dataKey={horizontal?'label':undefined} width={horizontal?155:78} interval={horizontal?0:undefined} allowDecimals={false} tickFormatter={horizontal?v=>shortLabel(String(v)):v=>format(Number(v))} tick={{fontSize:12}} label={{value:horizontal?categoryTitle:valueTitle,angle:-90,position:'insideLeft',offset:0}}/>
        <Tooltip content={({active,payload})=>{
          const row=payload?.[0]?.payload as typeof chart[number]|undefined;
          return active&&row?<div className="reference-chart-tooltip"><strong>{row.label}{!soil&&!landcover?' '+unit:''}</strong><p>{soil?'Mean soil fraction: '+format(row.value)+'%':format(row.count)+' sample points ('+format(row.percent)+'% of valid samples)'}</p>{soil&&<p>Based on {format(result.n)} complete soil samples.</p>}{landcover&&<p>Sample composition, not land-area coverage.</p>}</div>:null;
        }}/>
        <Bar dataKey="value" name={valueTitle} maxBarSize={horizontal?26:undefined}>{chart.map((row,i)=><Cell key={i} fill={row.color}/>)}</Bar>
      </ComposedChart>
    </ResponsiveContainer>}
    <div className="reference-explanation"><h3>Reading this chart</h3><p>{meaning} {result.sampling}.</p>
      <p>{result.n.toLocaleString()} valid of {result.total.toLocaleString()} points &middot; {result.missing.toLocaleString()} missing or ineligible &middot; completeness {result.coverage===null?'Unavailable':(result.coverage*100).toFixed(1)+'%'}.</p>
      <details><summary>Statistics and source details</summary>
        {result.statistics&&<dl className="details-list">{Object.entries(result.statistics).map(([key,value])=><div key={key}><dt>{key}</dt><dd>{format(value)}</dd></div>)}</dl>}
        <p>{result.source} &middot; {result.nativeResolution}</p>
        <p>Source period: {result.referencePeriod}. Reference assessment: {result.date}.</p>
        <p>Sample export processed: {result.processedAt?localTime(result.processedAt)+' MYT':'Not recorded'}. This is a processing timestamp, not a newer observation date.</p>
      </details>
    </div></section></div>;
}
