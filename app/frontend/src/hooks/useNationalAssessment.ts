import { useEffect, useState } from "react";
import type { MapViewport } from "../components/TerrainMap";
import type { StaticAssessment } from "../types";
import { apiGet } from "../services/api";

interface Coverage {
  assessmentDate: string;
  scoredCells: number;
  plannedCells: number;
  modelVersion: string;
  severeOODCells?: number;
  incompleteCells?: number;
  notAssessedCells?: number;
  completedAt?: string;
  refresh?: {state: string; attemptedAt?: string; lastSuccessfulGeneration?: string;error?:string};
  tiles: { id: string; bounds: MapViewport["bounds"]; processed: boolean; scored: number }[];
}

function intersects(a: MapViewport["bounds"], b: MapViewport["bounds"]) {
  return a[0] <= b[2] && b[0] <= a[2] && a[1] <= b[3] && b[1] <= a[3];
}

export function useNationalAssessment(enabled: boolean, visible: boolean, viewport: MapViewport | null, preview = true, date = "") {
  const query = preview ? `?preview=true${date ? `&assessment=${encodeURIComponent(date)}` : ""}` : "";
  const [overview, setOverview] = useState<Coverage | null>(null);
  const [assessment, setAssessment] = useState<StaticAssessment | null>(null);
  const [displayedCoverage, setDisplayedCoverage] = useState<Coverage | null>(null);
  const [refreshStatus, setRefreshStatus] = useState<Coverage["refresh"]>();
  const [error,setError]=useState('');
  const [dates,setDates]=useState<string[]>([]);
  useEffect(()=>{setOverview(null);setAssessment(null);setDisplayedCoverage(null);setRefreshStatus(undefined);setError('');},[enabled,query]);
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    let timer:ReturnType<typeof setTimeout>;
    async function poll(){
    try {
    if(preview){
      const catalog=await apiGet<{dates:string[]}>('/api/national-static/research-assessments',controller.signal);
      if(!controller.signal.aborted)setDates(catalog.dates);
    }
    const next=await apiGet<Coverage>(`/api/national-static/10000/coverage${query}`, controller.signal);
      if (controller.signal.aborted) return;
      setError('');
      setRefreshStatus(next.refresh);
      setOverview((old) => old?.assessmentDate === next.assessmentDate && old?.modelVersion === next.modelVersion ? old : next);
    }catch(e){if(!controller.signal.aborted)setError(e instanceof Error?e.message:'Assessment unavailable');}
    finally{if(!controller.signal.aborted)timer=setTimeout(poll,60_000);}
    }
    void poll();
    return () => {controller.abort();clearTimeout(timer);};
  }, [enabled, preview, query]);
  // The completed national temporal exports use a 10 km grid at every zoom.
  const resolution = 10000;
  const coverage = overview;
  useEffect(() => {
    if (!visible || !viewport || !coverage || (preview && date && coverage.assessmentDate!==date)) return;
    const controller = new AbortController();
    const tiles = coverage.tiles.filter((tile) => tile.processed && intersects(tile.bounds, viewport.bounds));
    const tileQuery = preview ? `?preview=true&assessment=${encodeURIComponent(coverage.assessmentDate)}&model_version=${encodeURIComponent(coverage.modelVersion)}` : "";
    async function load() {
      const features: StaticAssessment["features"] = [];
      // A limited number of parallel requests avoids opening every map tile at once.
      for (let offset = 0; offset < tiles.length && !controller.signal.aborted; offset += 8) {
        const results = await Promise.all(tiles.slice(offset, offset + 8).map((tile) =>
          apiGet<StaticAssessment>(`/api/national-static/${resolution}/tiles/${tile.id}${tileQuery}`, controller.signal),
        ));
        for (const result of results) {
          if (result.assessment.assessmentDate !== coverage?.assessmentDate || result.assessment.modelVersion !== coverage?.modelVersion) throw new Error("Assessment version changed while loading");
          features.push(...result.features);
        }
      }
      if (!controller.signal.aborted && coverage) {
        setDisplayedCoverage(coverage);
        setAssessment({
        type: "FeatureCollection",
        features,
        assessment: {
          assessmentDate: coverage.assessmentDate, model: "Balanced linear SVM",
          modelVersion: coverage.modelVersion, scoredCells: coverage.scoredCells, totalCells: coverage.plannedCells,
          rule: "Lower: score < -0.1; Moderate: -0.1 to +0.1; Higher: score > +0.1.",
        },
        });
      }
    }
    void load().catch((e) => {if(!controller.signal.aborted)setError(e instanceof Error?e.message:'Assessment tiles unavailable');});
    return () => controller.abort();
  }, [visible, viewport, coverage, resolution, query]);
  return { available: Boolean(overview), assessment, resolution, displayedCoverage, refreshStatus, error, dates };
}
