import pickle
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import stress


def fake_subject(seed):
    """Generated signals: two minutes calm, then two minutes with faster pulse."""
    rng = np.random.default_rng(seed)
    wrist = {}
    for name, rate in stress.RATES.items():
        parts = []
        for stressed in (0, 1):
            t = np.arange(120 * rate) / rate
            noise = rng.normal(0, 0.05, len(t))
            if name == "BVP":
                x = np.sin(2 * np.pi * (1.8 if stressed else 1.1) * t) + noise
            else:
                x = (3 if stressed else 1) + noise
            parts.append(x)
        x = np.concatenate(parts)
        wrist[name] = np.column_stack([x, x, x]) if name == "ACC" else x[:, None]
    labels = np.repeat([stress.BASELINE, stress.STRESS], 120 * stress.LABEL_RATE)
    return {"signal": {"wrist": wrist}, "label": labels}


class StressTests(unittest.TestCase):
    def test_heart_rate(self):
        t = np.arange(60 * 64) / 64
        self.assertAlmostEqual(stress.heart_features(np.sin(2 * np.pi * 1.5 * t))[0], 90, delta=3)

    def test_mixed_windows_are_skipped(self):
        data = fake_subject(0)
        rows = list(stress.windows(data["signal"]["wrist"], data["label"]))
        self.assertEqual([y for _, y in rows], [0, 0, 0, 1, 1, 1])

    def test_load_and_score(self):
        with tempfile.TemporaryDirectory() as root:
            for i in range(3):
                folder = Path(root, f"S{i}")
                folder.mkdir()
                (folder / f"S{i}.pkl").write_bytes(pickle.dumps(fake_subject(i)))
            result = stress.evaluate(*stress.load(root))
        self.assertEqual(result["people"], 3)
        self.assertGreater(result["balanced_accuracy"], 0.9)


if __name__ == "__main__":
    unittest.main()


class EvaluateTests(unittest.TestCase):
    def setUp(self):
        import evaluate
        self.ev = evaluate
        rng = np.random.default_rng(0)
        self.person = np.repeat([f"S{i}" for i in range(4)], 20)
        self.condition = np.tile(np.r_[[stress.BASELINE] * 10, [stress.STRESS] * 6, [stress.AMUSEMENT] * 4], 4)
        self.y = (self.condition == stress.STRESS).astype(int)
        offset = np.repeat(rng.normal(0, 3, 4), 20)[:, None]  # each person has a different resting level
        self.X = rng.normal(0, 1, (80, 15)) + offset + self.y[:, None] * 2

    def test_calibration_uses_first_half_of_baseline_only(self):
        calib = self.ev.calibration_mask(self.person, self.condition)
        self.assertEqual(calib.sum(), 4 * 5)
        self.assertTrue(np.all(self.condition[calib] == stress.BASELINE))
        self.assertTrue(calib[:5].all() and not calib[5:10].any())

    def test_normalisation_removes_person_offsets(self):
        Z = self.ev.baseline_normalise(self.X, self.person, self.ev.calibration_mask(self.person, self.condition))
        calm_means = [Z[(self.person == p) & (self.y == 0)].mean() for p in np.unique(self.person)]
        self.assertLess(np.ptp(calm_means), 1.0)

    def test_loso_never_trains_on_the_test_person(self):
        seen = []

        class Spy:
            def fit(s, X, y):
                seen.append(len(X))
                return s

            def predict(s, X):
                return np.zeros(len(X), int)
        self.ev.loso(self.X, self.y, self.person, Spy)
        self.assertEqual(seen, [60, 60, 60, 60])

    def test_fedavg_learns_a_separable_signal(self):
        pred = self.ev.fedavg_loso(self.X, self.y, self.person, rounds=20)
        self.assertGreater(self.ev.metrics(self.y, pred)["balanced_accuracy"], 0.8)
