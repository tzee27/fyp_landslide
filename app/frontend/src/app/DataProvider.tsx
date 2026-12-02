import {
  createContext,
  useContext,
  useEffect,
  useState,
  useRef,
  useCallback,
  type ReactNode,
} from "react";
import { loadDashboard, isDemo, apiGet } from "../services/api";
import type { DashboardPayload } from "../types";
import {useLocation} from 'react-router-dom';
type IncidentPayload=Pick<DashboardPayload,'incidents'|'pendingUpdates'|'collectionUpdatedAt'|'collectionSummary'|'featureAvailability'>;
const refreshIntervalMs = 60_000;
const Context = createContext<{
  data: DashboardPayload | null;
  loading: boolean;
  error: string;
  refresh: () => void;
  refreshIncidents: () => Promise<void>;
  incidentsLoading: boolean;
  incidentsError: string;
}>({ data: null, loading: true, error: "", refresh: () => {}, refreshIncidents: async()=>{}, incidentsLoading:false, incidentsError:'' });
export function DataProvider({ children }: { children: ReactNode }) {
  const incidentPage=useLocation().pathname==='/incidents';
  const [data, setData] = useState<DashboardPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const [incidentsLoading,setIncidentsLoading]=useState(false);
  const [incidentsError,setIncidentsError]=useState('');
  const incidentRequest=useRef<AbortController|null>(null);
  const incidentRevision=useRef(0);
  useEffect(()=>()=>incidentRequest.current?.abort(),[]);
  const refreshIncidents=useCallback(async()=>{
    incidentRequest.current?.abort();
    const controller=new AbortController();incidentRequest.current=controller;
    incidentRevision.current++;setIncidentsLoading(true);setIncidentsError('');
    try{
      if(isDemo)return;
      const records=await apiGet<IncidentPayload>('/api/incidents',controller.signal);
      if(!controller.signal.aborted){setData(previous=>({...previous,...records,sources:previous?.sources??[]}));setError('');}
    }catch(error){if(!controller.signal.aborted){const message=error instanceof Error?error.message:'Stored incident records could not be refreshed.';setIncidentsError(message);setError(message);}}
    finally{if(!controller.signal.aborted)setIncidentsLoading(false);}
  },[]);
  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    async function update() {
      const startedRevision=incidentRevision.current;
      setLoading(true);
      try {
        const incidentsOnly=incidentPage&&!isDemo;
        if(incidentsOnly){await refreshIncidents();return;}
        const payload = await loadDashboard(controller.signal);
        if (!controller.signal.aborted) {
          setData(previous=>{
            const merged:DashboardPayload=incidentsOnly?{...previous,...payload,sources:previous?.sources??[]}:payload as DashboardPayload;
            return previous&&startedRevision!==incidentRevision.current?{...merged,incidents:previous.incidents,pendingUpdates:previous.pendingUpdates,collectionUpdatedAt:previous.collectionUpdatedAt,collectionSummary:previous.collectionSummary}:merged;
          });
          setError("");
        }
      } catch (error) {
        if (!controller.signal.aborted) {
          setError(error instanceof Error ? error.message : "Dashboard refresh failed.");
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
          if (!isDemo) timer = window.setTimeout(update, refreshIntervalMs);
        }
      }
    }
    void update();
    return () => {
      controller.abort();
      if(incidentPage)incidentRequest.current?.abort();
      window.clearTimeout(timer);
    };
  }, [revision,incidentPage,refreshIncidents]);
  return (
    <Context.Provider
      value={{ data, loading, error, refresh: () => setRevision((r) => r + 1), refreshIncidents, incidentsLoading, incidentsError }}
    >
      {children}
    </Context.Provider>
  );
}
export const useData = () => useContext(Context);
export { isDemo };
