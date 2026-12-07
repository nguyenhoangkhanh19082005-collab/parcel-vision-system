# Building the vision station from zero

This document walks through how the station was built: from the requirement, through the hardware choices and data collection, to each algorithm. Every step answers three questions: **what problem**, **how it is solved**, and **why this way** (including what was tried and dropped). All figures come from real conveyor frames recorded on 2026-11-25 and are produced by [`scripts/make_algorithm_figures.py`](../scripts/make_algorithm_figures.py), which runs the station's own code.

Newcomers can read it top to bottom. If you already work in machine vision, sections 4 to 7 are the core. Vietnamese version: [docs/vi/QUY_TRINH_XAY_DUNG.md](vi/QUY_TRINH_XAY_DUNG.md).

<img src="media/station_twin.png" alt="3D model of the station: belt, gantry with the webcam and ring lamp 40 cm above the belt, pick sensor" width="560">

<sub>The station, rendered from its 3D twin (CAD meshes, camera at the configured 40 cm). The hardware has since been taken apart, so there is no photo.</sub>

**Contents**

1. [The problem, in numbers](#1-the-problem-in-numbers)
2. [Camera, height and lighting](#2-camera-height-and-lighting)
3. [Record real data before writing algorithms](#3-record-real-data-before-writing-algorithms)
4. [The camera detects the parcel and stops the belt](#4-the-camera-detects-the-parcel-and-stops-the-belt)
5. [Burst capture and the sharpest frame](#5-burst-capture-and-the-sharpest-frame)
6. [Finding and reading the QR code](#6-finding-and-reading-the-qr-code)
7. [Rectifying the label from the 4 QR corners](#7-rectifying-the-label-from-the-4-qr-corners)
8. [Decision](#8-decision)
9. [Driving the belt: a state machine](#9-driving-the-belt-a-state-machine)
10. [Verification: replay and tests](#10-verification-replay-and-tests)
11. [Faults that only showed up on the real belt](#11-faults-that-only-showed-up-on-the-real-belt)
12. [Reproduce it](#12-reproduce-it)

---

## 1. The problem, in numbers

"The camera reads the label" is not a design input. Before choosing anything, the requirement was rewritten as numbers:

| Question | Answer for this station |
|---|---|
| What is read? | A 20 mm QR code on an A7 waybill label (74 × 105 mm); the waybill number is in the QR payload |
| Parcel size? | Up to 150 mm tall and 140 mm wide, on a 100 mm belt |
| How does it arrive? | Riding on the belt, any rotation, label on top |
| How fast? | A few seconds per parcel, so the robot downstream does not wait |
| What if unsure? | Never guess: send it to review or to the reject bin. A wrong bin is the worst outcome |

The last row drives many later choices: the system may be slow or refuse a parcel, but it must not sort one into the wrong bin.

## 2. Camera, height and lighting

**Resolution.** The smallest QR code (Version 1) has 21 × 21 modules; at 20 mm each module is about 1 mm. Decoders want at least 3–4 pixels per module, so 3–4 px per mm on the label. A 2K webcam (2560 × 1440) 40 cm above the belt sees about 305 × 171 mm, roughly 8 px/mm: twice the need, which leaves room for a slightly soft image.

**Height.** Rather than trusting the theory, the same label was shot at 6 heights, 10–20 photos each, and its sharpness measured after rectification ([details](capture_analysis_2026-09-22.md)). The QR decoded on all 70 photos; label sharpness peaked at 35–40 cm, where the fixed-focus webcam is sharpest.

<img src="media/algorithm/camera_distance.png" alt="Label sharpness vs camera height, best at 40 cm" width="560">

**Straight down.** With the optical axis perpendicular to the belt the label shows almost no perspective distortion, which keeps section 7 simple.

**Locked exposure.** In auto mode the camera sees the dark belt, lengthens the exposure and burns out the white label. Measured on the station: auto exposure decoded the QR on 33–50 % of frames, exposure locked at −7 (about 1/128 s) on 93–100 %. The short exposure also reduces motion blur.

**Fixed lamp.** An LED lamp next to the camera. Stable light is what lets fixed thresholds keep working. The glossy belt reflects the lamp as bright bands; software handles those (section 4).

> **General rule of industrial vision:** fix everything you can (camera pose, light, exposure, focus). The algorithm then only has to deal with what really changes: the parcel.

## 3. Record real data before writing algorithms

Every threshold in the code was measured on real frames, not guessed. Example from section 4: real parcels have a lightness L of about 130–150, belt glare only 18–77; the thresholds 80 and 100 sit in the gap.

Every automatic run records itself in `logs/runs/<run>/` ([`ui/run_recorder.py`](../src/machine_vision/ui/run_recorder.py)):

```
logs/runs/20261125_152136/
  background.png        empty-belt reference used in the run
  settings.json         detector parameters
  p01/arrival/          frames while the parcel rides in, with timestamps
  p01/burst/            the 15 frames shot after the stop
  p01/meta.json         result, decision, time of every phase
```

So after each algorithm change the same frames are replayed (section 10). The 2026-11-25 session holds 38 inspections and 570 2K frames. The folder is not on GitHub because the labels carry personal data.

## 4. The camera detects the parcel and stops the belt

**Problem.** The belt is running; it must stop with the parcel fully under the camera. The usual answer is a light barrier across the belt. Here the camera itself is the sensor: no extra hardware, and it knows whether the parcel is fully in view.

**Idea: background subtraction.** Before running, press **Capture empty belt** with nothing on the belt. The software takes the median of about 10 frames (less noise) and refuses if a QR is still readable (a parcel is in view). Each new frame is then compared with this reference; whatever differs a lot is an object.

Code: [`services/arrival.py`](../src/machine_vision/services/arrival.py), class `ArrivalDetector`. Below, one real frame (the one on which STOP was sent) goes through each step:

<img src="media/algorithm/arrival_stages.png" alt="The seven steps of the arrival detector on a real frame" width="100%">

| Step | What | Why |
|---|---|---|
| Crop, shrink | Only the middle band (35–65 % of the width), resized to 320 px wide, 5 × 5 Gaussian blur | A few ms per frame, fast enough for 30 fps |
| Lighting gain | See the figure below | A room light change is not a parcel |
| Lab difference (3) | Convert to Lab, `max(ΔL, 2·max(Δa, Δb))` | Lab separates lightness from colour. A shadow changes L only; cardboard changes colour, weighted ×2 |
| Threshold (4) | Difference > 25 means "changed" | Measured on real frames |
| Glare filter (5) | Drop pixels both dark (L < 80) and smooth (texture < 8). A region is a parcel only if its median L ≥ 100 or median texture ≥ 30 | Belt reflections are dark and smooth; parcels are bright or textured |
| Clean up (6) | Morphological open then close, connected components, largest region ≥ 4 % of the ROI | Removes speckle, fills the holes left by label text |
| Ignore static regions | A region ≥ 90 % unchanged for 1 s is skipped; pixels unchanged for 4 s are copied into the reference | With the belt running, a real parcel always moves. The reference learns long-lasting changes (a forgotten object, a fixed shadow) |

**Lighting gain.** When the room gets brighter or darker, every background pixel is multiplied by the same factor. The per-pixel ratio current / reference is histogrammed: background pixels pile up in one peak, parcel pixels spread out. The peak is the lighting gain; divide it out. This holds even with a parcel covering half the view. In the real frame below the room was about 1.6× brighter than when the reference was shot, and the detector still worked. A gain outside 0.5–2.0 for 2 s raises a lamp fault and stops the cycle.

<img src="media/algorithm/brightness_gain.png" alt="Histogram of the brightness ratio; its peak is the lighting gain" width="560">

**When to stop.** Both ends of the parcel are tracked over the last 8 frames. The speed is the **median** of each end's frame-to-frame steps (ends clamped at the ROI border are skipped), so a sudden jump such as a hand leaving the parcel does not throw it off. Between sending STOP and the belt standing still there is about 0.12 s (camera, network, motor), so the centre is predicted 0.12 s ahead. STOP is sent when both hold:

- both ends are at least 2 % inside the ROI border (fully in view);
- the predicted centre has reached the centre line.

<img src="media/algorithm/stop_timing.png" alt="Parcel position over time and the STOP instant" width="680">

If the parcel still overshoots (fast belt, network delay), the cycle reverses the belt to bring it back under the camera.

<img src="media/reverse_recovery.gif" alt="Recorded frames: the parcel passes the camera, the belt reverses and the camera stops it on the way back" width="760">

<sub>Recorded on 2026-11-25 (parcel 4 of the run): the parcel ran past the camera to the pick sensor, the belt reversed, the camera stopped it on the way back and it passed. Right: the twin replaying the same events.</sub>

**Tried and dropped.** A plain grey difference (no Lab) took shadows for parcels. A mean speed (instead of median) broke whenever a hand left the parcel. Pooling both ends' motion broke when one end stuck to a glare band (section 11).

## 5. Burst capture and the sharpest frame

The belt stops, the parcel settles for 0.4 s, then 15 frames are shot. A single frame may carry vibration, noise or glare. Each frame is scored:

- **Laplacian variance:** the Laplacian (second derivative) responds to sharp edges; a sharp image has a large variance.
- **Tenengrad:** mean squared Sobel gradient, the edge energy.
- **Motion:** difference between consecutive frames; large means the parcel is still moving.

The frame with the highest `Laplacian + 0.02 × Tenengrad` wins. Code: [`imaging/focus.py`](../src/machine_vision/imaging/focus.py), `choose_best_frame` in [`services/pipeline.py`](../src/machine_vision/services/pipeline.py).

<img src="media/algorithm/burst_focus.png" alt="Focus score of the 15 burst frames" width="560">

Once the belt is fully stopped the 15 frames are nearly equally sharp, as above. The burst earns its keep in section 6: re-reading the QR on all 15 frames tells whether the result is stable.

## 6. Finding and reading the QR code

**No home-made decoder.** The hard part (sampling the grid, error correction) is done by proven libraries: ZXing-C++, with OpenCV as a fallback. The home-made part prepares the image and checks the result. Code: [`readers/qr_reader.py`](../src/machine_vision/readers/qr_reader.py).

**Why any rotation works.** A QR code has three finder squares in its corners. A line through the centre of a finder square, in any direction, crosses dark–light–dark–light–dark runs in the ratio **1 : 1 : 3 : 1 : 1**. The ratio does not change with rotation or scale. The detector scans pixel rows for it, confirms vertically and diagonally, and takes the three centres; the corner without a finder gives the orientation. The library then samples each module into a bit and decodes with Reed–Solomon error correction, so a partly dirty or torn code still reads.

<img src="media/algorithm/qr_finder.png" alt="A scan line through a QR finder pattern gives 1:1:3:1:1" width="680">

**Several image variants.** Real frames can be soft, low-contrast or unevenly lit. The variants below are tried in order until one decodes. ZXing is told to look for QR only, 10–40× faster than searching every symbology.

<img src="media/algorithm/qr_variants.png" alt="Image variants tried by the QR reader" width="100%">

| Variant | Effect |
|---|---|
| CLAHE | Tile-wise histogram equalisation, local contrast |
| Unsharp mask | Sharper edges |
| Upscale ×2 | More pixels per module on small codes |
| Otsu, adaptive threshold | Black and white; Otsu picks one threshold for the image, adaptive picks it per 31 × 31 neighbourhood |
| Inverted | White-on-black codes |

**Stability check.** One good read is not enough. A small crop around the QR is re-read on all 15 frames; the payload must agree on at least 50 % of them. Small crops take about 20 ms per frame instead of about 200 ms on a full 2K frame. The waybill number is extracted from the payload with a regular expression.

## 7. Rectifying the label from the 4 QR corners

**Problem.** Parcels arrive at any rotation. For the operator view, the evidence image and the logo check, the label is turned upright onto a 1050 × 1480 px canvas.

**How.** The QR sits at a fixed place on the label design, and the reader already returns its 4 corners. Find the transform that maps those corners onto the QR's place on the canvas and apply it to the whole frame. Code: [`imaging/perspective.py`](../src/machine_vision/imaging/perspective.py).

**Homography or similarity?** The first choice was a homography (8 degrees of freedom), fitting the 4 corners exactly. The catch: the QR is a small corner of the label. 1–2 px of corner error, which every decoder has, gets amplified into large skew at the far end of the label. On the station the logo was found on only 26–34 of 42 frames.

With the camera looking straight down, the label is only rotated, scaled and shifted. A **similarity** (4 DOF: angle, scale, x, y) describes exactly that, and a least-squares fit over all 4 corners averages the error out. The logo was then found on 42/42 frames. The figure jitters the 4 QR corners by up to 2 px, 400 times, and measures how far points far from the QR move:

<img src="media/algorithm/similarity_vs_homography.png" alt="Far-end error: homography median 30 px, similarity 3.6 px" width="100%">

The similarity comes from Umeyama's method (1991): subtract both centroids, build the covariance matrix, take the SVD for the best rotation (reflection excluded), then derive scale and shift. It is 15 lines in `similarity_transform`.

> **Lesson:** a model with more freedom is not automatically better. The model that just fits the real setup (here, a top-down camera) is the stable one.

## 8. Decision

Code: [`services/classifier.py`](../src/machine_vision/services/classifier.py). The station currently sorts on the QR only; the logo check (SIFT + RANSAC) and the package-damage check are written but switched off since 2026-11-23.

```mermaid
flowchart TD
    A[15-frame burst] --> B{QR read and<br/>waybill extracted?}
    B -- no --> R1[shoot again once] --> B2{OK?}
    B2 -- no --> REJ[REJECT]
    B2 -- yes --> C
    B -- yes --> C{Read on<br/>≥ 50 % of frames?}
    C -- no --> REJ
    C -- yes --> D{Look up orders}
    D -- offline --> MR[MANUAL_REVIEW]
    D -- no order --> REJ
    D -- order, no bin --> MR
    D -- order with bin --> PASS[PASS + bin]
```

Two rules: never guess (offline is MANUAL_REVIEW, not REJECT), and record everything. A result is written to an on-disk queue first and uploaded afterwards, so a network outage loses nothing.

## 9. Driving the belt: a state machine

A correct algorithm is half the job. The other half is driving the belt so that it never hangs or runs away. The cycle is a state machine ([`services/station_cycle.py`](../src/machine_vision/services/station_cycle.py)):

```mermaid
stateDiagram-v2
    [*] --> RUNNING
    RUNNING --> SETTLING: parcel fully in view, STOP sent
    SETTLING --> INSPECTING: 0.4 s to settle
    INSPECTING --> RELEASING: PASS
    INSPECTING --> EJECTING: REJECT / MANUAL_REVIEW
    RELEASING --> PICKING: light barrier sees the parcel, ESP32 runs 2.2 s more and stops
    PICKING --> RUNNING: robot or operator took the parcel
    EJECTING --> RUNNING: parcel drops into the reject bin
```

The PC sends commands to the ESP32 over UDP/Ethernet and waits for an ACK, resending when none comes. The ESP32 stops the belt by itself after 3 s without contact. Protocol: [`esp32_contract.md`](esp32_contract.md).

<img src="media/demo_cycle.gif" alt="One full cycle from recorded frames, next to the 3D twin" width="760">

<sub>One full cycle from the recording (parcel 1). Full video with a rejected parcel: [media/demo.mp4](media/demo.mp4).</sub>

## 10. Verification: replay and tests

- **Automated tests:** 128 tests, including a simulated ESP32 over UDP, no hardware needed: `python -m pytest -q`.
- **Replay:** [`scripts/replay_station_runs.py`](../scripts/replay_station_runs.py) feeds recorded frames through the current code. After every detector change, the old runs are replayed to make sure parcels that used to stop correctly still do.
- **Background robustness:** [`scripts/background_robustness.py`](../scripts/background_robustness.py) darkens, brightens, shifts and rotates real frames and adds foreign objects, then counts parcels still stopped correctly. Results in the [README](../README.md#results-on-the-real-conveyor).

On the real belt (2026-11-25): QR re-read on 401/405 frames of PASS parcels, 0/165 frames of defective labels misread as a valid code, capture plus inspection 2.21 s median per parcel.

## 11. Faults that only showed up on the real belt

None of these appeared with still photos on a desk. They are why section 3 (record everything) matters.

| Fault on the station | Cause | Fix |
|---|---|---|
| Empty belt, yet it stopped | Moving lamp reflections on the belt looked like a parcel | Glare filter on lightness and texture (section 4). After the fix: 0 false stops |
| Parcel overshot the camera (11 runs) | Real latency larger than expected at speed | Predict the position after the latency, plus belt reversal. After the fix: 0/10 |
| Reference wrong an hour later (11-23) | Light differed 2× between the two moments; the whole view looked "changed" | Lighting gain from the ratio histogram peak (section 4) |
| Belt never stopped (11-24) | Camera had been moved; the whole view differed, no parcel was ever "fully inside" | Whole view differs for 6 s → fault, re-capture the reference |
| Parcel seemed to stand still (11-25) | Leading end stuck on a glare band for 8 frames; the pooled median was near 0 | Speed per end, keep the end that moves more |
| Unstable logo matching | Homography amplified QR corner error | Similarity transform (section 7) |

Each fix is logged by date in [`logs/CHANGELOG.md`](../logs/CHANGELOG.md) and [`station_auto_cycle.md`](station_auto_cycle.md).

## 12. Reproduce it

No hardware is needed to watch the algorithms run:

```powershell
python -m pytest -q                                          # all tests
python scripts/replay_station_runs.py logs/runs/<run>        # replay your own recordings
python scripts/make_algorithm_figures.py logs/runs/<run>/p01 # regenerate the figures in this document
python scripts/make_demo_video.py logs/runs/<run>           # demo video and GIFs (camera + 3D twin)
```

To build a similar vision step for another task, follow sections 1 to 11 in order: write the requirement in numbers, fix the hardware and the light, record real data, use libraries for the hard parts, add a "never guess" rule, drive the actuator with a state machine that has ACKs and timeouts, then run it for real and record every run.
