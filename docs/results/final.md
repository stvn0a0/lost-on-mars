# The final test

The rules were fixed before the run: [final-rules.md](../final-rules.md). There's no pass line.

I could place 54 of 60 photos by hand. Near means within 5 m, lost means more than 10 m off.

## Where is it?

| Method | Within 5 m | 95% range | Median error |
|---|---|---|---|
| the log alone | 16 of 54 (30%) | 14 to 49% | 14.5 m |
| each photo alone | 24 of 54 (44%) | 23 to 65% | 35.3 m |
| the filter with full votes | 31 of 54 (57%) | 32 to 78% | 2.4 m |
| the program | 33 of 54 (61%) | 32 to 83% | 2.5 m |

Flight by flight, the share within 5 m and the median error:

| Flight | Photos placed | the log alone | each photo alone | the filter with full votes | the program |
|---|---|---|---|---|---|
| 11 | 14 of 15 | 3 of 14 (21%), 17.4 m | 8 of 14 (57%), 1.8 m | 10 of 14 (71%), 1.1 m | 10 of 14 (71%), 1.0 m |
| 15 | 14 of 15 | 6 of 14 (43%), 7.8 m | 8 of 14 (57%), 1.5 m | 9 of 14 (64%), 0.9 m | 12 of 14 (86%), 1.4 m |
| 21 | 14 of 15 | 3 of 14 (21%), 21.9 m | 5 of 14 (36%), 48.4 m | 4 of 14 (29%), 28.9 m | 4 of 14 (29%), 55.9 m |
| 28 | 12 of 15 | 4 of 12 (33%), 12.5 m | 3 of 12 (25%), 91.1 m | 8 of 12 (67%), 3.0 m | 7 of 12 (58%), 4.1 m |

How far off at the last marked photo:

| Flight | the log alone | each photo alone | the filter with full votes | the program |
|---|---|---|---|---|
| 11 | 21.3 m | 122.1 m | 0.5 m | 1.1 m |
| 15 | 25.5 m | 83.2 m | 89.6 m | 3.3 m |
| 21 | 53.2 m | 54.8 m | 17.7 m | 107.9 m |
| 28 | 67.9 m | 125.6 m | 117.8 m | 87.3 m |

## Does it know when it's lost?

| Judge | NO when fine | 95% range | NO but lost | 95% range | Lost photos where it said NO |
|---|---|---|---|---|---|
| network | 28 of 37 (76%) | 44 to 98% | 3 of 31 (10%) | 0 to 23% | 3 of 17 (18%) |
| plain match score | 9 of 34 (26%) | 9 to 42% | 0 of 9 (0%) | too few to say | 0 of 20 (0%) |

| Flight | Marked photos lost | NO when fine | NO but lost | Lost photos where it said NO |
|---|---|---|---|---|
| 11 | 3 of 14 (21%) | 10 of 11 (91%) | 1 of 11 (9%) | 1 of 3 (33%) |
| 15 | 1 of 14 (7%) | 6 of 13 (46%) | 1 of 7 (14%) | 1 of 1 (100%) |
| 21 | 9 of 14 (64%) | 4 of 5 (80%) | 1 of 5 (20%) | 1 of 9 (11%) |
| 28 | 4 of 12 (33%) | 8 of 8 (100%) | 0 of 8 (0%) | 0 of 4 (0%) |

## After a push of 100 m

| Flight | Noticed within 10 photos | Began while it already searched wide | Noticed, without those | Back within 5 m | Back, without those |
|---|---|---|---|---|---|
| 11 | 20 of 20 (100%) | 4 | 16 of 16 (100%) | 10 of 20 (50%) | 8 of 16 (50%) |
| 15 | 20 of 20 (100%) | 10 | 10 of 10 (100%) | 9 of 20 (45%) | 3 of 10 (30%) |
| 21 | 20 of 20 (100%) | 12 | 8 of 8 (100%) | 3 of 20 (15%) | 3 of 8 (38%) |
| 28 | 20 of 20 (100%) | 7 | 13 of 13 (100%) | 7 of 20 (35%) | 7 of 13 (54%) |
| all | 80 of 80 (100%) | 33 | 47 of 47 (100%) | 29 of 80 (36%) | 21 of 47 (45%) |
| all, plain match score | 80 of 80 (100%) | 62 | 18 of 18 (100%) | 24 of 80 (30%) | 4 of 18 (22%) |

95% ranges for all flights: noticed too few to say, back 17 to 54%.

Run on 2026-12-23 17:55:26 with code 37c0c1b48e5b. Fingerprint of the marks: 0e099c06e2d79e9c.

## The version in the browser

It ran on the same flights afterward, pushes included: 3700 photos above 4 m. Its place is within one map pixel on 100.00% of them, and its answer is the same on 100.00%.

## What this means

Written after the run. It changes nothing above.

- **Two flights are rescued, two aren't.** Flights 11 and 15 end 1.1 and 3.3 m off instead of 21.3 and 25.5 m. Flights 21 and 28 get lost partway and end worse than the log alone.
- **On those two it knew.** From the moment it got lost for good, it said YES at every marked photo.
- **The three wrong NOs aren't all near misses.** They were 41 m (flight 11), 24 m (flight 15) and 12 m (flight 21) off.
- **The network makes the check useful, not safer.** With the plain match score it was never wrong when it said NO, but it said NO on only 9 of 34 fine photos.
- **Weighing new ground didn't clearly help:** 33 of 54 photos within 5 m with it, 31 without.
- **Recovery is worse than on the open flights:** back after 36% of pushes, against 50% there.
- These four flights are used up. Any later improvement needs flights nobody has looked at.
