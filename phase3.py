"""FirstFail Phase 3. Train a classifier and replay five orders on the same cycles."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score,
                             precision_score, recall_score, roc_auc_score)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

import phase1
import phase2

OUT = phase1.REPORTS / "phase3"
FEATURES = phase2.FEATURES
BASELINE = phase1.POLICIES[-1]
RISK = "ML probability"
PER_COST = "ML probability / duration"
NAMES = [*phase1.POLICIES, RISK, PER_COST]


def read_data():
    """Check that the existing feature CSV matches the local Phase 1 and 2 code."""
    if not phase2.OUTPUT.is_file():
        raise FileNotFoundError("Run python phase2.py in your FirstFail folder first.")
    data = pd.read_csv(phase2.OUTPUT)
    # Restrict all processing to development cycles. Later cycles stay out of evaluation.
    raw = phase1.load_runs()
    development = raw.loc[raw.Cycle <= phase1.LAST_DEVELOPMENT_CYCLE]
    expected = phase2.make_features(development)
    # CSV represents nullable integer columns containing blanks as floats.
    expected = expected.astype({"last_verdict": "float64", "cycles_since_failure": "float64"})
    try:
        pd.testing.assert_frame_equal(
            data, expected, check_dtype=False, check_exact=False, rtol=1e-10, atol=1e-12
        )
    except AssertionError as exc:
        raise ValueError("The CSV and raw data disagree. Regenerate with python phase2.py.") from exc

    # Add actual duration and row ID for replay only. They never enter the classifier.
    retained = phase1.prepare(development)
    return data.merge(retained[["Cycle", "Name", "Id", "Duration"]],
                      on=["Cycle", "Name"], how="left", validate="one_to_one")


def split_cycles(data):
    """Keep time order. Never split a single CI cycle between groups."""
    if not data.Cycle.between(1, phase1.LAST_DEVELOPMENT_CYCLE).all():
        raise ValueError("Only development cycles belong in this experiment.")
    train = data.loc[data.Cycle <= phase2.TRAIN_THROUGH].copy()
    validation = data.loc[data.Cycle > phase2.TRAIN_THROUGH].copy()
    if train.empty or validation.empty or not train.split.eq("train").all() or not validation.split.eq("validation").all():
        raise ValueError("Expected training cycles 1–211 and validation cycles 212–281.")
    return train, validation


def fit_model(train):
    """Fit the missing-value handling, scaling and classifier on training rows only."""
    if not train.split.eq("train").all() or train.Cycle.max() > phase2.TRAIN_THROUGH:
        raise ValueError("Training received a row outside the training split.")
    # Impute unknown values from the train medians. Extra flags distinguish unseen
    # values from genuinely observed values that happen to equal the median.
    pipeline = Pipeline([
        ("impute", SimpleImputer(strategy="median", add_indicator=True)),
        ("scale", StandardScaler()),
        ("classifier", LogisticRegression(max_iter=2000, tol=1e-8))
    ])
    X = train[FEATURES]       # Seven inputs known before a run
    y = train["Verdict"]      # Label: 1 = failure, 0 = pass
    return pipeline.fit(X, y)


def predict(model, validation):
    """Each row gets one estimated failure probability and one time-aware score."""
    scored = validation.copy()
    scored["probability"] = model.predict_proba(scored[FEATURES])[:, 1]
    median_cost = model["impute"].statistics_[FEATURES.index("estimated_duration")]
    cost = scored.estimated_duration.fillna(median_cost)
    if not (cost > 0).all():
        raise ValueError("Estimated durations must be positive.")
    scored["per_cost"] = scored.probability / cost
    # Match the field names used by the unchanged Phase 1 ordering rules.
    scored["previous"] = scored.last_verdict
    scored["estimate"] = scored.estimated_duration
    return scored


def order(scored, policy):
    """Choose the order before scoring. No cutoff or skipped tests."""
    if policy in phase1.POLICIES:
        return phase1.choose_order(scored, policy)
    column = {RISK: "probability", PER_COST: "per_cost"}[policy]
    return scored.sort_values(["Cycle", column, "Name"], ascending=[True, False, True])


def replay(scored):
    """Evaluate each order under the same serial execution assumption."""
    tables = []
    for policy in NAMES:
        # Current verdicts and durations are revealed to score() only after ranking.
        schedule = order(scored, policy)
        results = phase1.score(schedule)
        results["policy"] = policy
        tables.append(results)
    cycles = pd.concat(tables, ignore_index=True)
    failing = cycles.loc[cycles.failures > 0]
    summary = failing.groupby("policy", sort=False).agg(
        failing_cycles=("Cycle", "size"),
        median_pct=("first_pct", "median"),
        mean_pct=("first_pct", "mean"),
        first_test_failed=("first_position", lambda s: int((s == 1).sum())),
    )
    costs = failing.pivot(index="Cycle", columns="policy", values="first_cost")
    for policy in NAMES:
        gap = costs[policy] - costs[BASELINE]
        summary.loc[policy, ["earlier", "tied", "later"]] = [
            int((gap < 0).sum()), int((gap == 0).sum()), int((gap > 0).sum())]
    return cycles, summary.astype({col: int for col in ["earlier", "tied", "later"]})


def classification(scored):
    """The 0.50 threshold is used only for these yes/no metrics."""
    y = scored.Verdict
    p = scored.probability
    decision = (p >= 0.5).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, decision, labels=[0, 1]).ravel()
    return {
        "threshold": 0.5, "precision": float(precision_score(y, decision, zero_division=0)),
        "recall": float(recall_score(y, decision, zero_division=0)),
        "f1": float(f1_score(y, decision, zero_division=0)),
        "average_precision": float(average_precision_score(y, p)),
        "roc_auc": float(roc_auc_score(y, p)),
        "true_positives": int(tp), "false_positives": int(fp),
        "false_negatives": int(fn), "true_negatives": int(tn)
    }


def export_model(model):
    """Return a portable description of the fitted binary logistic regression."""
    imp, scale, clf = model["impute"], model["scale"], model["classifier"]
    return {
        "sklearn": sklearn.__version__, "trained_through": phase2.TRAIN_THROUGH,
        "feature_order": FEATURES, "medians": imp.statistics_.tolist(),
        "missing_flags_for_indices": imp.indicator_.features_.tolist(),
        "transformed_names": imp.get_feature_names_out().tolist(),
        "means": scale.mean_.tolist(), "scales": scale.scale_.tolist(),
        "weights": clf.coef_[0].tolist(), "intercept": float(clf.intercept_[0]),
        "positive_class": 1,
    }


def predict_from_export(parameters, frame):
    """Reproduce predictions from model.json, including preprocessing."""
    x = frame[parameters["feature_order"]].to_numpy(dtype=float, na_value=np.nan)
    missing = np.isnan(x)
    filled = np.where(missing, parameters["medians"], x)
    flags = missing[:, parameters["missing_flags_for_indices"]]
    scaled = (np.column_stack((filled, flags)) - parameters["means"]) / parameters["scales"]
    z = scaled @ parameters["weights"] + parameters["intercept"]
    return np.exp(-np.logaddexp(0, -z))


def write_outputs(scored, cycles, summary, metrics, model):
    OUT.mkdir(parents=True, exist_ok=True)
    parameters = export_model(model)
    for name, payload in [("model", parameters), ("metrics", metrics)]:
        (OUT / (name + ".json")).write_text(
            json.dumps(payload, indent=2, allow_nan=False), encoding="utf-8")
    summary.to_csv(OUT / "comparison.csv")
    cycles.to_csv(OUT / "cycles.csv", index=False)
    columns = ["Cycle", "Name", *FEATURES, "probability", "per_cost", "Verdict", "Duration"]
    scored[columns].to_csv(OUT / "validation_predictions.csv", index=False)

    # Keep the browser report self-contained and use the same scores as the CSV files.
    per_cycle = {}
    for number, group in cycles.groupby("Cycle"):
        fields = ["first_pct", "first_position", "first_test", "first_cost"]
        rows = group.set_index("policy").loc[NAMES]
        per_cycle[str(number)] = {
            "tests": int(rows.tests.iloc[0]), "failures": int(rows.failures.iloc[0]),
            "total": int(rows.total_cost.iloc[0]),
            "scores": json.loads(rows[fields].to_json(orient="records")),
        }
    report = {"cycles": per_cycle, "names": NAMES, "stats": metrics,
              "summary": json.loads(summary.loc[NAMES].to_json(orient="records"))}
    template = Path(__file__).with_name("phase3_report.template").read_text(encoding="utf-8")
    text = template.replace("/*PHASE3*/null", json.dumps(report, allow_nan=False))
    (OUT / "FirstFail_Validation.html").write_text(text, encoding="utf-8")


def main():
    train, validation = split_cycles(read_data())
    model = fit_model(train)
    scored = predict(model, validation)
    cycles, summary = replay(scored)
    metrics = classification(scored)
    write_outputs(scored, cycles, summary, metrics, model)
    print(f"Train: {len(train):,} rows | Validation: {len(validation):,} rows")
    print("Cycles 212-281 only for validation. Cycles 282-352 remain reserved.")
    print("Percent of each cycle's runtime to the first failure. Lower is better.")
    print(summary[["median_pct", "mean_pct", "first_test_failed", "failing_cycles"]].round(3).to_string())
    print(f"Failure classification at 0.50: precision {metrics['precision']:.2%}, "
          f"recall {metrics['recall']:.2%}, F1 {metrics['f1']:.4f}")
    print("Open", OUT / "FirstFail_Validation.html")


if __name__ == "__main__":
    main()
