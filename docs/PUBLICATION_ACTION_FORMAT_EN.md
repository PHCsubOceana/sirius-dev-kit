# The Hengbot Sirius action format: decoded, written back — and played

*Publication draft — wiki and site. Studio 360 for Sirius, an independent
explorations360 project, unaffiliated with and unendorsed by Hengbot.*

---

The Sirius dances. It leans, it sits, it looks around, its ears change colour —
and all of it comes out of files the manufacturer calls "actions". There are a
hundred and eighty of them on the machine. You can play them through its API,
list them, even download them. But nobody, as far as we can tell, had ever
published **what is inside one**.

That is now done. And not merely read: **written**, then **played**. The
manufacturer's own compiler, the one running on the robot, cannot tell the
difference between an action that came from him and an action we made. And his
player plays ours **without going through that compiler at all**.

---

## 1. An action file is a video file

The first surprise is the extension: `.avi`. Not a house format in disguise, not
a proprietary container — a **standard RIFF/AVI**, the 1992 one, which any video
tool opens without complaint.

```
RIFF 'AVI '
  LIST hdrl
    avih                      10,000 µs/frame  →  100.0 frames per second
    LIST strl × N             N streams, all "vids", codec Y800
      strh  strf  JUNK
  LIST INFO → ISFT            "Lavf61.7.100"
  LIST movi                   00dc / 01dc / … interleaved
  idx1
```

Greyscale video streams, 172 to 700 pixels wide and **exactly one pixel tall**.
A video player will show you a few grey lines flickering.

That is the trick: **a "frame" is not a frame**. It is a line of JSON text,
padded to a fixed size. The manufacturer used a video container as a
multiplexer of synchronised tracks — which, after all, is what a video container
is.

| Stream | Chunk | Size | Contents |
|---|---|---|---|
| 0 | `00dc` | 500 B | **Motion** — pose of the body, the feet and the head |
| 1 | `01dc` | 200 B | **Led** — 2 head colours, 6 body colours |
| 2 | `02dc` | 400 B | **Ui** — the four eye layers |

### ★ And there is not one shape, but three

That table describes the most common shape, and it is not the only one. Across
the whole directory — 228 actions announced by the robot, **103 whose source
`.avi` still exists** — the same reading gives three:

| Shape | Files | Streams |
|---|---|---|
| **four streams** | **56** | Motion 500 · **audio 172** · Led 200 · Ui 400 |
| three streams | 43 | Motion 500 · Led 200 · Ui 400 |
| two streams | 4 | Motion **700** · Ui 400, no LED |

Three things follow, and none of them is visible on a single file.

**A track's size is not fixed.** The Motion track is 500 bytes in most actions
and **700** in those where the feet take coordinates with three decimals. It is
the room it needs, rounded up.

**The streams do not all run at the same rate.** In the two-stream shape, `strh`
declares 100 frames per second for Motion and **20 for Ui** — 250 chunks against
50. An action can therefore animate its posture five times faster than its eyes.

**And a stream's number does not say what it holds** — which brings us to the
trap in the next section.

One frame of the Motion track, verbatim:

```json
{"cmd": "Play_Keyframe", "acc": "Fastest", "speed": "Fastest", "time": 10,
 "Body": {"tran_x": -19.852, "tran_y": 0.0, "tran_z": 164.768,
          "roll": 0.0, "pitch": 0.05, "yaw": -0.0},
 "FootPoint": {"FrontLeftLeg": {"x": 80.0, "y": 70.0, "z": -0.0},
               "FrontRightLeg": {"x": 80.0, "y": -70.0, "z": 0.0},
               "BackLeftLeg": {"x": -80.0, "y": 70.0, "z": -0.0},
               "BackRightLeg": {"x": -80.0, "y": -70.0, "z": 0.0}},
 "Head": {"pitch": 0.0, "yaw": 0.0}}
```

The `"time": 10` confirms the rate: ten milliseconds per frame, one hundred
hertz.

### The padding is made of spaces

A tiny detail, and yet: the padding byte is **0x20, the space**, not the null
byte. Across all 1,656 chunks of the two actions we dissected — 552 frames of
three tracks — without a single exception. A decoder that strips on `\0` gets a
string trailed by dozens of spaces — which `json.loads` tolerates and other
parsers reject outright. This is the kind of detail that costs an evening.

---

## 2. The trap: `00dc` does not mean "Motion"

Here is the mistake we made, so that nobody else has to.

In an AVI, a chunk identifier encodes **the stream number**. `00dc` does not
mean "the Motion track", it means "stream zero". In the three-stream shape the
two coincide, because the tracks always come in the same order — and that is
exactly what makes the trap invisible.

Change shape and they diverge. In the two-stream shape the eye track is stream
1: it carries `01dc`, not `02dc`. A decoder reading "`01dc`, therefore LED" will
find eyelids in it.

And the moment you write a partial container, the gap becomes a failure. We built a file holding
only the LED track and kept the identifier `01dc` "because it is track 1". The
file declares **one** stream. Measured result:

```
chunks '01dc', one stream declared  →    0 packets demuxed
chunks '00dc', one stream declared  →  200 packets
```

Zero. And yet the file opens without an error, and `ffprobe` will even
confidently report 200 frames — because it reads the count declared in the
header, not what the container actually holds. **A perfectly silent failure.**

Hence the rule: number chunks by stream rank, and identify a track by **its JSON
keys** (`FootPoint` → Motion, `head_led` → Led, `eye_upper` → Ui), never by its
position. It is the only method that stays correct on a partial file.

---

## 2 bis. ★ The fourth track: the robot sings, and it is RTP

In 56 of the 103 actions, a **172-byte** stream slots in as the second one. It
is not readable: it is binary, and it is what made our decoder fail on more than
half the directory.

Twelve bytes of header, one hundred and sixty of payload. Measured across the
63 sound-carrying actions, that is 42,332 chunks:

```
RTP version        2
payload type       8        → G.711 A-law
SSRC               123456789 (0x075BCD15), fixed
sequence number    +1 per packet
timestamp          +160 per packet, without one exception
payload            160 bytes
```

The four cross-check one another: it is an **RTP stream** of compressed speech,
one packet per motion frame. It is the `AUDIO_RTP` event that the manufacturer's
own header file documents on the robot — and that we had never seen inside a
container.

### Not everything is a packet: 483 chunks are NULL

Beware the head sample: the first four hundred packets of an action are all
valid, and a check that stops there concludes wrongly. Across the whole
directory, **483 chunks out of 42,332 (1.1%) are entirely null** — 172 bytes of
zeros. That is how the container keeps the sound
track aligned with the motion track through silent passages: one chunk per
frame, even when there is nothing to say. The sequence-number gaps you think you
see are exactly there, and **outside those null chunks there are none at all**,
across all 63 actions.

A trap follows, and it is audible: **in A-law, the null byte is not silence.**
`0x00` decodes to −5504, a very audible plateau. A-law silence is `0xD5`. A
decoder that copies null chunks through as they stand produces a click on every
silent passage — and a measurable DC component, which is incidentally how we
caught it.

### ★ And the rate can be derived, no ear needed

Payload type 8 nominally means 8 kHz. No ear is needed to settle it, though: in
RTP the timestamp counts **samples at the codec's clock rate**, and it advances
by 160 per packet. The container, for its part, declares the audio
stream's **frame rate** in its `strh`. The product of the two is the rate:

```
160 samples/packet × 100 packets/s = 16,000 Hz
```

**All 63 actions give 16,000 Hz, without exception.** And three independent
checks agree: the packet count equals the motion frame count exactly (one packet
per frame); the resulting duration matches the action's duration to the
hundredth — 42.72 s of sound for 42.72 s of motion on `ChristmasDance` — where
8 kHz would make it double; and the tempo measured on that same action's
envelope comes to **117.6 beats per minute**, which is a dance, where 8 kHz would
make it 58.8, which is a funeral march.

The manufacturer therefore put **16 kHz inside a type that announces 8** — which
his own header already indicated ("PCM 16 kHz mono"), and which the measurement
confirms.

The directory therefore holds **423 seconds of sound**, not the 847 that the
8 kHz assumption gave.

---

## 3. What the robot really ships: the `.sact`

The `.avi` is not what the robot reads in production. The manufacturer compiles
it into a binary format, the **`.sact`**, whose source header sits on the
machine — so he documents it, for himself.

The reason is written in the comments: on every frame, reading an `.avi`
requires demultiplexing, padding removal and JSON parsing. The idle animation,
replayed all night long, **dominated the cost of the playback thread** —
profiled, on the real machine. The `.sact` precomputes everything; playback
becomes a memory map and a stream of events.

```
[ header 64 B ][ pose 160 B ][ events × 24 B ][ blob area ]

magic = "SACT", version 1
FNV-1a 64 hash of the source .avi, and its size
six event types: MOTION · LVGL_JSON · GIF · LED · AUDIO_RTP · AUDIO_PCM
```

Two interesting consequences. First, an action **can embed a GIF and audio** —
the container takes more than the three video streams you see in it. Second,
shipped products carry only the `.sact`: if the source `.avi` is present, the
player checks the hash and falls back to the slow path on a mismatch; if it is
absent, the `.sact` is taken on trust.

On the machine we opened, the library holds **180 `.avi` files for 384
`.sact`**: more than two hundred actions no longer have their source. Which
raises the question that governs everything else — **is that slow path still
alive?** The answer is in §5, and it is yes.

And a boundary, set down in black and white by the manufacturer in his own
header:

> "Generated by `action_compiler` […]; hand-written or third-party generation is
> not supported."

The format is *documented*. It is not *open*. We quote it as it stands.

---

## 4. The proof: his compiler cannot tell the difference

Decoding is one thing. Writing is another, and it is the only one that proves
you understood.

So we wrote a tool that takes an `.avi` apart into three text files and puts it
back together. First test, offline: **both official actions come back
byte-for-byte identical** — 355,242 and 320,082 bytes, header included, index
included.

Then the real test, on the robot. Three files dropped into `/tmp`: the official
action as downloaded, the same one taken apart and rebuilt by us, and an action
**entirely fabricated by us**. Then `action_compiler`, the manufacturer's
compiler, run on all three.

```
✅ official action    motion=291  led=285 (6 deduplicated)  lvgl=291   346 KB → 165 KB
✅ same, rebuilt      motion=291  led=285 (6 deduplicated)  lvgl=291   346 KB → 165 KB
✅ fabricated action  motion=200  led=200 (0 deduplicated)  lvgl=200   242 KB → 113 KB

1 file, 1 compiled, 0 skipped, 0 failed — for each of the three.
```

**The two witness `.sact` files are identical.** Same size, same source hash,
same event count. The manufacturer's compiler does not distinguish his container
from ours.

And the report confirms, in passing, four things we had only inferred:

- the source hash really is an **FNV-1a 64** — the one we computed offline lands
  exactly;
- the layout announced by the source header is **correct to the byte**: events
  start at offset 224, that is 64 of header plus 160 of pose;
- **LED deduplication is real**, and checks out in both directions: the official
  action goes from 291 frames to 285 events — six consecutive identical frames
  merged — while our colour ramp, in which no frame repeats the previous one,
  gives 200 for 200. We came back to it later with a file made of **three blocks
  of constant colour**: 600 LED frames, **3 events**. The same mechanism,
  measured from 1.02-to-1 all the way to **200-to-1**;
- the `.sact` is indeed **half the volume**, as one of the manufacturer's own
  release scripts claims.

---

## 5. And his player plays them — with no compilation at all

A compiler that accepts our file proves we understood its input format. It does
not prove the robot will do anything with it. So the real question remained:
**what does the action player make of our container?**

The witness has to be built with care, because it is judged by eye. A two-second
hue sweep at 35% brightness **is missable** while you are watching the body, and
a missed test looks exactly like a negative one. Hence a witness you cannot
miss: **six seconds, three blocks of two seconds, in pure saturated colours.**

```
0.0 - 2.0 s   GREEN     (0, 255, 0)
2.0 - 4.0 s   BLUE      (0, 0, 255)
4.0 - 6.0 s   MAGENTA   (255, 0, 255)
```

The LEDs' factory colour is a fixed red, `(194, 0, 0)`: none of the three is
anywhere near it, and no animation of the manufacturer's produces that
sequence. The question is no longer "did you see something", but **in what
order** — which you do not answer by chance.

The file is then dropped into the robot's library **alone**, with no `.sact`
beside it, that absence checked on the machine and written into the log. Then
played. Then the `.sact` is compiled, placed beside it, and the **same** file is
played again.

```
.avi alone, no .sact   ->  green, blue, magenta, then back to red
.avi + .sact           ->  green, blue, magenta, then back to red
```

The same sequence, exactly, on both passes. The trailing red is not an error:
it is the return to the factory colour when the action ends.

**So the `.sact` is not a condition.** The player opens our RIFF/AVI container,
demultiplexes it, strips the space padding, parses the JSON frame by frame and
plays its tracks. The slow path is alive, and it accepts a file no tool of the
manufacturer's has ever touched.

That is the strongest claim we can make about this format, and it is also the
most useful one: **writing a native action means writing a file.** No
toolchain, no step on the robot, no compiler. A well-formed `.avi`, dropped in,
played.

---

## 6. An oddity, and what it tells

`lvgl=291`: the compiler compiles the eye track, and emits its 291 events.

Except that track no longer does anything. The 2.4.8 release notes announce the
"full migration to GIF emoji expressions", and since then the four-eyelid layer
has been an orphan: the command that should play it answers `success: true` and
logs nothing at all. It acknowledges, and it discards.

The toolchain, meanwhile, keeps compiling it. That is the fingerprint of an
unfinished migration — the sort of thing you only see by looking at both ends at
once. And a warning: **a "success" response proves nothing** on this firmware.

---

## 7. What this opens

Writing native actions means writing motion, light and sound at a hundred hertz,
in the format the robot considers its own — and, as we saw, with nothing but a
file editor. It also means being able to **decompile the hundred and eighty
official repertoire** and read, frame by frame, the gestural vocabulary the
manufacturer wrote for his animal.

One measurement from that reading deserves to be known by anyone who will write
an action: in a "standing" action, **the four feet do not move by a
thousandth**. The whole animation fits in six numbers — the body's translation
and its three angles — plus two for the head.

### ★ But "the feet do not move" does not mean what you think

It would be tempting to conclude that the robot is "animated as a platform on
planted feet". The full corpus rules that out, in a single line:

| `forward_jump.avi` | |
|---|---|
| body, height | 117.4 → 181.3 |
| body, forward | −45.0 → +27.6 |
| front left foot | **80.0 → 80.0**, and **0.0 → 0.0** |

The robot makes a real jump — it rises by 64 and moves forward by 72 — while the
foot does not move by a thousandth. If the coordinates were ground coordinates,
the feet would have followed. They are therefore **body-relative**: "constant
feet" means *legs rigid under the body*, and a jump passes the filter without
difficulty.

What remains true, and is the essential point for anyone writing an action: a
standing posture is obtained by keeping the support coordinates constant and by
bounding the body's six numbers. **Safety comes from those bounds, not from the
feet.**

---

## Warnings

⚠️ **Playing an `.avi` plays all of its tracks, motors included.** A hand-written
action is not something you try "just to see": robot on the ground, clear space,
within arm's reach, action-stop ready.

⚠️ `action_compiler --verify` is **not read-only**: on a stale `.sact`, it
recompiles. And it writes its `.sact` next to its source — never run it on a
file in the official directories, or you will overwrite one.

⚠️ Stay inside the value envelope **observed in the manufacturer's own actions**
for as long as the machine's real limits are unknown.

⚠️ Dropping an action into the robot's library means writing into the
manufacturer's own directory. **Never overwrite an existing file**: use a
prefixed name, and a tool that refuses to write over anything. All our test
drops carry an `s360_` prefix and come out with one command.

---

*Measurements taken on a Sirius running firmware 2.5.5, between 1 and 6
September 2026. No password, no key, and no private-channel content appears in this
publication. Studio 360 for Sirius is independent work by explorations360; the
robot's official application is Hengbot's, and this project does not come from
them.*
