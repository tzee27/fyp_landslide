export type RecordKind =
  "reported-area" | "verified-point" | "historical" | "news-lead" | "new-inventory";
export interface Evidence {
  publisher: string;
  title: string;
  url?: string;
  originalUrl?: string;
  urlStatus?: string;
  classification:
    "New occurrence" | "Reported occurrence" | "Follow-up report" | "Retrospective article" | "Review evidence";
}
export interface Incident {
  assessmentAvailability?: {available:boolean;reason:string|null};
  id: string;
  title: string;
  state: string;
  district: string;
  locality: string;
  reportedAt: string | null;
  occurredAt: string | null;
  kind: RecordKind;
  precision: string;
  coordinates: [number, number] | null;
  locator: [number, number] | null;
  description: string;
  impacts: string;
  evidence: Evidence[];
  demo: boolean;
  reviewNotes?: string;
  approvedAt?: string;
  distinctOccurrenceReviewed?: boolean;
  evidenceStatus?: string;
  historicalDuplicateCandidates?: {id:string;reason:string}[];
  datePrecision?: string;
  coordinatePrecision?: string;
  uncertaintyMetres?: number|null;
  enrichment?: {status:string;featureOrder?:string[];verificationRequirements?:string[];errors?:Record<string,string>;compatibility?:string;completeness?:number;missingFeatures?:string[];outOfRangeFeatures?:string[];observationEndExclusive?:string;extractedAt?:string;features?:Record<string,{missingReason?:string|null;value:number|null;unit:string;source:string;sourceVersion:string;availability:string;window:Record<string,string>}>;lastError?:string;sampling?:string};
  sourceImage?: { url: string; credit: string; articleUrl: string };
  verificationStatus?: "VERIFIED" | "PARTIALLY_VERIFIED" | "PENDING_REVIEW";
  inventory?: {
    source: string;
    sourceRecordId: string;
    datePrecision: string;
    originalDateValue: string | null;
    curationStatus: string;
    coordinateStatus: string;
    verifiedUniqueEvent: boolean;
    modelUseStatus: string;
  };
}
export interface Prediction {
  coordinates: [number, number];
  score: number | null;
  category: string | null;
  timestamp: string | null;
  demo: boolean;
}
export interface EnvironmentalLayer {
  id: string;
  name: string;
  group: string;
  status: "demo" | "not-configured";
  unit?: string;
  temporal: boolean;
}
export interface SourceFreshness {
  name: string;
  purpose: string;
  status: "Not configured" | "Available" | "Review required";
  updatedAt: string | null;
  url: string | null;
}
export interface ModelResult {
  name: string;
  version: string | null;
  auc: number | null;
  precision: number | null;
  recall: number | null;
  f1: number | null;
  status: string;
}
export interface SeriesPoint {
  day: string;
  rainfall: number;
  antecedent: number;
  moisture: number;
}
export interface DashboardPayload {
  featureAvailability?: {staticSusceptibility:boolean;temporalResearch:boolean;researchPreviewAccess:boolean;environmentalObservations:boolean;incidentCollection:boolean};
  incidents: Incident[];
  pendingUpdates?: Incident[];
  collectionUpdatedAt?: string | null;
  collectionSummary?: {historicalCandidates:number;pendingReview:number;approvedIncidents:number;storedArticles?:number;retainedArticles?:number;distinctCandidates?:number;foreignExcluded?:number;queuedUrls?:number;completeEnrichment:number;partialOrFailedEnrichment:number;lastSuccessfulRefresh?:string;range?:{start:string;end:string};backfill?:{attemptedSearches:number;plannedSearches:number;failedSearches:string[];unprocessedSearches:string[];limitations:string[]}};
  pilotGridCellCount?: number | null;
  pilotFeatureCoverage?: { completeCells: number } | null;
  sources: SourceFreshness[];
  modelEvaluation?: {
    branch: "static" | "temporal";
    folds: number;
    rocAuc: number;
    prAuc: number;
    precision: number;
    recall: number;
    f1: number;
  }[] | null;
  modelComparison?: {branch:string;algorithm:string;folds:number;rocAuc:number;rocAucSd:number;prAuc:number;accuracy:number;precision:number;recall:number;f1:number;balancedAccuracy:number}[] | null;
  pairedStaticComparison?: DashboardPayload["modelComparison"];
  academicEvaluation?: {status:string;total?:number;complete?:number;incomplete?:number;severe_ood?:number;supported?:number;coverage?:number;completed_at?:string;full_scorable?:AcademicMetrics;supported_subset?:AcademicMetrics};
}
export interface PilotCell {
  cellId: string;
  tileId?: string;
  score: number | null;
  category: "Lower" | "Higher" | null;
  missing: string[];
  environment: Record<string, number | string | null>;
}

export interface StaticAssessment extends GeoJSON.FeatureCollection<GeoJSON.Polygon | GeoJSON.MultiPolygon, PilotCell> {
  assessment: {
    assessmentDate: string;
    model: string;
    modelVersion: string;
    scoredCells: number;
    totalCells: number;
    rule: string;
  };
}

export interface AcademicMetrics {
 count:number;landslide:number;background:number;
 roc_auc:number|null;average_precision:number|null;accuracy:number|null;precision:number|null;
 recall:number|null;f1:number|null;balanced_accuracy:number|null;specificity:number|null;
 confusion_matrix:number[][];
 roc_curve?:{fpr:number[];tpr:number[]};
 precision_recall_curve?:{precision:number[];recall:number[]};
}
