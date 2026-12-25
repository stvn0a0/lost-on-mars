# Lost on Mars

NASA's Mars helicopter Ingenuity had no GPS. It guessed its position by adding up its own motion, and the guess drifted. This project finds it again by matching its photos to a map taken from orbit, and says when the answer can't be trusted.

**[Try it: lost-on-mars.stvn0a0.dev](https://lost-on-mars.stvn0a0.dev)** replays real flights with the matching running in your browser. You can push the helicopter 100 m off course and watch whether it notices.

## The final test

Four flights were set aside at the start. The [rules](docs/final-rules.md) were written and the code locked under the tag `final`. Then the program ran on them once. The truth is 54 photos I placed on the map by hand.

| | Helicopter's log alone | With photos |
|---|---|---|
| Marked photos within 5 m | 16 of 54 (30%) | 33 of 54 (61%) |
| Off at the end: flight 11 | 21.3 m | 1.1 m |
| Off at the end: flight 15 | 25.5 m | 3.3 m |
| Off at the end: flight 21 | 53.2 m | 107.9 m |
| Off at the end: flight 28 | 67.9 m | 87.3 m |

- **Does it know when it's lost?** It said "not lost" on 28 of 37 photos that were fine. When it said so, it was wrong 3 times out of 31.
- **Pushed 100 m off:** noticed 80 times out of 80, back within 5 m only 29 times.
- **Two flights end worse than the log alone.** Finding out it's lost works much better than finding the way back.
- Four flights are few, so the ranges are wide. All numbers: [final.md](docs/results/final.md). The earlier test on 11 other flights: [step2-round1.md](docs/results/step2-round1.md).

## How it works

1. **Flatten** each photo with the lens model and the logged height and tilt.
2. **Compare** it with the map at every nearby position (normalized cross-correlation through a fast Fourier transform).
3. **Combine** the photos with the logged motion in a grid of likely places (a Bayes filter).
4. **Judge:** a small neural network, about 100,000 weights, looks at photo and map side by side. Its recent answers and the grid's spread become yes, no or not sure.

Python and PyTorch do the training and scoring. The matching, filter and network are written again in C++20 and compiled to WebAssembly for the page. On 11 flights and 10,651 photos both versions give the same place, within one map pixel, and the same answer.

## Run it

Python 3.12 or newer. An NVIDIA card helps a lot.

```
python -m venv .venv
.venv/Scripts/python -m pip install torch --index-url https://download.pytorch.org/whl/cu130
.venv/Scripts/python -m pip install -e .[dev]
.venv/Scripts/python -m lostmars.fetch      # about 1 GB from NASA, 3 files at a time
.venv/Scripts/python -m pytest -q
```

The page also needs Node and [Emscripten](https://emscripten.org), plus the hand marks and trained networks, which aren't in this repository:

```
bash core/build.sh
.venv/Scripts/python -m lostmars.pack
.venv/Scripts/python -m lostmars.reference
cd web && npm install && node build.mjs     # the site, in web/dist
node test/parity.mjs                        # C++ against Python
```

## Learn how it works

[docs/lessons](docs/lessons) explains it from the basics in seven short lessons.

## Credit

Matching this helicopter's photos to an orbital map was [published by JPL in 2025](https://orbilu.uni.lu/bitstream/10993/66967/1/ingenuity_mbl_revision_orbilu.pdf) (Georgakis and others). [OnePeak](https://huyj2001-ship-it.github.io/), a student project by Yujie Hu, does it too and reports a smaller error on many more flights.

Photos and flight logs: Courtesy NASA/JPL-Caltech. Map: [HiRISE mosaic by the USGS Astrogeology Science Center](https://doi.org/10.5066/P9QJDP48), images NASA/JPL/University of Arizona. This project isn't made or endorsed by NASA.
