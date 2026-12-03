import type { DashboardPayload, Prediction } from "../types";
import { incidents, sources } from "../mocks/data";
export const apiBase = import.meta.env.VITE_API_BASE_URL?.replace(/[/]$/, "") ?? "";
export const isDemo = import.meta.env.VITE_DATA_MODE === "demo";
export function cleanArticleUrl(value:string):string {
  try {
    const url=new URL(value), ids=url.searchParams.getAll('id');
    if(['http:','https:'].includes(url.protocol)&&!url.username&&!url.password&&
      (url.hostname==='bernama.com'||url.hostname.endsWith('.bernama.com'))&&
      url.pathname.endsWith('/news.php')&&ids.length===1&&/^\d+$/.test(ids[0])){
      url.host='www.bernama.com';url.search='?id='+ids[0];url.hash='';return url.href;
    }
  }catch{/* Preserve non-URL evidence without guessing a destination. */}
  return value;
}
export async function apiGet<T>(
  route: string,
  signal?: AbortSignal,
  timeoutMs = 10_000,
): Promise<T> {
  const timeout = AbortSignal.timeout(timeoutMs);
  const response = await fetch(apiBase + route, {
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
    cache: "no-store",
  });
  if (!response.ok) {
    const result = await response.json().catch(() => null);
    throw new Error(typeof result?.detail === "string" ? result.detail : "API request failed (" + response.status + ").");
  }
  return response.json();
}
// Share short-lived read requests across remounts; failures also have a cooldown.
const sharedReads = new Map<string,{expires:number;request:Promise<unknown>}>();
export function apiGetShared<T>(route:string, revision=''):Promise<T> {
  const key=route+'|'+revision, now=Date.now();
  for(const [id,entry] of sharedReads)if(entry.expires<=now)sharedReads.delete(id);
  const saved=sharedReads.get(key);
  if(saved)return saved.request as Promise<T>;
  const request=apiGet<T>(route);
  sharedReads.set(key,{expires:now+60_000,request});
  return request;
}
export async function loadDashboard(
  signal?: AbortSignal,
): Promise<DashboardPayload> {
  if (isDemo) return { incidents, sources };
  const result = await apiGet<DashboardPayload>("/api/dashboard", signal);
  if (!Array.isArray(result.incidents) || !Array.isArray(result.sources))
    throw new Error("Unexpected dashboard API response.");
  return result;
}
export async function inspectLocation(
  coordinates: [number, number],
): Promise<Prediction> {
  return { coordinates, score: null, category: null, timestamp: null, demo: isDemo };
}

export async function approveIncident(id: string, fields: Record<string, unknown>, action="review", token="", method:"POST"|"PUT"="POST") {
  const response = await fetch(apiBase + "/api/incident-updates/" + encodeURIComponent(id) + "/"+action, {
    method,
    headers: { "Content-Type": "application/json", ...(token ? {Authorization:"Bearer "+token} : {}) },
    body: JSON.stringify(fields),
  });
  if (!response.ok) {
    const result = await response.json().catch(() => null);
    throw new Error(typeof result?.detail === "string" ? result.detail : "Review could not be saved. Check the required fields.");
  }
}
