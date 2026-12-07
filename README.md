<div align="center">

# Parcel Vision System

**A camera-triggered machine-vision station that stops parcels on a moving conveyor, reads their QR waybill and decides where each one goes.**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV-4.10-5C3EE8?logo=opencv&logoColor=white)
![PyQt6](https://img.shields.io/badge/GUI-PyQt6-41CD52?logo=qt&logoColor=white)
![ZXing-C++](https://img.shields.io/badge/QR-ZXing--C%2B%2B-555)
![ESP32](https://img.shields.io/badge/Firmware-ESP32%20%2B%20W5500-E7352C?logo=espressif&logoColor=white)
![Tests](https://img.shields.io/badge/tests-128%20passed-2ea44f)

[Tiếng Việt](README.vi.md) · [How it works](#how-it-works) · [Results](#results-on-the-real-conveyor) · [Quick start](#quick-start) · [Docs](#documentation)

<img src="docs/media/arrival_detection.gif" alt="Camera view while a parcel rides in; the detector draws the parcel box and sends STOP when it is fully inside and centred" width="820">

<sub>Real frames from the station (2026-11-25). Left: camera view, ROI and the tracked parcel. Right: what the detector sees, the Lab difference against the empty belt. Label text is blurred for privacy.</sub>

</div>

---

## What it does

The station sits above a 100 mm wide belt in a parcel-sorting cell. For every parcel it:

1. **Detects the parcel with the camera alone** while the belt runs, predicts where it will be after the stop latency and stops the belt with the parcel fully in view.
2. **Inspects a burst of 15 frames**: picks the sharpest, finds the QR code from its finder patterns, rectifies the shipping label on the QR corners and reads the waybill.
3. **Decides** PASS / REJECT / MANUAL_REVIEW, looks up the order to get its destination bin, releases the parcel to the robot pick point and logs the result to the database, queueing it on disk if the network is down.

It is one part of a larger sorting cell (6-axis robot arm, digital twin, web dashboard): see [vision-robotic-parcel-sorting](https://github.com/nguyenhoangkhanh19082005-collab/vision-robotic-parcel-sorting).

## Demo

<img src="docs/media/demo_cycle.gif" alt="Left: recorded camera frames of one parcel being stopped, inspected and passed. Right: the 3D twin replaying the same events" width="900">

<sub>One automatic cycle, real time. Left: frames recorded by the station camera on 2026-11-25, with the arrival detector drawn on top. Right: the Vision GUI's 3D twin replaying the same recorded events (a simulation of where the parcel is on the belt). The full 52 s video with a rejected parcel and a belt-reversal recovery: **[docs/media/demo.mp4](docs/media/demo.mp4)**. All of it is rebuilt from the recordings by [`scripts/make_demo_video.py`](scripts/make_demo_video.py).</sub>


| The vision pipeline on one real parcel |
|:--:|
| <img src="docs/media/inspection_steps.png" alt="Four panels: burst sharpness scores, QR found with its corners, label rectified on the QR, PASS decision" width="900"> |
| <sub>1. sharpest of 15 frames → 2. QR located by its finder patterns → 3. label warped to a 1050×1480 canvas with a 4-DOF similarity transform → 4. decision. Personal fields on the label are pixelated.</sub> |

## Vision GUI

<img src="docs/media/vision_gui.png" alt="Vision GUI: camera view with the detector box, last parcel inspected, 3D twin of the station, conveyor panel, history table" width="900">

`run_vision_gui.bat` (or `python -m machine_vision.vision_gui`) opens a single-window station GUI: live camera with the arrival ROI, the last parcel inspected, a 1:1 3D twin of the station (belt, gantry, camera, lamp and pick sensor from the CAD model) that follows the parcel through the cycle, the conveyor panel (default PWM 40) and the history. The screenshot above is the real window fed with two recorded parcels ([`scripts/make_gui_screenshot.py`](scripts/make_gui_screenshot.py)). The 3D view needs `pyvista` and `pyvistaqt`; without them the GUI runs without it.

## How it works

> New to machine vision? [How it was built](docs/how-it-was-built.md) explains every step below with figures from real frames.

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

### 1. Camera trigger: when to stop the belt

`services/arrival.py` replaces a photo sensor at the inspection point. Each frame (ROI resized to 320 px wide):

| Step | What it does | Why |
|---|---|---|
| Brightness gain | Ratio of current and reference gray levels; the histogram peak is the global gain | Room light changes must not look like a parcel |
| Lab difference | `max(ΔL, 2·max(Δa, Δb)) > 25` against the empty-belt reference | Separates shading (L only) from cardboard (colour) |
| Glare filter | Drops pixels that are dark (L < 80) **and** smooth (texture < 8); a parcel needs median L ≥ 100 or texture ≥ 30 | The glossy belt reflects the lamp as a moving band |
| Moving-only | A blob that stays still for 1 s is ignored; still pixels are written into the reference after 4 s | The belt is running, so a real parcel always moves |
| Stop rule | Both ends ≥ 2 % inside the ROI, and the centre, predicted 0.12 s ahead, has reached the middle line | Compensates camera + network + motor latency |

Speed is the median of frame-to-frame steps of the parcel ends over 8 frames. Medians make a hand leaving the parcel or a shadow harmless. If the parcel still overshoots, the cycle backs the belt up under the camera.

### 2. Inspection

| Stage | Method |
|---|---|
| Settle | Wait 0.4 s after the stop, then grab 15 fresh frames |
| Best frame | Score = variance of Laplacian + 0.02 · Tenengrad |
| QR | ZXing-C++ on several variants (gray, CLAHE, unsharp, upscale, Otsu, adaptive threshold, inverted), OpenCV as fallback. The 1:1:3:1:1 finder pattern makes it rotation invariant, and Reed–Solomon corrects damaged modules |
| Stability | The same text must decode on ≥ 50 % of the burst (crop around the first hit) |
| Label rectification | The 4 QR corners are mapped onto their fixed position on the label template with a least-squares **similarity** transform (Umeyama: rotation, uniform scale, shift). A full homography turned 2 px of corner noise into visible skew at the far end of the label (logo found 26–34/42 frames vs 42/42) |
| Decision | Waybill → `orders` table → destination bin. Unknown waybill or no QR → REJECT/REVIEW |

Logo verification (SIFT + RANSAC) and carton damage checks are implemented (`readers/logo_reader.py`, `services/damage.py`) but **switched off on the station since 2026-11-23**: sorting runs on the QR only. See [limitations](#limitations).

### 3. Talking to the hardware

| Link | Physical | Frame | Reliability |
|---|---|---|---|
| Conveyor | Ethernet, ESP32 + W5500, static IP | Text: `FWD:40`, `STOP:0`, `PING`, `STATUS`, `AUTO:1:2200` → `ACK:...` | ACK checked against the command, 0.6 s timeout, 2 retries, peer IP check. PING every 1 s; the ESP32 stops the motor after 3 s of silence or when the cable is pulled |
| Events | same, port 8121 | `EVT:SENSOR`, `EVT:AUTOSTOP`, `EVT:WATCHDOG_STOP` | Pushed by the ESP32, no polling |
| Camera | USB UVC (Media Foundation) | YUY2 frames | Frame grabber thread keeps only the newest frame |
| Database | HTTPS (Supabase REST) | JSON row per parcel | Written to a JSONL outbox first (atomic `os.replace`), retried every 10 s; `upsert` on `inspection_uuid` so retries never duplicate |

The GUI never blocks: camera, UDP commands, the automatic cycle and uploads run on worker threads and report back through Qt signals. Run buttons unlock only after a PING and a STOP are acknowledged, and STOP is always available.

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

### Robustness when the scene no longer matches the reference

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

## Quick start

Requirements: Windows 10/11, Python 3.12 (3.11 works), a UVC webcam for live use.

```powershell
git clone https://github.com/nguyenhoangkhanh19082005-collab/parcel-vision-system.git
cd parcel-vision-system
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -e .
.\.venv\Scripts\python.exe -m machine_vision.app --config .\config\default.yaml
```

The GUI starts without a camera, ESP32 or database. The interface is in Vietnamese:

1. **Kết nối camera** (connect camera) → with the belt empty, **Chụp nền trống** (capture empty background).
2. Put a parcel under the camera → **Kiểm tra tay** (manual inspection) to test the vision pipeline.
3. Tab **Băng tải & camera**: ESP32 address `192.168.2.100` (PC on `192.168.2.x`) → PING → jog the belt.
4. **Bắt đầu chạy tự động** (start automatic run) for the full camera-triggered cycle.

Database (optional): copy `.env.example` to `.env` and fill `SUPABASE_URL` and `SUPABASE_KEY`. Without it the station runs in local test mode.

Without hardware:

```powershell
.\.venv\Scripts\python.exe -m pytest -q          # 128 tests, includes a simulated ESP32 over UDP
.\.venv\Scripts\python.exe scripts\replay_station_runs.py logs\runs\<run>   # replay your own recordings
```

Firmware: open [`firmware/conveyor_sensor/conveyor_sensor.ino`](firmware/conveyor_sensor/conveyor_sensor.ino) in Arduino IDE (ESP32 board package, `Ethernet` library for the W5500). Flashing steps: [`NAP_FIRMWARE.md`](firmware/conveyor_sensor/NAP_FIRMWARE.md).

## Hardware

| Part | Used |
|---|---|
| Camera | Stafor 2K webcam, 2560×1440, fixed focus, exposure locked at −7 (≈ 1/128 s); auto exposure decoded the QR on only 33–50 % of frames vs 93–100 % locked |
| Light | LED livestream lamp beside the camera; the glare it leaves on the belt is filtered in software |
| Conveyor controller | ESP32 DevKit V1 + W5500 Ethernet, BTS7960 H-bridge (5 kHz PWM), E18-D80NK photo sensor on GPIO13 (15 ms debounce) |
| Belt | 400 × 100 mm; parcels up to 150 mm high, 140 mm wide |
| Label | A7 shipping label with a QR waybill code |

Wiring: [`hardware/esp32_conveyor_schematic.png`](hardware/esp32_conveyor_schematic.png).

## Repository layout

```text
src/machine_vision/
  services/arrival.py        camera trigger (background difference, tracking, stop rule)
  services/station_cycle.py  automatic cycle: run, stop, inspect, release, back-up
  services/pipeline.py       inspection: best frame, QR, rectification, decision
  readers/qr_reader.py       ZXing-C++ with image variants, OpenCV fallback
  imaging/perspective.py     QR-anchored similarity / homography rectification
  controllers/conveyor_udp.py  UDP client: ACK, retries, events
  controllers/fake_esp32.py    software ESP32 for tests
  repositories/              Supabase order lookup and sorting_logs outbox
  ui/                        PyQt6 main window, worker threads, run recorder, digital twin
  vision_gui/                standalone Vision GUI with the 1:1 3D twin (PyVista)
assets/station_twin/        CAD meshes of the gantry, camera, lamp and sensor for the twin
config/default.yaml          every threshold, with the measurement behind it in comments
firmware/conveyor_sensor/    ESP32 conveyor firmware (UDP, watchdog, AUTO stop)
scripts/                     replay, rehearsal, calibration, robustness test, README media and demo video
tests/                       pytest suite
docs/                        design notes and the Vietnamese operator guide
```

## Documentation

| Document | Content |
|---|---|
| [docs/how-it-was-built.md](docs/how-it-was-built.md) | **Start here:** how the station was built step by step, every algorithm with figures from real frames, and the field faults |
| [docs/station_auto_cycle.md](docs/station_auto_cycle.md) | Automatic cycle, field faults and how each was fixed |
| [docs/esp32_contract.md](docs/esp32_contract.md) | UDP protocol between PC and ESP32 |
| [docs/architecture.md](docs/architecture.md) | Software architecture |
| [docs/vision_redesign.md](docs/vision_redesign.md) | Why the pipeline looks like it does |
| [docs/vi/HUONG_DAN_VAN_HANH.md](docs/vi/HUONG_DAN_VAN_HANH.md) | Operator guide (Vietnamese) |
| [docs/vi/Giai_thich_nguyen_ly_Vision.pdf](docs/vi/Giai_thich_nguyen_ly_Vision.pdf) | Vision explained from zero, with figures and Q&A (Vietnamese) |
| [logs/CHANGELOG.md](logs/CHANGELOG.md) | Day-by-day engineering log |

## Limitations

- Logo and damage inspection are implemented but disabled on the station since 2026-11-23. Their earlier results came from offline samples, not from conveyor runs.
- Stopping is open-loop in time: no belt encoder. The camera trigger compensates with a measured latency and backs up on overshoot.
- The camera trigger needs an empty-belt reference taken on site. Strong lighting changes (≤ 0.5× brightness) can miss parcels without raising a fault.
- Exposure is fixed: a much brighter room can wash out the label until the exposure is re-measured.

## Roadmap

- Belt encoder for position-based stopping.
- Automatic exposure calibration against the label white.
- Re-enable damage detection with conveyor-recorded training data.
- Small anonymised sample run in the repository so the replay tools work out of the box.

## Author

Nguyen Hoang Khanh, vision and conveyor subsystem of the parcel-sorting cell project (2026).

## License

[MIT](LICENSE).
