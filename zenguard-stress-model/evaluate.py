"""Full evaluation of the wrist stress model on WESAD.

    python evaluate.py path/to/WESAD            # writes results/wesad.json and results/REPORT.md

What it checks, all with the same 60 s windows (30 s step) and features from stress.py:

1. Split protocol: random window split vs leave-one-subject-out (LOSO). A random split
   puts overlapping windows from the same person in train and test, which is how
   near-perfect accuracy figures are usually produced.
2. Baselines vs the Random Forest: majority class, logistic regression, gradient boosting.
3. Per-subject normalisation using each person's own baseline-condition windows
   (needs ~20 min of calm data from a new user before predictions are made).
4. Sensor ablation: each wrist signal removed in turn, and each used alone.
5. Centralised vs federated training (FedAvg over a logistic regression, one client
   per training subject), both under LOSO.

Metrics: precision, recall, F1 (stress class), balanced accuracy, confusion matrix,
and balanced accuracy per held-out person (mean, worst).
"""
import json
import pickle
import sys
from pathlib import Path

import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (balanced_accuracy_score, confusion_matrix, f1_score, precision_score,
                             recall_score)
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

import stress

HERE = Path(__file__).resolve().parent
# Column groups produced by stress.features(): 3 pulse, 5 EDA, 5 temperature, 2 movement.
GROUPS = {"BVP (pulse)": range(0, 3), "EDA (skin conductance)": range(3, 8),
          "TEMP (skin temperature)": range(8, 13), "ACC (movement)": range(13, 15)}


def load(root: Path, cache: Path):
    """Features, labels, subject and condition per window. Cached because each pickle is ~1 GB."""
    if cache.exists():
        d = np.load(cache)
        return d["X"], d["y"], d["person"], d["condition"]
    X, y, person, condition = [], [], [], []
    for path in sorted(root.glob("S*/S*.pkl"), key=lambda p: int(p.stem[1:])):
        with path.open("rb") as f:
            data = pickle.load(f, encoding="latin1")
        wrist, labels = data["signal"]["wrist"], np.asarray(data["label"])
        del data
        seconds = len(labels) // stress.LABEL_RATE
        for start in range(0, seconds - stress.WINDOW + 1, stress.STEP):
            span = labels[start * stress.LABEL_RATE:(start + stress.WINDOW) * stress.LABEL_RATE]
            label = span[0]
            if label not in (stress.BASELINE, stress.STRESS, stress.AMUSEMENT) or np.any(span != label):
                continue
            cut = {k: wrist[k][start * r:(start + stress.WINDOW) * r] for k, r in stress.RATES.items()}
            X.append(stress.features(cut))
            y.append(int(label == stress.STRESS))
            person.append(path.stem)
            condition.append(int(label))
        print(f"  {path.stem}: {sum(p == path.stem for p in person)} windows", flush=True)
    out = [np.array(X), np.array(y), np.array(person), np.array(condition)]
    np.savez(cache, X=out[0], y=out[1], person=out[2], condition=out[3])
    return out


def metrics(y, pred, person=None) -> dict:
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    m = {"precision": precision_score(y, pred, zero_division=0), "recall": recall_score(y, pred, zero_division=0),
         "f1": f1_score(y, pred, zero_division=0), "balanced_accuracy": balanced_accuracy_score(y, pred),
         "confusion": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)}}
    if person is not None:
        per = {p: balanced_accuracy_score(y[person == p], pred[person == p]) for p in np.unique(person)}
        m["per_subject_ba"] = {k: round(v, 3) for k, v in per.items()}
        m["per_subject_mean"], m["per_subject_worst"] = float(np.mean(list(per.values()))), float(min(per.values()))
    return {k: (round(v, 3) if isinstance(v, float) else v) for k, v in m.items()}


MODELS = {
    "majority class": lambda: DummyClassifier(strategy="most_frequent"),
    "logistic regression": lambda: make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=2000)),
    "random forest": lambda: RandomForestClassifier(n_estimators=200, class_weight="balanced", random_state=0, n_jobs=-1),
    "gradient boosting": lambda: HistGradientBoostingClassifier(class_weight="balanced", random_state=0),
}


def loso(X, y, person, make, cols=None):
    cols = list(cols) if cols is not None else slice(None)
    pred = np.zeros_like(y)
    for who in np.unique(person):
        test = person == who
        pred[test] = make().fit(X[~test][:, cols], y[~test]).predict(X[test][:, cols])
    return pred


def random_split(X, y, make):
    pred = np.zeros_like(y)
    for tr, te in StratifiedKFold(5, shuffle=True, random_state=0).split(X, y):
        pred[te] = make().fit(X[tr], y[tr]).predict(X[te])
    return pred


def calibration_mask(person, condition):
    """The first half (in time) of each person's baseline windows: the calm data a new
    user would record before the model makes predictions for them. These windows are
    used for normalisation and are never scored."""
    calib = np.zeros(len(person), bool)
    for p in np.unique(person):
        idx = np.flatnonzero((person == p) & (condition == stress.BASELINE))
        calib[idx[: len(idx) // 2]] = True
    return calib


def baseline_normalise(X, person, calib):
    """z-score each person's features using only their own calibration windows."""
    Z = np.empty_like(X)
    for p in np.unique(person):
        mine, ref = person == p, (person == p) & calib
        mu, sd = X[ref].mean(0), X[ref].std(0) + 1e-6
        Z[mine] = (X[mine] - mu) / sd
    return Z


def fedavg_loso(X, y, person, rounds=60, local_epochs=2, lr=0.05, seed=0):
    """FedAvg of a weighted logistic regression. Each training subject is a client.

    Clients share only model weights and, once, their feature sums and counts so a
    common scaler can be built (raw windows never leave the client). Simulated in
    one process; no network, encryption or differential privacy.
    """
    pred = np.zeros_like(y)
    rng = np.random.default_rng(seed)
    for who in np.unique(person):
        clients = [p for p in np.unique(person) if p != who]
        n = sum((person == c).sum() for c in clients)
        mu = sum(X[person == c].sum(0) for c in clients) / n
        var = sum(((X[person == c] - mu) ** 2).sum(0) for c in clients) / n
        sd = np.sqrt(var) + 1e-6
        pos = sum(y[person == c].sum() for c in clients) / n
        w = np.zeros(X.shape[1] + 1)
        for _ in range(rounds):
            updates, sizes = [], []
            for c in clients:
                Xc = np.c_[(X[person == c] - mu) / sd, np.ones((person == c).sum())]
                yc = y[person == c]
                cw = np.where(yc == 1, 0.5 / pos, 0.5 / (1 - pos))  # same class weighting as centralised
                wc = w.copy()
                for _ in range(local_epochs):
                    for idx in np.array_split(rng.permutation(len(yc)), max(1, len(yc) // 32)):
                        p = 1 / (1 + np.exp(-Xc[idx] @ wc))
                        grad = Xc[idx].T @ ((p - yc[idx]) * cw[idx]) / len(idx) + 1e-3 * np.r_[wc[:-1], 0]
                        wc -= lr * grad
                updates.append(wc)
                sizes.append(len(yc))
            w = np.average(updates, axis=0, weights=sizes)
        test = person == who
        pred[test] = ((np.c_[(X[test] - mu) / sd, np.ones(test.sum())] @ w) > 0).astype(int)
    return pred


def main(root):
    cache = HERE / "results" / "wesad_features.npz"
    cache.parent.mkdir(exist_ok=True)
    X, y, person, condition = load(Path(root), cache)
    print(f"{len(y)} windows, {len(np.unique(person))} people, {y.mean():.1%} stress")
    R = {"data": {"windows": int(len(y)), "people": int(len(np.unique(person))),
                  "stress_share": round(float(y.mean()), 3), "window_s": stress.WINDOW, "step_s": stress.STEP}}
    rf = MODELS["random forest"]
    R["split_protocol"] = {"random 5-fold (leaky)": metrics(y, random_split(X, y, rf)),
                           "leave one subject out": metrics(y, loso(X, y, person, rf), person)}
    R["models_loso"] = {name: metrics(y, loso(X, y, person, make), person) for name, make in MODELS.items()}
    calib = calibration_mask(person, condition)
    keep = ~calib
    R["data"]["calibration_windows"] = int(calib.sum())
    Z = baseline_normalise(X, person, calib)

    def m(pred):  # scored on the same windows for every model in the normalised comparison
        return metrics(y[keep], pred[keep], person[keep])
    R["baseline_normalised_loso"] = {}
    for name in ("logistic regression", "random forest", "gradient boosting"):
        R["baseline_normalised_loso"][f"{name}, raw features"] = m(loso(X, y, person, MODELS[name]))
        R["baseline_normalised_loso"][f"{name}, normalised"] = m(loso(Z, y, person, MODELS[name]))
    all_cols = range(X.shape[1])
    lr_ = MODELS["logistic regression"]
    R["ablation_loso_lr_normalised"] = {"all signals": R["baseline_normalised_loso"]["logistic regression, normalised"]}
    for g, cols in GROUPS.items():
        R["ablation_loso_lr_normalised"][f"without {g}"] = m(loso(Z, y, person, lr_, [c for c in all_cols if c not in cols]))
        R["ablation_loso_lr_normalised"][f"only {g}"] = m(loso(Z, y, person, lr_, cols))
    R["federated_vs_centralised_loso"] = {
        "centralised logistic regression": metrics(y, loso(X, y, person, MODELS["logistic regression"]), person),
        "federated logistic regression (FedAvg)": metrics(y, fedavg_loso(X, y, person), person),
        "centralised, baseline-normalised*": R["baseline_normalised_loso"]["logistic regression, normalised"],
        "federated, baseline-normalised*": m(fedavg_loso(Z, y, person)),
    }
    (HERE / "results" / "wesad.json").write_text(json.dumps(R, indent=1))
    (HERE / "results" / "REPORT.md").write_text(report(R))
    print((HERE / "results" / "REPORT.md").read_text())


def row(name, m):
    extra = f" | {m['per_subject_mean']:.3f} | {m['per_subject_worst']:.3f}" if "per_subject_mean" in m else " | – | –"
    return (f"| {name} | {m['precision']:.3f} | {m['recall']:.3f} | {m['f1']:.3f} | {m['balanced_accuracy']:.3f}"
            f"{extra} |")


def report(R) -> str:
    head = "| | Precision | Recall | F1 (stress) | Balanced acc. | Per-person mean | Worst person |\n|---|---|---|---|---|---|---|"
    out = [f"# WESAD results\n\n{R['data']['windows']} windows of {R['data']['window_s']} s from "
           f"{R['data']['people']} people; {R['data']['stress_share']:.0%} are stress. Generated by `evaluate.py`; "
           "do not edit by hand.\n"]
    for key, title in [("split_protocol", "Split protocol (Random Forest)"),
                       ("models_loso", "Models, leave one subject out"),
                       ("baseline_normalised_loso", "Calibrated on each person's first calm minutes, leave one subject out (calibration windows not scored)"),
                       ("ablation_loso_lr_normalised", "Sensor ablation (best model: logistic regression, calibrated)"),
                       ("federated_vs_centralised_loso", "Centralised vs federated (logistic regression)")]:
        out += [f"## {title}\n", head] + [row(k, v) for k, v in R[key].items()] + [""]
    out += ["\\* scored without the calibration windows, so not directly comparable with the two rows above it.\n"]
    cm = R["models_loso"]["random forest"]["confusion"]
    out += ["## Confusion matrix, Random Forest, leave one subject out\n",
            "| | Predicted calm | Predicted stress |\n|---|---|---|",
            f"| Actually calm | {cm['tn']} | {cm['fp']} |", f"| Actually stress | {cm['fn']} | {cm['tp']} |", ""]
    return "\n".join(out)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python evaluate.py path/to/WESAD")
    main(sys.argv[1])
