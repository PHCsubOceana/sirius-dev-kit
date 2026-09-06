# Teaching a robot a gesture by standing in front of it — and checking that it learned

*Publication draft — wiki and site. Studio 360 pour Sirius, an independent
project by explorations360, unaffiliated with Hengbot.*

---

An earlier publication showed that the Hengbot Sirius action format can be
decoded, rewritten, and that the robot plays our files without even going
through its own compiler. It ended on a passing remark: a "standing" action fits
in six numbers, the four feet never moving by a thousandth — *exactly the shape
a human torso knows how to give, but that is another story.*

Here is that story. A person stands in front of the robot, moves for twenty
seconds or so, and the robot replays their gesture. Not a loose approximation:
**the same gesture, and it can be measured.**

What follows also tells the mistakes. There were many, and two of them cost an
evening chasing artefacts that did not belong to the machine. They are in the
text because they are the useful part.

---

## 1. What the robot sees, and what it merely believes it sees

The Sirius returns a skeleton: nineteen points per person, about thirty times a
second. Each point carries coordinates and a **score**.

First result, and it overturns intuition: **all nineteen points are filled in
one hundred per cent of the time.** None is ever missing. Which means nothing at
all — when the model cannot see, it **extrapolates**. A presence of 100 %
measures the model's policy, not the quality of the observation.

*Read the score, never the presence.*

And the score depends on something unexpected: **the height of the camera.**

| | robot on the floor | robot at chest height |
|---|---|---|
| shoulders | 0.23 / 0.29 | **0.96 / 0.97** |
| one shoulder's jitter | 10 – 12.5 px | **2.2 px** |
| frames carrying a skeleton | 73.9 % | **100 %** |
| tracking identity | lost twice | **unbroken** |

The explanation is geometric and becomes obvious once written down: **a
thirty-centimetre robot sitting on the floor, looking at a standing human, mostly
sees their legs.** Ankles were flawless, shoulders guessed — and shoulders are
precisely what is needed.

That explanation made a prediction that could have failed: raising the viewpoint
should make the shoulders **overtake** the ankles, not merely improve alongside
them. They do overtake them — 0.96 against 0.90.

> **The framing rule**, for anyone repeating this: robot at chest height, or the
> person two to three metres away. **Whole torso, centred, not touching the
> edges.** The top of the head may leave the frame without harm: that is
> measured — the ear goes from 0.10 to 0.88 while still touching the top of the
> image.

---

## 2. Six numbers, and three decisions that settle everything

The skeleton is **flat** — two dimensions. The action wants six numbers per
frame: three translations and three body angles, plus two for the head. Three
choices bridge the gap, and none of them is neutral.

**The person is compared to themselves.** Every quantity is expressed in
shoulder widths, and the deviation is measured against their own neutral pose,
taken over the first seconds. The same lean therefore gives the same number at
one metre or at three, and for any build.

⚠️ **But not by the current frame's shoulder width.** This was the costliest
mistake. Shoulder width is only about forty pixels and wobbles by 7 %, whereas
the shoulder-to-ankle distance is two hundred pixels and wobbles by 2 %.
Dividing by that small noisy number injected into the height axis a noise worth
**121 % of its useful scale**: the axis was being walked from stop to stop by
skeleton jitter alone. The denominator must be the **neutral** pose's width —
the median of two seconds, eight times less noisy.

> **You do not smooth a signal whose noise equals its scale.** You renormalise
> it, or you leave the axis at rest. More smoothing changed nothing, and that is
> what put us on the trail.

**Pitch rests on a hypothesis, and the tool says so.** A flat skeleton cannot
tell leaning forward from leaning back: both shorten the torso the same way. The
convention chosen is "shortened torso = leaning forward", and an option flips
it. It is a hypothesis, not a measurement, and it is written in the report the
tool prints.

**Speed is capped at the manufacturer's own.** Measured on its own actions, the
fastest axis it ever allows itself moves by **0.012 per frame**. Our first
attempt ran at **0.061** — five times faster, simply because a human gesture
resampled to a hundred hertz asks the servos for a speed the manufacturer never
asks for. The tool therefore caps each axis at the maximum observed in its own
actions, and counts the capped frames.

---

## 3. A neutral pose that was not neutral

Calibration takes the median of the first seconds as its reference. If the
person is still moving then — because they are walking back from the keyboard
after starting the recording — **the whole gesture is measured against a pose
that was never held.**

There is a clear symptom: the action **starts at 100 % of its amplitude** and
its first move is to leave it. Two checks now say so, and an option discards the
beginning of a session. With three seconds dropped, the start falls to **2 %**.

> The first version of that check cried wolf on a perfectly still session: it
> was measuring skeleton jitter, not movement. It had to be smoothed first, then
> tested **both ways** — silent on stillness, triggered by movement.

---

## 4. The robot plays the file, and needs nothing else

The written action is placed in the robot's library and played by its native
player. **The `.avi` alone is enough**, without the compiled binary that usually
accompanies it: identical checksum from the PC all the way to the library, and
the player announces our file.

The written curve resembles the recorded choreography: still, leaning one way,
upright, leaning the other with six millimetres of hip shift, crouched with the
head low, back up.

**But the observer saw something else.** They reported "fast up-and-down
wobbling", whereas the file mostly contains slow lateral leans of 0.13 rad —
just below the perception threshold measured separately, where 0.10 was not seen
and 0.20 clearly was.

> **The eye sees speed, not amplitude.** A 0.095 rad jump in half a second is
> striking; the same deviation spread over three seconds goes unnoticed. Which
> is exactly why an instrument is needed.

---

## 5. ★ And it follows — measured, not eyeballed

The inertial unit is read during playback and compared to the curve **written in
the file**. Both terms are known: there is no longer a resemblance to judge, but
a coefficient, a slope and an offset to measure.

| axis | written amplitude | measured | **correlation** |
|---|---|---|---|
| roll | 0.251 rad | 0.227 | **−0.840** |
| pitch | 0.244 rad | 0.242 | **+0.782** |
| *no-relation control* | | | **+0.229** |

**The control is the same written curve read backwards in time**: same shape,
same distribution, no possible causal link. A correlation is not read in the
absolute, it is read against that number.

And an internal check that could have failed: the two axes, aligned
**independently**, point to the **same offset** between command and movement —
two hundred milliseconds. Two separate measurements landing on the same latency
is physical latency, not a lucky fit.

---

## 6. What the robot does with a pure-axis command

To find out, two staircase actions: one axis moved, three amplitudes in both
directions, each step held for nearly two seconds with a return to rest in
between.

| axis | gain | linearity | cross-talk |
|---|---|---|---|
| **pitch** | **0.94** | proportional, 7 % spread over ×2.7 amplitude | ~5 % |
| **roll** | **0.77** | 13 % spread, gain rises with amplitude | < 3 % |

The body therefore reaches **94 % of what is asked in pitch and 77 % in roll**,
with no measurable mixing between axes. Roll responds less well, and less well
to small commands — and it is also the axis whose resting posture drifts the
most. The two hang together: something binds laterally. That is a fact, not yet
an explanation.

---

## 7. ★ And the warning that matters to anyone reading this inertial unit

`GET /api/v1/sensor/imu` returns a quaternion, an acceleration and an angular
velocity, with a data age of zero to a few milliseconds. It is a real, calibrated
unit: two independent derivations of tilt — from gravity and from the quaternion
— land within a tenth of a degree of each other.

**And yet roll and pitch must not be read from the quaternion.**

The same file, replayed twenty minutes later without moving anything, returned
the **same amplitude** and the **same gain**, with a direction **rotated by two
hundred and eight degrees**. Amplitude preserved and direction turning is not a
machine changing behaviour: it is a frame turning.

The cause is known and was in our own notes that very morning: **with no
magnetometer, yaw drifts freely** — and that drift enters the Euler
decomposition, carrying roll and pitch along with it.

**The remedy is the accelerometer.** Gravity is read in the *body* frame and
knows nothing of yaw. Read that way, the robot's response is clean — and that is
what produces the figures in §6.

With one limit worth stating: **tilt derived from gravity is only valid at
rest.** As soon as the body accelerates, its own acceleration adds to gravity. In
one recording of a hundred and three readings, seventeen were taken in motion —
and they were enough to make the pitch amplitude read 0.652 rad for an action
asking 0.246. **Counting them is not enough: they must be discarded.**

> **A known limitation of an instrument must be checked in every measurement
> that uses it, not merely written down once.** Three hours were spent chasing
> an "axis mixing" that was this drift, in a file set that already carried the
> caveat.

---

## 8. What it opens, and what it does not prove

The full chain holds: a human in front of the robot, a skeleton recording, an
action written by us, played by the native player — and a body that follows the
curve, with numbers to say so.

What it does not establish:

- **one session, one person, one geometry.** None of these figures is a general
  property of the machine;
- **the naming of the nineteen points remains a reading hypothesis.** The
  manufacturer does not document the order of its points; "left shoulder" means
  "the sixth point", and the correspondence is not established;
- **the direction of pitch rests on an assumed convention**, the skeleton being
  flat;
- **yaw is not observable** on this unit, and is not measured.

---

## Warnings

⚠️ **Playing an action plays all of its tracks, motors included.** An action
written from a human is not tried "just to see": robot on the floor, clear space,
within arm's reach, stop button ready.

⚠️ **Stay within the range of values observed in the manufacturer's own
actions** until the machine's real limits are known, and keep the four feet at
the official coordinates.

⚠️ **Never overwrite a file in the robot's library.** A prefixed name, and a tool
that refuses to write over anything — checking **every** destination before
writing a single one.

⚠️ **A skeleton recording is body data.** The recordings from which every figure
in this publication is drawn never left their author's machine: no image, no
trajectory, no capture circulates. Only the statistics above are published, and
the tools that read those files never copy out a trajectory — the resulting
action contains no skeleton coordinate.

---

*Measurements taken on a Sirius running firmware 2.5.5, on 3 September 2026. No
password, no key, no private-channel content appears in this publication. Studio
360 pour Sirius is an independent work by explorations360; the robot's official
application is Hengbot's, and this project does not originate from them.*
