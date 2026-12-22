# Stress detection from wrist signals

A rebuild of the sensing and model part of ZenGuard AI, a four-person college project. This is **not** the original team code, and it does not include the mobile app or chat assistant.

## What is here
- `stress.py`: cuts wrist signals (pulse, skin conductance, temperature, movement) into 60 second windows, extracts features and trains a Random Forest to tell stress from non-stress.
- `sensor/sensor.ino`: an Arduino example that prints the four signals. Not tested on hardware.
- `tests/`: checks on generated signals.

## Run it
Request the WESAD dataset from its authors and unzip it, then:

    pip install -r requirements.txt
    python stress.py path/to/WESAD

The dataset files are Python pickles, so only load a copy from the official source.

## How it is scored
Each person is held out in turn, so the model is always tested on someone it has not seen. Splitting windows at random puts the same person in training and testing and gives a much higher, misleading score.

## Results
Not yet run on WESAD. The tests use generated signals and say nothing about real accuracy.
