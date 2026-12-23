# Lost on Mars

NASA's Mars helicopter had no GPS. This project finds it again from its own photos, and says when it can't.

Work in progress. The first part tests one question on real flights: can a small trained network tell when the position is wrong?

## Run it

```
python -m venv .venv
.venv/Scripts/python -m pip install torch --index-url https://download.pytorch.org/whl/cu130
.venv/Scripts/python -m pip install -e .[dev]
.venv/Scripts/python -m lostmars.fetch      # about 1 GB from NASA, 3 files at a time
.venv/Scripts/python -m pytest -q
```

## Credit

Photos, flight logs and map: Courtesy NASA/JPL-Caltech. Matching the helicopter's photos to an orbital map was published by JPL in 2025 (Georgakis et al.). OnePeak, a student project by Yujie Hu, does this too.
