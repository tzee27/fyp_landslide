/** Pure normalization/verification helpers. No network or database dependencies. */
export const LOCALITIES = [
  ['hulu langat', 'Hulu Langat','Selangor','district'],
  ['ulu langat', 'Hulu Langat','Selangor','district'],
  ['kampung raja', 'Kampung Raja','Pahang','locality'],
  ['blue valley', 'Blue Valley','Pahang','locality'],
  ['cameron highlands', 'Cameron Highlands','Pahang','district'],
  ['tanah rata', 'Tanah Rata','Pahang','locality'],
  ['ringlet', 'Ringlet','Pahang','locality'],
  ['ranau', 'Ranau','Sabah','district'],
  ['kundasang', 'Kundasang','Sabah','locality'],
  ['tanjung bungah', 'Tanjung Bungah','Pulau Pinang','locality'],
  ['kinta','Kinta','Perak','district'],
  ['gombak','Gombak','Selangor','district'],
];
const TERMS = /\b(landslide|landslides|landslip|landslips|slope collapse|mudslide|mudslides|tanah runtuh|gelongsoran tanah)\b/i;
export function classifyLocation(text = '') {
  const t=String(text).toLowerCase();
  const matches=LOCALITIES.filter(([needle])=>t.includes(needle));
  const chosen=matches.find(m=>m[3]==='locality') || matches[0];
  return chosen? {locality:chosen[1],state:chosen[2],location_precision:chosen[3]} : {locality:null,state:null,location_precision:'unknown'};
}
export function isLandslide(text=''){return TERMS.test(String(text));}
export function normalizeDate(v) {
  if(!v) return null;
  const s=String(v).trim();
  if(/^\d{4}-\d{2}-\d{2}$/.test(s)) return Number.isFinite(Date.parse(s+'T00:00:00Z'))?s:null;
  const parsed=Date.parse(s); return Number.isFinite(parsed)? new Date(parsed).toISOString().slice(0,10):null;
}
export function normalizeUrl(v){ try{const u=new URL(v); if(!['http:','https:'].includes(u.protocol))return null;u.hash=''; for(const p of ['utm_source','utm_medium','utm_campaign','fbclid','gclid'])u.searchParams.delete(p);return u.toString();}catch{return null;} }
export function incomingReport(input) {
  const title=String(input.title||'').slice(0,450), description=String(input.description||'').slice(0,3500);
  const url=normalizeUrl(input.url);if(!url) return null;
  if(!isLandslide(title+' '+description)) return null;
  const loc=classifyLocation(title+' '+description);
  const source=String(input.source||'UNKNOWN').slice(0,50);
  const report_date=normalizeDate(input.report_date);
  const occurrence_date=input.occurrence_date_confirmed===true ? normalizeDate(input.occurrence_date):null;
  const hasCoord=Number.isFinite(Number(input.latitude))&&Number.isFinite(Number(input.longitude))&&input.latitude!==null&&input.longitude!==null;
  const exact=source==='COOLR'&&hasCoord&&input.source_site_coordinates===true;
  return {
    source, source_id:String(input.source_id||url).slice(0,300),url,title,description,
    report_date,occurrence_date,locality:loc.locality,state:loc.state,
    latitude:exact?Number(input.latitude):null,longitude:exact?Number(input.longitude):null,
    location_precision:exact?'reported_point':loc.location_precision,
    verification_status:input.mock===true?'MOCK_TEST_ONLY':(source==='COOLR'?'SOURCE_REPORTED_POINT':'AREA_REPORT_UNVERIFIED'),
    mock:input.mock===true?1:0,
    // Never automatically mark as ML-ready: requires a separate trained analyst review.
    ml_eligible:0,
  };
}
export function possibleOverlap(a,b){
 if(a.source===b.source && a.source_id===b.source_id)return 'SAME_SOURCE_ID';
 if(a.occurrence_date && b.occurrence_date && a.occurrence_date===b.occurrence_date && a.locality && a.locality===b.locality)return 'REVIEW_SAME_DATE_LOCALITY';
 if(a.locality && b.locality && a.locality===b.locality && a.report_date && b.report_date && Math.abs(Date.parse(a.report_date)-Date.parse(b.report_date))<=14*86400000)return 'REVIEW_NEARBY_REPORTS';
 return null;
}
export async function sha(input){ const bytes=new TextEncoder().encode(input);const dig=await crypto.subtle.digest('SHA-256',bytes);return [...new Uint8Array(dig)].map(v=>v.toString(16).padStart(2,'0')).join(''); }
export async function fingerprint(r){return sha(JSON.stringify([r.title,r.description,r.report_date,r.occurrence_date,r.locality,r.state,r.latitude,r.longitude,r.location_precision]));}
