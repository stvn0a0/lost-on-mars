# Can anything tell when it's lost? Round 1

- **Network beats the simple signals:** pass
- **Whole check:** pass
- **May the project continue?** yes, with: network, match

Hand marks repeat to within 1.2 m (median). Near means 5.0 m, lost means 10.0 m.

Every network and threshold is scored on a flight it never saw. The filter's own settings are different: they were chosen once, on all of these flights, against NASA's path.

## Is a photo's best match right? (AUC, 0.5 is a coin flip)

| | Flight 9 | Flight 10 | Flight 12 | Flight 13 | Flight 17 | Flight 18 | Flight 20 | Flight 23 | Flight 25 | Flight 26 | Flight 27 | Average | 95% range |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| network | 0.84 | 1.00 | 0.98 | 1.00 | 1.00 | 1.00 | 1.00 | 0.93 | 0.95 | 0.99 | 1.00 | **0.97** | 0.93 to 0.99 |
| match | 0.58 | 0.71 | 0.78 | 0.72 | 0.47 | 0.30 | 0.69 | 0.43 | 0.88 | 0.43 | 0.48 | **0.59** | 0.49 to 0.74 |
| margin | 0.75 | 0.97 | 0.91 | 0.93 | 0.97 | 1.00 | 0.93 | 0.96 | 0.88 | 0.67 | 0.98 | **0.90** | 0.84 to 0.96 |
| spread | 0.73 | 0.79 | 0.84 | 0.63 | 0.77 | 0.87 | 0.76 | 0.77 | 0.81 | 0.38 | 0.80 | **0.74** | 0.63 to 0.82 |
| height | 0.69 | 0.80 | 0.72 | 0.86 | 0.88 | 1.00 | 0.67 | 0.84 | 0.56 | 0.60 | 0.89 | **0.77** | 0.67 to 0.85 |

Flights without at least 8 right and 8 wrong matches don't count: none.

## The whole check, all flights together

| Judge | Says NO when fine (needs 60%) | NO but lost (needs 5% or less) | Pushes noticed (needs 80%) |
|---|---|---|---|
| network | 77% | 1.7% | 94% |
| match | 70% | 1.3% | 86% |
| margin | 50% | 1.8% | 89% |
| spread | 21% | 2.1% | 89% |
| height | 10% | 1.2% | 92% |

## Flight by flight, network as judge

| Flight | Checked by | Off at the end: log | Off at the end: photos | Within near line | Photos lost | NO when fine | NO but lost | Pushes noticed | Back after a push |
|---|---|---|---|---|---|---|---|---|---|
| 9 | corrected path | 37.7 m | 18.4 m | 50% | 42 of 181 | 71% | 8 of 106 | 20 of 20 | 9 of 20 |
| 10 | NASA's path | 4.7 m | 1.6 m | 82% | 0 of 180 | 70% | 0 of 126 | 19 of 20 | 5 of 20 |
| 12 | corrected path | 12.8 m | 2.7 m | 78% | 0 of 184 | 83% | 0 of 153 | 20 of 20 | 12 of 20 |
| 13 | NASA's path | 0.5 m | 0.6 m | 60% | 0 of 180 | 100% | 0 of 180 | 17 of 20 | 7 of 20 |
| 17 | NASA's path | 2.6 m | 2.7 m | 64% | 0 of 175 | 67% | 0 of 117 | 19 of 20 | 6 of 20 |
| 18 | NASA's path | 2.5 m | 0.4 m | 100% | 0 of 169 | 66% | 0 of 112 | 16 of 20 | 15 of 20 |
| 20 | NASA's path | 11.9 m | 2.1 m | 97% | 0 of 177 | 76% | 0 of 135 | 20 of 20 | 16 of 20 |
| 23 | NASA's path | 3.6 m | 1.6 m | 100% | 0 of 176 | 78% | 0 of 137 | 18 of 20 | 15 of 20 |
| 25 | corrected path | 61.6 m | 67.9 m | 48% | 59 of 181 | 94% | 15 of 130 | 19 of 20 | 8 of 20 |
| 26 | corrected path | 15.6 m | 4.1 m | 28% | 95 of 178 | 0% | 0 of 0 | 20 of 20 | 3 of 20 |
| 27 | corrected path | 15.8 m | 0.3 m | 100% | 0 of 172 | 100% | 0 of 172 | 19 of 20 | 14 of 20 |

## Hand-marked photos only (a cross-check, too few to decide)

31 photos. The filter is within 5 m on 21. It says NO on 19, and 1 of those are lost.

## What this means

The network passes its test, and so does the whole check. Round 2 isn't needed. The checks below were made after the score, to try to break it. They don't change it.

**Is the network really comparing photo and map?** Several flights cross the same ground, so it could have learned where helicopters fly instead.

| Same places, but | Average AUC |
|---|---|
| the real photo | 0.97 |
| a photo from more than 40 m away | 0.65 |
| no photo at all | 0.31 |

With the wrong photo, its typical answer drops from about 1.00 to 0.01. So the place alone hints a little, but never convinces it. On photos taken more than 50 m from every other open flight, the average is still 0.97 (six flights have enough of them: 10, 20, 23, 25, 26, 27).

**Where it's weak**

- **The 1.7% hides two flights.** All 23 wrong NO answers come from flights 9 and 25: 8 of 106 and 15 of 130. Only three flights were ever lost without a push (9, 25, 26), so on flights that do get lost the rate is about 10%. Put another way, it said NO on 23 of the 196 lost photos.
- **All 23 are near misses,** 10 to 15 m off, just past the 10 m line. Some may be errors in the truth: the flight 9 cases sit next to one mark that disagrees with its neighbors by about 12 m, and one group on flight 25 has no mark within 20 photos. The marks were used as they were made.
- **Two of the five repeated marks were 5 m and 9 m apart,** although the typical gap is 1.2 m.
- **Knowing you're lost isn't the same as finding your way.** Flight 25 ends 68 m off, a bit worse than the log alone (62 m). Flight 26 is within 5 m only 28% of the time. After a 100 m push, half of the runs (110 of 220) are back within 5 m after 40 photos.
- **The simple match score also passes the bar for continuing.** Inside the whole check it does nearly as well as the network (70% against 77% NO when fine, 86% against 94% of pushes noticed). The network's clear win is on single photos.
- A push made while the check already says YES counts as noticed. That flatters flight 26, where it never says NO.
