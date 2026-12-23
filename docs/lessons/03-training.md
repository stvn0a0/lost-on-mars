# Lesson 3: teaching a network to say "same place" or "not"

**The problem.** The best match is sometimes wrong, and its score often doesn't show it. We want a second opinion that has seen many right and wrong matches.

**What it looks at.** Two small pictures, 32 m wide: the flattened photo, and the piece of map at the place we chose. A third picture says which parts of the photo show ground. We add a fourth ourselves, photo times map, which is bright wherever the two agree. (`patches` and `MatchNet` in `net.py`)

**What it gives.** One number. Squeezed through a sigmoid, it becomes a chance from 0 to 1 that both show the same place.

**Where examples come from.**

- *Same place:* the photo and the map at the true position.
- *Different place, hard:* the wrong places the matcher itself liked best. These look right and aren't.
- *Different place, easy:* one random spot.
- *Practice:* a piece of map, blurred and speckled, standing in for a photo.

*Pause: why not just use random wrong places?* They're too easy. The network would learn "ripples versus rocks" and never face the case that fools the matcher: ripples versus very similar ripples 20 m away.

**Why whole flights are kept apart.** Photo 100 and photo 101 show almost the same ground. Train on one and test on the other, and the network can score well by remembering. So for each flight we train a separate network that never saw *any* photo of that flight. Eleven flights, eleven networks.

One leak remains: some flights passed over the same ground, so a network may have seen that piece of map before, with a different photo.

**What training does.** Show 128 pairs, compare the answers with the truth, nudge about 100,000 numbers so the answers get a little better, repeat. We keep the version that did best on one more flight set aside, because a network trained for too long starts memorizing.

## Remember

- Hard wrong examples teach more than easy ones.
- Split by flight, never by photo.
- The score that matters is on flights the network never saw, next to the simple signals on the same photos.
- If a plain number does as well, use the plain number.

## Try it

In `net.py`, change `HARD` from 5 to 0 and run `pytest tests/test_net.py`. One test fails. Say why that test protects the project. Change it back afterward.
