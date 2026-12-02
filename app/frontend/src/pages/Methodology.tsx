import type {AcademicMetrics, DashboardPayload} from "../types";
import {ResponsiveContainer, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend} from "recharts";
import { useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { isDemo, useData } from "../app/DataProvider";
import { PageHeader, DemoNote, DataGate } from "../components/Common";
const steps = [
  "Collect historical occurrence records",
  "Validate dates, coordinates and provenance",
  "Deduplicate cross-source records",
  "Sample environmental predictors",
  "Prepare positive and control samples",
  "Train and validate candidate models",
  "Generate susceptibility estimates",
  "Update supported dynamic predictors",
  "Display recent reports separately",
  "Track quality, freshness and model versions",
];
export default function Methodology() {
  const { data } = useData();
  const [query, setQuery] = useState("");
  const records = data?.incidents ?? [];
  const quality = [
    [isDemo ? "Sample records" : "Historical candidates", records.length],
    [
      "With inventory dates",
      records.filter((i) => i.occurredAt).length,
    ],
    [
      isDemo ? "With synthetic point coordinates" : "With displayable candidate coordinates",
      records.filter((i) => i.coordinates).length,
    ],
    [
      "Area reports excluded from point training",
      records.filter((i) => i.kind === "reported-area").length,
    ],
    [
      "Flagged as verified unique events",
      records.filter((i) => i.inventory?.verifiedUniqueEvent).length,
    ],
  ];
  return (
    <div className="page">
      <PageHeader
        number="05"
        title="Data & Methodology"
        description="The provenance, process and limitations behind the perspective."
      />
      <DemoNote>
        {isDemo
          ? "Inventory counts use demonstration fixtures."
          : "Inventory counts use the curated historical candidate CSV."}
      </DemoNote>
      <DataGate>
        <section className="quality-grid">
          {quality.map(([name, count]) => (
            <div key={name}>
              <strong>{count}</strong>
              <span>{name}</span>
            </div>
          ))}
        </section>
        <section className="table-section">
          <div className="section-title">
            <div>
              <span className="eyebrow">PROVENANCE FIRST</span>
              <h2>Dataset catalogue</h2>
            </div>
            <input
              aria-label="Search datasets"
              placeholder="Find a dataset…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Source</th>
                  <th>Role in the research</th>
                  <th>Connection</th>
                  <th>Last update</th>
                  <th>
                    <span className="sr-only">Reference link</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {data?.sources
                  .filter((s) =>
                    (s.name + s.purpose)
                      .toLowerCase()
                      .includes(query.toLowerCase()),
                  )
                  .map((s) => (
                    <tr key={s.name}>
                      <td>{s.name}</td>
                      <td className="muted">{s.purpose}</td>
                      <td>
                        <span className="tag">{s.status}</span>
                      </td>
                      <td>{s.updatedAt ?? "Not available"}</td>
                      <td>
                        {s.url && <a
                          href={s.url}
                          target="_blank"
                          rel="noreferrer"
                          aria-label={"Visit " + s.name}
                        >
                          <ArrowUpRight size={17} />
                        </a>}
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
          {!data?.sources.some((s) =>
            (s.name + s.purpose).toLowerCase().includes(query.toLowerCase()),
          ) && <p className="empty">No datasets match this search.</p>}
        </section>
        {!isDemo && (
          <section className="table-section">
            <div className="section-title">
              <div>
                <span className="eyebrow">RESEARCH CROSS-VALIDATION</span>
                <h2>Five-model development comparison</h2>
              </div>
            </div>
            <p>
              Geographic development validation: unchanged static 19-feature
              results and corrected temporal 26-feature results with January 2022 OSM distances.
              Means use three geographic validation folds, a 5 km training buffer and
              SVM decision threshold 0.0 (other classifiers 0.5). Average precision is step-weighted AP, not trapezoidal
              precision-recall area. Independent held-out testing is reported separately below.
            </p>
            {data?.modelComparison ? (
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Branch / model</th><th scope="col">Folds</th>
                      <th scope="col">ROC AUC &plusmn; SD</th><th scope="col">Average precision</th>
                      <th scope="col">Precision</th><th scope="col">Recall</th>
                      <th scope="col">F1</th><th scope="col">Accuracy</th><th scope="col">Balanced accuracy</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.modelComparison.map((row) => (
                      <tr key={row.branch+row.algorithm}>
                        <th scope="row">{row.branch === "static" ? "Static 19" : "Temporal 26"} &middot; {row.algorithm}</th>
                        <td>{row.folds}</td><td>{row.rocAuc.toFixed(3)} &plusmn; {row.rocAucSd.toFixed(3)}</td>
                        <td>{row.prAuc.toFixed(3)}</td><td>{row.precision.toFixed(3)}</td>
                        <td>{row.recall.toFixed(3)}</td><td>{row.f1.toFixed(3)}</td><td>{row.accuracy.toFixed(3)}</td><td>{row.balancedAccuracy.toFixed(3)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p className="muted">Evaluation summary unavailable.</p>}
            <p>Linear SVM leads mean ROC-AUC and average precision; Logistic Regression has slightly higher recall, F1 and balanced accuracy. Historical 27-feature results are retained separately.</p>
            <AcademicEvaluation result={data?.academicEvaluation}/>
          </section>
        )}
        <div className="two-columns">
          <section className="pipeline">
            <span className="eyebrow">FROM INVENTORY TO INSIGHT</span>
            <h2>A traceable research pipeline.</h2>
            {steps.map((s, i) => (
              <div className="pipeline-step" key={s}>
                <span>{String(i + 1).padStart(2, "0")}</span>
                <p>{s}</p>
              </div>
            ))}
          </section>
          <section className="methodology-notes">
            <span className="eyebrow">RESEARCH NOTES</span>
            <h2>Honest about the unknowns.</h2>
            <details open>
              <summary>Occurrence is not susceptibility</summary>
              <p>
                Inventories describe recorded events. A susceptibility layer
                describes modelled potential. An external LHASA hazard nowcast
                is a separate model product and must never be counted as an
                occurrence.
              </p>
            </details>
            <details open>
              <summary>Precision determines eligibility</summary>
              <p>
                Reported districts and named localities are useful for
                monitoring, but not substitutes for verified event-level
                coordinates. Only approved precise observations should enter
                point-based training.
              </p>
            </details>
            <details>
              <summary>Historical testing context</summary>
              <p>
                The project brief reports a 261-record COOLR test ingestion and
                13 overlapping Continuuiti records. These are historical testing
                notes, not current dataset counts or newly observed events. No
                test workspace was modified.
              </p>
            </details>
            <details>
              <summary>Licensing and coverage</summary>
              <p>
                Source terms, redistribution permissions, dates, duplicates and
                spatial accuracy require review before data ingestion. GFLD,
                archived JMG records and optional Continuuiti sources can be
                added after these checks.
              </p>
            </details>
            <details>
              <summary>Geographic context</summary>
              <p>
                Country outlines use Natural Earth geometry distributed with
                world-atlas. OpenStreetMap and Esri provide selectable online
                basemaps. Country outlines are generalised and not suitable for
                cadastral decisions.
              </p>
            </details>
            <details>
              <summary>Semi-dynamic, by design</summary>
              <p>
                Rainfall and moisture may update periodically. Terrain, soils
                and faults do not change daily. Date comparisons remain
                unavailable until compatible dated layers exist.
              </p>
            </details>
          </section>
        </div>
      </DataGate>
    </div>
  );
}

function AcademicEvaluation({result}:{result:DashboardPayload['academicEvaluation']}){
 const groups=[{name:'All complete (including severe OOD)',metrics:result?.full_scorable,color:'#36513e'},
 {name:'Supported subset',metrics:result?.supported_subset,color:'#a66535'}].filter((g):g is {name:string;metrics:AcademicMetrics;color:string}=>!!g.metrics);
 const metrics=['roc_auc','average_precision','accuracy','precision','recall','f1','balanced_accuracy','specificity'] as const;
 const labels=['ROC-AUC','Average precision','Accuracy','Precision','Recall','F1','Balanced accuracy','Specificity'];
 return <section aria-label="Independent academic held-out evaluation"><h3>Independent academic held-out evaluation</h3><p>{result?.status??'Evaluation unavailable'}</p>
 {groups.length>0&&<><p>{result?.total} original test observations · {result?.complete} complete · {result?.incomplete} incomplete (unscored) · {result?.severe_ood} severe OOD · {result?.supported} supported ({((result?.coverage??0)*100).toFixed(2)}%).</p>
 <p>Frozen corrected 26-feature Linear SVM, threshold zero. Independent testing is separate from the development-fold means above. Severe-OOD scores are diagnostic only; the 3,229-cell operational publication gate is unchanged.</p>
 <div className="table-scroll"><table><thead><tr><th>Test population</th><th>Count (landslide / background)</th>{labels.map(label=><th key={label}>{label}</th>)}</tr></thead><tbody>{groups.map(g=><tr key={g.name}><th>{g.name}</th><td>{g.metrics.count} ({g.metrics.landslide} / {g.metrics.background})</td>{metrics.map(key=><td key={key}>{g.metrics[key]?.toFixed(4)??'Undefined'}</td>)}</tr>)}</tbody></table></div>
 <div className="two-columns">{groups.map(g=><section key={g.name}><h4>{g.name}: confusion matrix</h4><table><thead><tr><th>Actual / predicted</th><th>Background</th><th>Landslide</th></tr></thead><tbody><tr><th>Background</th><td>{g.metrics.confusion_matrix[0][0]} (TN)</td><td>{g.metrics.confusion_matrix[0][1]} (FP)</td></tr><tr><th>Landslide</th><td>{g.metrics.confusion_matrix[1][0]} (FN)</td><td>{g.metrics.confusion_matrix[1][1]} (TP)</td></tr></tbody></table></section>)}</div>
 <div className="two-columns">{(['roc','pr'] as const).map(kind=><section key={kind}><h4>{kind==='roc'?'Independent test ROC':'Independent test precision–recall'}</h4><ResponsiveContainer width="100%" height={300}><LineChart margin={{top:10,right:20,bottom:25,left:10}}><CartesianGrid strokeDasharray="3 3"/><XAxis type="number" dataKey="x" domain={[0,1]} label={{value:kind==='roc'?'False-positive rate':'Recall',position:'insideBottom',offset:-15}}/><YAxis type="number" domain={[0,1]} label={{value:kind==='roc'?'True-positive rate':'Precision',angle:-90,position:'insideLeft'}}/><Tooltip/><Legend verticalAlign="top"/>{groups.map(g=><Line key={g.name} name={g.name} data={kind==='roc'?g.metrics.roc_curve?.fpr.map((x,i)=>({x,y:g.metrics.roc_curve!.tpr[i]})):g.metrics.precision_recall_curve?.recall.map((x,i)=>({x,y:g.metrics.precision_recall_curve!.precision[i]}))} dataKey="y" stroke={g.color} dot={false} isAnimationActive={false}/>)}</LineChart></ResponsiveContainer></section>)}</div>
 <p className="microcopy">Completed {result?.completed_at}. Average precision is step-weighted AP. Supported-subset performance is conditional on the frozen support policy, not a replacement for the full test population.</p></>}
 </section>;
}