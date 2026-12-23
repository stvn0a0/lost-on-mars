# Lesson 4: reading the result

Imagine a friend who navigates by looking out of the car window. You ask two questions. "Where are we?" and "Are you sure?" This test is about the second one. A navigator who's wrong and knows it is useful. One who's wrong and certain drives you into a lake.

## One number for "can you tell right from wrong?"

Take one photo whose best match on the map is right and one whose best match is wrong. Show both to the network. How often does it give the right one the higher score? That's the AUC. A coin flip gets 0.5 and a perfect judge gets 1.

The network gets 0.97. The best simple rule, "how much better is the best place than the second best?", gets 0.90.

**Pause:** the plain match score gets only 0.59. Why would a high match score not mean a right match?

Because ripples look like other ripples. A field of dunes matches well almost everywhere. A lone rock on dull sand matches weakly, but only in one place.

## Too good? Try to break it

0.97 should make you suspicious. Our worry: helicopters fly over the same ground again and again. Maybe the network only learned "this looks like a place we fly over".

So we kept every place and swapped the photo for one from somewhere else. If the network were just recognizing places, nothing would change. Its answer dropped from about 1.00 to 0.01. It really compares the two.

## Averages hide things

The check says "I'm not lost" and is wrong 1.7% of the time. But eight of the eleven flights were never lost at all. You can't be wrong about being lost if you never are. In the three flights that did get lost, it's about 10%.

**Pause:** which number would you want if you were flying?

## Your turn

Four matches: two right (0.9 and 0.6) and two wrong (0.4 and 0.7). Work out the AUC by hand first: of the four right-wrong pairs, how many have the right one on top? Then check:

```
.venv/Scripts/python -c "import numpy as np; from lostmars.score import auc; print(auc(np.array([.9, .4, .6, .7]), np.array([True, False, True, False])))"
```

Now change one number so it becomes 1.

## Remember

- **AUC:** the chance that a right case scores higher than a wrong one. 0.5 is guessing.
- **Set the pass line first,** then look. Ours was written down before any score.
- **Hold out whole flights,** not single photos. Neighboring photos are nearly the same picture.
- **When a result looks too good, try to break it.** Swap the input that should matter and see if the score falls.
- **Ask what an average is made of.** Easy cases can drown the hard ones.
- **The truth has errors too.** Marks repeat to about 1.2 m, and sometimes 5 to 9 m.
