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


def read_model_comparison():
    try:
        rows=[]
        for row in csv.DictReader((SUMMARY.parent/'02_final_algorithm_comparison.csv').read_text().splitlines()):
            rows.append({'branch':row['branch'],'algorithm':row['algorithm'],'folds':int(row['folds']),
                **{name:float(row[column]) for name,column in METRICS.items()},
                'rocAucSd':float(row['roc_auc_sd']),'accuracy':float(row['accuracy_mean']),
                'balancedAccuracy':float(row['balanced_accuracy_mean'])})
        if len(rows)!=10:raise ValueError('Incomplete comparison')
        return rows
    except (OSError,ValueError,KeyError):return None


def academic_status():
    path=SUMMARY.parent/'academic_heldout_evaluation.json'
    if not path.exists():return {'status':'Pending explicit one-time academic evaluation authorization; operational publication remains blocked.'}
    # Reuse the evaluation loader's provenance checks; never trigger scoring here.
    from validate_modis_replacement import academic_evaluation
    try:return academic_evaluation()
    except (OSError,ValueError,AssertionError):return {'status':'Saved academic evaluation failed provenance verification.'}
