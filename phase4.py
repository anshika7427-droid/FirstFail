"""FirstFail Phase 4. Compare three classifiers and their test ordering policies."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeClassifier

import phase1
import phase2
import phase3

OUT = phase1.REPORTS / "phase4"
FEATURES = phase2.FEATURES
LR, TREE, FOREST = "Logistic regression", "Decision tree", "Random forest"
HISTORY = phase3.BASELINE
FOREST_TIME = FOREST + " / duration"


def fit_models(train):
    """Use the same chronological training rows for each model."""
    if not train.split.eq("train").all() or not train.Cycle.between(1, phase2.TRAIN_THROUGH).all():
        raise ValueError("Only cycles 1 to 211 may be used for fitting.")

    # Refit the Phase 3 model so the comparison uses identical source data.
    models = {LR: phase3.fit_model(train)}
    classifiers = {
        TREE: DecisionTreeClassifier(max_depth=5, min_samples_leaf=25, random_state=42),
        FOREST: RandomForestClassifier(
            n_estimators=160, max_depth=8, min_samples_leaf=10,
            max_features="sqrt", random_state=42, n_jobs=1
        ),
    }
    for name, classifier in classifiers.items():
        # A tree compares values with thresholds, so the original units work.
        # Each pipeline learns its medians from the training partition alone.
        model = Pipeline([
            ("impute", SimpleImputer(strategy="median", add_indicator=True)),
            ("classifier", classifier),
        ])
        models[name] = model.fit(train[FEATURES], train.Verdict)
    return models


def compare(models, validation):
    """Apply the unchanged Phase 3 replay. Only the predicted scores vary."""
    if not validation.split.eq("validation").all() or not validation.Cycle.between(
            phase2.TRAIN_THROUGH + 1, phase1.LAST_DEVELOPMENT_CYCLE).all():
        raise ValueError("Only cycles 212 to 281 belong in this validation replay.")
    predictions = validation[["Cycle", "Name", "Verdict", "Duration"]].copy()
    metrics, schedules, summaries = [], [], []
    for name, model in models.items():
        scored = phase3.predict(model, validation)
        predictions[name] = scored.probability
        predictions[name + " / duration"] = scored.per_cost
        metrics.append({"model": name, **phase3.classification(scored)})
        cycles, summary = phase3.replay(scored)
        # The three fixed rules are identical for all models. Include them once.
        keep = [phase3.RISK, phase3.PER_COST]
        if name == LR:
            keep = list(phase3.NAMES)
        labels = {phase3.RISK: name, phase3.PER_COST: name + " / duration"}
        schedules.append(cycles.loc[cycles.policy.isin(keep)].replace({"policy": labels}))
        summaries.append(summary.loc[keep].rename(index=labels))

    return (pd.DataFrame(metrics).set_index("model"), pd.concat(summaries),
            pd.concat(schedules, ignore_index=True), predictions)


def sensitivity(cycles):
    """Leave out one failing cycle at a time. Positive gaps favour the forest."""
    shares = cycles.pivot(index="Cycle", columns="policy", values="first_pct")
    pair = shares[[HISTORY, FOREST_TIME]].dropna()
    if len(pair) < 2:
        raise ValueError("Need at least two failing cycles to test sensitivity.")
    remaining = (pair.sum() - pair) / (len(pair) - 1)
    result = pair.rename(columns={HISTORY: "rule_pct", FOREST_TIME: "forest_pct"})
    result["gain_points"] = pair[HISTORY] - pair[FOREST_TIME]
    result["rule_mean_without"] = remaining[HISTORY]
    result["forest_mean_without"] = remaining[FOREST_TIME]
    result["gain_without_points"] = remaining[HISTORY] - remaining[FOREST_TIME]
    return result


def explain(models, validation, cycle=220, test=113234):
    """Trace one real validation prediction with all three fitted models."""
    row = validation[(validation.Cycle == cycle) & (validation.Name == test)]
    if len(row) != 1:
        raise ValueError("Select a retained test from a validation cycle.")
    x = row[FEATURES]
    lr = models[LR]
    # Each standardised feature multiplied by its weight contributes to the log odds.
    terms = lr[:-1].transform(x)[0] * lr["classifier"].coef_[0]
    names = lr["impute"].get_feature_names_out()
    linear = {str(k): float(v) for k, v in zip(names, terms)}

    # Follow the exact questions from the fitted decision tree down to its leaf.
    fitted = models[TREE]
    tree = fitted["classifier"].tree_
    filled = fitted["impute"].transform(x)[0].astype(np.float32)
    columns = fitted["impute"].get_feature_names_out()
    node, path = 0, []
    while tree.children_left[node] != -1:
        key = tree.feature[node]
        left = bool(filled[key] <= tree.threshold[node])
        path.append({"feature": str(columns[key]), "value": float(filled[key]),
                     "threshold": float(tree.threshold[node]), "left": left})
        node = int(tree.children_left[node] if left else tree.children_right[node])

    forest = models[FOREST]
    X = forest["impute"].transform(x)
    votes = [float(est.predict_proba(X)[0, 1]) for est in forest["classifier"].estimators_]
    return {
        "cycle": cycle, "test": test,
        "inputs": json.loads(x.to_json(orient="records"))[0],
        "probabilities": {name: float(m.predict_proba(x)[0, 1]) for name, m in models.items()},
        "intercept": float(lr["classifier"].intercept_[0]), "terms": linear,
        "tree_path": path, "leaf_size": int(tree.n_node_samples[node]),
        "forest_estimates": votes, "actual": int(row.Verdict.iloc[0])
    }


def tree_parameters(pipeline):
    """Save numeric parameters for replay without executable model files."""
    imp = pipeline["impute"]
    clf = pipeline["classifier"]
    trees = clf.estimators_ if hasattr(clf, "estimators_") else [clf]
    result = {"features": list(FEATURES), "medians": imp.statistics_.tolist(),
              "missing_flags": imp.indicator_.features_.tolist(), "trees": []}
    for estimator in trees:
        t = estimator.tree_
        counts = t.value[:, 0, :]
        result["trees"].append({
            "feature": t.feature.tolist(), "threshold": t.threshold.tolist(),
            "left": t.children_left.tolist(), "right": t.children_right.tolist(),
            "probability": (counts[:, 1] / counts.sum(axis=1)).tolist()
        })
    return result


def score_export(parameters, frame):
    """Reproduce tree or forest probabilities from the saved JSON parameters."""
    raw = frame[parameters["features"]].to_numpy(dtype=float, na_value=np.nan)
    missing = np.isnan(raw)
    values = np.where(missing, parameters["medians"], raw)
    x = np.column_stack((values, missing[:, parameters["missing_flags"]])).astype(np.float32)
    predictions = np.zeros(len(x))
    for tree in parameters["trees"]:
        f, t, a, b, p = [np.asarray(tree[key]) for key in
                          ("feature", "threshold", "left", "right", "probability")]
        nodes = np.zeros(len(x), dtype=int)
        while True:
            active = np.flatnonzero(a[nodes] != -1)
            if not len(active):
                break
            current = nodes[active]
            go_left = x[active, f[current]] <= t[current]
            nodes[active] = np.where(go_left, a[current], b[current])
        predictions += p[nodes]
    return predictions / len(parameters["trees"])


def write_report(metrics, summary, cycles, example, destination):
    """All figures in the offline report come from this run."""
    table = cycles.pivot(index="Cycle", columns="policy", values="first_pct")[summary.index]
    ranks = cycles.pivot(index="Cycle", columns="policy", values="first_position")[summary.index]
    data = {"names": summary.index.tolist(),
            "first": json.loads(ranks.to_json(orient="values")),
            "ids": table.index.tolist(), "shares": json.loads(table.to_json(orient="values")),
            "metrics": json.loads(metrics.reset_index().to_json(orient="records")),
            "example": example, "rule": HISTORY, "forest": FOREST_TIME}
    template = Path(__file__).with_name("phase4_report.template").read_text(encoding="utf-8")
    destination.write_text(template.replace("/*DATA*/null", json.dumps(data, allow_nan=False)),
                           encoding="utf-8")


def main():
    train, validation = phase3.split_cycles(phase3.read_data())
    models = fit_models(train)
    metrics, summary, cycles, predictions = compare(models, validation)
    changes = sensitivity(cycles)
    example = explain(models, validation)

    OUT.mkdir(parents=True, exist_ok=True)
    metrics.to_csv(OUT / "classification.csv")
    summary.to_csv(OUT / "comparison.csv")
    cycles.to_csv(OUT / "cycles.csv", index=False)
    changes.to_csv(OUT / "sensitivity.csv")
    predictions.to_csv(OUT / "predictions.csv", index=False)
    for key, payload in [("worked_example", example),
                         ("logistic", phase3.export_model(models[LR])),
                         ("tree", tree_parameters(models[TREE])),
                         ("forest", tree_parameters(models[FOREST]))]:
        (OUT / (key + ".json")).write_text(json.dumps(payload, allow_nan=False), encoding="utf-8")
    report = OUT / "FirstFail_Comparison.html"
    write_report(metrics, summary, cycles, example, report)
    print(f"Training: {len(train):,} rows | Validation: {len(validation):,} rows")
    print("Validation cycles 212-281. Cycles 282-352 remain reserved.")
    print("\nFailure classification at threshold 0.50")
    print(metrics[["precision", "recall", "f1", "average_precision"]].round(4).to_string())
    print("\nRuntime share to first failure (%). Lower is better.")
    print(summary[["mean_pct", "median_pct", "first_test_failed"]].round(3).to_string())
    top = changes.gain_points.idxmax()
    print(f"\nBiggest forest time benefit vs previous failures first: cycle {top}.")
    print(f"Without it, means are {changes.loc[top, 'forest_mean_without']:.2f}% for the "
          f"duration-aware forest and {changes.loc[top, 'rule_mean_without']:.2f}% for the rule.")
    print("Open", report)


if __name__ == "__main__":
    main()
