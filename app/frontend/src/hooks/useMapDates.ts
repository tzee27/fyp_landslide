import {useEffect,useState} from "react";
import {useData} from "../app/DataProvider";
import {apiBase,apiGet} from "../services/api";

type MapMetadata = {source:string; status:string[]; unit:string; maximum:number; colors:string[];version?:string;generatedAt?:string;refresh?:{state:string}};
export type MapDates = Record<string, Record<string,MapMetadata>>;
export const rasterUrl=(field:string,part:string,version?:string)=>apiBase+"/api/environmental-maps/"+field+"-"+part+".png"+(version?"?v="+encodeURIComponent(version):"");
export function useMapDates(){
  const [maps,setMaps]=useState<MapDates>({});
  const {data}=useData();
  useEffect(()=>{
    const controller=new AbortController();
    apiGet<MapDates>("/api/environmental-maps/environmental-map-dates.json",controller.signal)
      .then(next=>{if(!controller.signal.aborted)setMaps(next)}).catch(()=>{});
    return ()=>controller.abort();
  },[data]);
  return maps;
}
