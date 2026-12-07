<div align="center">

# Parcel Vision System

**Trạm thị giác máy dùng camera cho băng tải phân loại bưu kiện:**<br>
**dừng kiện, đọc mã QR vận đơn, quyết định kiện đi về đâu.**

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![OpenCV](https://img.shields.io/badge/OpenCV-4.10-5C3EE8?logo=opencv&logoColor=white)](https://opencv.org/)
[![PyQt6](https://img.shields.io/badge/GUI-PyQt6-41CD52?logo=qt&logoColor=white)](https://www.riverbankcomputing.com/software/pyqt/)
[![ZXing-C++](https://img.shields.io/badge/QR-ZXing--C%2B%2B-555)](https://github.com/zxing-cpp/zxing-cpp)
[![ESP32](https://img.shields.io/badge/Firmware-ESP32%20%2B%20W5500-E7352C?logo=espressif&logoColor=white)](firmware/conveyor_sensor/)
[![Tests](https://img.shields.io/badge/tests-128%20passed-2ea44f)](tests/)
[![Platform](https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white)](#cài-đặt-và-chạy)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[**Demo**](#demo) · [**Nguyên lý**](#nguyên-lý-hoạt-động) · [**Kết quả**](#kết-quả-trên-băng-tải-thật) · [**Cài đặt**](#cài-đặt-và-chạy) · [**Tài liệu**](#tài-liệu) · [**English**](README.md)

<img src="docs/media/demo_cycle.gif" alt="Trái: khung camera đã ghi của một kiện được dừng, kiểm tra và cho qua. Phải: mô hình 3D phát lại đúng các sự kiện đó" width="900">

<sub>Một chu trình tự động, đúng tốc độ thật. <b>Trái:</b> khung hình camera của trạm ghi ngày 25/11/2026, có vẽ kết quả của bộ phát hiện kiện. <b>Phải:</b> mô hình 3D của GUI phát lại đúng các sự kiện đã ghi. Chữ trên tem đã làm mờ.<br>
▶️ <b><a href="docs/media/demo.mp4">Video đầy đủ 52 s</a></b>: một kiện đạt, một kiện tem lỗi bị loại và một lần băng chạy lùi.</sub>

</div>

<br>

| 🎯 Đọc được QR trên ảnh thật | ⏱️ Chụp + kiểm tra | 🛑 Camera dừng kiện trọn khung | 🧪 Bộ test |
|:--:|:--:|:--:|:--:|
| **401 / 405** ảnh | **2,21 s** trung vị | **10 / 10** kiện | **128** đạt |

## Điểm nổi bật

- **Không cần cảm biến ở điểm kiểm tra.** Camera tự quan sát băng đang chạy, theo dõi kiện và gửi lệnh STOP có dự đoán trước độ trễ 0,12 s, nên kiện dừng nằm trọn trong khung.
- **Đọc QR chắc chắn.** Chọn ảnh nét nhất trong loạt 15 ảnh, chạy ZXing-C++ trên bảy biến thể ảnh, và kết quả phải trùng nhau trên ít nhất nửa loạt ảnh.
- **Nắn tem theo mã QR.** Dùng phép đồng dạng 4 bậc tự do trên 4 góc QR thay cho phép phối cảnh: sai số ở đầu kia tem giảm 8 lần.
- **Tự sửa sai.** Kiện trôi quá thì băng chạy lùi đưa về dưới camera; vẫn không được thì chuyển kiểm tra thủ công, không bao giờ vào nhầm thùng.
- **Giao tiếp phần cứng an toàn.** UDP có ACK, gửi lại và watchdog 3 s trên ESP32; nút Dừng luôn bật, GUI không bao giờ bị đơ.
- **Mọi thứ đều tái tạo được.** Mỗi phiên tự động đều được ghi lại; mọi hình, ảnh động và con số trong README này đều sinh lại từ dữ liệu ghi bằng script.

## Demo

<table>
  <tr>
    <th width="50%">Kiện chạy vào: camera ra lệnh dừng</th>
    <th width="50%">Các bước kiểm tra trên một tem</th>
  </tr>
  <tr>
    <td><img src="docs/media/arrival_detection.gif" alt="Camera nhìn kiện chạy vào, kèm phần khác ảnh nền mà bộ phát hiện nhìn thấy"></td>
    <td><img src="docs/media/inspection_steps.gif" alt="Ảnh nét nhất, tìm QR, nắn tem, PASS"></td>
  </tr>
  <tr>
    <td><sub>Trái: ảnh camera, vùng ROI và kiện đang theo dõi. Phải: phần khác ảnh băng trống trong không gian màu Lab. Lệnh STOP gửi khi kiện nằm trọn và ở giữa khung.</sub></td>
    <td><sub>Ảnh nét nhất trong 15 ảnh → định vị QR bằng ô vuông định vị → nắn tem về mẫu → quyết định. Thông tin cá nhân đã che.</sub></td>
  </tr>
  <tr>
    <th>Kiện trôi quá → băng chạy lùi → PASS</th>
    <th>Trạm nhìn từ mô hình 3D tỉ lệ 1:1</th>
  </tr>
  <tr>
    <td><img src="docs/media/reverse_recovery.gif" alt="Khung hình đã ghi: kiện trôi qua camera, băng chạy lùi và camera dừng kiện trên đường quay về"></td>
    <td><img src="docs/media/station_twin.png" alt="Mô hình 3D của trạm: băng tải, giá đỡ với webcam và đèn vòng, cảm biến gắp"></td>
  </tr>
  <tr>
    <td><sub>Ghi ngày 25/11/2026: kiện trôi qua camera tới cảm biến gắp, băng chạy lùi và camera dừng kiện trên đường quay về.</sub></td>
    <td><sub>Băng tải, giá đỡ, camera cách mặt băng 40 cm, đèn và cảm biến gắp, dựng từ lưới CAD. Phần cứng đã tháo nên không còn ảnh chụp thật.</sub></td>
  </tr>
</table>

Không có cảnh nào dàn dựng: khung camera lấy từ chính dữ liệu trạm đã ghi, mô hình 3D phát lại các sự kiện đã ghi ([`scripts/make_readme_media.py`](scripts/make_readme_media.py), [`scripts/make_demo_video.py`](scripts/make_demo_video.py)).

## GUI Vision

<p align="center">
  <img src="docs/media/vision_gui.png" alt="GUI Vision: ảnh camera có khung phát hiện, kiện vừa kiểm tra, mô hình 3D của trạm, bảng điều khiển băng tải, bảng lịch sử" width="900">
</p>

GUI một cửa sổ cho trạm (`run_vision_gui.bat`, hoặc `python -m machine_vision.vision_gui`):

- ảnh camera trực tiếp với vùng ROI và kiện đang theo dõi;
- kiện vừa kiểm tra, kèm quyết định và thời gian;
- mô hình 3D tỉ lệ 1:1 của trạm, đi theo kiện suốt chu trình;
- bảng điều khiển băng tải (mặc định PWM 40) và bảng lịch sử.

Ảnh trên là cửa sổ thật được nạp hai kiện đã ghi ([`scripts/make_gui_screenshot.py`](scripts/make_gui_screenshot.py)). Phần 3D cần `pyvista` và `pyvistaqt`; thiếu thì GUI vẫn chạy, chỉ không có phần 3D.

## Nguyên lý hoạt động

> [!TIP]
> Mới học thị giác máy? **[Quy trình xây dựng](docs/vi/QUY_TRINH_XAY_DUNG.md)** giải thích từng bước bên dưới, có hình minh họa từ ảnh thật.

```mermaid
flowchart LR
    CAM["Webcam 2K<br/>2560×1440, 30 khung/s<br/>khóa phơi sáng"] --> ARR
    subgraph PC["Máy tính trạm (Python, PyQt6)"]
        ARR["Phát hiện kiện<br/>trừ ảnh nền trong Lab"] -->|STOP| CYC["Chu trình trạm<br/>máy trạng thái"]
        CYC -->|loạt 15 ảnh| VIS["Kiểm tra<br/>ảnh nét → QR → nắn tem"]
        VIS --> DEC["Quyết định<br/>PASS / REJECT / REVIEW"]
    end
    CYC <-->|"UDP 8120 lệnh / ACK<br/>UDP 8121 sự kiện"| ESP["ESP32 + W5500<br/>cầu H BTS7960<br/>cảm biến quang"]
    DEC -->|"HTTPS upsert<br/>(hàng đợi khi mất mạng)"| DB[("Supabase<br/>orders, sorting_logs")]
    DEC -->|PASS| ROBOT["Điểm gắp robot"]
```

<details>
<summary><b>1. Camera thay cảm biến: khi nào dừng băng</b> (<code>services/arrival.py</code>)</summary>
<br>

Mỗi khung hình, vùng ROI thu nhỏ về rộng 320 điểm ảnh:

| Bước | Làm gì | Vì sao |
|---|---|---|
| Bù độ sáng | Lấy tỉ lệ xám hiện tại / ảnh nền; đỉnh histogram là hệ số sáng chung | Đèn phòng đổi không bị nhầm thành kiện |
| Chênh lệch Lab | `max(ΔL, 2·max(Δa, Δb)) > 25` so với ảnh băng trống | Tách bóng mờ (chỉ đổi độ sáng) khỏi thùng carton (đổi màu) |
| Lọc vệt chói | Bỏ điểm vừa tối (L < 80) vừa trơn (độ gồ ghề < 8); kiện phải có L trung vị ≥ 100 hoặc độ gồ ghề ≥ 30 | Mặt băng bóng phản chiếu đèn thành vệt sáng di chuyển |
| Chỉ nhận vật di chuyển | Vùng đứng yên 1 s bị bỏ qua; điểm đứng yên 4 s được chép vào ảnh nền | Băng đang chạy thì kiện thật luôn di chuyển |
| Luật dừng | Hai đầu kiện cách mép ROI ≥ 2 %, và tâm kiện (dự đoán trước 0,12 s) đã tới đường giữa | Bù độ trễ camera, mạng và động cơ |

Tốc độ là trung vị bước dịch chuyển của hai đầu kiện qua 8 khung, nên tay người rút ra hay bóng đổ không làm sai. Nếu kiện vẫn trôi quá, chu trình cho băng chạy lùi đưa kiện về dưới camera.

</details>

<details>
<summary><b>2. Kiểm tra kiện: ảnh nét, QR, nắn tem, quyết định</b> (<code>services/pipeline.py</code>)</summary>
<br>

| Khâu | Phương pháp |
|---|---|
| Chờ ổn định | 0,4 s sau khi dừng rồi chụp 15 khung mới |
| Ảnh tốt nhất | Điểm = phương sai Laplacian + 0,02 · Tenengrad |
| Đọc QR | ZXing-C++ trên nhiều biến thể ảnh (xám, CLAHE, làm nét, phóng to, Otsu, ngưỡng thích nghi, đảo màu), OpenCV dự phòng. Mẫu định vị 1:1:3:1:1 không phụ thuộc góc xoay; mã Reed–Solomon sửa ô hỏng |
| Ổn định | Cùng một nội dung phải đọc được trên ≥ 50 % loạt ảnh |
| Nắn tem | 4 góc QR được ánh xạ về vị trí cố định trên mẫu tem bằng phép **đồng dạng** bình phương tối thiểu (Umeyama: xoay, tỉ lệ, tịnh tiến). Với nhiễu 2 điểm ảnh ở góc QR, phép phối cảnh cho sai số trung vị 30,7 điểm ảnh ở đầu kia tem, phép đồng dạng chỉ 3,6 |
| Quyết định | Mã vận đơn → bảng `orders` → thùng đích. Không đọc được hoặc không có đơn → REJECT / REVIEW |

Kiểm tra logo (SIFT + RANSAC) và hư hỏng bao bì đã viết xong (`readers/logo_reader.py`, `services/damage.py`) nhưng **tắt trên trạm từ 23/11/2026**: hiện phân loại chỉ theo QR.

</details>

<details>
<summary><b>3. Giao tiếp với phần cứng</b> (<code>controllers/conveyor_udp.py</code>)</summary>
<br>

| Kênh | Vật lý | Gói tin | Độ tin cậy |
|---|---|---|---|
| Băng tải | Ethernet, ESP32 + W5500, IP tĩnh | Chữ: `FWD:40`, `STOP:0`, `PING`, `STATUS`, `AUTO:1:2200` → `ACK:...` | Kiểm tra ACK khớp lệnh, chờ 0,6 s, gửi lại 2 lần, kiểm tra IP. PING mỗi 1 s; ESP32 tự dừng motor sau 3 s không nghe gì hoặc khi rút cáp |
| Sự kiện | như trên, cổng 8121 | `EVT:SENSOR`, `EVT:AUTOSTOP`, `EVT:WATCHDOG_STOP` | ESP32 tự đẩy lên, không cần hỏi vòng |
| Camera | USB UVC (Media Foundation) | Khung YUY2 | Luồng đọc camera chỉ giữ khung mới nhất |
| Cơ sở dữ liệu | HTTPS (Supabase REST) | Mỗi kiện một dòng JSON | Ghi vào hàng đợi JSONL trước (đổi tên nguyên tử `os.replace`), thử lại mỗi 10 s; `upsert` theo `inspection_uuid` nên gửi lại không bị trùng |

Camera, lệnh UDP, chu trình tự động và việc gửi dữ liệu chạy trên luồng riêng, báo về giao diện qua signal của Qt. Nút chạy chỉ mở khi PING và STOP đã có ACK; nút Dừng luôn bật.

</details>

## Kết quả trên băng tải thật

Đo từ dữ liệu ghi ngày 25/11/2026. Mỗi phiên tự động đều lưu ảnh và quyết định vào `logs/runs/` (`ui/run_recorder.py`), nên mọi con số đều tính lại được.

| Chỉ số | Giá trị |
|---|---|
| Số kiện được ghi | 38, với 570 ảnh chụp |
| Ảnh của kiện PASS đọc lại được QR | **401 / 405** |
| Thời gian ổn định sau khi dừng | 0,40 s (trung vị) |
| Chụp + kiểm tra (PASS, n = 19) | **2,21 s** trung vị (2,10–2,81 s) |
| Từ lúc dừng tới lúc băng chạy lại (PASS) | 2,61 s trung vị |
| Từ camera tới điểm gắp (PASS) | 4,44 s trung vị |
| Phát hiện kiện, phát lại hai phiên cuối với mã hiện tại | 10 / 10 kiện dừng nằm trọn khung |

<details>
<summary><b>Khi cảnh thật không còn giống ảnh nền</b></summary>
<br>

Trạm sẽ được chuyển đi chỗ khác và ảnh nền cũ sẽ không còn đúng. [`scripts/background_robustness.py`](scripts/background_robustness.py) phát lại khung ảnh thật của 10 kiện trên với **ảnh nền cũ**, khung ảnh bị biến đổi, sau 6 s băng chạy trống:

| Thay đổi | Số kiện dừng được |
|---|---|
| Phòng sáng hơn 1,3 lần, hoặc tối còn 0,6–0,7 lần | 10 / 10 |
| Vật lạ (sáng hoặc tối) nằm yên trong khung | 10 / 10 |
| Camera lệch 1 %, xoay 2° hoặc 5° | 10 / 10 |
| Camera lệch 3 % / 5 % / 10 % | 9 / 8 / 10 |
| Ánh sáng còn 0,5 lần | 5 / 10, không báo lỗi |
| Ánh sáng còn 0,4 lần (đèn gần tắt) | 1 / 10, báo lỗi đèn ở một nửa |

Kiện bị lỡ vẫn được bắt lại: cảm biến ở điểm gắp thấy kiện, băng chạy lùi đưa kiện về dưới camera; vẫn không được thì ghi MANUAL_REVIEW và đưa vào thùng lỗi. Kiện không bao giờ bị phân nhầm thùng. Cách xử lý thay đổi lớn: bấm **Chụp nền trống** tại chỗ.

</details>

## Cài đặt và chạy

**Yêu cầu:** Windows 10/11, Python 3.12 (3.11 cũng chạy), webcam UVC nếu chạy thật.

```powershell
git clone https://github.com/nguyenhoangkhanh19082005-collab/parcel-vision-system.git
cd parcel-vision-system
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -e .
```

Sau đó mở một trong hai GUI. Cả hai đều mở được khi chưa có camera, ESP32 hay cơ sở dữ liệu:

```powershell
.\run_vision_gui.bat                                                          # GUI Vision có mô hình 3D
.\.venv\Scripts\python.exe -m machine_vision.app --config .\config\default.yaml   # GUI trạm đầy đủ
```

<details>
<summary><b>Chạy lần đầu trên trạm</b></summary>
<br>

1. **Kết nối camera** → khi băng trống, bấm **Chụp nền trống**.
2. Đặt kiện dưới camera → **Kiểm tra tay** để thử đường ống Vision.
3. Tab **Băng tải & camera**: địa chỉ ESP32 `192.168.2.100` (máy tính đặt `192.168.2.x`) → PING → chạy thử băng.
4. **Bắt đầu chạy tự động** để chạy cả chu trình.

Cơ sở dữ liệu (không bắt buộc): chép `.env.example` thành `.env`, điền `SUPABASE_URL` và `SUPABASE_KEY`. Không có thì trạm chạy chế độ thử cục bộ.

Firmware: mở [`firmware/conveyor_sensor/conveyor_sensor.ino`](firmware/conveyor_sensor/conveyor_sensor.ino) bằng Arduino IDE (gói board ESP32, thư viện `Ethernet` cho W5500). Cách nạp: [`NAP_FIRMWARE.md`](firmware/conveyor_sensor/NAP_FIRMWARE.md). Hướng dẫn vận hành chi tiết: [docs/vi/HUONG_DAN_VAN_HANH.md](docs/vi/HUONG_DAN_VAN_HANH.md).

</details>

**Không có phần cứng:**

```powershell
.\.venv\Scripts\python.exe -m pytest -q                                       # 128 test, có ESP32 giả lập qua UDP
.\.venv\Scripts\python.exe scripts\replay_station_runs.py logs\runs\<phien>   # phát lại dữ liệu bạn tự ghi
```

## Phần cứng

| Bộ phận | Sử dụng |
|---|---|
| Camera | Webcam Stafor 2K, 2560×1440, lấy nét cố định, khóa phơi sáng −7 (≈ 1/128 s); phơi sáng tự động chỉ đọc QR được 33–50 % khung, khóa lại được 93–100 % |
| Đèn | Đèn LED livestream cạnh camera; vệt chói trên băng được lọc bằng phần mềm |
| Điều khiển băng tải | ESP32 DevKit V1 + W5500, cầu H BTS7960 (PWM 5 kHz), cảm biến quang E18-D80NK ở GPIO13 (lọc dội 15 ms) |
| Băng tải | 400 × 100 mm; kiện cao tối đa 150 mm, rộng tối đa 140 mm |
| Tem | Tem vận đơn A7 có mã QR |

Sơ đồ đấu nối: [`hardware/esp32_conveyor_schematic.png`](hardware/esp32_conveyor_schematic.png).

<details>
<summary><b>Cấu trúc thư mục</b></summary>
<br>

```text
src/machine_vision/
  services/arrival.py          camera ra lệnh dừng (trừ ảnh nền, theo dõi kiện, luật dừng)
  services/station_cycle.py    chu trình tự động: chạy, dừng, kiểm tra, nhả kiện, chạy lùi
  services/pipeline.py         kiểm tra: ảnh nét nhất, QR, nắn tem, quyết định
  readers/qr_reader.py         ZXing-C++ trên nhiều biến thể ảnh, OpenCV dự phòng
  imaging/perspective.py       nắn tem theo QR (đồng dạng / phối cảnh)
  controllers/conveyor_udp.py  client UDP: ACK, gửi lại, sự kiện
  controllers/fake_esp32.py    ESP32 giả lập cho test
  repositories/                tra đơn hàng Supabase và hàng đợi sorting_logs
  ui/                          cửa sổ chính PyQt6, luồng nền, ghi phiên chạy, digital twin
  vision_gui/                  GUI Vision riêng có mô hình 3D 1:1 (PyVista)
assets/station_twin/           lưới CAD của giá đỡ, camera, đèn và cảm biến cho mô hình 3D
config/default.yaml            mọi ngưỡng, kèm số đo làm căn cứ trong chú thích
firmware/conveyor_sensor/      firmware ESP32 cho băng tải (UDP, watchdog, tự dừng)
scripts/                       phát lại, diễn tập, hiệu chuẩn, test độ bền, sinh ảnh README và video demo
tests/                         bộ test pytest
docs/                          ghi chú thiết kế, tài liệu cho người mới, hướng dẫn vận hành
```

</details>

## Tài liệu

| Tài liệu | Nội dung |
|---|---|
| 📘 [Quy trình xây dựng](docs/vi/QUY_TRINH_XAY_DUNG.md) · [English](docs/how-it-was-built.md) | **Nên đọc trước:** trạm được làm ra từng bước thế nào, mỗi thuật toán có hình từ ảnh thật, và các lỗi gặp khi chạy thật |
| [Giải thích nguyên lý Vision (PDF)](docs/vi/Giai_thich_nguyen_ly_Vision.pdf) | Vision cho người mới, có hình và hỏi đáp |
| [Hướng dẫn vận hành](docs/vi/HUONG_DAN_VAN_HANH.md) | Cài đặt, vận hành, xử lý sự cố |
| [Chu trình tự động](docs/station_auto_cycle.md) | Chu trình trạm, các lỗi gặp khi chạy thật và cách sửa |
| [Giao thức ESP32](docs/esp32_contract.md) | Giao thức UDP giữa máy tính và ESP32 |
| [Kiến trúc](docs/architecture.md) | Kiến trúc phần mềm |
| [Thiết kế lại Vision](docs/vision_redesign.md) | Vì sao đường ống Vision có dạng như hiện nay |
| [Nhật ký thay đổi](logs/CHANGELOG.md) | Nhật ký kỹ thuật theo ngày |

## Giới hạn và hướng phát triển

| Hiện tại | Tiếp theo |
|---|---|
| Kiểm tra logo và hư hỏng đã viết nhưng tắt trên trạm từ 23/11/2026; kết quả trước đó lấy từ mẫu thử ngoài trạm | Bật lại kiểm tra hư hỏng với dữ liệu huấn luyện ghi trên băng tải |
| Dừng băng theo thời gian, chưa có encoder; bù bằng độ trễ đo được và chạy lùi khi trôi quá | Gắn encoder để dừng theo vị trí |
| Phát hiện kiện cần ảnh nền chụp tại chỗ; ánh sáng còn ≤ 0,5 lần có thể lỡ kiện mà không báo lỗi | Tự hiệu chuẩn phơi sáng theo màu trắng của tem |
| Phơi sáng khóa cứng; phòng sáng hơn nhiều có thể làm tem cháy trắng | Đưa một phiên chạy mẫu đã ẩn danh vào repo để công cụ phát lại chạy được ngay |

## Thuộc hệ thống lớn hơn

Repo này là phần Vision và băng tải của ô phân loại bưu kiện gồm cánh tay robot 6 bậc, digital twin và web giám sát: **[vision-robotic-parcel-sorting](https://github.com/nguyenhoangkhanh19082005-collab/vision-robotic-parcel-sorting)**.

## Ghi nhận

Xây dựng trên [OpenCV](https://opencv.org/), [ZXing-C++](https://github.com/zxing-cpp/zxing-cpp), [PyQt6](https://www.riverbankcomputing.com/software/pyqt/), [PyVista](https://pyvista.org/), [NumPy](https://numpy.org/) và [Supabase](https://supabase.com/).

## Trích dẫn

Nếu dự án giúp ích cho công việc của bạn, hãy trích dẫn. Nút **Cite this repository** trên GitHub lấy thông tin từ [`CITATION.cff`](CITATION.cff).

## Tác giả và giấy phép

Nguyen Hoang Khanh, 2026. Phát hành theo [giấy phép MIT](LICENSE).
