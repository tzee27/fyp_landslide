import {incomingReport} from './core.js';
const FIXTURES=[
  {source:'MOCK_ADINET',source_id:'AHA-FL-2026-000917-MYS',title:'TEST ONLY: Malaysia Flooding Landslides Storms',description:'Simulated landslide report in Hulu Langat Selangor, occurrence date unknown',report_date:'2026-10-01',url:'https://example.org/mock/adinet/917',mock:true},
  {source:'MOCK_SECOND_REPORT',source_id:'FOLLOWUP_HULU_LANGAT_TEST',title:'TEST ONLY: Landslides reported in Hulu Langat',description:'Simulated follow-up mentioning Hulu Langat in Selangor. This might describe the same disaster',report_date:'2026-09-26',url:'https://example.org/mock/news/hulu-langat',mock:true},
  {source:'MOCK_NEWS',source_id:'BERNAMA_KG_RAJA_TEST',title:'TEST ONLY: Landslide blocked road at Kampung Raja',description:'Simulated article: Jalan Besar Kampung Raja in Cameron Highlands',report_date:'2025-01-06',url:'https://example.org/mock/news/kampung-raja',mock:true}
];
async function fetchJson(url,timeout=10000){const ac=new AbortController();const timer=setTimeout(()=>ac.abort(),timeout);try{const r=await fetch(url,{headers:{'Accept':'application/json','User-Agent':'LandslideAcademicResearch/1.0'},signal:ac.signal});if(!r.ok)throw Error('HTTP '+r.status);return await r.json();}finally{clearTimeout(timer);}}
export async function collectMock(){return {records:FIXTURES.map(incomingReport).filter(Boolean),checks:[{source:'MOCK',status:'ok',count:FIXTURES.length}]};}
export async function collectGdelt() {
  // GDELT is a NEWS LEAD source, not an independently verified incident inventory.
  const query='("landslide" OR "landslides" OR "tanah runtuh") (Malaysia OR Selangor OR Pahang OR Sabah)';
  const u=new URL('https://api.gdeltproject.org/api/v2/doc/doc');
  for(const [k,v] of Object.entries({query,mode:'artlist',format:'json',timespan:'7d',maxrecords:'20',sort:'datedesc'}))u.searchParams.set(k,v);
  const j=await fetchJson(u.toString(),12000);
  const articles=Array.isArray(j.articles)?j.articles:[];
  return articles.map(a=>incomingReport({source:'GDELT_NEWS_LEAD',source_id:a.url,url:a.url,title:a.title,description:a.title,report_date:a.seendate})).filter(Boolean);
}
export async function collectCoolr(){
 // Three Malaysia bounding boxes, not country clipping: every result requires Malaysian geographic QC.
 const endpoint='https://gis.earthdata.nasa.gov/portal/rest/services/Landslides/COOLR_Reports_Points/FeatureServer/0/query';
 const params=new URLSearchParams({f:'json',where:"country_name='Malaysia'",orderByFields:'event_date DESC,objectid DESC',resultRecordCount:'8',returnGeometry:'true',outSR:'4326',outFields:'objectid,event_id,event_date,event_title,event_description,country_name'});
 const batch=await fetchJson(endpoint+'?'+params,20000);
 if(batch.error||!Array.isArray(batch.features))throw Error('COOLR query unavailable');
 return batch.features.flatMap(({attributes:a,geometry:g})=>{
   if(a.country_name!=='Malaysia'||!Number.isFinite(g?.x)||!Number.isFinite(g?.y)||!a.objectid)return [];
   const day=Number.isFinite(a.event_date)?new Date(a.event_date).toISOString().slice(0,10):null;
   const record=incomingReport({source:'COOLR',source_id:String(a.objectid),url:endpoint.replace('/query','/'+a.objectid),
     title:a.event_title||'Malaysia landslide report',description:'NASA COOLR landslide catalogue. '+(a.event_description||''),
     occurrence_date:day,occurrence_date_confirmed:!!day,latitude:g.y,longitude:g.x,source_site_coordinates:true});
   return record?[record]:[];
 });
}
export async function collectConfigured(env){
 if(env.MOCK_MODE!=='false')return collectMock();
 const records=[],checks=[];
 for(const [name,enabled,fn] of [['GDELT',env.ENABLE_GDELT==='true',collectGdelt],['COOLR',env.ENABLE_COOLR==='true',collectCoolr]]){
  if(!enabled){checks.push({source:name,status:'disabled',count:0});continue;}
  try{const batch=await fn();records.push(...batch);checks.push({source:name,status:'ok',count:batch.length});}
  catch(e){checks.push({source:name,status:'error',count:0,error:String(e).slice(0,300)});}
 }
 return {records,checks};
}
