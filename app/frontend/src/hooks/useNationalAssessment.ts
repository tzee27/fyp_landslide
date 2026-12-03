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

async function loadAssessmentData<T>(route: string, signal: AbortSignal): Promise<T> {
  try {
    return await apiGet<T>(route, signal, 25_000);
  } catch (error) {
    if (signal.aborted || !(error instanceof Error) || error.name !== "TimeoutError") throw error;
    return apiGet<T>(route, signal, 25_000);
  }
}

function assessmentError(error: unknown, part: string) {
  if (error instanceof Error) {
    return error.name === "TimeoutError" ? `${part} took too long to load.` : error.message;
  }
  return `${part} is unavailable.`;
}

export function useNationalAssessment(enabled: boolean, visible: boolean, viewport: MapViewport | null, preview = true, date = "") {
  const query = preview ? `?preview=true${date ? `&assessment=${encodeURIComponent(date)}` : ""}` : "";
  const [overview, setOverview] = useState<Coverage | null>(null);
  const [assessment, setAssessment] = useState<StaticAssessment | null>(null);
  const [displayedCoverage, setDisplayedCoverage] = useState<Coverage | null>(null);
  const [refreshStatus, setRefreshStatus] = useState<Coverage["refresh"]>();
  const [coverageError, setCoverageError] = useState("");
  const [tileError, setTileError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [dates,setDates]=useState<string[]>([]);
  useEffect(()=>{setOverview(null);setAssessment(null);setDisplayedCoverage(null);setRefreshStatus(undefined);setCoverageError('');setTileError('');},[enabled,query]);
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    let timer:ReturnType<typeof setTimeout>;
    async function poll(){
      if (preview) {
        void apiGet<{dates:string[]}>('/api/national-static/research-assessments', controller.signal, 25_000)
          .then(catalog => { if (!controller.signal.aborted) setDates(catalog.dates); })
          .catch(() => { /* Date discovery will retry on the next poll. */ });
      }
      try {
        const next = await loadAssessmentData<Coverage>(`/api/national-static/10000/coverage${query}`, controller.signal);
        if (controller.signal.aborted) return;
        setCoverageError("");
        setRefreshStatus(next.refresh);
        setOverview(old => old?.assessmentDate === next.assessmentDate && old?.modelVersion === next.modelVersion ? old : next);
      } catch (error) {
        if (!controller.signal.aborted) setCoverageError(assessmentError(error, "Assessment coverage"));
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(poll, 60_000);
      }
    }
    void poll();
    return () => {controller.abort();clearTimeout(timer);};
  }, [enabled, preview, query, attempt]);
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
      for (let offset = 0; offset < tiles.length && !controller.signal.aborted; offset += 4) {
        const results = await Promise.all(tiles.slice(offset, offset + 4).map((tile) =>
          loadAssessmentData<StaticAssessment>(`/api/national-static/${resolution}/tiles/${tile.id}${tileQuery}`, controller.signal),
        ));
        for (const result of results) {
          if (result.assessment.assessmentDate !== coverage?.assessmentDate || result.assessment.modelVersion !== coverage?.modelVersion) throw new Error("Assessment version changed while loading");
          features.push(...result.features);
        }
      }
      if (!controller.signal.aborted && coverage) {
        setTileError("");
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
    void load().catch(error => {
      if (!controller.signal.aborted) setTileError(assessmentError(error, "Susceptibility map tiles"));
      controller.abort();
    });
    return () => controller.abort();
  }, [visible, viewport, coverage, resolution, query, attempt]);
  return { available: Boolean(overview), assessment, resolution, displayedCoverage, refreshStatus,
    error: coverageError || tileError, dates, retry: () => setAttempt(value => value + 1) };
}
