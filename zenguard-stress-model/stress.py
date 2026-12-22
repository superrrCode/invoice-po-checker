"""Stress vs non-stress from wrist signals in the WESAD dataset."""
import pickle
import sys
from pathlib import Path

import numpy as np
from scipy.signal import butter, filtfilt, find_peaks
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import balanced_accuracy_score, f1_score

RATES = {"BVP": 64, "EDA": 4, "TEMP": 4, "ACC": 32}  # samples per second
LABEL_RATE = 700
WINDOW, STEP = 60, 30  # seconds
BASELINE, STRESS, AMUSEMENT = 1, 2, 3


def heart_features(bvp):
    b, a = butter(3, [0.7, 3.5], btype="bandpass", fs=RATES["BVP"])
    clean = filtfilt(b, a, bvp)
    peaks, _ = find_peaks(clean, distance=int(RATES["BVP"] * 0.33), prominence=clean.std() * 0.5)
    gaps = np.diff(peaks) / RATES["BVP"]
    if len(gaps) < 2:
        return [0.0, 0.0, 0.0]
    return [60 / gaps.mean(), gaps.std(), np.sqrt(np.mean(np.diff(gaps) ** 2))]


def summary(x, rate):
    t = np.arange(len(x)) / rate
    return [x.mean(), x.std(), x.min(), x.max(), np.polyfit(t, x, 1)[0]]


def features(window):
    """One row of features from a dict of 60 second signals."""
    movement = np.linalg.norm(window["ACC"], axis=1)
    return np.array(
        heart_features(window["BVP"].ravel())
        + summary(window["EDA"].ravel(), RATES["EDA"])
        + summary(window["TEMP"].ravel(), RATES["TEMP"])
        + [movement.mean(), movement.std()]
    )


def windows(wrist, labels):
    """Yield (features, is_stress) for windows that have one clear condition."""
    seconds = len(labels) // LABEL_RATE
    for start in range(0, seconds - WINDOW + 1, STEP):
        span = labels[start * LABEL_RATE:(start + WINDOW) * LABEL_RATE]
        label = span[0]
        if label not in (BASELINE, STRESS, AMUSEMENT) or np.any(span != label):
            continue
        cut = {k: wrist[k][start * r:(start + WINDOW) * r] for k, r in RATES.items()}
        yield features(cut), int(label == STRESS)


def load(root):
    X, y, person = [], [], []
    for path in sorted(Path(root).glob("S*/S*.pkl")):
        with path.open("rb") as f:
            data = pickle.load(f, encoding="latin1")
        for row, label in windows(data["signal"]["wrist"], np.asarray(data["label"])):
            X.append(row)
            y.append(label)
            person.append(path.stem)
    return np.array(X), np.array(y), np.array(person)


def evaluate(X, y, person):
    """Leave one person out."""
    predicted = np.zeros_like(y)
    for who in np.unique(person):
        test = person == who
        model = RandomForestClassifier(n_estimators=200, class_weight="balanced", random_state=0)
        predicted[test] = model.fit(X[~test], y[~test]).predict(X[test])
    return {
        "windows": len(y),
        "people": len(np.unique(person)),
        "balanced_accuracy": balanced_accuracy_score(y, predicted),
        "stress_f1": f1_score(y, predicted),
    }


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: python stress.py path/to/WESAD")
    X, y, person = load(sys.argv[1])
    if len(np.unique(person)) < 2:
        sys.exit("Need at least two subject folders, such as S2/S2.pkl")
    for name, value in evaluate(X, y, person).items():
        print(f"{name}: {value:.3f}" if isinstance(value, float) else f"{name}: {value}")


if __name__ == "__main__":
    main()
