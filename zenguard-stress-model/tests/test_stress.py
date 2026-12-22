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
