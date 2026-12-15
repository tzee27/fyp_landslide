import type {AcademicMetrics, DashboardPayload} from "../types";
import {ResponsiveContainer, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend} from "recharts";
import { useState, useEffect } from "react";
import { ArrowUpRight } from "lucide-react";
import { isDemo, useData } from "../app/DataProvider";
import { PageHeader, DemoNote, DataGate } from "../components/Common";
import {Link} from 'react-router-dom';
import {apiGetShared} from '../services/api';
const modelName=(value:string)=>({LinearSVM:'Linear SVM',LogisticRegression:'Logistic Regression',RandomForest:'Random Forest',ExtraTrees:'Extra Trees',HistGradientBoosting:'Histogram Gradient Boosting',GradientBoosting:'Gradient Boosting',XGBoost:'XGBoost',LightGBM:'LightGBM',SVM:'Linear SVM',RF:'Random Forest',LR:'Logistic Regression'} as Record<string,string>)[value]??value.replace(/([a-z])([A-Z])/g,'$1 $2').replaceAll('_',' ');
const displayTime=(value:string)=>new Date(value).toLocaleString('en-MY',{timeZone:'Asia/Kuala_Lumpur'})+' MYT';
const steps = [
  "Curate historical records from JMG, NASA COOLR and GFLD. Check source provenance, dates, locations and potential duplicates.",
  "Match each eligible landslide with two background locations. Sample environmental predictors using pre-occurrence windows for rainfall, soil moisture and runoff.",
  "Compare five algorithms on the same three geographic development folds. Exclude training groups within 5 km of validation observations.",
  "Evaluate the frozen 26-predictor temporal Linear SVM on an independent set of 642 reserved observations and report how many it could assess.",
  "Generate dated 10 km susceptibility assessments from eligible environmental inputs. Retain the last successful assessment between updates.",
  "Review new reports in Incident Monitor. Approved additions can enter a separate development comparison after environmental and geographic checks.",
];
const sections=[['data','Data sources'],['results','Model results'],['workflow','Methodology']] as const;
export default function Methodology() {
  const { data } = useData();
  const [section,setSection]=useState<typeof sections[number][0]>('data');
  const [query, setQuery] = useState("");
  const records = data?.incidents ?? [];
  const [branch,setBranch]=useState('temporal');
  const comparisons=branch==='static'?data?.pairedStaticComparison:data?.modelComparison?.filter(row=>row.branch==='temporal');
  const quality = [
    ['Total inventory records', data?records.length:'Unavailable'],
    ['Original historical candidates',data?.collectionSummary?.historicalCandidates??'Unavailable'],
    ['Approved new incidents',data?.collectionSummary?.approvedIncidents??'Unavailable'],
    ['Records with occurrence dates',data?records.filter(i=>i.occurredAt).length:'Unavailable'],
    ['Records with displayable coordinates',data?records.filter(i=>i.coordinates||i.locator).length:'Unavailable'],
    ['Historically verified unique events',data?records.filter(i=>i.kind==='historical'&&i.inventory?.verifiedUniqueEvent).length:'Unavailable'],
  ];
  return (
    <div className="page methodology-page">
      <PageHeader
        number="05"
        title="Data & Methodology"
        description="Explore the datasets, model results and research workflow."
      />
      <nav className="model-branch-pills" aria-label="Data and Methodology sections">
        {sections.filter(([key])=>!isDemo||key!=='results').map(([key,label])=><button key={key} type="button" aria-pressed={key===section} onClick={()=>setSection(key)}>{label}</button>)}
      </nav>
      {section==='data'&&<><DemoNote>
        {isDemo
          ? "Inventory counts use demonstration fixtures."
          : "Inventory totals combine original historical candidates and separately approved additions."}
      </DemoNote>
      <DataGate>
        <h2 className="methodology-heading">Inventory overview</h2>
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
                  <th>Local file updated (MYT)</th>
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
                      <td>{s.updatedAt?displayTime(s.updatedAt):"Unavailable"}</td>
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
      </DataGate></>}
        {!isDemo && section==='results' && <DataGate>
          <div className="methodology-results">
          <section className="methodology-card methodology-metrics" aria-label="Development validation">
            <div className="section-title">
              <div>
                <h2>Five-model development comparison</h2>
              </div>
            </div>
            <p>Both branches use the same 1,287 development observations and geographic folds. The temporal branch adds eight antecedent weather and hydrology predictors.</p>
            <div className="model-branch-pills" role="group" aria-label="Development model branch">{['static','temporal'].map(value=><button type="button" aria-pressed={branch===value} key={value} onClick={()=>setBranch(value)}>{value==='static'?<>Static baseline &middot; 18 features</>:<>Temporal &middot; 26 features</>}</button>)}</div>
            {comparisons?.length ? (
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Model</th>
                      <th scope="col">ROC-AUC &plusmn; SD</th><th scope="col">Average Precision</th>
                      <th scope="col">F1</th><th scope="col">Balanced Accuracy</th>
                    </tr>
                  </thead>
                  <tbody>
                    {comparisons.map((row) => (
                      <tr key={row.branch+row.algorithm}>
                        <th scope="row">{modelName(row.algorithm)}</th>
                        <td>{row.rocAuc.toFixed(3)} &plusmn; {row.rocAucSd.toFixed(3)}</td>
                        <td>{row.prAuc.toFixed(3)}</td>
                        <td>{row.f1.toFixed(3)}</td><td>{row.balancedAccuracy.toFixed(3)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p className="muted">Evaluation summary unavailable.</p>}
          </section>
            <AcademicEvaluation result={data?.academicEvaluation}/>
            <SavedModelImpact refreshKey={data}/>
          </div>
        </DataGate>}
        {section==='workflow'&&<div className="two-columns methodology-workflow">
          <section className="pipeline methodology-card">
            <h2>Research workflow</h2>
            {steps.map((s, i) => (
              <div className="pipeline-step" key={s}>
                <span>{String(i + 1).padStart(2, "0")}</span>
                <p>{s}</p>
              </div>
            ))}
          </section>
          <section className="methodology-notes methodology-card">
            <h2>Research notes</h2>
            <details>
              <summary>Historical inventory and new reports</summary>
              <p>
                The historical inventory preserves source records as curated candidates. New reports first appear under Updates to review.
                Reviewers check the evidence and rule out duplicates before approving an addition. Approved additions appear alongside historical candidates in the Report Notebook.
              </p>
            </details>
            <details>
              <summary>Environmental enrichment for approved incidents</summary>
              <p>
                Enrichment requires a distinct occurrence, a confirmed point in Malaysia, a verified occurrence day and a documented location uncertainty of at most 100 m.
                The system then retrieves environmental measurements for the reviewed point using the pre-occurrence cutoff.
              </p>
            </details>
            <details>
              <summary>Static baseline and temporal model</summary>
              <p>
                The paired comparison uses the same 1,287 development observations and geographic folds for the 18-predictor static baseline and the 26-predictor temporal configuration.
                The temporal configuration adds five antecedent rainfall windows, one soil moisture measure and two runoff measures.
              </p>
            </details>
            <details>
              <summary>Independent testing and Model Impact Analysis</summary>
              <p>
                The held-out evaluation reports scores for all complete observations and for the subset within the model’s development support limits.
                Model Impact Analysis measures the effect of eligible new incidents and their matched backgrounds on the original development folds.
              </p>
            </details>
            <details>
              <summary>Reading the susceptibility map</summary>
              <p>
                Lower, Moderate and Higher describe relative susceptibility based on the Linear SVM score.
                Cells with incomplete inputs or conditions far outside the model’s development support limits are marked Not assessed.
                The temporal maps are available for research. Operational publication requires at least 3,229 supported cells.
              </p>
            </details>
            <details>
              <summary>Environmental refresh and assessment dates</summary>
              <p>
                Rainfall, soil moisture and runoff observations refresh as new source data becomes available.
                Map generation runs separately and uses complete predictor windows. The Explorer shows the date of each assessed environmental snapshot.
              </p>
            </details>
          </section>
        </div>}
    </div>
  );
}

function AcademicEvaluation({result}:{result:DashboardPayload['academicEvaluation']}){
 const groups=[{name:'All complete',metrics:result?.full_scorable,color:'#36513e'},
 {name:'Supported subset',metrics:result?.supported_subset,color:'#a66535'}].filter((g):g is {name:string;metrics:AcademicMetrics;color:string}=>!!g.metrics);
 const metrics=['roc_auc','average_precision','f1','balanced_accuracy'] as const;
 const labels=['ROC-AUC','Average Precision','F1','Balanced Accuracy'];
 return <section className="methodology-card methodology-metrics" aria-label="Independent academic held-out evaluation"><h2>Independent held-out evaluation</h2>
 {groups.length===0&&<p>{result?.status??'Evaluation unavailable'}</p>}
 {groups.length>0&&<><p>Independent test of the frozen temporal Linear SVM{result?.total ? ` on ${result.total.toLocaleString()} held-out observations` : ''}. Coverage is the share of the full test set.</p>
 <div className="table-scroll"><table><thead><tr><th>Population</th><th>Count</th>{labels.map(label=><th key={label}>{label}</th>)}<th>Coverage</th></tr></thead><tbody>{groups.map(g=><tr key={g.name}><th>{g.name}</th><td>{g.metrics.count}</td>{metrics.map(key=><td key={key}>{g.metrics[key]?.toFixed(4)??'Undefined'}</td>)}<td>{result?.total?((g.metrics.count/result.total)*100).toFixed(2)+'%':'Unavailable'}</td></tr>)}</tbody></table></div>
 <details className="methodology-disclosure"><summary>Test coverage and confusion matrices</summary><p>All complete includes observations with severe out-of-distribution inputs. The supported subset excludes them. {result?.incomplete??'Unavailable'} incomplete observations were unscored. Severe out-of-distribution count: {result?.severe_ood??'Unavailable'}.</p>
 <div className="two-columns">{groups.map(g=><section key={g.name}><h4>{g.name}: confusion matrix</h4><table><thead><tr><th>Actual / predicted</th><th>Background</th><th>Landslide</th></tr></thead><tbody><tr><th>Background</th><td>{g.metrics.confusion_matrix[0][0]} (TN)</td><td>{g.metrics.confusion_matrix[0][1]} (FP)</td></tr><tr><th>Landslide</th><td>{g.metrics.confusion_matrix[1][0]} (FN)</td><td>{g.metrics.confusion_matrix[1][1]} (TP)</td></tr></tbody></table></section>)}</div>
 </details>
 <div className="two-columns methodology-curves">
   {(['roc', 'pr'] as const).map(kind => {
     const isRoc = kind === 'roc';
     return <section key={kind}>
       <h3>{isRoc ? 'ROC curve' : 'Precision–recall curve'}</h3>
       <ResponsiveContainer width="100%" height={300}>
         <LineChart margin={{ top: 12, right: 18, bottom: 5, left: 6 }}>
           <CartesianGrid strokeDasharray="3 3" vertical={false} />
           <XAxis type="number" dataKey="x" domain={[0, 1]} height={48}
             label={{ value: isRoc ? 'False-positive rate' : 'Recall', position: 'insideBottom', offset: 5 }} />
           <YAxis type="number" domain={[0, 1]} width={57}
             label={{ value: isRoc ? 'True-positive rate' : 'Precision', angle: -90,
               position: 'insideLeft', offset: 5, style: { textAnchor: 'middle' } }} />
           <Tooltip />
           <Legend verticalAlign="top" />
           {groups.map(({ name, metrics, color }) => {
             const curve = isRoc ? metrics.roc_curve : metrics.precision_recall_curve;
             const points = curve && ('fpr' in curve
               ? curve.fpr.map((x, i) => ({ x, y: curve.tpr[i] }))
               : curve.recall.map((x, i) => ({ x, y: curve.precision[i] })));
             return <Line key={name} name={name} data={points} dataKey="y"
               stroke={color} dot={false} isAnimationActive={false} />;
           })}
         </LineChart>
       </ResponsiveContainer>
       <p>{isRoc
         ? 'Shows the share of landslides detected against the share of background observations incorrectly flagged, across thresholds.'
         : 'Shows how precision changes as more landslides are detected. Precision is the share of flagged observations that are landslides.'}</p>
     </section>;
   })}
 </div>
 </>}
 </section>;
}

type SavedImpact={completedAt:string;originalDatasetSize:number|null;expandedDatasetSize:number|null;addedLandslides:number;addedBackgrounds:number;evaluationRows:number;aggregation:string;selectedIncidents:{id:string;title:string}[];original:Record<string,number>;expanded:Record<string,number>;change:Record<string,number>};
function SavedModelImpact({refreshKey}:{refreshKey:DashboardPayload|null}){
  const [result,setResult]=useState<SavedImpact|null>(null),[error,setError]=useState(''),[loaded,setLoaded]=useState(false);
  useEffect(()=>{let active=true;apiGetShared<{latestCompleted?:SavedImpact|null}>('/api/model-impact').then(value=>{if(active){setResult(value.latestCompleted??null);setError('');setLoaded(true);}}).catch(()=>{if(active){setError('Saved comparison unavailable.');setLoaded(true);}});return()=>{active=false;};},[refreshKey]);
  return <section className="methodology-card" aria-label="Model Impact Comparison"><h2>Model Impact Comparison</h2>
    <p>See how approved incident additions affect development results.</p>
    <p role="status">{error||(result?'Latest comparison completed '+displayTime(result.completedAt)+'.':loaded?'No completed comparison is available.':'Loading saved comparison...')}</p>
    <Link className="button" to="/incidents">Open Incident Monitor <ArrowUpRight size={15}/></Link>
  </section>;
}
