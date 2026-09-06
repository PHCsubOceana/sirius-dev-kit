# The Hengbot Sirius has no sleep mode — and it cannot tell you what it draws

*Publication draft — wiki and site. Studio 360 for Sirius, an independent
explorations360 project, unaffiliated with and unendorsed by Hengbot.*

---

The starting observation fits in one sentence, and it is an owner's, not an
engineer's: **switched on, this robot is warm. All the time.** Even lying down.
Even doing nothing. Put your hand on its rear shoulders after an idle hour: it
is hot.

What follows explains why, and how to give it the sleep mode it does not have —
without ever having the one instrument that would have settled it in ten seconds.

---

## 1. "Lying down" is not "at rest"

The firmware offers several lying postures. We send `lie_default_idle`, the most
natural one, and look at what the robot says about itself on its live channel.

The fourteen motors are **working**. Loads from 10 to 172 ‰ depending on the
channel, absolute values summing to between 700 and 1300 ‰, a peak at 307 ‰.
Nothing moves, and everything pushes.

The explanation is visible to the naked eye as soon as you look at the robot
instead of the screen: in that posture, **it holds both front legs in the air**.
This is not a resting position, it is an **actively held** pose. The weight rests
on the rear shoulders — and those are precisely the ones that are hot, while the
front stays lukewarm. The heat is where the work is.

Which holds for everything that follows: **a posture called "lying" tells you
nothing about the effort it costs.** An action's name says nothing about what it
draws.

---

## 2. ★ We are blind to the quantity that matters

Then the obvious question: how much does it draw? And there, a series of closed
doors, each of which has to be listed because each one is a result.

**The motor temperature probes return zero.** The API exposes four motor
temperature values. They read `0 / 0 / 0 / 0`, permanently. We first assumed a
plumbing failure — a bridge not relaying. It is simpler than that: walking the
kernel thermal zones and the `hwmon` sensors of the whole machine, **there is
exactly one thermometer on this robot**, the processor's (`soc-thermal`, around
56 to 63 °C depending on the session). No motor sensor anywhere. **The
measurement does not exist.**

**"Motor load" is not a measurement.** It is a **PWM setpoint**, in parts per
thousand. A servo that is straining, stalled, or holding a heavy load can draw a
great deal while displaying a modest setpoint. Nothing can therefore be concluded
from "12 ‰" — in either direction.

**The per-motor topics are gone.** An analysis of firmware 2.3.6 documented
`/state_sensor/motor_sirius/temperature`, `/current` and `/position` for the
fourteen motors. In 2.5.5 they are **no longer published**: the topic inventory
returns only the fan, the motor mode and the thermal protection. A capability
present in an earlier version, and withdrawn.

**And the battery measures nothing either.** This was the last avenue we looked
at, and the only one left: a `sensor_msgs/BatteryState` message carries voltage
**and current**, and battery current is the whole machine's draw. The topic does
exist. Its contents:

```
voltage: 0.0     current: 0.0     percentage: 0.0
present: false
capacity: 2.25   design_capacity: 2.5      ← configuration constants
```

`present: false`. The node is wired up and does not read the gauge. Ten samples
two seconds apart, all identical. The matching REST routes return empty.

**Bottom line: on this robot there is no current measurement, no voltage
measurement, and no motor temperature measurement.** An owner cannot know what
their machine draws, nor whether a servo is overheating.

---

## 3. The lever, and the false trail before it

Since we cannot measure, we can at least act: **is there a way to release the
servos?**

⚠️ One service has a misleading name: `/scs_config/set_motor_mode` has **nothing
to do with torque**. It is an acceleration-limit toggle — `NORMAL 254`, `GAIT 0`,
`CUSTOM` reserved and unimplemented — and its node is not even active any more.

The lever is elsewhere:

```
/device_modbus/set_motor_torque        sirius_msg/srv/SetMotorTorque

    uint16[] motor_indices     the fourteen motors, 0 to 13
    uint16[] torque_values
    bool     set_all
  → bool success, string message, uint16[] failed_motors, uint32 duration_ms
```

And the scale can be read in the manufacturer's own application: it sends
`torque: 2047` — 2¹¹−1, the maximum — in its motion commands. **The restore path
was therefore written in advance**, which lets you prove it *before* allowing
yourself the outward journey. It is a rule we have held to since this project
began: never cut what you do not know how to give back.

⚠️ The service type does not follow its node's name: it is not
`device_modbus_node/srv/…` as the symmetry suggests, but `sirius_msg/srv/SetMotorTorque`.
It can be read off the machine in one command — `ros2 service type` — and an
"invalid service type" error usually comes from that.

---

## 4. It works — and the physical proof beats the number

Robot lying on the floor, on a forgiving surface. Restore proven first (2047,
`success=True`). Then torque 0.

```
commanded load       307 ‰   →   5 ‰      and it stays there, for two minutes
```

But the number is the less convincing of the two witnesses. The good one is this:

> In `lie_default_idle` the robot **holds both front legs in the air**. At zero
> torque **they drop**. On restore **it lifts them again**.

Binary, visible from three metres, impossible to misread. When you get to choose
your witness, take the one you cannot read wrong.

---

## 5. ★ The trap: the robot re-decides while you are commanding it

First attempt from the standing station: the robot goes into a **loop** — down,
up, down, up. And once lying "at rest", it plays an **idle animation**: the head
sways, the legs move slightly.

It is not at rest at all. And the mechanism is plain as soon as you put together
two facts we knew separately: the manufacturer's application sends
`torque: 2047` **in every motion command**. So:

```
we cut the torque  →  the robot replays an idle animation
                   →  that animation RE-ARMS the torque
                   →  it holds again, it heats again
```

**A posture command addressed to a robot that is still deliberating is not a
command, it is an opinion.** You must first silence what decides — autonomous
behaviour and random actions — then lie the robot down, then cut. And give the
autonomy back on waking, after the torque: you do not hand autonomy to a limp
robot.

⚠️ Practical consequence for anyone measuring: **record the state of the autonomy
in your protocol.** The same test gives opposite results depending on whether it
is running, and nothing on screen will tell you which of the two you are looking
at.

---

## 6. ★ Zero torque does not mean free motors

The robot no longer holds itself up. But the legs **stay stiff**, and you have to
turn the motors with the leg to move them. They do **not**, however, return to
position when you let go.

The temptation is to put that stiffness down to mechanics: there is no knee
motor, and the leg is driven by rods from the shoulder. The test that settles it
costs ten seconds, and it says the opposite:

```
robot SWITCHED OFF    the legs are LOOSE, they hang depending on how you
                      hold the robot
robot at zero torque  it stays STIFF in its position
```

The gearbox is therefore back-drivable. The stiffness is **electrical**.

The explanation rests on a fact that is easy to forget: an H-bridge has **three**
states, not two.

| H-bridge state | to the hand | returns to position |
|---|---|---|
| servoed | hard, and it pushes | **yes** |
| coasting (transistors open) | loose, it hangs | no |
| **braking** (windings shorted) | **resists** | **no** |

Braking is exactly the description: it resists without ever returning. The motor
becomes a generator feeding a short circuit. `set_motor_torque` at zero therefore
sets the torque **limit** to zero — the robot no longer has the force to hold
itself — and leaves a passive brake.

Which left the question that decides everything: **does that brake cost
anything?**

---

## 7. ★★ The power supply is an ammeter — you only have to listen

This robot has always emitted a **very high-pitched whine**. Many adults cannot
hear it; young ears find it unpleasant. That detail, mentioned in passing, is the
key to the whole affair — because a high whine on a servo machine is the
signature of its **power stage switching**, and it follows the supply in real
time, where temperature lags by tens of minutes.

The test is not a silence, it is a **round trip**, done with the ears that can
hear it:

```
action stop      →  noise
reboot           →  noise
put to rest      →  SILENCE
torque given back →  noise
```

Twice, both ways. And one observation worth as much as the result: **the noise
comes from the front, between the two shoulders** — from the body, then, not the
motors. That is the signature of a switching power supply singing louder the more
current it is asked for: magnetostriction in the inductor, the piezoelectric
effect in ceramic capacitors.

Hence the conclusion, and the irony:

> **This machine has no current sensor, no voltage sensor and no motor
> temperature sensor — but its power supply says its consumption out loud.** You
> only had to listen.

The brake therefore costs nothing: shorted windings dissipate only when
back-driven. The robot **stops drawing current**, and the stiffness that remains
is free.

We do not claim to have measured a current: we have no means of doing so on this
machine, and we have just explained why. What we put forward is a convergence —
the commanded load collapsing, the legs dropping, the whine stopping and
returning on demand, and its localisation at the power supply. Each is weak
alone; together they leave little room.

### ★ And the instrument saw nothing — here is why that is useful

Testimony by ear depends on the age of the ear. So we tried to turn it into a
measurement, with the best-placed instrument there is: **the robot's own
microphone**, centimetres from its power supply.

The protocol is three twelve-second phases — torque 0, torque 2047, torque 0 —
and the third is not a luxury: two measurements give a difference, three give a
round trip. We are not looking for a level but for a **sustained line**: a
switching whine is narrow and permanent, where a passing car is not. For each
line we therefore count the fraction of the time it dominates its neighbourhood.

**Result: nothing.** No line is present when awake and absent from both rests.
The best candidate at the relaxed threshold holds 34% of the time against 9% at
rest, where a real whine would give 100% against 0. And the method is not blind:
on the control it produces exactly **one** false detection.

Two reasons, and the first is the one that matters:

- **the robot's recorder runs at 16 kHz.** It therefore sees nothing above
  **8 kHz** — precisely the range where a whine lives that adults no longer hear
  and young ears find unpleasant. The negative does not contradict the ear: **it
  narrows the signal's range to above 8 kHz**;
- **and the session itself was worthless in levels.** The control — the gap
  between two rests supposed to be identical — is **+5 to +7 dB per octave**,
  where the effect sought is only **+2**. The room noise had drifted.

That last point deserves to be said plainly: **without that third recording we
would have read those +2 dB as a confirmation.** A control that costs twelve
seconds saves a wrong conclusion.

Capturing the line would mean sampling higher, and so taking the sound card from
the node that holds it — which cuts the robot's voice and AI until reboot. We did
not do it. A figure is not worth that, when the round trip by ear has already
been reproduced twice.

---

## 8. The lever that exists, and that we do not pull

One question stays open, and we leave it open deliberately: can the motors be
frankly opened rather than braked? On serial-bus servos this is called "torque
enable", and it is a register — number 40, usually — distinct from the torque
limit.

The firmware **contains** what is needed: a `WriteScsRegister` service definition,
the direct write of a servo register. But **no service exposes it** — the node
that should serve it no longer exists in the graph. The safe path has been
removed.

What remains open is raw writing on the servo bus. And there:

⚠️ **We do not do it, and we recommend not doing it.** There is **no read-back
service** at all. You would therefore be writing blind into registers holding the
servo's id, the bus speed and the angle limits. That is how a working robot
becomes a paperweight. Our rule — prove the restore path before the outward
journey — cannot be satisfied here, so we do not go.

---

## 9. What to take away, if you own this robot

**A Sirius that is switched on heats continuously.** Its fourteen servos are
powered from the moment it boots, whatever its posture, including the ones with
the word "rest" in their name. The manufacturer provided no sleep mode.

**You can build it one**, with the manufacturer's own service: lie the robot
down, silence the autonomy, torque 0. The robot settles as gravity decides and
stops drawing current.

**And you will not be able to monitor your motors.** No temperature, no current.
If a servo is straining, nothing will tell you — except your hand, and the whine.

---

## Warnings

⚠️ **Cutting the torque on a STANDING robot makes it collapse.** Any handling of
this kind is done with the robot lying on the floor, on a forgiving surface.

⚠️ **Prove the restore path BEFORE the outward journey**, through the same
service. A robot you put to sleep without knowing how to wake it is a robot you
have broken.

⚠️ **Silence the autonomous behaviour and random actions first**, or the next
idle animation will re-arm the torque without telling you.

⚠️ **Do not write blind on the servo bus.** See § 8.

⚠️ Very hot motors are a range where you burn yourself and a magnet
demagnetises. Between sessions, the right move is not a setting: it is switching
the machine off.

---

*Measurements taken on a Sirius running firmware 2.5.5, on 6 September 2026. No
password, no key, no address and no private-channel content appears in this
publication. Studio 360 for Sirius is independent work by explorations360; the
robot's official application is Hengbot's, and this project does not come from
them.*
