# Lesson 1: from a bent photo to a place on the map

**The problem.** The helicopter took a photo looking down. A satellite took a photo of the same ground years earlier. Where on the satellite's photo does the helicopter's photo fit?

**Step 1: undo the lens.** A normal lens keeps straight lines straight, but can't see very wide. This camera sees more than 120 degrees, so it squeezes the edges and lines bend. In a normal lens, distance from the photo's center grows with the *tangent* of the angle, and the tangent of 90 degrees is infinite. In this lens it grows with the angle itself, so wide angles still fit.

We don't unbend the photo. We go backward: for every spot on the ground, ask "which pixel of the photo shows this spot?" and copy that pixel. That needs three things from the helicopter's log: how high it was, how it was tilted, and which way it faced. The answer is a flat picture with north up, at the same scale as the map. (`flatten` in `camera.py`)

*Pause: if the log says 10 m up but it was really 11 m, what goes wrong with the flat picture?* It comes out about 10% too small. That's why we try three heights.

**Step 2: ignore brightness, keep texture.** The two photos were taken by different cameras at different times of day. So we blur a little to remove noise, blur a lot to get the slow shading, and subtract. What's left is rocks and ripples. (`highpass` in `match.py`)

**Step 3: slide and score.** Lay the flat picture on the map, multiply pixel by pixel, add up. Bright on bright and dark on dark both add, bright on dark subtracts. Divide by how strong each picture's texture is, so the score is at most 1. That's *normalized correlation*. Do it at every place within 60 m and you get a landscape of scores. The highest hill is the best guess.

**The trick that makes it fast.** Sliding means the same multiply-and-add at hundreds of thousands of places. A Fourier transform turns all of that into one multiplication per frequency.

## Remember

- Go backward: ground spot to photo pixel, never the other way.
- Angle lens: radius grows with the angle. Normal lens: with its tangent.
- High-pass = small blur minus big blur.
- Normalized correlation is at most 1, and ignores brightness and contrast.
- A high score means "looks alike", not "is the same place". Everything after this lesson is about that difference.

## Try it

In `match.py`, change `smooth(12.0)` to `smooth(4.0)`, run `pytest tests/test_match.py`, and see whether flight 27 still passes. Then explain why a smaller second blur throws away the big ripples. Change it back afterward.
