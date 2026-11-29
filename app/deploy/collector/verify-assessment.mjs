import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync} from 'node:fs';
const backend=new URL('../../backend/',import.meta.url);
const folder=new URL('national_data/2023-01-01-10000/',backend);
const hash=data=>createHash('sha256').update(data).digest('hex');
const raw=readFileSync(new URL('coverage.json',folder));
const coverage=JSON.parse(raw);
const modelSha=hash(readFileSync(new URL('model_data/static_linear_svm.joblib',backend)));
if(modelSha.slice(0,12)!==coverage.modelVersion)throw Error('Model version mismatch');
const tiles=[];
for(const t of coverage.tiles.filter(t=>t.processed)){
  const dir=new URL(t.id+'/',folder);
  const bytes=readFileSync(new URL('static_assessment.geojson',dir));
  const {features,assessment}=JSON.parse(bytes);
  if(assessment.modelSha256!==modelSha||assessment.assessmentDate!==coverage.assessmentDate||
    hash(readFileSync(new URL('static_grid.geojson',dir)))!==assessment.gridSha256||
    hash(readFileSync(new URL('static_features.csv',dir)))!==assessment.featureTableSha256||
    features.filter(f=>Number.isFinite(f.properties.score)).length!==t.scored||features.length!==t.cells)throw Error('Unverified tile '+t.id);
  tiles.push({id:t.id,scored:t.scored,cells:t.cells,digest:hash(bytes),processedAt:assessment.processedAt});
}
const {assessmentDate,modelVersion,scoredCells,plannedCells,processedCells,unprocessedCells,unscoredProcessedCells}=coverage;
writeFileSync(new URL('./src/assessment.json',import.meta.url),JSON.stringify({assessmentDate,modelVersion,scoredCells,plannedCells,processedCells,unprocessedCells,unscoredProcessedCells,modelSha,coverageDigest:hash(raw),tiles},null,2));
console.log('Validated',tiles.length,'published tiles');
