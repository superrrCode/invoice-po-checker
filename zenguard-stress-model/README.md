# ZenGuard: stress detection from wrist signals

ZenGuard AI was a four-person college project: an Arduino wearable, a stress classifier, a Flutter app and a Gemini chat assistant. The team presented it as *ZenGuard AI: AI Stress Detection and Management System* at the International Conference on Sustainable AI & Intelligent Computing (ICSAIC-2026), Noorul Islam Centre for Higher Education, Kumaracoil, Tamil Nadu, on 20 April 2026. My part was the sensing and the machine learning model.

This folder is a **rebuild of the model part only**, written after the project because the team's original code was not shared. It does not contain the app, the chat assistant or the original training code. Its purpose is to check, on the public WESAD dataset, how well a wrist-signal stress model really generalises to a new person.

## Results on WESAD (15 people, 1,015 one-minute windows, 30% stress)

Every number below is produced by `python evaluate.py path/to/WESAD`, which writes [`results/REPORT.md`](results/REPORT.md) and [`results/wesad.json`](results/wesad.json). Tested on people the model never saw (leave one subject out) unless stated.

| Question | Answer |
| --- | --- |
| How much does the split matter? | A random window split gives **0.983** balanced accuracy. Holding out whole people gives **0.877**. Overlapping windows from the same person in train and test inflate the score, which is the most likely source of the original project's 99.82% figure. |
| Best model on a new person | Random Forest on raw features: balanced accuracy **0.877**, stress F1 **0.826** (precision 0.820, recall 0.831). Gradient boosting is about the same (0.873); logistic regression lower (0.820); always guessing "calm" scores 0.500. |
| Does a short calibration help? | Normalising by the first half of each person's calm windows lifts logistic regression from 0.818 to **0.879** balanced accuracy and its **worst person from 0.55 to 0.70**. The average barely beats the raw Random Forest (0.870 on the same windows); the gain is for the hardest people. Tree models got *worse* with calibration. |
| Which sensor matters? | Skin conductance (EDA). Removing it drops balanced accuracy from 0.879 to 0.738; EDA alone reaches 0.774. Removing pulse changes almost nothing (0.877). |
| Federated vs centralised | FedAvg with one client per person matches centralised logistic regression on raw features (0.818 vs 0.820). With calibration it trails (0.849 vs 0.879). Its settings were fixed in advance, not tuned. |
| Worst case | With raw features, one held-out person is classified at chance (0.500) by the Random Forest. Per-person scores are in `results/wesad.json`. |

## How it works

```mermaid
flowchart LR
  W[WESAD wrist signals<br>BVP 64 Hz, EDA 4 Hz, TEMP 4 Hz, ACC 32 Hz] --> S[60 s windows, 30 s step,<br>one clear condition only]
  S --> F[15 features: heart rate and variability,<br>EDA and temperature level and slope, movement]
  F --> M[Models, leave one person out]
  M --> R[Precision, recall, F1, balanced accuracy,<br>confusion matrix, per-person scores]
```

- **Labels:** stress (TSST) vs non-stress (baseline and amusement). Windows that cross a condition change are dropped.
- **Splits:** leave one subject out everywhere except the deliberately leaky random split shown for comparison.
- **Calibration:** each person's first-half baseline windows set their feature means and spreads, as if a new user wore the device calmly for about 10 minutes first. Those windows are then **not scored**, and all models in that table are scored on the same remaining windows.
- **Federated:** each training person is a client. Clients send model weights and, once, feature sums and counts for a shared scaler; raw windows stay local. It is a single-process simulation with no network, secure aggregation or differential privacy.

## Reproduce

1. Download WESAD from its authors (University of Siegen). It is about 2.2 GB and the pickles hold about 17 GB once unzipped. Only load pickles from the official source: unpickling runs code.
2. Run:

```bash
pip install -r requirements.txt
python evaluate.py path/to/WESAD     # about 3 minutes; features are cached in results/
python -m pytest -q tests            # 7 tests, generated signals, no dataset needed
```

## Limits

- **Research prototype, not a medical device.** Nothing here is clinically validated. WESAD is 15 young adults in a lab with a scripted stressor (public speaking and mental arithmetic); real-life stress, other ages and other devices will look different.
- **15 people is small.** One person moves balanced accuracy by several points, so differences under about 0.02 are noise.
- **The Arduino sketch was never tested against WESAD's Empatica E4**, and its sensors differ. A model trained on E4 data would need re-checking on the team's hardware.
- **Not the team's original code or result.** The 99.82% accuracy reported for the original project could not be reproduced without its code; the random-split row shows how such a figure arises.
- **Privacy:** physiological signals are health data. The app design sent them to Firebase; a real deployment would need consent, encryption and on-device inference. The federated experiment is a first step towards that, not a privacy guarantee.
