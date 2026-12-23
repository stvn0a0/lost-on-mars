# Can anything tell when it's lost? The rules, fixed before any score

- **Network passes** if its AUC averages at least 0.80 over the flights that count, and at least 0.05 above the best simple signal on the same photos. Natural failures only.
- **Whole check passes** if, on photos with no push, at most 5% of NO answers are wrong and it says NO on at least 60% of photos that are fine, and if it says YES within 10 photos on at least 80% of pushes.
- **Stop the project** if, after both rounds, no version (network or simple signal) can do all three: say NO on at least 60% of fine photos, keep wrong NO answers at 15% or less, and notice at least half of the pushes. The headline would be false. A check that always says NO fails this, because it notices no pushes.
- Truth is the corrected path on marked flights and NASA's path on the rest. The result on the marked photos alone is shown beside it as a cross-check. It's too few photos to decide anything.
- Coding can start before the marks arrive, but nothing is scored until they're in.

**Words**
- A photo's best match is the highest score within 90 m of the logged position. The largest drift on the open flights is about 62 m, so the true place is always inside.
- A flight counts for AUC if it has at least 8 right and 8 wrong best matches. Right means within 10 m of truth, unless rough marks widen the line.
- Lost means the filter's position is more than 10 m from truth (same exception).
- Photos below 4 m aren't scored. NOT SURE is neither YES nor NO.
- Every number for a flight comes from a network and thresholds that never saw that flight.
- Pushes: 20 per flight, 100 m, moments and directions from random seed 7.

**Rounds:** at most two. This is round 1.

**Marks, changed before any score:** the first try showed single photos. 37 of 50 couldn't be placed, and only one repeat could be compared (2.7 m apart), so those marks aren't used. In the second try each photo is joined with its neighbors into a strip up to about 28 m either way. The logged motion places the neighbors, never the map. A dashed circle shows where the middle can be: 30 m of random shift plus 15 m for errors in NASA's path. The photos are the same 40, with 10 hidden repeats.
