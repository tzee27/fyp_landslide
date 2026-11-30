import { useEffect, useState } from "react";
import type { MapViewport } from "../components/TerrainMap";
import type { StaticAssessment } from "../types";
import { apiGet } from "../services/api";
import { useData } from "../app/DataProvider";

interface Coverage {
  assessmentDate: string;
  scoredCells: number;
  plannedCells: number;
  modelVersion: string;
  severeOODCells?: number;
  incompleteCells?: number;
  notAssessedCells?: number;
  refresh?: {state: string; attemptedAt?: string; lastSuccessfulGeneration?: string};
  tiles: { id: string; bounds: MapViewport["bounds"]; processed: boolean; scored: number }[];
}

function intersects(a: MapViewport["bounds"], b: MapViewport["bounds"]) {
  return a[0] <= b[2] && b[0] <= a[2] && a[1] <= b[3] && b[1] <= a[3];
}

export function useNationalAssessment(enabled: boolean, visible: boolean, viewport: MapViewport | null, preview = false, date = "") {
  const { data: dashboard } = useData();
  const query = preview ? `?preview=true${date ? `&assessment=${encodeURIComponent(date)}` : ""}` : "";
  const [overview, setOverview] = useState<Coverage | null>(null);
  const [detail, setDetail] = useState<Coverage | null>(null);
  const [assessment, setAssessment] = useState<StaticAssessment | null>(null);
  const [displayedCoverage, setDisplayedCoverage] = useState<Coverage | null>(null);
  const [refreshStatus, setRefreshStatus] = useState<Coverage["refresh"]>();
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    apiGet<Coverage>(`/api/national-static/10000/coverage${query}`, controller.signal).then((next) => {
      if (controller.signal.aborted) return;
      setRefreshStatus(next.refresh);
      setOverview((old) => old?.assessmentDate === next.assessmentDate && old?.modelVersion === next.modelVersion ? old : next);
    }).catch(() => {});
    if (!preview) apiGet<Coverage>("/api/national-static/500/coverage", controller.signal).then(setDetail).catch(() => {});
    return () => controller.abort();
  }, [enabled, preview, query, dashboard]);
  const detailed = Boolean(viewport && viewport.zoom >= 11 && detail?.tiles.some((tile) => {
    if (!tile.scored) return false;
    const [west, south, east, north] = viewport.bounds;
    const x = (west + east) / 2;
    const y = (south + north) / 2;
    return intersects([x, y, x, y], tile.bounds);
  }));
  const resolution = detailed ? 500 : 10000;
  const coverage = detailed ? detail : overview;
  useEffect(() => {
    if (!visible || !viewport || !coverage?.scoredCells) return;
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
    void load().catch(() => { /* Keep the previous complete map on any tile failure. */ });
    return () => controller.abort();
  }, [visible, viewport, coverage, resolution, query]);
  return { available: Boolean(overview?.scoredCells), assessment, resolution, displayedCoverage, refreshStatus };
}
