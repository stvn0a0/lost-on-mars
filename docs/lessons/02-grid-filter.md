# Lesson 2: a grid of maybes

**The problem.** One photo can fit the map in several places. Its best match is often right, but sometimes it's 50 m off and looks just as good. How do you use a guess like that without being fooled?

**The idea.** Don't keep one position. Keep a grid over the ground where every cell holds "how likely is it that we're here?" Two things change it.

1. **Moving.** The helicopter logs how far it flew, but the log is a bit wrong each time. So we carry the grid along with the log and blur it a little: we're now slightly less sure. (`move`)
2. **Seeing.** A new photo gives every cell a score. Multiply the grid by the scores, then rescale so it adds up to 1. Cells that were likely *and* match the photo grow. A great match 50 m away barely matters, because we were almost certain we weren't there. (`vote`)

That's **Bayes' rule**: new belief = old belief x how well the evidence fits, rescaled.

*Pause: what if a photo is garbage and scores the true place near zero?* Multiplying by zero would rule out the truth forever. So no cell's factor goes below 0.02. That small floor is what lets the program recover.

**Don't count the same evidence twice.** Ten people reading the same wrong newspaper aren't ten witnesses. Photos taken a second apart show mostly the same ground, so they make the same mistake. Each photo's vote is weakened by how little new ground it shows. We tried three versions on the 11 open flights:

| Vote | Flight 27's error at the end | Flight 26: share of "sure" positions over 10 m off |
|---|---|---|
| Full vote every time | 1.2 m | 25% |
| Vote = share of new ground | 8.9 m | 0% |
| Full vote from a quarter new ground on | 0.5 m | 0% |

(Measured against NASA's own path, before the hand marks.) The middle one is careful but too timid to follow the drift. The last one is what we use.

**Am I lost?** After each photo, a judge looks at the photo and the map at our believed position and says how likely they show the same place. We average that over the last few photos. High and the grid is tight: NO. Low: YES, and we search wider. In between: NOT SURE. (`lostcheck.py`)

## Remember

- Belief is a grid, not a point. Move = shift and blur. See = multiply and rescale.
- Never multiply by exactly zero.
- Evidence that shares its mistakes must share its vote.
- Tight is not the same as right. The filter can be sure and wrong, which is why the judge exists.

## Try it

In `gridfilter.py`, make `vote_weight` return 1.0 always, and run `pytest tests/test_gridfilter.py`. One test fails. Read its name and explain in one sentence why it should. Change it back afterward.
