"""Read saved cross-validation metrics for the selected research model."""

import csv
import json
from math import isfinite
from pathlib import Path

SUMMARY = (
    Path(__file__).resolve().parents[2]
    / "outputs/model_evaluation/final_common_features_v1/LinearSVM_summary.csv"
)
BRANCHES = ("static", "temporal")
METRICS = {
    "rocAuc": "roc_auc_mean",
    "prAuc": "pr_auc_mean",
    "precision": "precision_mean",
    "recall": "recall_mean",
    "f1": "f1_mean",
}


def read_model_evaluation():
    try:
        branches = {}
        with SUMMARY.open(encoding="utf-8-sig", newline="") as source:
            for row in csv.DictReader(source, strict=True):
                branch = row["branch"]
                if branch not in BRANCHES or branch in branches or row["algorithm"] != "LinearSVM":
                    raise ValueError("Unexpected model summary row")
                scores = {name: float(row[column]) for name, column in METRICS.items()}
                folds = int(row["folds"])
                if folds < 2 or any(not isfinite(score) or not 0 <= score <= 1 for score in scores.values()):
                    raise ValueError("Invalid cross-validation summary")
                branches[branch] = {"branch": branch, "folds": folds, **scores}
        return [branches[branch] for branch in BRANCHES]
    except (OSError, UnicodeError, csv.Error, KeyError, TypeError, ValueError):
        # Historical inventory remains usable if the evaluation summary is unavailable.
        return None


def _read_comparison_csv(path, branches):
    try:
        rows=[]
        with path.open(encoding='utf-8-sig', newline='') as source:
            entries = list(csv.DictReader(source, strict=True))
        for row in entries:
            rows.append({'branch':row['branch'],'algorithm':row['algorithm'],'folds':int(row['folds']),
                **{name:float(row[column]) for name,column in METRICS.items()},
                'rocAucSd':float(row['roc_auc_sd']),'accuracy':float(row['accuracy_mean']),
                'balancedAccuracy':float(row['balanced_accuracy_mean'])})
        algorithms = {'LogisticRegression', 'RandomForest', 'XGBoost', 'LinearSVM', 'LightGBM'}
        expected = {(branch, algorithm) for branch in branches for algorithm in algorithms}
        if len(rows) != len(expected) or {(row['branch'], row['algorithm']) for row in rows} != expected:
            raise ValueError('Incomplete comparison')
        return rows
    except (OSError, UnicodeError, csv.Error, ValueError, KeyError):
        return None


def read_model_comparison():
    return _read_comparison_csv(SUMMARY.parent / '02_final_algorithm_comparison.csv', BRANCHES)


def read_paired_static_comparison():
    return _read_comparison_csv(SUMMARY.parent / 'paired_static18_summary.csv', ('static18',))


def academic_status():
    path=SUMMARY.parent/'academic_heldout_evaluation.json'
    if not path.exists():return {'status':'Pending explicit one-time academic evaluation authorization; operational publication remains blocked.'}
    # Reuse the evaluation loader's provenance checks; never trigger scoring here.
    from validate_modis_replacement import academic_evaluation
    try:return academic_evaluation()
    except (OSError,ValueError,AssertionError):return {'status':'Saved academic evaluation failed provenance verification.'}

# Controlled development-only impact comparison; never promotes a fitted artifact.
IMPACT_PROTOCOL = 'fixed-26-svm-development-impact-v1'

def impact_eligibility(record, metadata, support):
    from incident_updates import coordinate_geography, pre_event_reference, historical_matches
    reasons=[]
    if record.get('kind')!='new-inventory' or record.get('evidenceStatus')!='approved': reasons.append('Awaiting approved incident verification')
    if not record.get('distinctOccurrenceReviewed') or record.get('historicalDuplicateCandidates'): reasons.append('Distinct occurrence and duplicate screening required')
    coordinates=record.get('coordinates')
    if not coordinates or record.get('coordinatePrecision')!='confirmed_point' or record.get('uncertaintyMetres') is None or not 0<=record['uncertaintyMetres']<=100: reasons.append('Confirmed coordinates with uncertainty at most 100 m required')
    else:
        geo=coordinate_geography(*coordinates,record.get('state'))
        if not geo['nationalBoundary'] or geo['stateAgreement']!='match' or len(geo['states'])!=1: reasons.append('National and state location verification required')
    if coordinates:
        screening={**record,'sourceProvenance':{**record.get('sourceProvenance',{}),'longitude':coordinates[0],'latitude':coordinates[1]}}
        if historical_matches(screening):reasons.append('Potential historical duplicate requires resolution')
    env=record.get('enrichment') or {}
    try:
        cutoff=pre_event_reference(record['occurredAt']).isoformat()+'T00:00:00Z'
        if record.get('datePrecision')!='day' or env.get('observationEndExclusive')!=cutoff: reasons.append('Verified day and matching pre-event measurements required')
    except (KeyError,ValueError,TypeError): reasons.append('Verified occurrence date required')
    request=env.get('request',{})
    if (request.get('model')!=metadata['artifact_sha256'] or request.get('features')!=metadata['features']
        or request.get('date')!=record.get('occurredAt') or not coordinates
        or [request.get('longitude'),request.get('latitude')]!=coordinates): reasons.append('Enrichment provenance does not match the approved point and frozen contract')
    features=env.get('features',{})
    if env.get('status')!='complete' or env.get('featureOrder')!=metadata['features']: reasons.append('Complete ordered 26-feature enrichment required')
    for name in metadata['features']:
        value=features.get(name,{}).get('value')
        if not isinstance(value,(float,int)) or isinstance(value,bool) or not isfinite(value):
            reasons.append('Missing or invalid environmental predictors');break
        if not support['minimum'][name]<=value<=support['maximum'][name]:
            reasons.append('Outside frozen development support limits');break
    return list(dict.fromkeys(reasons))


def impact_status():
    from incident_updates import read_updates, feature_contract
    metadata,support=feature_contract()
    pending,approved,_=read_updates()
    rows=[]
    for record in approved:
        reasons=impact_eligibility(record,metadata,support)
        rows.append({'id':record['id'],'title':record['title'],'eligible':not reasons,'reasons':reasons})
    count=sum(row['eligible'] for row in rows)
    # Read completed experiments only; page loads never prepare controls or fit models.
    import sqlite3
    from incident_updates import DATABASE
    latest=None
    if DATABASE.is_file():
        from contextlib import closing
        with closing(sqlite3.connect(DATABASE.as_uri()+'?mode=ro',uri=True)) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='model_impact'").fetchone():
                completed=[json.loads(row[0]) for row in db.execute("SELECT payload FROM model_impact WHERE status='complete'")]
                latest=max(completed,key=lambda r:r.get('completedAt',''),default=None)
    if latest:
        latest=dict(latest)
        cases=[r for r in latest.get('matchedObservations',[]) if r.get('target')==1]
        titles={r['id']:r['title'] for r in approved}
        latest['selectedIncidents']=[{'id':r['matched_event_id'],'title':titles.get(r['matched_event_id'],r['matched_event_id'])} for r in cases]
        latest['originalDatasetSize']=support.get('development_rows')
        latest['expandedDatasetSize']=(latest['originalDatasetSize']+len(latest['matchedObservations'])
                                       if latest['originalDatasetSize'] is not None else None)
        latest.pop('matchedObservations',None)
    return {'status':'ready for geographic and background checks' if count else 'awaiting verification',
            'eligibleCount':count,'pendingCount':len(pending),'incidents':rows,'latestCompleted':latest,
            'reason':('Select approved additions to prepare matched controls and validate geographic separation.' if count else
                      'No approved incident currently meets coordinate, date, duplicate and complete predictor requirements.'),
            'protocol':IMPACT_PROTOCOL,'model':'Balanced Linear SVM · C=1.0 · 26 predictors',
            'method':'Paired development-fold evaluation; identical validation observations; original parent blocks and ≥5 km embargo. Two screened background observations per added landslide. Reserved held-out observations are never scored.'}


def original_sampling_functions():
    """Load only two pure definitions from Notebook 03; execute no notebook cells."""
    import ast
    import math
    import numpy as np
    import pandas as pd
    from rasterio.warp import transform
    path=next(SUMMARY.parents[3].glob('notebooks/03*.ipynb'))
    definitions=[]
    for cell in json.loads(path.read_text(encoding='utf-8'))['cells']:
        if cell['cell_type']!='code':continue
        tree=ast.parse(''.join(cell['source']))
        definitions.extend(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name in {'destination','historical_glc'})
    if {n.name for n in definitions}!={'destination','historical_glc'}:raise ValueError('Original sampling definitions unavailable')
    scope={'np':np,'pd':pd,'math':math,'warp_transform':transform,'GLC_INVALID_CODES':{0,250,220}}
    exec(compile(ast.Module(body=definitions,type_ignores=[]),str(path),'exec'),scope)
    return scope


def prepare_impact_groups(records, development, project):
    """Bounded original 8–65 km proposals, 2 km exclusion, land/GLC screening, exact point adapters."""
    import numpy as np
    import pandas as pd
    import rasterio
    from contextlib import ExitStack
    from sklearn.neighbors import BallTree
    from pyproj import Transformer
    from incident_updates import valid_coordinate, extract_incident_environment, feature_contract, historical_rows
    metadata,support=feature_contract(); names=metadata['features']
    if not project:raise ValueError('EARTH_ENGINE_PROJECT is required to prepare matched background predictors')
    scope=original_sampling_functions(); rng=np.random.default_rng(42)
    # Coordinates only: no held-out predictors, scores or model selection.
    original=pd.read_csv(SUMMARY.parents[3]/'data/processed/modelling/temporal_model_dataset.csv',usecols=['longitude','latitude','target'])
    known=original.loc[original.target.eq(1),['latitude','longitude']].values.tolist()
    inventory_path=SUMMARY.parents[3]/'data/processed/inventory/event_candidates.csv'
    for r in historical_rows(str(inventory_path),inventory_path.stat().st_mtime_ns):
        try:
            x,y=float(r['longitude_candidate']),float(r['latitude_candidate'])
            if np.isfinite([x,y]).all():known.append([y,x])
        except (KeyError,ValueError,TypeError):pass
    from incident_updates import read_updates
    _,all_approved,_=read_updates()
    known.extend([[r['coordinates'][1],r['coordinates'][0]] for r in all_approved if r.get('coordinates')])
    known.extend([[r['coordinates'][1],r['coordinates'][0]] for r in records])
    tree=BallTree(np.radians(known),metric='haversine')
    generated={tuple(np.round(x,5)) for x in original[['longitude','latitude']].values}
    project_block=Transformer.from_crs(4326,3857,always_xy=True)
    rows=[]
    with ExitStack() as stack:
        scope['glc']=[];scope['glc_tiles']={}
        for path in sorted((SUMMARY.parents[3]/'data/raw/references/landcover/GLC_FCS30D').rglob('*20002022*.tif')):
            ds=stack.enter_context(rasterio.open(path))
            if ds.count==23 and ds.crs:scope['glc'].append((path,ds))
        # Populate the native geographic tile index expected by the original sampler.
        import math
        for path,ds in scope['glc']:
            if ds.crs.to_epsg()==4326:
                for x in range(math.floor(ds.bounds.left/5),math.ceil(ds.bounds.right/5)):
                    for y in range(math.floor(ds.bounds.bottom/5),math.ceil(ds.bounds.top/5)):
                        scope['glc_tiles'].setdefault((x,y),[]).append((path,ds))
        if not scope['glc']:raise ValueError('Original annual GLC screening rasters are unavailable; no substitute mask is allowed')
        for record in records:
            lon,lat=record['coordinates']; year=int(record['occurredAt'][:4])
            # Same explicit out-of-range screening fallback as Notebook 03 (2021 land map).
            screen_year=year if 2001<=year<=2023 else 2022
            xx,yy=project_block.transform(lon,lat);block=f'{int(np.floor(xx/50000))}_{int(np.floor(yy/50000))}'
            common={'matched_event_id':record['id'],'spatial_block_id':block,'reference_date':record['occurredAt']}
            case={**common,'sample_id':'impact-case:'+record['id'],'target':1,'longitude':lon,'latitude':lat,
                  **{n:record['enrichment']['features'][n]['value'] for n in names}}
            controls=[]
            # Three original candidate slots, at most 120 geographic proposals each.
            for slot in range(3):
                candidate=None
                for _ in range(120):
                    x,y=scope['destination'](lon,lat,float(rng.uniform(8,65)),float(rng.uniform(0,2*np.pi)))
                    if not valid_coordinate(x,y):continue
                    nearest=float(tree.query(np.radians([[y,x]]),k=1)[0][0,0]*6371.0088)
                    if nearest<2:continue
                    cover,_=scope['historical_glc'](x,y,screen_year)
                    if cover is None or cover in {0,250,220,210,181,182,185,187}:continue
                    key=tuple(np.round([x,y],5))
                    if key in generated:continue
                    generated.add(key);candidate=(x,y,nearest);break
                if candidate is None:continue
                x,y,nearest=candidate
                env=extract_incident_environment({'request':{'longitude':x,'latitude':y,'date':record['occurredAt']}},project)
                if env['missingFeatures'] or env['outOfRangeFeatures']:continue
                values={n:env['features'][n]['value'] for n in names}
                if values['elevation_m']<=0 or values['slope_deg']<0:continue
                controls.append({**common,'sample_id':f'impact-control:{record["id"]}:{slot}','target':0,
                    'longitude':x,'latitude':y,**values,'land_water_screen_year':screen_year-1,
                    'distance_to_nearest_known_event_km':nearest})
                if len(controls)==2:break
            if len(controls)!=2:raise ValueError(f'{record["id"]}: two complete compatible screened controls could not be established')
            rows.extend([case,*controls])
    return pd.DataFrame(rows)


def paired_impact(development, additions):
    """Fit paired temporary pipelines on unchanged development folds; no artifact writes."""
    import numpy as np
    import pandas as pd
    from sklearn.neighbors import BallTree
    from sklearn.metrics import roc_auc_score, average_precision_score, accuracy_score, precision_score, recall_score, f1_score, balanced_accuracy_score
    from export_susceptibility import geographic_folds, FEATURES
    from validate_modis_replacement import pipeline
    names=FEATURES['temporal']
    if additions.empty or set(additions.sample_id)&set(development.sample_id) or set(additions.matched_event_id)&set(development.matched_event_id):raise ValueError('New distinct matched groups required')
    counts=additions.groupby(['matched_event_id','target']).size().unstack(fill_value=0)
    if set(counts.columns)!={0,1} or not counts[0].eq(2).all() or not counts[1].eq(1).all():raise ValueError('Each new group requires exactly one landslide and two backgrounds')
    if not np.isfinite(additions[names].to_numpy(float)).all():raise ValueError('Incomplete new predictors')
    if additions.groupby('matched_event_id').spatial_block_id.nunique().ne(1).any():raise ValueError('New matched groups must preserve parent blocks')
    folds,audit=geographic_folds(development);results=[];used=set()
    def metrics(labels,scores):
        predicted=(scores>=0).astype(int)
        return {'rocAuc':roc_auc_score(labels,scores),'averagePrecision':average_precision_score(labels,scores),
                'accuracy':accuracy_score(labels,predicted),'precision':precision_score(labels,predicted,zero_division=0),
                'recall':recall_score(labels,predicted,zero_division=0),'f1':f1_score(labels,predicted,zero_division=0),
                'balancedAccuracy':balanced_accuracy_score(labels,predicted)}
    for index,(train,validation) in enumerate(folds):
        testing=development.iloc[validation];training=development.iloc[train]
        distance=BallTree(np.radians(testing[['latitude','longitude']]),metric='haversine').query(np.radians(additions[['latitude','longitude']]),k=1)[0][:,0]*6371.0088
        excluded=set(additions.loc[(distance<5-1e-8)|additions.spatial_block_id.isin(testing.spatial_block_id),'matched_event_id'])
        extra=additions.loc[~additions.matched_event_id.isin(excluded)]
        used.update(extra.matched_event_id)
        original=pipeline().fit(training[names],training.target)
        expanded=pipeline().fit(pd.concat([training[names],extra[names]],ignore_index=True),pd.concat([training.target,extra.target],ignore_index=True))
        before=metrics(testing.target,original.decision_function(testing[names]));after=metrics(testing.target,expanded.decision_function(testing[names]))
        results.append({'fold':index+1,'evaluationRows':len(testing),'evaluationLandslides':int(testing.target.sum()),
            'evaluationBackgrounds':int((testing.target==0).sum()),'trainingRows':len(training),
            'addedLandslides':int(extra.target.sum()),'addedBackgrounds':int((extra.target==0).sum()),
            'excludedGroups':sorted(excluded),'minimumOriginalDistanceKm':audit[index]['minimum_km'],
            'minimumAddedDistanceKm':float(distance[~additions.matched_event_id.isin(excluded)].min()) if len(extra) else None,
            'evaluationIdentity':__import__('hashlib').sha256('|'.join(testing.sample_id).encode()).hexdigest(),
            'original':before,'expanded':after,'change':{k:after[k]-before[k] for k in before}})
    if used!=set(additions.matched_event_id):raise ValueError('Some selected groups cannot enter any fold without violating geographic separation')
    before={k:float(np.mean([r['original'][k] for r in results])) for k in results[0]['original']}
    after={k:float(np.mean([r['expanded'][k] for r in results])) for k in before}
    return {'status':'complete','protocol':IMPACT_PROTOCOL,'aggregation':'Unweighted mean of paired development folds',
            'addedLandslides':len(additions)//3,'addedBackgrounds':len(additions)*2//3,
            'evaluationRows':sum(r['evaluationRows'] for r in results),'original':before,'expanded':after,
            'change':{k:after[k]-before[k] for k in before},'folds':results,
            'limitations':'Exploratory development comparison, not independent held-out evidence. No model promotion. Controls retain the original historical land-mask screen; current land cover is not inferred.'}


def request_impact(ids):
    import hashlib
    import os
    import sqlite3
    from contextlib import closing
    from datetime import datetime, UTC
    from incident_updates import read_updates, feature_contract, connect
    from validate_modis_replacement import verify
    import export_susceptibility as base
    if not ids or len(ids)>20 or len(set(ids))!=len(ids):raise ValueError('Select between one and twenty distinct eligible incidents')
    metadata,support=feature_contract();verify()
    _,approved,_=read_updates();by_id={r['id']:r for r in approved}
    selected=[]
    for key in sorted(ids):
        if key not in by_id:raise ValueError('Only approved incidents may be compared')
        reasons=impact_eligibility(by_id[key],metadata,support)
        if reasons:raise ValueError('; '.join(reasons))
        selected.append(by_id[key])
    from sklearn.neighbors import BallTree
    import numpy as np
    for i,record in enumerate(selected):
        for other in approved:
            if other['id']==record['id'] or other.get('occurredAt')!=record.get('occurredAt') or not other.get('coordinates'):continue
            km=BallTree(np.radians([[other['coordinates'][1],other['coordinates'][0]]]),metric='haversine').query(np.radians([[record['coordinates'][1],record['coordinates'][0]]]))[0][0,0]*6371.0088
            if km<=0.25:raise ValueError('Approved additions may represent the same occurrence; resolve duplicate review first')
    contract={'protocol':IMPACT_PROTOCOL,'records':selected,'model':metadata['artifact_sha256'],
              'training':metadata['training_input_sha256'],'manifest':base.digest(base.MANIFEST),
              'implementation':base.digest(Path(__file__)),'sampling':base.digest(next(base.ROOT.glob('notebooks/03*.ipynb')))}
    key=hashlib.sha256(json.dumps(contract,sort_keys=True).encode()).hexdigest()
    with closing(connect()) as db,db:
        db.execute('CREATE TABLE IF NOT EXISTS model_impact (id TEXT PRIMARY KEY,status TEXT NOT NULL,payload TEXT NOT NULL)')
        db.execute('BEGIN IMMEDIATE')
        previous=db.execute('SELECT status,payload FROM model_impact WHERE id=?',(key,)).fetchone()
        if previous:
            result=json.loads(previous[1]);result['cached']=True;return result
        db.execute('INSERT INTO model_impact VALUES (?,?,?)',(key,'running',json.dumps({'status':'running','requestId':key,'startedAt':datetime.now(UTC).isoformat(),'reason':'Comparison is running; a stopped runner requires manual recovery before retry.'})))
    try:
        development=base.development_rows('temporal')
        additions=prepare_impact_groups(selected,development,os.getenv('EARTH_ENGINE_PROJECT'))
        result=paired_impact(development,additions)
        # Preserve reproducible input evidence, not fitted artifacts or national scores.
        result.update(requestId=key,modelSha256=metadata['artifact_sha256'],completedAt=datetime.now(UTC).isoformat(),
                      matchedObservations=additions.astype(object).where(additions.notna(),None).to_dict('records'))
    except Exception as error:
        result={'status':'blocked','requestId':key,'reason':str(error)}
    with closing(connect()) as db,db:
        if result['status']=='blocked':db.execute('DELETE FROM model_impact WHERE id=?',(key,))
        else:db.execute('UPDATE model_impact SET status=?,payload=? WHERE id=?',(result['status'],json.dumps(result,allow_nan=False),key))
    return result
