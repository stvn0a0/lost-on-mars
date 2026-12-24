# Lesson 6: the final test, and what it can't prove

Think of a student who writes their own practice exam, takes it five times, and gets an A. You'd want to see one exam they had no hand in. That's what flights 11, 15, 21 and 28 were for.

## Why set flights aside?

Every time you look at a result and change something, a little of the answer leaks into your program. Nobody has to cheat for this to happen. After enough rounds, you've tuned it to the exam.

So I put four flights in a drawer at the start. The code refused to open them. I wrote down what would be measured, set the git tag `final`, and only then ran it, once.

## What came out

| | Log alone | With photos |
|---|---|---|
| Marked photos within 5 m | 16 of 54 (30%) | 33 of 54 (61%) |
| Off at the end, flight 11 | 21.3 m | 1.1 m |
| Off at the end, flight 15 | 25.5 m | 3.3 m |
| Off at the end, flight 21 | 53.2 m | 107.9 m |
| Off at the end, flight 28 | 67.9 m | 87.3 m |

On two flights the photos rescue it. On the other two it gets lost and ends worse than if it had never looked.

**Pause:** how can looking at photos make things worse?

Because a wrong match isn't a small error. A lost program searches 150 m around, and ripples there look like the ripples here. It always takes the best fit it sees, and neighboring photos tend to make the same mistake together. The log only drifts slowly. A wrong match jumps. That's my best reading of it. I haven't tested why exactly these two flights fail, and I didn't change anything after seeing them.

## Did it know?

Mostly. Of 17 lost photos, it said "not lost" on 3. And from the moment it got lost on flights 21 and 28, it said "yes, lost" at every marked photo until the end.

Compare the plain match score. It was never wrong when it said "not lost", 0 of 9. Is it the better judge?

**Pause:** what did it pay for that?

It stayed silent on most photos that were fine: it said "not lost" on 9 of 34, the network on 28 of 37. Always ask for both numbers. A smoke alarm that never stops ringing never misses a fire.

## What didn't hold up

I had a careful rule that gives new ground more weight. On these flights the simple version did almost the same, 31 of 54 against 33 of 54. That's too close to call, so I can't claim the rule helps.

## What it can't prove

- 54 photos sound like a lot. But neighboring photos share their fate, so it's closer to four examples. The range for "within 5 m" is 32 to 83%.
- All four flights are over one crater, with one helicopter.
- I made the marks, from the same logged height and tilt the program uses.

## Your turn

Say each of these is true. Which one is a fair summary, and what's wrong with the other two?

1. "It doubles the share of photos placed within 5 m."
2. "It works on 61% of Mars flights."
3. "It notices 100% of errors."

<details><summary>Answer</summary>

The first is fair if you add "on four unseen flights". The second mixes up photos and flights. The third is about pushes of 100 m that I made on purpose. On photos where it was really lost, it said "not lost" on 3 of 17.

</details>

## Remember

- **Set data aside before you start,** and let the code enforce it.
- **Write the rules, lock, run once, publish.** In that order.
- **A disappointing number you can defend beats a great one you can't.**
- **Never quote "how often it's right when sure" without "how often it's sure".**
- **Count independent things.** Four flights, not 54 photos.
- **Say what didn't help.** It makes the rest believable.
