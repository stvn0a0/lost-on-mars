# Lesson 5: the same math in your browser

You have a torn scrap of a photo and a big map on the table. You slide the scrap around until the lines continue across its edge. The program does exactly that, but it tries every position, and it has to do it again for the next photo a moment later. This lesson is about making that fast enough for a web page.

## From bent photo to flat scrap

We work backwards. Don't ask "where does this photo pixel land on the ground?" Ask "for this spot on the ground, which photo pixel shows it?" Then no spot is left empty and none is filled twice.

For each spot (`core/camera.cpp`):

1. Draw a line from the helicopter to the spot.
2. Turn it by the logged tilt, so it's in the camera's own directions.
3. Measure its angle from the middle of the lens. This lens is so wide that distance in the photo grows with the angle itself.
4. Read the photo there, blending the four nearest pixels.

We read nine points per map pixel and average them. **Pause:** why not just one?

Because one map pixel can cover several photo pixels. Reading one of them would be picking a grain of sand and calling it the beach.

## Trying every place, without trying every place

The scrap is 144 by 144 pixels. A normal search has 481 by 481 positions and three heights. Done directly, that's about 14 billion multiplications per photo.

The way out is the Fourier transform. It rewrites a picture as a sum of waves. Sliding a picture only shifts its waves, so comparing two pictures at **every** shift becomes one multiplication per wave. Transform both, multiply, transform back, and all the scores appear together.

The fast version (`core/fft.cpp`) splits a long transform into short ones of 2, 3, 4 or 5. That's why sizes are rounded up to numbers built from 2s, 3s and 5s: 624 becomes 625, which is 5 × 5 × 5 × 5.

## How do we know the C++ is right?

The Python version was already tested, so it's the answer key. Both ran on 2,090 photos, many of them replayed after 100 m pushes: 10,651 steps in all. The first time, the place agreed on all of them and the answer on 99.96%. The pass line was 99%, so that looked done.

It wasn't. A review found that the last 0.04% was a real bug. When two heights scored best at the same spot, the C++ wrote down the new score first and compared second, so it compared the score with itself and kept the wrong height. The network then got a slightly wrong picture. With those two lines swapped, both versions give the same place and answer on every photo.

**Pause:** why didn't the comparison catch it?

Because it only looked at the end result. The network's own number was off by as much as 0.5 on one photo, but the check averages several photos and usually hid it. Now that number is compared too.

On this PC a normal search takes about 0.1 s per photo in the browser.

That shows the two versions agree. It doesn't show that either is right about Mars. That's what the hand marks are for.

## Your turn

Slide `5 9 2` along `3 1 4 1 5 9 2 6`. At each stop, multiply the pairs and add. Which stop wins? Work out two of them by hand, then let the transform do all six:

```
.venv/Scripts/python -c "import numpy as np; F = np.fft.fft; print(np.fft.ifft(F([3,1,4,1,5,9,2,6]) * np.conj(F([5,9,2], 8))).real.round()[:6])"
```

The last two of its eight numbers are cut off because the piece would hang over the end and wrap around to the start.

## Remember

- **Go from output to input** when bending pictures, so there are no holes.
- **Average when shrinking,** or fine detail turns into noise.
- **Fourier transform:** "score every shift" becomes "multiply once per wave".
- **It wraps around.** Leave enough room that the wrapped part never matters.
- **Rewriting code?** Keep the old version as the answer key and set the pass line first. Ours was 99%.
- **A small mismatch is a clue, not noise.** Find out where it comes from, even when you've passed.
- **Compare the steps in between,** not only the final answer.
- **Agreeing isn't the same as being right.**
