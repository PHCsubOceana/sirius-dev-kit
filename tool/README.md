# Studio 360 for Sirius — user guide

**Studio 360** — development kit *for Hengbot Sirius, an independent project*.

> **Independent project by explorations360 — not affiliated with, endorsed by,
> or supported by Hengbot.** Sirius and Hengbot are trademarks of their
> respective owners. This kit was reconstructed by reverse-engineering the
> robot's API; it is neither supplied nor approved by the manufacturer.

> ## ⚠️ Who this kit is for — read before you begin
>
> **This tool is for people who can code and know what they are doing.** It
> drives a real robot: motors that move, a machine that walks, stands up and
> can fall over. It has no parental safety rails, no authentication, and it
> exposes commands obtained by reverse-engineering that the manufacturer does
> not document.
>
> **Provided as is, with no support and no warranty of any kind.** Nobody
> undertakes to answer questions, fix defects, or keep compatibility with future
> firmware. Some commands are marked "to be confirmed": they may do nothing, or
> do something other than what you expect.
>
> **You alone are responsible for your robot, its surroundings and any damage.**
> Use it on flat, clear ground, staying within arm's reach, and do not run a
> command whose effect you do not understand. If these terms do not suit you, do
> not use it.


*The tool was called "Sirius Studio" up to v2.6; renamed at v2.7 so it would no
longer be confused with the manufacturer's official application. Already-released
archives keep their original filenames.*

**The interface installs on your phone (made functional in v2.8.1).** By default
the helper only listens on this PC; run **`demarrer_telephone.bat`** to make it
reachable over Wi-Fi. The window then shows the address to type into the phone's
browser (the "to open on the phone" line — same network as the PC). Open it, then
"Add to Home Screen": the app opens full-screen, with no address bar, and its own
icon. The five screens are usable at 390 px wide, and zoom stays active if you
need it.

⚠️ Phone mode makes robot control accessible to **anyone on the Wi-Fi, without a
password**: use it only on a trusted network. The cut-out stays active, and PC
mode (`demarrer.bat`) exposes nothing.

On iPhone, adding to the Home Screen is enough. On Android, Chrome reserves the
install prompt for secure addresses: the page remains perfectly usable, but
without one-click install — that is a browser constraint, not a kit one.

**The theme now follows the computer.** The button in the top bar cycles through
dark, light, then "system". In that last mode, the interface switches with the
machine's day/night setting, even while in use. The chosen theme is now applied
before the first render: no more light flash on load.

The version is shown in three places: in the black window at startup, on the
connection screen, and in the interface's top bar. It comes from the
`VERSION.txt` file — a single place to change, everything follows.

---

## Getting started

### With your robot

1. Power the robot on, check that it is on **the same Wi-Fi network** as your PC.
2. **Double-click `demarrer.bat`** — the browser opens by itself.
3. **Enter the robot's IP address in the interface**, then click "Connect".
   It is remembered: next time, a single click on the recent address is enough.

The robot's IP is shown on its screen, in the Network menu.

### Without a robot (discovery, demonstration)

**Double-click `demarrer_simulateur.bat`**, then connect to `127.0.0.1` in the
interface. A simulated robot answers, with data modelled on measurements from the
real one. Nothing can be damaged — ideal for showing off the tool.

### Wandering — the robot roams on its own

The **Wandering** tab shows what the robot perceives in front of it (its distance
sensor, sixteen zones in a 4×4 grid), what it infers from it, and lets you launch
it. The avoidance itself runs **on board the robot**: a network route does exist
(`GET /api/v1/sensor/tof`), but the computation happens on board. So you have to
drop a file onto it, once:

```
scp deambulation.py root@<IP_DU_ROBOT>:/root/
ssh root@<IP_DU_ROBOT>
python3 /root/deambulation.py --service
```

> ⚠️ **On firmware 2.5.5 this will not be enough — and it is not your fault.**
> That firmware **disables the distance sensor at every boot**: the node runs,
> but only ever receives zeros. The tab will tell you so on load, with the date
> of the measurement. Nothing to fix on your side; the feature will resume as-is
> the day the sensor comes back. Verified 2026-09-01.


The Wandering tab then comes alive. As long as this program is not running, it
shows "service unreachable" — that is normal, that is the only thing missing.

> ⚠️ **FLAT GROUND ONLY.** Never on a table, a worktop or a bed, never near a
> staircase, a step or an edge. The robot can see an obstacle in front of it, and
> *in principle* can see a drop — but **this drop detection has never been tested
> at the edge of a real height difference**: do not rely on it. It sees nothing
> behind it. Stay within arm's reach.
>
> On launch, **nothing moves**: the program observes and writes down what it
> would do. The robot only walks if you click **Start**. **Stop**, or the **Esc**
> and **Space** keys, halt it and reset the commands to zero.

### On the phone

**Double-click `demarrer_telephone.bat`** (instead of `demarrer.bat`). The window
shows an address of the form `http://192.168.x.x:8787`: type it into your phone's
browser, on the **same Wi-Fi** as the PC, then "Add to Home Screen" to install
it.

⚠️ This mode opens robot control to the whole Wi-Fi network, **without a
password** — trusted network only.

> The first use installs the Python dependencies (~30 s). After that, startup is
> immediate. Python must be installed — https://www.python.org/downloads/
> with **"Add Python to PATH"** ticked.

To stop everything: close the black window.

---

## ⚠️ The setting to know about: Ground or Desktop

The robot has two **environments**, and this is trap number one:

- **Desktop** — it restricts its gait and wide movements so it won't fall off a
  table. Result: **it moves its legs without going anywhere**.
- **Ground** — full gait, real travel.

Out of the box it is in **Desktop** mode. If your robot marches in place, it is
almost always this — not the battery, not the network. The setting is in
**Dashboard → Modes & behaviour → Environment**.

Another useful thing: the robot **falls asleep after a while of inactivity** and
crouches down. In that state, a walk command does nothing. Wake it up by playing
an action (for example "Standard standing posture") before driving it.

On the robot, this setting is also changed by a **vertical swipe on the head
screen**. The **Ground / Desktop** button in the interface does the same thing
remotely; the **Stand up** button plays the role of the wake-up.

---

## The interface

**Dashboard** — battery, motor temperatures, posture, emotion, ROS nodes, camera
view, quick control, favourite actions.

**Control** — two joysticks like on the Xbox controller: the left one for
translation, the right one for orientation. Mouse and touch. On the keyboard:
`W`/`S` forward-backward, `A`/`D` sideways, `Q`/`E` rotation, **`Space` = stop**.
Below: live telemetry and the API call log.

The **Posture** selector lies the robot down and stands it up. "Stand" replays
exactly the Reset button's action — the safe route, captured from the official
interface. "Down" looks for the matching action in your robot's library and shows
you the chosen name: check by eye that it is the right one the first time.

**Head** — a third joystick, separate, on the Control page. It is *sticky*: the
head keeps the direction you give it when you let go of the knob, which is the
useful behaviour for looking around with the camera. The **Recentre** button
brings it back to neutral. The range is limited to ±26° in yaw and ±20° in pitch,
below the robot's declared domain. This command is the only one in the kit not
yet confirmed on the hardware: if the head does not move, flip the selector to
**Body** and watch the robot's response in the API log — it will tell us which of
the two field names is the right one.

**Camera view** (on the Dashboard) — the video stream arrives live from the
robot, peer-to-peer. Over the image, the **detection boxes** and the **skeleton
points** are drawn in real time. Just below, the **Real-time tracking** panel
lists what the vision can recognise with, next to each name, the number of
objects currently tracked: `Corps (1)`, `Main (0)`… An unknown class that appears
adds itself to the list — this is how we will discover what the on-board model
can really detect.

**Actions** — the robot's library, filterable, with a French translation of the
names (the robot stores them in Chinese).

**System** *(new in v2.7)* — the diagnostics page, and the one that most frankly
says what the robot **does not measure**.

- *Vision* — the detection and face-tracking switches, and the real-time
  perception counters: `face`, `body`, `head`, the frame rate and the age of the
  last one.
- *Thermal* — the **battery temperature** is the only one the robot actually
  publishes, and it is shown. The **four leg probes are mute** on this firmware:
  they return 0, which is written on the screen rather than faked. The **CPU
  temperature is not available**, and the interface says why: it exists neither on
  the robot's WebSocket nor on its REST API; its only known source is an internal
  ROS topic (`/fan_breathing/cpu_temp`) that nothing relays to the web bridge. An
  honest dash is better than an invented number.
- *Motors* — the load of the 14 motors and the state of the cut-out.
- *Metrics* — CPU, disk, active ROS nodes, network, link freshness.

⏳ **Two switches on this page are not tested**, and the interface flags it: motor
**thermal protection** (`MOTOR_SET_THERMAL_PROTECTION`) and **face tracking**
(`VISION_SET_FACE_TRACKING`). Their wire name is certain, their effect is not —
and for the second, the `face_tracker` node **is not running** on this firmware:
the command will probably be accepted without anything moving. If you observe the
opposite on your machine, tell us: that is exactly what we are trying to find
out.

📌 This is face **detection** — knowing that a face is there and where it is. **No
identity-based facial recognition**: the robot does not know *who* is in front of
it, and nothing in its API allows it.

**Modes & behaviour** (on the Dashboard) — the Ground/Desktop environment,
autonomous mode, random actions, AI interaction and voice triggering. The
**autonomous mode** deserves attention: when it is active, the robot decides on
its own and can cancel your commands.

A **Stop** button stays accessible at all times in the top bar, next to the
**autonomous / manual** switch. Since v2.7, this switch really acts on the robot —
previously it sent its toggle to the display only.

---

## Safety

Three protections stack.

**The robot** itself clips joint angles and its workspace
(`joint_clamp_enabled`, `ws_clamp_enabled`) and detects angle jumps.

**The helper** refuses out-of-domain commands *before* sending them. Limits read
off the robot: forward 0.24 m/s, backward 0.16 m/s, sideways ±0.20 m/s, rotation
±1.2 rad/s, pitch and roll ±30°.

**The cut-out** watches the load of the 14 motors. Beyond **850 ‰ sustained for
0.8 s**, it stops the robot and locks the commands until rearmed from the
interface. Threshold calibrated on real measurements: normal operation tops out
at ~540 ‰ whatever the pace, a motor at a hard stop exceeds 950 ‰ in a
*sustained* way.

The stop is **verified**: the helper repeats the command until telemetry
confirms zero speed, and alerts if it does not.

### Best practices

Robot **on the ground**, clear space, kept an eye on during the first tries.
Disable **autonomous mode** during your tests (robot's official interface →
Inner World): otherwise it takes over and cancels your commands. Avoid very long
continuous sessions, the motors heat up.

---

## Folder contents

```
VERSION.txt                  the kit's version number
demarrer.bat                 launch with the robot
demarrer_simulateur.bat      launch without a robot
demarrer_telephone.bat       launch in network mode (phone access)
sirius_helper.py             the robot ↔ browser bridge (+ safety)
deambulation.html            the Wandering page, served on /deambulation
perception.html              the Perception page, served on /perception
boite_noire.html             the Black box page, served on /boite
boite_noire.py               the recorder and replayer of the robot's streams
orgue.html                   the audio-reactive LED organ, served on /orgue
sifflement.html              the sound meter, served on /sifflement
tableau.html                 the Robot life page, served on /tableau
enchainements.html           the Sequences page, served on /enchainements
accueil.html                 the "All tools" page, served on /accueil
yeux.html                    the Eyes and face page, served on /yeux
editeur.html                 the action editor, served on /editeur
miroir.html                  the Mirror, served on /miroir
pilote.html                  AI piloting, served on /pilote
coffre.html                  the Vault, served on /coffre
fabrique.py                  builds looks (GIF) and actions (.avi)
forge.py                     reads and writes the action container
miroir.py                    the Mirror's calculation
coffre.py                    the robot backup (read-only)
restaure.py                  restoring a copy
sirius_mcp.py                the MCP server, started by Claude Desktop
i18n.js                      the translation engine shared by those pages
pont_ros.py                  the HTTP → ROS bridge — to DROP ON THE ROBOT
                             (optional: without it, everything goes over SSH)
deambulation.py              the obstacle avoidance — to DROP ONTO THE ROBOT
                             (see "Wandering" above · flat ground)
mock_robot.py                the simulated robot
ui/                          the web interface
lire_limites_servos.sh       servo limit readout (advanced, SSH)
ecran_tete.sh                head-screen diagnostics (advanced, SSH)
```

---

## What's new in v2.9.4

**The Vault** (`/coffre`) copies what is inside the robot to the PC: actions and
faces, settings and memory, software, previous version. Saving reads over SSH and
writes nothing to the robot; each archive is read back in full before it is
declared good. Copies may contain your Wi-Fi password and your conversations:
keep them to yourself.

**And it can restore.** The page first compares the copy with the robot, writing
nothing, then sends back only the missing or changed files. Those it replaces are
copied to the PC first, so a restore can be undone. Nothing is deleted from the
robot, and everything is read again at the end. The robot's software only goes
back onto the **same version**, with the robot lying down: to change version, you
need the manufacturer's official package.

**The Eyes page is cleaned up.** The UDP control pad, which never controlled
anything on this firmware, is gone along with its `/api/eyes` routes. In its
place, the **Look maker**: an expression, a movement, colours, and the page
builds a GIF at the screen's size (240 × 284), sends it and shows it.

**The Action editor** (`/editeur`) builds a movement pose by pose and turns it
into a real `.avi` action, played by the robot like its own. Planted feet only.
Ranges and speeds are bounded by what was measured on sixteen original actions; a
pose that is too fast is slowed down, and the page says so.

**The Mirror** (`/miroir`): in front of the camera, the robot follows your torso,
sideways and back and forth, feet in place. Nothing is recorded. It stops if the
page closes, if the safety trips, or after five minutes. The head is
experimental: its direction is not verified yet. For leaning forward, the robot
sees you better at chest height than from the floor. **Experimental**: it responds
with a slight delay, and works best when you are alone in view.

**AI piloting** (`/pilote`) connects Claude Desktop, or any MCP-compatible
software, to the kit. Movement is refused until you allow it on the page, and
permission ends when the kit closes. A photo is sent to the AI only when it asks
what the robot sees.

**Security: the helper no longer accepts other sites.** Until now, any web page
open in the same browser could call the helper, and so command the robot, while
the Studio was running. Only the Studio's own pages can now, WebSocket included.
This alone is a reason to update.

**Known limits.** Checked on a real robot (firmware 2.5.5): backup, restoring a
file, the Look maker, the Action editor and the Mirror, side to side. Restoring the software and AI
piloting have only run on the simulator.

## What's new in v2.9.3

**No more raw keys on screen.** In v2.9.2 the LED card of the *Robot life* tab
showed eight key names (`js.ledToutes`, `js.ledUni`…) instead of its labels, in
French and in English alike. The grid was drawn at page load, before the page's
dictionary was installed. Every page now hands its dictionary to
`S360.charge()` as soon as it is defined, and the grid's labels are retranslated
on every language switch without redrawing the card.

**English is complete on all nine pages.** A systematic pass in the browser,
page by page, rendered text and tooltips included: the *Perception* page (Faces /
Gestures / Objects), the *Black box* sizes (KB, MB), the tooltips of the
*Wander* step pad, and a dozen labels in *Sequences* and *Eyes* were still in
French.

**One more check before every release.** `verif_coherence.py` checks that every
page loads its dictionary before any translation call, and that every key in use
exists in French AND in English. It caught a slip while this very version was
being written.

## What's new in v2.9.2

**The tools finally open on top of the interface.** Six of the kit's pages were
served without a single link from the main interface leading to them: they
existed, they were translated, and you had to know their address. A **Tools**
button now opens each of them in a frame laid over the interface, with a close
button and a "Full page" link — **nothing navigates away, the main menu stays
behind**. The first attempt sent the user elsewhere and lost them; this one
moves nothing.

> This is the third time a page has shipped with no entry point. A check now
> forbids it: `verif_coherence.py` compares the helper's page routes against
> whatever cites them, and **refuses the release** if one of them is
> unreachable. It was tested on a rigged kit before being trusted.

**Rest — cutting the torque.** A Sirius that is switched on heats continuously:
lying down, its fourteen servos are still working — 307 ‰ of commanded load, and
the robot's rear hot to the touch, because it is the shoulders that carry.
`lie_default_idle` is not a resting position, it is an **actively held** pose,
front legs in the air.

A card in the *Robot life* tab lays the robot down and cuts the torque on all
fourteen motors. The load drops to **5 ‰** and gravity decides the posture.
Three precautions are wired into it:

- **waking is proven before sleeping** — maximum torque is sent back first, and
  nothing is cut if the service does not answer;
- **the robot is always laid down first** — cutting the torque while standing
  makes it collapse;
- **the autonomy is silenced first**, and given back on waking. Without that the
  robot re-decides its posture while you are imposing one: every idle animation
  sends maximum torque back, and the whole thing loops down/up/down.

The robot stays **stiff** to the touch: at zero torque the windings are shorted,
which brakes without spending anything. Switched off, the legs hang loose — that
is how we found out.

**The 18-LED organ actually works.** It shipped broken, in two ways that said
nothing: the microphone stream was stored in a read-only property — the
exception was swallowed, and **the microphone mode had never started** — and the
analysis loop ran on `requestAnimationFrame`, which does not run when the tab is
in the background. The page now says when its channel fails to open,
distinguishes "no sound heard" from "sound heard, output dark", and starts with
settings that light something up on a laptop microphone. Full chain verified on
the robot: the **12 head LEDs and 6 body LEDs are addressable one by one**.

**A sound meter, to measure instead of listening.** A servo that whines is a
servo being powered: that whine follows the supply in real time, where
temperature lags by tens of minutes and the displayed "load" is only a setpoint.
A page listens to the microphone, shows the spectrum above 2 kHz and tracks a
line's **prominence** — how far the peak stands above its band's median, which
separates "a line appeared" from "everything got louder". With a reference
silence, *wake* / *rest* marks and a scrolling trace. It never talks to the
robot: the microphone does not leave the machine.

**Body posture can be driven in real time — and the kit no longer warns about
it wrongly.** Since July, every response from `POST /api/head` carried a
warning: "command inferred from the firmware, not yet verified on the real
robot". It is verified now. `attitude_control` was tested on the machine, and
its **body** variant does tilt the robot: in a blind series, **four trials
detected out of four, with no false positive** across four null trials. There
is therefore a posture channel that goes neither through an action file nor
through walking.

The signs are established, in the robot's own frame — its left is on the right
of whoever faces it:

| input | effect on the body |
|---|---|
| positive `yaw` | the robot turns towards **its left** |
| positive `pitch` | it leans **forward** |

**And a threshold that explains a false failure.** Below a certain amplitude
the command is sent and simply cannot be seen: **0.20 rad for the body, 0.30
for the head**. A smaller input looks exactly like nothing responding. The
helper now exposes these thresholds in `/api/limits`, and flags in its response
when an input falls below one.

What is **not** established, and what the kit does not claim: the sign for the
head — the two trials contradicted each other — its pitch, never tried, and
whether the posture holds once you stop sending. Measurements, figures and
caveats in `docs/VERIF_MACHINE_20260902_attitude.md`.

**An action written outside the robot plays on it as it stands.** The `.avi`
action format was already decoded; it is now written, compiled and **played**.
The manufacturer's compiler cannot tell our container from his own, and his
player plays ours **with no compilation at all**: dropped in alone, without its
`.sact`, the file is read, demultiplexed and played. Writing a native action
means writing a file.

This is not yet a tool in the interface — the Forge lives beside the kit — but
it is what opens the rest: motion, light and sound at a hundred hertz, in the
format the robot considers its own. Details in
`docs/VERIF_MACHINE_20260902_lecture_action.md`, and in the two publications,
French and English.

**The Black box — the robot's twelve streams, recorded and replayable.** The
robot pushes its state on a single real-time channel: mood, motor load, battery,
behaviour, network, vision… A new tab notes them on the fly into a dated file,
and can **replay** them afterwards, with an editing table: one lane per stream,
an in point, an out point, the speed, and "save the cut", which writes a **new**
file — the original is never rewritten.

> **Replay never talks to the robot.** It re-emits already-written frames to the
> browser, flagged as such, and an orange banner says so for as long as it runs:
> what the other tabs then display is a memory, not the present moment. No Black
> box route commands anything at all.

What it is for, concretely: watching in slow motion the second the robot
stumbled; comparing two settings on the same sequence; measuring a real rate
instead of assuming one; and feeding offline analysis — the first tool to use
it, `analyse_squelette.py`, answers the question "is this skeleton steady enough
to drive a posture?".

The format is JSON lines, one line per event, in the kit's `enregistrements/`
folder. Anything can read it.

**The 18-LED organ — sound makes light.** Twelve head LEDs and six body LEDs
react to music or to the microphone, in three modes: an eighteen-band spectrum,
bass on the back and treble on the ears, or a VU meter. The manufacturer's own
editor addresses only two head LEDs out of twelve; the map of the twelve ear
micro-LEDs was measured on the robot, and the internal API of its onboard agent
confirms it.

> **Sound is analysed in the browser**: nothing the microphone hears leaves the
> machine, only eighteen colours go to the robot. The dedicated channel accepts
> colours and nothing else — **no motor is reachable through it** — and the
> helper clips it at 40 frames per second. On close, the LEDs return to the
> manufacturer's original colour.

A detail only a measured map makes possible: the left ear is wired the other way
round from the right. So the "symmetric ears" box writes the mirror image, for
both to show the same thing. And a "test without sound" button sweeps the
eighteen LEDs one by one — enough to check the wiring in ten seconds.

> Browsers only grant the microphone on a secure address: it works on
> `127.0.0.1`, not from the phone over http. An audio file works everywhere.

**The eight standalone pages finally speak English.** The main interface has been
bilingual for a long time; Wandering, Sequences, Robot life, Eyes, Perception
and the "All tools" page had stayed French-only — and the Black box and the LED
organ were born bilingual. An **EN / FR** button now sits
at the top right of each, and the language follows the one chosen in the main
interface — it is the same key. A change propagates across tabs, frames
included.

> French stays written in the HTML and acts as the **fallback**: if a
> translation is missing, the French sentence shows as-is rather than vanishing.
> A forgotten translation must be visible.

**Two tools were missing from the "All tools" page**: Eyes and Perception. They
are there now, and with the Black box and the LED organ described above the
page is up to seven tabs.

**A "Perception" tab: what the robot sees, live.** One tile per detected class —
bodies, heads, faces, hands — fed by the robot's real-time channel, the same one
that draws the tracking overlays on the Pilot page. The tiles are **always
shown**: zero when the stream is running and nothing is in view, a dash when the
stream is stopped, because then we do not know and a zero would be a claim. It
is not a whitelist either: any unknown class the model reports is appended and
flagged as new. A single switch starts and stops detection, and its label
follows the **actual** state reported by the robot, never the fact that you
clicked. The page also reads, on demand, the robot's working memory — the
perceived facts with the date of their last change.

**A firmware trap, neutralised.** The robot's face-detection route answers
`503 Service Unavailable` when it sees **nobody**, and `200` as soon as a face
enters the frame. That is not a failure: it is an empty result with the wrong
code, and its sibling gesture route answers `200 count: 0` correctly in the same
situation. The kit translates that 503 into "no face" — otherwise an honest tool
greys out a feature that works. Verified on 2026-09-02 by a three-phase
experiment: 503 with nobody present, `count: 1` as soon as someone steps in,
five and eight samples without exception.

**Home-made gestures — the classification the firmware never shipped.** The
2.5.5 release notes announced gestures; the robot's `/vision/gestures` route
answers empty. So the kit does the recognition itself, in the *Perception* tab,
from the **trajectory of the hand's box** sampled at 31 frames per second on the
real-time channel. Four gestures: **wave** (horizontal oscillation), **raised
hand** (high and held), **swipe** (a clean one-way crossing), **hand
approaching** (the box grows).

> **What the kit does not promise.** The robot's skeleton stops at the wrists:
> no thumbs-up, no fingers. And the detections carry **no tracking id** —
> verified 2026-09-02, they only have `class_id`, `class_name`, `confidence` and
> `rect`. So the kit follows **a single hand**, by positional continuity; with
> two people in frame the gestures become doubtful. That is written in the page,
> under the tiles.

Along the way, an undocumented class: the model does report `hand`
(`class_id` 3), where the documentation mentions only `body`, `head` and `face`.

**The ROS bridge — from thirteen seconds to the blink of an eye.** Every
command going through ROS cost **13 seconds**, measured on the robot. It was
neither the robot nor the network: `ros2 service call` starts a whole Python
process that redoes DDS discovery on every call, only to forget what it found.
A client kept alive answers in **5 milliseconds**.

Hence **`pont_ros.py`**, a small server to drop on the robot that keeps its ROS
clients alive and answers over HTTP. Measured end to end from the browser:

| | before | with the bridge |
|---|---|---|
| adjust the mood | 13,000 ms | **300 – 480 ms** |
| show an animation | ~13,000 ms | **680 ms** |
| give the screen back | ~13,000 ms | **760 ms** |

**The kit does not require the bridge.** If it is not running, everything
continues over SSH, more slowly, and the interface says so with the steps to
follow. Every answer carries its `voie`: `pont` or `ssh`.

> **Security.** The bridge listens without authentication, like
> `deambulation.py`. It accepts only **seven named services**, with their
> declared fields — an unknown field is refused. **No motion service is in the
> list**: it can neither make the robot walk nor play a sound. Trusted network
> only, and stop it when you no longer need it.

**A freeze fixed, older than the feature that revealed it.** Every route that
goes through SSH — the face, the tracking, and now the mood — called the
subprocess **directly inside the event loop**. The helper therefore froze
entirely for the duration of the round trip, up to 25 seconds: no WebSocket
relay, no pushed state, interface stuck. The defect dated back to v2.9.0; the
mood buttons, which you click several times in a row, made it obvious. SSH now
runs on a separate thread — measured: the loop goes from **0 to 20 beats**
during two seconds of SSH. The buttons also disarm during the call, so three
impatient clicks do not stack three connections.

**The mood bridge — the robot becomes adjustable.** The Sirius emotional model
is addressable from outside: verified on the machine on 2026-09-02, a write to
pleasure or arousal is accepted, applied to the exact delta, and **the robot's
symbolic state switches on its own** — we watched it go from `calm` to `sad` to
`curled_up`. The *Robot life* tab lets you act on pleasure, arousal and satiety,
and **restore the mood recorded at connection time**.

The kit goes through `/character/adjust`, the door the firmware itself
designates as its source of authority, and which **clamps every call to 50 and
says so**. The kit clamps nothing of its own: it reports what the robot answers.
That is safer — the day the manufacturer changes its clamp, the tool follows
without inventing anything. Details and evidence:
`docs/VERIF_MACHINE_20260902_humeur.md`.

**"Stage" — the scene mode.** Every serious session starts with the same
gestures: pause the autonomous behaviour, switch off random actions, the AI
dialogue and the wake word, turn detection on. The *Robot life* tab now applies
them with a single button — and **restores the previous state** when you leave.

That is the part that matters: a tool that changes the robot's state must know
how to give it back. The kit **captures before touching anything**, shows what
it will restore, and — where it did not know a setting's previous value because
the robot never announced it — **says so** instead of arbitrarily resetting it
to "off". The reference posture is not included by default: it moves the robot,
and an interface toggle must not surprise whoever clicks it. It is opted into
explicitly.

**A real availability table, inside the tool.** The *Robot life* tab gains a
**"What actually answers"** card: one button exercises the robot's read routes
one by one and shows, for each, its code, its response time and a verdict —
*answers*, *answers empty*, *in error*, *silent*. Reads only: no motors, no
sound.

> Three routes are **deliberately skipped** and shown as such: `/ota/check`
> would contact the manufacturer's server, `/network/scan` would trigger a Wi-Fi
> scan, `/action-file/download` would download a file. A diagnostic probe must
> have no effect outside the robot.

The verdict describes the **route's health**, not the content: a `503` on a
vision route means "nothing to see right now", so it counts as *answers*, with
the note spelled out. That is the whole point — never count a working feature
as a failure.

**The measurement behind it.** All 51 read routes were exercised one by one: 41
answer, 3 answer empty, 4 fail — while the manufacturer's capability map declares
them **all** ready, its `availability` field never being populated. Details,
evidence and causes in `docs/VERIF_MACHINE_20260902_disponibilite_reelle.md`.
Two outright defects are reported there: two audio-recording routes return the
same response, and its `is_recording` flag contradicts its own message.

> With no robot connected, the Perception tab shows dashes and a disabled
> button: that is the expected behaviour, not a failure.

## What's new in v2.9.1

**The Eyes tab could not be reached.** Its page existed, so did its route and its
bilingual label — but the entry had vanished from the navigation bar, most likely
removed back when we concluded the eyes could not be driven. The new "Visage —
animations" section shipped in v2.9.0 therefore lived in a page nothing linked
to. The tab is restored, eighth, after Wandering.

> The interface bundle keeps its filename: after updating, force a browser reload
> (**Ctrl+F5**) so you don't stay on the cached one.

## What's new in v2.9.0

This release comes out of a measurement campaign on the robot on 31 August and
1 September 2026 (firmware **2.5.5**). Two important corrections, two verified
additions.

**The distance sensor is disabled by the firmware — Wandering is suspended.**
On firmware 2.5.5 the low-level driver turns ToF avoidance off at every boot
(`setAvoidOff`, `mode=OFF`): the network route answers, but all sixteen channels
are invalid, raw registers included. Comparing against the previous firmware's
OTA backup, kept on the robot, shows that this function **did not exist** before
and was introduced by the update. This firmware offers no way to turn it back on.
→ The Wandering tab now **queries the robot on load** and shows a dated banner
when the sensor is mute; the "Start" button is disabled. The feature is **not
obsolete**: it would work again as-is if the sensor came back. Nothing was
removed from the kit.

**The eyes: a door that works.** Our July negative result concerned the UDP
channel and **still holds**. But the screen will play an arbitrary **GIF** or
**Lottie** through the ROS services `play_gif` and `play_lottie`, with an
absolute path, position, size, infinite loop and eye-layer hiding. Successful
test on 2026-09-01.
→ New **"Visage — animations"** section in the Eyes tab: lists the animations on
the robot, plays one, and hands the screen back. Screen is **240 × 284**. Goes
through SSH, like hand tracking.

**New helper routes**: `GET /api/tof` (grid and availability verdict),
`GET /api/visage/animations`, `POST /api/visage/jouer`, `POST /api/visage/stop`.

**A trap worth knowing**: `POST /api/v1/behavior/pause` **without a valid
`paused` field pauses the robot** — an unknown key is ignored and the default is
`true`. Hit during the session.

**Confirmation**: the **12 head LEDs + 6 back LEDs** this kit has addressed since
v2.8.5 are confirmed by the manufacturer's internal documentation, while its
public editor drives only 2 + 6.

## What's new in v2.8.7

- **Hand tracking — native.** The robot follows your hand with its own kinematics
  (smooth, on-board, no latency). Two switches in the **Vision** tab: *Face
  tracking* and *Hand tracking*, under the **Detection** master. Hand takes
  priority; when it disappears, it falls back to the face automatically.
- **How.** The native `face_tracker` node handles face AND hand (the `follow_hand`
  command on `/face_tracker/control`). The kit drives this mode via a small
  persistent ROS node held on-board through one SSH connection — instant
  switching, nothing permanently installed on the robot.
- **Requires a password-less SSH key** from the PC to the robot (see
  `README_suivi_cible.md`). A command-line script `suivi_cible.ps1` is included
  for tinkerers (`.\suivi_cible.ps1 hand` / `face`).
- **Text fix.** The old, wrong warning "untested command, the face_tracker node is
  not running" is removed everywhere: that node runs and works (verified on
  firmware 2.5.5).

## What's new in v2.8.6

- **CPU / system temperature now shown.** The top-bar pill used to display the
  motor probes, which are muted on this firmware ("—"); it now shows the **real
  CPU temperature** (~57 °C), read live from the robot's WebSocket. The System tab,
  which wrongly declared it "unavailable", now provides it too. (Root-cause fix:
  the robot DOES publish this value — we were looking in the wrong place.)
- **Face tracking confirmed, independent of Detection**: texts and docs no longer
  say "untested" — tracking runs on-board and works with Detection off.
- **Firmware 2.5.5 compatibility verified.** After updating the robot to 2.5.5,
  driving, LEDs (UDP 8768), the API and network commands respond as before: no
  regression on the kit side.

## What's new in v2.8.5

- **LEDs — per-LED control.** Both ears are shown as clock dials (6 points each,
  1 = twelve o'clock, clockwise) and driven LED by LED, like the 6 back LEDs; an
  **Identify** mode lights one diode at a time. The 4 tail/junction lights are not
  colour-addressable — they are the battery gauge (from the official manual). The
  helper now drives 12 head channels instead of 2.
- **Mood plane fixed.** Valence / arousal / satiety are read on the robot's 0–100
  scale, so the marker reflects the real state (lying down = calm, at the bottom)
  instead of sticking to the top-right corner.
- **Robot life reorganised**: Audio volume and Head screen moved up; Recent
  interactions and AI dialogue grouped above the motor load.
- **Main interface**: a **Reset** button in the top bar, and **Recovery** fixed —
  it now triggers the robot's real get-up-after-a-fall routine (`/api/recovery`),
  distinct from simply standing back up.
- **Wandering**: a banner at the top of the page reminds that nothing works
  without the on-board service (launched over SSH / by `deambulation_robot.bat`),
  linking to the wiki; and **stronger drop anticipation** (node v16) — it stops
  advancing the instant a drop is suspected, and a single fully-lost floor zone now
  triggers, to catch diagonal approaches. ⚠ This reduces the risk, it does not make
  a table safe: stay within arm's reach.

## What's new in v2.8.4

**The new tools are tabs of the main interface** — nothing else to open. Menu
order: Dashboard · System · Robot life · Actions · Sequences · Control ·
Wandering.

- **Robot life** — dashboard: the robot's mood (pleasure, arousal, satiety,
  fatigue), **audio volume**, **LEDs** (2 on the head, 6 on the body), **head
  screen** (text message and animations from its library), battery, network, load
  of the 14 motors, touch interactions, logs, reset of the AI dialogue memory.
- **Sequences** — "Play Blocks" editor: animations, random-draw groups, pauses
  and wandering blocks placed end to end, looping or not; save to the PC,
  JSON export/import.
- **Wandering** — redesigned in three columns (see / measure / act), with
  **step-by-step walking** (movements bounded in strides), a **Wake / Stand up**
  button and camera on demand.
- **`deambulation_robot.bat`** — drops the node onto the robot and launches its
  service with the right ROS environment, in one double-click.
- Fixes: end of the left bias in avoidance, reversing on drop detection now
  bounded, the head's "Recentre" button that really commands the robot, and
  removal of a polling loop that was saturating the bridge.

⚠️ **The interface (`ui/`) is a hand-patched build** to add these tabs and two
fixes. A future rebuild of the frontend from source would overwrite these
changes: they would have to be reapplied.


This version adds several modules, all linked by a **common navigation** at the
top of each page. Entry point: **`/accueil`** (opens from any page via the "Home"
menu).

- **Home** (`/accueil`) — a hub with one tile per module.
- **Sequences** (`/enchainements`) — "Play Blocks" editor: you place animations,
  groups (random draw), pauses and "auto-wander" blocks one after another, then
  launch the cycle (looping or stopping at the end of the cycle). Sequences are
  saved to the PC (via the helper) with a browser fallback and JSON export/import.
- **Eyes and face** (`/yeux`) — shows a GIF or Lottie on the robot's screen, and
  makes your own looks. Screen only — no motors, no sound.
- **Life & System** (`/tableau`) — dashboard: mood (valence/arousal/satiety/
  fatigue), **audio volume**, battery, network, load per motor (14), touch
  interactions, logs, reset of the dialogue memory.
- **Wandering** — two additions: a **Wake / Stand up** button (wakes and freezes
  the robot standing: ground mode + autonomous paused + hold upright — useful at
  first startup), and **step-by-step walking** (movements bounded in strides).
- **Audio volume** — adjustable from 0 to 100 (`audio_volume` parameter of the
  `wmix_audio_player_node` node, command verified on the official interface).
- Wandering node fixes (v15): end of the left bias in avoidance, reversing
  triggered by a drop now bounded, and optional animation played when approaching
  an obstacle before reversing.

## Troubleshooting

**"Cannot reach the robot"** — check the IP, and that the robot and PC are on the
same network.

**The browser does not open** — go to http://127.0.0.1:8787

**"Python not found"** — install Python with "Add Python to PATH" ticked.

**It moves its legs but does not advance** — two possible causes: it is in
**Desktop** mode (switch to **Ground** in Modes & behaviour), or the requested
speed is too low. Raise the speed slider: at 0.24 m/s the robot walks at full
amplitude.

**It does not react at all** — either it is asleep (play an action to wake it
up), or **autonomous mode** is active and cancelling your commands (turn it off
in Modes & behaviour).

**Seeing what's happening** — the helper's API is documented and testable at
http://127.0.0.1:8787/docs
