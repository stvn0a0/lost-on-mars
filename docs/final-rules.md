# The final test: rules, fixed before it runs

Flights 11, 15, 21 and 28 were set aside at the start. The program has never run on them. It runs once, after everything is frozen, and whatever comes out is published. There's no pass line.

## What's frozen

- The code, under the git tag `final`.
- One network, trained on the 11 open flights with the settings from round 1 (`src/lostmars/frozen/net.bin`). Ten flights teach it. Flight 9 picks the best training pass, as in round 1.
- The check: NO at 0.45 or more with a spread of at most 5 m, YES at 0.40 or less. Round 1 chose these for all 11 flights.
- The same check with the plain match score as judge, its limits chosen on the 11 open flights by round 1's method (`src/lostmars/frozen/match.json`).
- The photos are the web versions (JPEG quality 85), so the test and the page see the same pictures.

## What counts as true

- **My hand marks:** 15 photos per flight, evenly spaced in time, chosen before I saw them. The page never showed me the program's answer or NASA's path.
- **The page did lean on NASA's path a little.** The piece of map it shows is centered on that path, moved by a random shift of up to 30 m, with 90 m to each side. A dashed circle of 45 m showed where the middle usually is. At first the text said "must" be inside. Before the lock it was changed to say the true place can be outside.
- Photos I couldn't place are counted and reported. They can't be scored.
- Near means within 5 m, lost means more than 10 m off. On the open flights my repeated marks were typically 1.2 m apart, so round 1's distances stay. But two of the five repeats were 5 and 9 m apart. The sealed photos have no repeats, so how rough these marks are can't be measured, and some photos near the 5 m line will be counted wrong.
- Slips, such as a mark saved without moving anything, are looked for before the run, by `marker/check.py`. I redo or confirm those photos without seeing any result.

## What's measured

1. **Position, on marked photos.** Share within 5 m, median error, and error at the last marked photo, for each flight. Beside it, three simple methods:
   - the log alone
   - each photo alone: its best match within 90 m of the log
   - the same filter, but every photo gets a full vote, even if it shows no new ground
2. **"Am I lost?", on marked photos.** How often it says NO when it's fine, how many NO answers are wrong, and on how many lost photos it said NO. All three beside the plain match score.
3. **Pushes.** 20 per flight, 100 m, moments and directions from random seed 7, as in round 1.
   - Noticed: it says YES within 10 photos.
   - Some pushes begin while it already says YES or is still searching 150 m around after a YES. Those prove little: the push stays inside the search. Both shares are shown with and without them.
   - Back: within 5 m at the last photo above 4 m among the 40 after the push. Near the end of a flight there are fewer than 40. That photo usually has no mark, so here the truth is NASA's path moved to pass through my marks, or the plain path if I couldn't place any photo of that flight.

Counts stand next to every percentage. Ranges are 95%, from drawing flights and blocks of neighboring photos again and again. With four flights they'll be wide. If something happened never or always, drawing again can't give a range, so the table says "too few to say".

## Once means once

- The program refuses to run without the tag, with changed files, without all 60 marks, or if a result already exists.
- If it crashes, the crash may be fixed and the test run again. It must use the very same marks, and the result lists everything that broke. A run that goes silent counts as a crash. A bad number doesn't.
- Afterward the browser version runs on the same photos, and the result says how often the two agree.

## What it can't show

- Four flights over one crater, by one helicopter. Nothing here says how it would do elsewhere.
- My marks use the logged height and tilt, and the logged motion that joins neighboring photos into a strip. The program uses the same log. An error there would hit both.
