<div align="center">

# Parcel Vision System

**Camera-triggered machine vision for a parcel-sorting conveyor:**<br>
**stop the parcel, read the QR waybill, decide where it goes.**

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![OpenCV](https://img.shields.io/badge/OpenCV-4.10-5C3EE8?logo=opencv&logoColor=white)](https://opencv.org/)
[![PyQt6](https://img.shields.io/badge/GUI-PyQt6-41CD52?logo=qt&logoColor=white)](https://www.riverbankcomputing.com/software/pyqt/)
[![ZXing-C++](https://img.shields.io/badge/QR-ZXing--C%2B%2B-555)](https://github.com/zxing-cpp/zxing-cpp)
[![ESP32](https://img.shields.io/badge/Firmware-ESP32%20%2B%20W5500-E7352C?logo=espressif&logoColor=white)](firmware/conveyor_sensor/)
[![Tests](https://img.shields.io/badge/tests-128%20passed-2ea44f)](tests/)
[![Platform](https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white)](#quick-start)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[**Demo**](#demo) · [**How it works**](#how-it-works) · [**Results**](#results-on-the-real-conveyor) · [**Quick start**](#quick-start) · [**Docs**](#documentation) · [**Tiếng Việt**](README.vi.md)

<img src="docs/media/demo_cycle.gif" alt="Left: recorded camera frames of one parcel being stopped, inspected and passed. Right: the 3D twin replaying the same events" width="900">

<sub>One automatic cycle in real time. <b>Left:</b> frames recorded by the station camera on 2026-11-25, with the arrival detector drawn on top. <b>Right:</b> the GUI's 3D twin replaying the same recorded events. Label text is blurred.<br>
▶️ <b><a href="docs/media/demo.mp4">Full 52 s video</a></b>: a passed parcel, a rejected label and a belt-reversal recovery.</sub>

</div>

<br>

| 🎯 QR decoded on real bursts | ⏱️ Capture + inspection | 🛑 Camera stops in view | 🧪 Test suite |
|:--:|:--:|:--:|:--:|
| **401 / 405** frames | **2.21 s** median | **10 / 10** parcels | **128** passed |

## Highlights

- **No sensor at the inspection point.** The camera itself watches the running belt, tracks the parcel and sends STOP with a 0.12 s latency prediction, so the parcel lands fully in view.
- **Robust QR reading.** Sharpest of a 15-frame burst, ZXing-C++ on seven image variants, and a decode must agree on at least half of the burst.
- **Label rectified on the QR.** A 4-DOF similarity fit on the QR corners instead of a homography: 8× less error at the far end of the label.
- **Recovers its own mistakes.** If a parcel overshoots, the belt backs it up under the camera; if that fails it goes to manual review, never to a wrong bin.
- **Safe hardware link.** UDP with ACK, retries and a 3 s watchdog on the ESP32; STOP is always available and the GUI never blocks.
- **Everything is reproducible.** Every automatic run is recorded, and every figure, GIF and number in this README is regenerated from those recordings by a script.

## Demo

<table>
  <tr>
    <th width="50%">Parcel arrival: camera trigger</th>
    <th width="50%">Inspection steps on one label</th>
  </tr>
  <tr>
    <td><img src="docs/media/arrival_detection.gif" alt="Camera view while a parcel rides in, with the Lab difference the detector sees"></td>
    <td><img src="docs/media/inspection_steps.gif" alt="Sharpest frame, QR found, label rectified, PASS"></td>
  </tr>
  <tr>
    <td><sub>Left: camera view, ROI and tracked parcel. Right: the Lab difference against the empty belt. STOP is sent when the parcel is fully inside and centred.</sub></td>
    <td><sub>Sharpest of 15 frames → QR located by its finder patterns → label warped to the template → decision. Personal fields pixelated.</sub></td>
  </tr>
  <tr>
    <th>Overshoot → belt reverses → PASS</th>
    <th>The station, from its 1:1 3D twin</th>
  </tr>
  <tr>
    <td><img src="docs/media/reverse_recovery.gif" alt="Recorded frames: the parcel passes the camera, the belt reverses and the camera stops it on the way back"></td>
    <td><img src="docs/media/station_twin.png" alt="3D model of the station: belt, gantry with webcam and ring lamp, pick sensor"></td>
  </tr>
  <tr>
    <td><sub>Recorded on 2026-11-25: the parcel ran past the camera to the pick sensor, the belt reversed and the camera stopped it on the way back.</sub></td>
    <td><sub>Belt, gantry, camera 40 cm above the belt, lamp and pick sensor, from the CAD meshes. The hardware has been taken apart, so there is no photo.</sub></td>
  </tr>
</table>

Nothing here is staged: camera frames come from the station's own recordings and the twin replays the recorded events ([`scripts/make_readme_media.py`](scripts/make_readme_media.py), [`scripts/make_demo_video.py`](scripts/make_demo_video.py)).

## Vision GUI

<p align="center">
  <img src="docs/media/vision_gui.png" alt="Vision GUI: camera view with the detector box, last parcel inspected, 3D twin of the station, conveyor panel, history table" width="900">
</p>

A single-window station GUI (`run_vision_gui.bat`, or `python -m machine_vision.vision_gui`):

- live camera with the arrival ROI and the tracked parcel;
- the last parcel inspected, with its decision and timing;
- a 1:1 3D twin of the station that follows the parcel through the cycle;
- the conveyor panel (default PWM 40) and the history table.

The screenshot is the real window fed with two recorded parcels ([`scripts/make_gui_screenshot.py`](scripts/make_gui_screenshot.py)). The 3D view needs `pyvista` and `pyvistaqt`; without them the GUI runs without it.

## How it works

> [!TIP]
> New to machine vision? **[How it was built](docs/how-it-was-built.md)** walks through every step below with figures from real frames ([Tiếng Việt](docs/vi/QUY_TRINH_XAY_DUNG.md)).

```mermaid
flowchart LR
    CAM["2K webcam<br/>2560×1440, 30 fps<br/>fixed exposure"] --> ARR
    subgraph PC["Station PC (Python, PyQt6)"]
        ARR["Arrival detector<br/>background difference in Lab"] -->|STOP| CYC["Station cycle<br/>state machine"]
        CYC -->|burst of 15| VIS["Inspection<br/>best frame → QR → rectify"]
        VIS --> DEC["Decision<br/>PASS / REJECT / REVIEW"]
    end
    CYC <-->|"UDP 8120 commands / ACK<br/>UDP 8121 events"| ESP["ESP32 + W5500<br/>BTS7960 motor driver<br/>photo sensor"]
    DEC -->|"HTTPS upsert<br/>(disk outbox when offline)"| DB[("Supabase<br/>orders, sorting_logs")]
    DEC -->|PASS| ROBOT["Robot pick point"]
```

<details>
<summary><b>1. Camera trigger: when to stop the belt</b> (<code>services/arrival.py</code>)</summary>
<br>

Each frame, with the ROI resized to 320 px wide:

| Step | What it does | Why |
|---|---|---|
| Brightness gain | Ratio of current and reference gray levels; the histogram peak is the global gain | Room light changes must not look like a parcel |
| Lab difference | `max(ΔL, 2·max(Δa, Δb)) > 25` against the empty-belt reference | Separates shading (L only) from cardboard (colour) |
| Glare filter | Drops pixels that are dark (L < 80) **and** smooth (texture < 8); a parcel needs median L ≥ 100 or texture ≥ 30 | The glossy belt reflects the lamp as a moving band |
| Moving-only | A blob that stays still for 1 s is ignored; still pixels are written into the reference after 4 s | The belt is running, so a real parcel always moves |
| Stop rule | Both ends ≥ 2 % inside the ROI, and the centre, predicted 0.12 s ahead, has reached the middle line | Compensates camera + network + motor latency |

Speed is the median of frame-to-frame steps of the parcel ends over 8 frames. Medians make a hand leaving the parcel or a shadow harmless. If the parcel still overshoots, the cycle backs the belt up under the camera.

</details>

<details>
<summary><b>2. Inspection: best frame, QR, rectification, decision</b> (<code>services/pipeline.py</code>)</summary>
<br>

| Stage | Method |
|---|---|
| Settle | Wait 0.4 s after the stop, then grab 15 fresh frames |
| Best frame | Score = variance of Laplacian + 0.02 · Tenengrad |
| QR | ZXing-C++ on several variants (gray, CLAHE, unsharp, upscale, Otsu, adaptive threshold, inverted), OpenCV as fallback. The 1:1:3:1:1 finder pattern makes it rotation invariant, and Reed–Solomon corrects damaged modules |
| Stability | The same text must decode on ≥ 50 % of the burst (crop around the first hit) |
| Label rectification | The 4 QR corners are mapped onto their fixed position on the label template with a least-squares **similarity** transform (Umeyama: rotation, uniform scale, shift). With 2 px of corner noise, a homography gave 30.7 px median error at the far end of the label versus 3.6 px for the similarity |
| Decision | Waybill → `orders` table → destination bin. Unknown waybill or no QR → REJECT / REVIEW |

Logo verification (SIFT + RANSAC) and carton damage checks are implemented (`readers/logo_reader.py`, `services/damage.py`) but **switched off on the station since 2026-11-23**: sorting runs on the QR only.

</details>

<details>
<summary><b>3. Talking to the hardware</b> (<code>controllers/conveyor_udp.py</code>)</summary>
<br>

| Link | Physical | Frame | Reliability |
|---|---|---|---|
| Conveyor | Ethernet, ESP32 + W5500, static IP | Text: `FWD:40`, `STOP:0`, `PING`, `STATUS`, `AUTO:1:2200` → `ACK:...` | ACK checked against the command, 0.6 s timeout, 2 retries, peer IP check. PING every 1 s; the ESP32 stops the motor after 3 s of silence or when the cable is pulled |
| Events | same, port 8121 | `EVT:SENSOR`, `EVT:AUTOSTOP`, `EVT:WATCHDOG_STOP` | Pushed by the ESP32, no polling |
| Camera | USB UVC (Media Foundation) | YUY2 frames | Frame grabber thread keeps only the newest frame |
| Database | HTTPS (Supabase REST) | JSON row per parcel | Written to a JSONL outbox first (atomic `os.replace`), retried every 10 s; `upsert` on `inspection_uuid` so retries never duplicate |

Camera, UDP commands, the automatic cycle and uploads run on worker threads and report back through Qt signals. Run buttons unlock only after a PING and a STOP are acknowledged, and STOP is always available.

</details>

## Results on the real conveyor

Measured from the recordings of 2026-11-25. Every automatic run saves its frames and decisions in `logs/runs/` (`ui/run_recorder.py`), so each number can be recomputed.

| Metric | Value |
|---|---|
| Parcels recorded | 38, with 570 burst images |
| QR decoded offline on PASS burst images | **401 / 405** |
| Settling time after the stop | 0.40 s (median) |
| Capture + inspection (PASS, n = 19) | **2.21 s** median (2.10–2.81 s) |
| Stop → belt running again (PASS) | 2.61 s median |
| Camera stop → pick point (PASS) | 4.44 s median |
| Camera trigger, replay of the last two runs with the current code | 10 / 10 parcels stopped fully inside the view |

<details>
<summary><b>Robustness when the scene no longer matches the reference</b></summary>
<br>

The station will be moved and the empty-belt reference will be stale. [`scripts/background_robustness.py`](scripts/background_robustness.py) replays the real arrival frames of those 10 parcels against the **old** reference with the frames altered, after 6 s of empty belt:

| Change | Parcels stopped |
|---|---|
| Room 1.3× brighter, or 0.6–0.7× as bright | 10 / 10 |
| Foreign object (bright or dark) lying in view | 10 / 10 |
| Camera shifted 1 %, rotated 2° or 5° | 10 / 10 |
| Camera shifted 3 % / 5 % / 10 % | 9 / 8 / 10 |
| Light at 0.5× | 5 / 10, not flagged |
| Light at 0.4× (lamp nearly off) | 1 / 10, lamp fault raised on half of them |

A missed parcel is still caught: the pick-point sensor sees it, the belt reverses it under the camera, and if that fails too it is logged MANUAL_REVIEW and sent to the reject bin. It is never sorted to a wrong bin. The fix for large changes is one click on site: **Chụp nền trống** (capture empty background).

</details>

## Quick start

**Requirements:** Windows 10/11, Python 3.12 (3.11 works), a UVC webcam for live use.

```powershell
git clone https://github.com/nguyenhoangkhanh19082005-collab/parcel-vision-system.git
cd parcel-vision-system
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -e .
```

Then launch either GUI. Both start without a camera, ESP32 or database:

```powershell
.\run_vision_gui.bat                                                          # Vision GUI with the 3D twin
.\.venv\Scripts\python.exe -m machine_vision.app --config .\config\default.yaml   # full station GUI
```

<details>
<summary><b>First run on the station</b> (the interface is in Vietnamese)</summary>
<br>

1. **Kết nối camera** (connect camera) → with the belt empty, **Chụp nền trống** (capture empty background).
2. Put a parcel under the camera → **Kiểm tra tay** (manual inspection) to test the vision pipeline.
3. Tab **Băng tải & camera**: ESP32 address `192.168.2.100` (PC on `192.168.2.x`) → PING → jog the belt.
4. **Bắt đầu chạy tự động** (start automatic run) for the full camera-triggered cycle.

Database (optional): copy `.env.example` to `.env` and fill `SUPABASE_URL` and `SUPABASE_KEY`. Without it the station runs in local test mode.

Firmware: open [`firmware/conveyor_sensor/conveyor_sensor.ino`](firmware/conveyor_sensor/conveyor_sensor.ino) in Arduino IDE (ESP32 board package, `Ethernet` library for the W5500). Flashing steps: [`NAP_FIRMWARE.md`](firmware/conveyor_sensor/NAP_FIRMWARE.md).

</details>

**Without hardware:**

```powershell
.\.venv\Scripts\python.exe -m pytest -q                                       # 128 tests, includes a simulated ESP32 over UDP
.\.venv\Scripts\python.exe scripts\replay_station_runs.py logs\runs\<run>     # replay your own recordings
```

## Hardware

| Part | Used |
|---|---|
| Camera | Stafor 2K webcam, 2560×1440, fixed focus, exposure locked at −7 (≈ 1/128 s); auto exposure decoded the QR on only 33–50 % of frames vs 93–100 % locked |
| Light | LED livestream lamp beside the camera; the glare it leaves on the belt is filtered in software |
| Conveyor controller | ESP32 DevKit V1 + W5500 Ethernet, BTS7960 H-bridge (5 kHz PWM), E18-D80NK photo sensor on GPIO13 (15 ms debounce) |
| Belt | 400 × 100 mm; parcels up to 150 mm high, 140 mm wide |
| Label | A7 shipping label with a QR waybill code |

Wiring: [`hardware/esp32_conveyor_schematic.png`](hardware/esp32_conveyor_schematic.png).

<details>
<summary><b>Repository layout</b></summary>
<br>

```text
src/machine_vision/
  services/arrival.py          camera trigger (background difference, tracking, stop rule)
  services/station_cycle.py    automatic cycle: run, stop, inspect, release, back-up
  services/pipeline.py         inspection: best frame, QR, rectification, decision
  readers/qr_reader.py         ZXing-C++ with image variants, OpenCV fallback
  imaging/perspective.py       QR-anchored similarity / homography rectification
  controllers/conveyor_udp.py  UDP client: ACK, retries, events
  controllers/fake_esp32.py    software ESP32 for tests
  repositories/                Supabase order lookup and sorting_logs outbox
  ui/                          PyQt6 main window, worker threads, run recorder, digital twin
  vision_gui/                  standalone Vision GUI with the 1:1 3D twin (PyVista)
assets/station_twin/           CAD meshes of the gantry, camera, lamp and sensor for the twin
config/default.yaml            every threshold, with the measurement behind it in comments
firmware/conveyor_sensor/      ESP32 conveyor firmware (UDP, watchdog, AUTO stop)
scripts/                       replay, rehearsal, calibration, robustness test, README media and demo video
tests/                         pytest suite
docs/                          design notes, beginner walkthrough, Vietnamese operator guide
```

</details>

## Documentation

| Document | Content |
|---|---|
| 📘 [How it was built](docs/how-it-was-built.md) · [Tiếng Việt](docs/vi/QUY_TRINH_XAY_DUNG.md) | **Start here:** how the station was built step by step, every algorithm with figures from real frames, and the field faults |
| [Automatic cycle](docs/station_auto_cycle.md) | The station cycle, field faults and how each was fixed |
| [ESP32 contract](docs/esp32_contract.md) | UDP protocol between PC and ESP32 |
| [Architecture](docs/architecture.md) | Software architecture |
| [Vision redesign](docs/vision_redesign.md) | Why the pipeline looks like it does |
| [Operator guide](docs/vi/HUONG_DAN_VAN_HANH.md) | Installation, operation, troubleshooting (Vietnamese) |
| [Vision explained (PDF)](docs/vi/Giai_thich_nguyen_ly_Vision.pdf) | Vision from zero, with figures and Q&A (Vietnamese) |
| [Changelog](logs/CHANGELOG.md) | Day-by-day engineering log |

## Limitations and roadmap

| Today | Next |
|---|---|
| Logo and damage inspection implemented but disabled on the station since 2026-11-23; their earlier results came from offline samples | Re-enable damage detection with conveyor-recorded training data |
| Stopping is open-loop in time (no belt encoder); compensated by measured latency and back-up on overshoot | Belt encoder for position-based stopping |
| The camera trigger needs an empty-belt reference taken on site; light at ≤ 0.5× can miss parcels without a fault | Automatic exposure calibration against the label white |
| Exposure is fixed; a much brighter room can wash out the label | Small anonymised sample run in the repository so the replay tools work out of the box |

## Part of a larger system

This repository is the vision and conveyor subsystem of a parcel-sorting cell with a 6-axis robot arm, a digital twin and a web dashboard: **[vision-robotic-parcel-sorting](https://github.com/nguyenhoangkhanh19082005-collab/vision-robotic-parcel-sorting)**.

## Acknowledgements

Built on [OpenCV](https://opencv.org/), [ZXing-C++](https://github.com/zxing-cpp/zxing-cpp), [PyQt6](https://www.riverbankcomputing.com/software/pyqt/), [PyVista](https://pyvista.org/), [NumPy](https://numpy.org/) and [Supabase](https://supabase.com/).

## Citation

If this project helps your work, please cite it. GitHub's **Cite this repository** button gives the details from [`CITATION.cff`](CITATION.cff).

## Author and license

Nguyen Hoang Khanh, 2026. Released under the [MIT License](LICENSE).
