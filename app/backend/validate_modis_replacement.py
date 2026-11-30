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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fit-corrected", action="store_true")
    args = parser.parse_args()
    if args.fit_corrected:
        fit_corrected()
    else:
        print(json.dumps(verify()["corrected_geographic_validation"], indent=2))
