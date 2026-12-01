"""Verify or explicitly rebuild the corrected temporal research candidate."""
import argparse
import hashlib
import json
import os
from pathlib import Path

import joblib
import numpy as np
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

import export_susceptibility as base

OUT = base.ROOT / "outputs/model_evaluation/modis_replacement_candidate"
CANDIDATE = OUT / "temporal_linear_svm_candidate.joblib"
FROZEN_SHA256 = 'd4b2561b1357ab2d4a085736e8b25daf06ac9dbf4d0dc22e43a94746557aa3da'
FEATURES = base.FEATURES["temporal"]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pipeline():
    return Pipeline([
        ("prep", Pipeline([("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
                           ("scaler", StandardScaler())])),
        ("model", SVC(kernel="linear", C=1.0, class_weight="balanced", random_state=base.SEED)),
    ])


def verify():
    metadata = json.loads((OUT / "metadata.json").read_text(encoding="utf-8"))
    if metadata['artifact_sha256'] != FROZEN_SHA256:
        raise ValueError('Candidate differs from the approved frozen artifact')
    reference_path = os.getenv('LANDSLIDE_SUPPORT_REFERENCE')
    if reference_path:
        reference = json.loads(Path(reference_path).read_text())
        if (digest(Path(reference_path)) != os.environ['LANDSLIDE_SUPPORT_REFERENCE_SHA256']
                or reference['features'] != FEATURES or reference['model_sha256'] != metadata['artifact_sha256']
                or reference['development_rows'] != 1287):
            raise ValueError('Frozen development support reference failed integrity validation')
        source_hashes = reference['training_input_sha256']
    else:
        source_hashes = {**base.source_digests("temporal"), base.PINNED_NETWORK.name: digest(base.PINNED_NETWORK)}
    if metadata["training_input_sha256"] != source_hashes or metadata["artifact_sha256"] != digest(CANDIDATE):
        raise ValueError("Candidate inputs or artifact differ from the frozen metadata.")
    model = joblib.load(CANDIDATE)
    if list(model.feature_names_in_) != FEATURES or metadata["features"] != FEATURES:
        raise ValueError("Candidate feature order differs from the frozen contract.")
    return metadata


def fit_corrected():
    verify()
    development = base.development_rows("temporal")
    predictors = development[FEATURES]
    fitted = pipeline().fit(predictors, development.target)
    reference = fitted.decision_function(predictors)
    stage = CANDIDATE.with_suffix(".tmp")
    joblib.dump(fitted, stage, compress=3)
    np.testing.assert_allclose(joblib.load(stage).decision_function(predictors), reference, atol=1e-12, rtol=0)
    metadata_path = OUT / "metadata.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata.update(
        selected_definition="OSM_2022_CORRECTED_26_FEATURES",
        status="Research candidate; held-out evaluation pending national acceptance",
        national_publication_status="pending corrected national validation",
        osm_snapshot="2022-01-01",
        training_input_sha256={**base.source_digests("temporal"), base.PINNED_NETWORK.name: digest(base.PINNED_NETWORK)},
        artifact_sha256=digest(stage),
        reference_scores=dict(zip(development.sample_id.iloc[:5], reference[:5].tolist(), strict=True)),
        reload_tolerance=1e-12,

    )
    stage.replace(CANDIDATE)
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")


ACADEMIC_PROTOCOL = 'frozen-26-svm-one-time-academic-holdout-v1'
ACADEMIC_OUT = base.EVALUATION / 'final_common_features_v1'
ACADEMIC_RESULT = ACADEMIC_OUT / 'academic_heldout_evaluation.json'
ACADEMIC_APPROVAL = ACADEMIC_OUT / 'academic_heldout_authorization.json'


def require_academic_authorization():
    """A user-approved protocol record is required before any held-out predictors are read."""
    if not ACADEMIC_APPROVAL.exists():
        raise PermissionError('Pending explicit academic protocol authorization; national acceptance remains unmet.')
    approval = json.loads(ACADEMIC_APPROVAL.read_text())
    if (approval.get('protocol') != ACADEMIC_PROTOCOL or approval.get('model_sha256') != FROZEN_SHA256
            or approval.get('approved') is not True or not approval.get('user_authorization')
            or not approval.get('approved_at')):
        raise PermissionError('Invalid academic evaluation authorization record.')
    return approval


def heldout_membership():
    """Read identity/label/partition columns only; never inspect reserved predictors."""
    import pandas as pd
    identity = pd.read_csv(base.dataset_path('temporal'), usecols=['sample_id','matched_event_id','target'])
    manifest = pd.read_csv(base.MANIFEST, dtype={'spatial_block_id':str}).query("branch == 'temporal'")
    assert set(identity.sample_id) == set(manifest.sample_id) and identity.sample_id.is_unique
    rows = identity.merge(manifest, on=['sample_id','matched_event_id'], validate='one_to_one')
    assert len(rows)==1929 and rows.partition.notna().all()
    assert rows.groupby('matched_event_id').partition.nunique().eq(1).all()
    held = rows.loc[rows.partition.eq('heldout')]
    assert len(held)==642 and held.target.value_counts().to_dict()=={0:428,1:214}
    assert held.groupby(['matched_event_id','target']).size().unstack().eq([2,1]).all().all()
    return {'total':642,'landslide':214,'background':428,
            'membership_sha256':hashlib.sha256('|'.join(held.sample_id).encode()).hexdigest(),
            'status':'saved' if ACADEMIC_RESULT.exists() else 'pending explicit academic authorization'}


def prepare_heldout_network():
    require_academic_authorization()
    verify()
    import pandas as pd
    from pilot_environment import sample_network, ARCHIVE_NAME, ARCHIVE_SNAPSHOT
    from download_historical_osm import PILOT, URL
    archive = PILOT / ARCHIVE_NAME
    receipt = json.loads(archive.with_suffix('.provenance.json').read_text())
    with archive.open('rb') as stream:
        archive_hash = hashlib.file_digest(stream,'sha256').hexdigest()
    if (receipt['source']!=URL or receipt['snapshot_date']!=ARCHIVE_SNAPSHOT
            or receipt['bytes']!=archive.stat().st_size or receipt['sha256']!=archive_hash):
        raise ValueError('Pinned OSM receipt mismatch')
    ids = pd.read_csv(base.MANIFEST).query("branch=='temporal' and partition=='heldout'").sample_id
    raw = pd.read_csv(base.dataset_path('temporal'),usecols=['sample_id','longitude','latitude'])
    rows = raw.loc[raw.sample_id.isin(ids)].copy()
    assert len(rows)==642 and rows.sample_id.is_unique
    target=base.PINNED_NETWORK.with_name('temporal_network_2022_heldout.csv')
    if target.exists():
        stored=pd.read_csv(target)
        pd.testing.assert_frame_equal(stored[rows.columns].reset_index(drop=True),rows.reset_index(drop=True),check_exact=False,atol=1e-9,rtol=0)
        if not stored.osm_archive_sha256.eq(archive_hash).all():raise ValueError('Held-out OSM provenance mismatch')
        return target
    for feature,folder in [('road_distance_m','roads'),('waterway_distance_m','waterways')]:
        rows[feature]=np.nan
        sample_network(rows,base.ROOT/'data/raw/references'/folder,feature,archive=archive)
    rows['osm_archive_sha256']=archive_hash
    rows['osm_snapshot']=ARCHIVE_SNAPSHOT
    stage=target.with_suffix('.tmp')
    rows.to_csv(stage,index=False);stage.replace(target)
    return target


def academic_metrics(labels, scores):
    from sklearn import metrics
    labels=np.asarray(labels);scores=np.asarray(scores);pred=(scores>=0).astype(int)
    tn,fp,fn,tp=metrics.confusion_matrix(labels,pred,labels=[0,1]).ravel() if len(labels) else (0,0,0,0)
    both=len(np.unique(labels))==2
    def ratio(a,b):return float(a/b) if b else None
    result={'count':len(labels),'landslide':int((labels==1).sum()),'background':int((labels==0).sum()),
        'roc_auc':float(metrics.roc_auc_score(labels,scores)) if both else None,
        'average_precision':float(metrics.average_precision_score(labels,scores)) if both else None,
        'accuracy':ratio(tp+tn,len(labels)),'precision':ratio(tp,tp+fp),'recall':ratio(tp,tp+fn),
        'f1':ratio(2*tp,2*tp+fp+fn),'specificity':ratio(tn,tn+fp),
        'balanced_accuracy':float(metrics.balanced_accuracy_score(labels,pred)) if both else None,
        'confusion_matrix':[[int(tn),int(fp)],[int(fn),int(tp)]],
        'undefined_reason':None if both else 'Insufficient observations or classes for ranking metrics'}
    if both:
        fpr,tpr,_=metrics.roc_curve(labels,scores)
        precision,recall,_=metrics.precision_recall_curve(labels,scores)
        result['roc_curve']={'fpr':fpr.tolist(),'tpr':tpr.tolist()}
        result['precision_recall_curve']={'precision':precision.tolist(),'recall':recall.tolist()}
    return result


def academic_evaluation(execute=False):
    if execute and not ACADEMIC_RESULT.exists():
        require_academic_authorization()
        lock=ACADEMIC_RESULT.with_suffix('.lock')
        handle=lock.open('x')
        try:return _academic_evaluation(execute=True)
        finally:
            handle.close()
            lock.unlink(missing_ok=True)
    return _academic_evaluation(execute=False)


def _academic_evaluation(execute=False):
    """One-time frozen scoring. Normal execution loads provenance-verified saved evidence."""
    membership=heldout_membership()
    if ACADEMIC_RESULT.exists():
        saved=json.loads(ACADEMIC_RESULT.read_text())
        verify()
        network=base.PINNED_NETWORK.with_name('temporal_network_2022_heldout.csv')
        if (saved['model_sha256']!=FROZEN_SHA256 or saved['membership_sha256']!=membership['membership_sha256']
                or saved['network_sha256']!=digest(network) or saved['training_input_sha256']!=verify()['training_input_sha256']):
            raise ValueError('Saved academic evaluation provenance mismatch')
        return saved
    if not execute:return membership
    approval=require_academic_authorization()
    network=prepare_heldout_network()
    held=base.development_rows('temporal',_heldout=True)
    model=joblib.load(CANDIDATE);x=held[FEATURES]
    complete=np.isfinite(x.to_numpy(float)).all(axis=1)
    support=json.loads((OUT/'development_support.json').read_text())
    if digest(OUT/'development_support.json')!='f80ca7cc901e0eb6984b9d32c99c2e3c3078f260461b182fc398ae60bc8639f4':
        raise ValueError('Frozen support reference changed')
    assert support['model_sha256']==FROZEN_SHA256 and support['features']==FEATURES
    severe=np.zeros(len(held),dtype=bool)
    if complete.any():
        severe[complete]=(np.abs(model.named_steps['prep'].transform(x.loc[complete])).max(axis=1)>5)
    for name in FEATURES:
        severe|=(x[name]<support['minimum'][name]).to_numpy()|(x[name]>support['maximum'][name]).to_numpy()
    severe &= complete
    supported=complete & ~severe
    scores=np.full(len(held),np.nan)
    if complete.any():scores[complete]=model.decision_function(x.loc[complete])
    result={**membership,'status':'completed academic evaluation; operational acceptance separate',
        'protocol':ACADEMIC_PROTOCOL,'authorization':approval,'model_sha256':FROZEN_SHA256,
        'network_sha256':digest(network),'training_input_sha256':verify()['training_input_sha256'],
        'features':FEATURES,'threshold':0,'complete':int(complete.sum()),'incomplete':int((~complete).sum()),
        'severe_ood':int(severe.sum()),'supported':int(supported.sum()),'coverage':float(supported.mean()),
        'full_scorable':academic_metrics(held.target[complete],scores[complete]),
        'supported_subset':academic_metrics(held.target[supported],scores[supported]),
        'incomplete_classes':held.target[~complete].value_counts().to_dict(),
        'severe_ood_classes':held.target[severe].value_counts().to_dict(),
        'denominator_note':'All complete observations are scored, including severe OOD; incomplete records are not imputed for evaluation.'}
    from datetime import datetime, UTC
    result['completed_at']=datetime.now(UTC).isoformat()
    temp=ACADEMIC_RESULT.with_suffix('.tmp');temp.write_text(json.dumps(result,indent=2,allow_nan=False));temp.replace(ACADEMIC_RESULT)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fit-corrected", action="store_true")
    args = parser.parse_args()
    if args.fit_corrected:
        fit_corrected()
    else:
        print(json.dumps(verify()["corrected_geographic_validation"], indent=2))
