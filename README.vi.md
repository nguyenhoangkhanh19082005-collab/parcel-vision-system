<div align="center">

# Parcel Vision System

**Trạm thị giác máy dùng camera để dừng kiện trên băng tải đang chạy, đọc mã QR vận đơn và quyết định kiện đi về đâu.**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV-4.10-5C3EE8?logo=opencv&logoColor=white)
![PyQt6](https://img.shields.io/badge/GUI-PyQt6-41CD52?logo=qt&logoColor=white)
![ZXing-C++](https://img.shields.io/badge/QR-ZXing--C%2B%2B-555)
![ESP32](https://img.shields.io/badge/Firmware-ESP32%20%2B%20W5500-E7352C?logo=espressif&logoColor=white)
![Tests](https://img.shields.io/badge/tests-128%20passed-2ea44f)

[English](README.md) · [Nguyên lý](#nguyên-lý-hoạt-động) · [Kết quả](#kết-quả-trên-băng-tải-thật) · [Cài đặt](#cài-đặt-và-chạy) · [Tài liệu](#tài-liệu)

<img src="docs/media/arrival_detection.gif" alt="Camera nhìn kiện chạy vào, bộ phát hiện vẽ khung kiện và gửi lệnh STOP khi kiện nằm trọn và ở giữa khung" width="820">

<sub>Khung hình thật của trạm (25/11/2026). Trái: ảnh camera, vùng xét (ROI) và kiện đang được theo dõi. Phải: thứ bộ phát hiện "nhìn thấy", tức phần khác ảnh nền băng trống trong không gian màu Lab. Chữ trên tem đã làm mờ.</sub>

</div>

---

## Hệ thống làm gì

Trạm đặt phía trên băng tải rộng 100 mm, là một khâu của ô phân loại bưu kiện. Với mỗi kiện, trạm:

1. **Phát hiện kiện chỉ bằng camera** khi băng đang chạy, dự đoán vị trí kiện sau độ trễ dừng rồi dừng băng khi kiện nằm trọn trong khung.
2. **Kiểm tra loạt 15 ảnh**: chọn ảnh nét nhất, tìm mã QR bằng ba ô vuông định vị, nắn thẳng tem theo 4 góc QR rồi đọc mã vận đơn.
3. **Ra quyết định** PASS / REJECT / MANUAL_REVIEW, tra đơn hàng để biết thùng đích, chuyển kiện tới điểm gắp của robot và ghi kết quả lên cơ sở dữ liệu. Nếu mất mạng, kết quả được xếp hàng chờ trên ổ đĩa.

Đây là một phần của hệ thống lớn hơn (cánh tay robot 6 bậc, digital twin, web giám sát): xem [vision-robotic-parcel-sorting](https://github.com/nguyenhoangkhanh19082005-collab/vision-robotic-parcel-sorting).

## Demo

<img src="docs/media/demo_cycle.gif" alt="Trái: khung camera đã ghi của một kiện được dừng, kiểm tra và cho qua. Phải: mô hình 3D phát lại đúng các sự kiện đó" width="900">

<sub>Một chu trình tự động, đúng tốc độ thật. Trái: khung hình camera của trạm ghi ngày 25/11/2026, có vẽ kết quả của bộ phát hiện kiện. Phải: mô hình 3D của GUI Vision phát lại đúng các sự kiện đã ghi (mô phỏng vị trí kiện trên băng). Video đầy đủ 52 s, có thêm một kiện bị loại và một lần băng chạy lùi: **[docs/media/demo.mp4](docs/media/demo.mp4)**. Toàn bộ dựng lại từ dữ liệu ghi bằng [`scripts/make_demo_video.py`](scripts/make_demo_video.py).</sub>


| Đường ống Vision trên một kiện thật |
|:--:|
| <img src="docs/media/inspection_steps.png" alt="Bốn bước: điểm nét của loạt ảnh, tìm QR, nắn tem, quyết định PASS" width="900"> |
| <sub>1. chọn ảnh nét nhất trong 15 ảnh → 2. định vị QR bằng ô vuông định vị → 3. nắn tem về khung 1050×1480 bằng phép đồng dạng 4 bậc tự do → 4. quyết định. Thông tin cá nhân trên tem đã che.</sub> |

## GUI Vision

<img src="docs/media/vision_gui.png" alt="GUI Vision: ảnh camera có khung phát hiện, kiện vừa kiểm tra, mô hình 3D của trạm, bảng điều khiển băng tải, bảng lịch sử" width="900">

`run_vision_gui.bat` (hoặc `python -m machine_vision.vision_gui`) mở GUI một cửa sổ cho trạm: ảnh camera với vùng ROI, kiện vừa kiểm tra, mô hình 3D tỉ lệ 1:1 (băng tải, giá đỡ, camera, đèn và cảm biến gắp lấy từ CAD) đi theo kiện suốt chu trình, bảng điều khiển băng tải (mặc định PWM 40) và lịch sử. Ảnh trên là cửa sổ thật được nạp hai kiện đã ghi ([`scripts/make_gui_screenshot.py`](scripts/make_gui_screenshot.py)). Mô hình 3D cần `pyvista` và `pyvistaqt`; thiếu thì GUI vẫn chạy, chỉ không có phần 3D.

## Nguyên lý hoạt động

> Mới học thị giác máy? [Quy trình xây dựng](docs/vi/QUY_TRINH_XAY_DUNG.md) giải thích từng bước bên dưới, có hình minh họa từ ảnh thật.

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

### 1. Camera thay cảm biến: khi nào dừng băng

`services/arrival.py`. Mỗi khung hình (vùng ROI thu nhỏ về rộng 320 điểm ảnh):

| Bước | Làm gì | Vì sao |
|---|---|---|
| Bù độ sáng | Lấy tỉ lệ xám hiện tại / ảnh nền; đỉnh histogram là hệ số sáng chung | Đèn phòng đổi không bị nhầm thành kiện |
| Chênh lệch Lab | `max(ΔL, 2·max(Δa, Δb)) > 25` so với ảnh băng trống | Tách bóng mờ (chỉ đổi độ sáng) khỏi thùng carton (đổi màu) |
| Lọc vệt chói | Bỏ điểm vừa tối (L < 80) vừa trơn (độ gồ ghề < 8); kiện phải có L trung vị ≥ 100 hoặc độ gồ ghề ≥ 30 | Mặt băng bóng phản chiếu đèn thành vệt sáng di chuyển |
| Chỉ nhận vật di chuyển | Vùng đứng yên 1 s bị bỏ qua; điểm đứng yên 4 s được chép vào ảnh nền | Băng đang chạy thì kiện thật luôn di chuyển |
| Luật dừng | Hai đầu kiện cách mép ROI ≥ 2 %, và tâm kiện (dự đoán trước 0,12 s) đã tới đường giữa | Bù độ trễ camera, mạng và động cơ |

Tốc độ là trung vị bước dịch chuyển của hai đầu kiện qua 8 khung, nên tay người rút ra hay bóng đổ không làm sai. Nếu kiện vẫn trôi quá, chu trình cho băng chạy lùi đưa kiện về dưới camera.

### 2. Kiểm tra kiện

| Khâu | Phương pháp |
|---|---|
| Chờ ổn định | 0,4 s sau khi dừng rồi chụp 15 khung mới |
| Ảnh tốt nhất | Điểm = phương sai Laplacian + 0,02 · Tenengrad |
| Đọc QR | ZXing-C++ trên nhiều biến thể ảnh (xám, CLAHE, làm nét, phóng to, Otsu, ngưỡng thích nghi, đảo màu), OpenCV dự phòng. Mẫu định vị 1:1:3:1:1 không phụ thuộc góc xoay; mã Reed–Solomon sửa ô hỏng |
| Ổn định | Cùng một nội dung phải đọc được trên ≥ 50 % loạt ảnh |
| Nắn tem | 4 góc QR được ánh xạ về vị trí cố định trên mẫu tem bằng phép **đồng dạng** bình phương tối thiểu (Umeyama: xoay, tỉ lệ, tịnh tiến). Phép phối cảnh biến 2 điểm ảnh nhiễu ở góc QR thành méo lớn ở đầu kia tem (nhận logo 26–34/42 khung so với 42/42) |
| Quyết định | Mã vận đơn → bảng `orders` → thùng đích. Không đọc được hoặc không có đơn → REJECT/REVIEW |

Kiểm tra logo (SIFT + RANSAC) và hư hỏng bao bì đã viết xong (`readers/logo_reader.py`, `services/damage.py`) nhưng **tắt trên trạm từ 23/11/2026**: hiện phân loại chỉ theo QR. Xem [Giới hạn](#giới-hạn).

### 3. Giao tiếp với phần cứng

| Kênh | Vật lý | Gói tin | Độ tin cậy |
|---|---|---|---|
| Băng tải | Ethernet, ESP32 + W5500, IP tĩnh | Chữ: `FWD:40`, `STOP:0`, `PING`, `STATUS`, `AUTO:1:2200` → `ACK:...` | Kiểm tra ACK khớp lệnh, chờ 0,6 s, gửi lại 2 lần, kiểm tra IP. PING mỗi 1 s; ESP32 tự dừng motor sau 3 s không nghe gì hoặc khi rút cáp |
| Sự kiện | như trên, cổng 8121 | `EVT:SENSOR`, `EVT:AUTOSTOP`, `EVT:WATCHDOG_STOP` | ESP32 tự đẩy lên, không cần hỏi vòng |
| Camera | USB UVC (Media Foundation) | Khung YUY2 | Luồng đọc camera chỉ giữ khung mới nhất |
| Cơ sở dữ liệu | HTTPS (Supabase REST) | Mỗi kiện một dòng JSON | Ghi vào hàng đợi JSONL trước (đổi tên nguyên tử `os.replace`), thử lại mỗi 10 s; `upsert` theo `inspection_uuid` nên gửi lại không bị trùng |

GUI không bao giờ bị đơ: camera, lệnh UDP, chu trình tự động và việc gửi dữ liệu chạy trên luồng riêng, báo về giao diện qua signal của Qt. Nút chạy chỉ mở khi PING và STOP đã có ACK; nút Dừng luôn bật.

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

### Khi cảnh thật không còn giống ảnh nền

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

## Cài đặt và chạy

Yêu cầu: Windows 10/11, Python 3.12 (3.11 cũng chạy), webcam UVC nếu chạy thật.

```powershell
git clone https://github.com/nguyenhoangkhanh19082005-collab/parcel-vision-system.git
cd parcel-vision-system
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -e .
.\.venv\Scripts\python.exe -m machine_vision.app --config .\config\default.yaml
```

GUI mở được cả khi chưa có camera, ESP32 hay cơ sở dữ liệu. Sau đó:

1. **Kết nối camera** → khi băng trống, bấm **Chụp nền trống**.
2. Đặt kiện dưới camera → **Kiểm tra tay** để thử đường ống Vision.
3. Tab **Băng tải & camera**: địa chỉ ESP32 `192.168.2.100` (máy tính đặt `192.168.2.x`) → PING → chạy thử băng.
4. **Bắt đầu chạy tự động** để chạy cả chu trình.

Cơ sở dữ liệu (không bắt buộc): chép `.env.example` thành `.env`, điền `SUPABASE_URL` và `SUPABASE_KEY`. Không có thì trạm chạy chế độ thử cục bộ.

Không có phần cứng:

```powershell
.\.venv\Scripts\python.exe -m pytest -q          # 128 test, có ESP32 giả lập qua UDP
.\.venv\Scripts\python.exe scripts\replay_station_runs.py logs\runs\<phien>   # phát lại dữ liệu bạn tự ghi
```

Firmware: mở [`firmware/conveyor_sensor/conveyor_sensor.ino`](firmware/conveyor_sensor/conveyor_sensor.ino) bằng Arduino IDE (gói board ESP32, thư viện `Ethernet` cho W5500). Cách nạp: [`NAP_FIRMWARE.md`](firmware/conveyor_sensor/NAP_FIRMWARE.md). Hướng dẫn vận hành chi tiết: [docs/vi/HUONG_DAN_VAN_HANH.md](docs/vi/HUONG_DAN_VAN_HANH.md).

## Phần cứng

| Bộ phận | Sử dụng |
|---|---|
| Camera | Webcam Stafor 2K, 2560×1440, lấy nét cố định, khóa phơi sáng −7 (≈ 1/128 s); phơi sáng tự động chỉ đọc QR được 33–50 % khung, khóa lại được 93–100 % |
| Đèn | Đèn LED livestream cạnh camera; vệt chói trên băng được lọc bằng phần mềm |
| Điều khiển băng tải | ESP32 DevKit V1 + W5500, cầu H BTS7960 (PWM 5 kHz), cảm biến quang E18-D80NK ở GPIO13 (lọc dội 15 ms) |
| Băng tải | 400 × 100 mm; kiện cao tối đa 150 mm, rộng tối đa 140 mm |
| Tem | Tem vận đơn A7 có mã QR |

Sơ đồ đấu nối: [`hardware/esp32_conveyor_schematic.png`](hardware/esp32_conveyor_schematic.png).

## Tài liệu

| Tài liệu | Nội dung |
|---|---|
| [docs/vi/QUY_TRINH_XAY_DUNG.md](docs/vi/QUY_TRINH_XAY_DUNG.md) | **Nên đọc trước:** trạm được làm ra từng bước thế nào, mỗi thuật toán có hình từ ảnh thật, và các lỗi gặp khi chạy thật |
| [docs/vi/Giai_thich_nguyen_ly_Vision.pdf](docs/vi/Giai_thich_nguyen_ly_Vision.pdf) | Giải thích Vision cho người mới, có hình và hỏi đáp |
| [docs/vi/HUONG_DAN_VAN_HANH.md](docs/vi/HUONG_DAN_VAN_HANH.md) | Hướng dẫn cài đặt, vận hành, xử lý sự cố |
| [docs/station_auto_cycle.md](docs/station_auto_cycle.md) | Chu trình tự động, các lỗi gặp trên trạm và cách sửa |
| [docs/esp32_contract.md](docs/esp32_contract.md) | Giao thức UDP giữa máy tính và ESP32 |
| [docs/architecture.md](docs/architecture.md) | Kiến trúc phần mềm |
| [logs/CHANGELOG.md](logs/CHANGELOG.md) | Nhật ký kỹ thuật theo ngày |

Cấu trúc thư mục xem ở [README tiếng Anh](README.md#repository-layout).

## Giới hạn

- Kiểm tra logo và hư hỏng đã viết nhưng tắt trên trạm từ 23/11/2026; kết quả trước đó lấy từ mẫu thử ngoài trạm, không phải từ băng tải.
- Dừng băng theo thời gian, chưa có encoder; camera bù bằng độ trễ đo được và cho băng lùi khi trôi quá.
- Phát hiện kiện cần ảnh nền chụp tại chỗ. Ánh sáng giảm mạnh (≤ 0,5 lần) có thể làm lỡ kiện mà không báo lỗi.
- Phơi sáng khóa cứng: phòng sáng hơn nhiều có thể làm tem cháy trắng cho tới khi đo lại phơi sáng.

## Tác giả

Nguyen Hoang Khanh, phụ trách phần Vision và băng tải của đồ án ô phân loại bưu kiện (2026).

## Giấy phép

[MIT](LICENSE).
