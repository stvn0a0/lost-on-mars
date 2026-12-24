# Lesson 7: the whole story, and the questions you'll get

## The story in a minute

"NASA's Mars helicopter had no GPS. It added up its own motion, and small errors piled up to 68 m on the flights I tested. I match its photos to a map from orbit to find it again. The hard part is that sand ripples look alike, so a match can be wrong and look great. So I trained a small network that answers 'am I lost?'. I kept four flights sealed until everything was locked. On those, photos within 5 m went from 30% to 61%. Two flights still got lost, but the program mostly knew. The whole thing runs in your browser."

Practice saying it without looking. Then stop talking. The next question is theirs.

## Seven questions

Answer each out loud before you open it.

**1. Your truth and your motion both come from NASA. How do you know you aren't grading the filter against its own input?**
*Hint: what did you do by hand?*

<details><summary>Answer</summary>

On flight 13, NASA's path stays within 0.8 m of the helicopter's own log, so it probably is that log. That's why I placed photos on the map by hand: 36 on five open flights, and 54 on the four sealed ones. The final test's positions use only those marks. They repeat to a typical 1.2 m, though two of five repeats were 5 and 9 m apart. One thing is still shared: my marking tool uses the logged height, tilt and short-range motion too.

</details>

**2. Ten photos in a row agree on the wrong place. How does your program notice?**
*Hint: are they ten separate witnesses?*

<details><summary>Answer</summary>

Neighboring photos show the same ground, so they share their mistakes. Two things guard against that. A photo's vote shrinks when little of its ground is new. And the network looks at the photo and the map directly, instead of trusting agreement. It isn't perfect: on the final flights it said "not lost" on 3 of 17 lost photos.

</details>

**3. What did training add over the plain match score, and is that more than noise?**
*Hint: two numbers, never one.*

<details><summary>Answer</summary>

For single photos on 11 flights, the network ranks right above wrong matches 97% of the time. The match score gets 59%, and the best simple rule 90%. On the sealed flights the full check said "not lost" on 28 of 37 fine photos with the network and on 9 of 34 with the match score. But the match score was never wrong when it said so (0 of 9), and the network was wrong on 3 of 31. So it's far more useful, and a bit less careful. With four flights I wouldn't claim more.

</details>

**4. You assume flat ground. How far off are you with 2 degrees of tilt error, or 1 m of height error, at 10 m up?**
*Hint: draw a triangle.*

<details><summary>Answer</summary>

Tilt: 10 m x tan(2 degrees) = 0.35 m. Height: the picture comes out 10% too big or small, so a rock 15 m from the center lands 1.5 m off, while the center stays put. The matcher tries heights of 90, 100 and 110% for that reason. Both are small next to the 5 m line.

</details>

**5. Why a grid filter instead of a Kalman filter or particles?**
*Hint: what does the belief look like on a field of ripples?*

<details><summary>Answer</summary>

It has several hills, one for each place that looks right. A Kalman filter keeps one hill, so it would have to choose too early. Particles can hold several, but they can die out in the right spot, and results change from run to run. With only two numbers to track, east and north, a grid is cheap, repeatable and easy to draw.

</details>

**6. Why correlation instead of a big pretrained matcher like the one JPL tuned?**
*Hint: where does it have to run?*

<details><summary>Answer</summary>

It has to run in a browser, and I wanted to be able to explain every step. Correlation is a few hundred lines of C++, and a normal search takes about 0.1 s per photo on my PC. The price is accuracy. JPL and OnePeak report better positions, and I say so on the page. I never tested a big matcher here, so I can't say how much better it would do on my flights.

</details>

**7. Your forecast scored 0.80 and then 0.48. What happened?**
*Hint: how many flights was the 0.80 from?*

<details><summary>Answer</summary>

I wanted to predict from the map alone where matching fails. On three flights it scored 0.80. Before trusting it, I wrote down a pass line of 0.70 and tried eight new flights: 0.48, a coin flip. The pattern belonged to those three flights. So I dropped the forecast and built the check that looks at the photo as well.

</details>

## If they ask what you'd do next

Recovery. Noticing works (80 of 80 pushes), coming back doesn't (29 of 80). I'd first find out why flights 21 and 28 fail, then test one fix on flights nobody has looked at. The four sealed flights are used up.

## Remember

- **Flatten, compare, combine, judge.** Everything hangs on those four words.
- **30% to 61% within 5 m,** on 54 hand-marked photos from four unseen flights.
- **Two flights ended worse than the log alone.** Say it before they find it.
- **"Not lost" was wrong 3 of 31 times.** It said so on 28 of 37 fine photos.
- **Noticing isn't recovering:** 80 of 80, and 29 of 80.
- **The idea is JPL's.** Mine are the matcher, the filter, the network, the browser version and the test.
