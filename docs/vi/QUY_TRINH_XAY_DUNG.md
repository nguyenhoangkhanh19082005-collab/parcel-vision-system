# Xây dựng trạm Vision từ con số 0

Tài liệu này kể lại cách trạm Vision được làm ra: bắt đầu từ yêu cầu, chọn phần cứng, thu dữ liệu, rồi tới từng thuật toán. Mỗi bước trả lời ba câu: **cần giải quyết gì**, **làm thế nào**, **vì sao chọn cách đó** (gồm cả những cách đã thử và bỏ). Hình minh họa đều sinh từ khung ảnh thật của băng tải ngày 25/11/2026 bằng [`scripts/make_algorithm_figures.py`](../../scripts/make_algorithm_figures.py), chạy đúng mã nguồn của trạm.

Người mới có thể đọc lần lượt từ đầu. Người đã làm thị giác máy có thể đọc thẳng các mục 4 đến 7.

<img src="../media/station_twin.png" alt="Mô hình 3D của trạm: băng tải, giá đỡ với webcam và đèn vòng cách mặt băng 40 cm, cảm biến gắp" width="560">

<sub>Trạm được render từ mô hình 3D (lưới CAD, camera đặt ở độ cao 40 cm theo cấu hình). Phần cứng đã được tháo, nên không còn ảnh chụp thật.</sub>

**Mục lục**

1. [Bài toán viết bằng con số](#1-bài-toán-viết-bằng-con-số)
2. [Chọn camera, độ cao và ánh sáng](#2-chọn-camera-độ-cao-và-ánh-sáng)
3. [Thu dữ liệu thật trước khi viết thuật toán](#3-thu-dữ-liệu-thật-trước-khi-viết-thuật-toán)
4. [Camera tự phát hiện kiện và dừng băng](#4-camera-tự-phát-hiện-kiện-và-dừng-băng)
5. [Chụp loạt ảnh và chọn ảnh nét nhất](#5-chụp-loạt-ảnh-và-chọn-ảnh-nét-nhất)
6. [Tìm và đọc mã QR](#6-tìm-và-đọc-mã-qr)
7. [Nắn thẳng tem theo 4 góc QR](#7-nắn-thẳng-tem-theo-4-góc-qr)
8. [Ra quyết định](#8-ra-quyết-định)
9. [Ghép với băng tải: máy trạng thái](#9-ghép-với-băng-tải-máy-trạng-thái)
10. [Kiểm chứng: phát lại dữ liệu và kiểm thử](#10-kiểm-chứng-phát-lại-dữ-liệu-và-kiểm-thử)
11. [Những lỗi chỉ lộ ra khi chạy thật](#11-những-lỗi-chỉ-lộ-ra-khi-chạy-thật)
12. [Tự làm lại trên máy của bạn](#12-tự-làm-lại-trên-máy-của-bạn)

---

## 1. Bài toán viết bằng con số

Một yêu cầu như "camera đọc được tem" không đủ để thiết kế. Trước khi chọn bất cứ thứ gì, yêu cầu được viết lại thành con số:

| Câu hỏi | Trả lời của trạm này |
|---|---|
| Đọc cái gì? | Mã QR cạnh 20 mm trên tem vận đơn khổ A7 (74 × 105 mm). Mã vận đơn nằm trong nội dung QR |
| Kiện to cỡ nào? | Cao tối đa 150 mm, rộng tối đa 140 mm, trên băng rộng 100 mm |
| Kiện tới như thế nào? | Chạy trên băng, đặt xoay bất kỳ, tem nằm ở mặt trên |
| Nhanh cỡ nào? | Xử lý một kiện trong vài giây để robot phía sau không phải chờ |
| Sai thì sao? | Không chắc chắn thì không đoán: đưa vào diện xem lại hoặc thùng lỗi. Phân nhầm thùng là lỗi nặng nhất |

Dòng cuối cùng quyết định nhiều thiết kế phía sau. Hệ thống được phép chậm hoặc từ chối, nhưng không được đưa kiện vào sai thùng.

## 2. Chọn camera, độ cao và ánh sáng

**Độ phân giải.** Một mã QR nhỏ nhất (Version 1) có 21 × 21 ô. Cạnh 20 mm thì mỗi ô khoảng 1 mm. Bộ giải mã cần ít nhất 3–4 điểm ảnh cho mỗi ô, tức 3–4 điểm ảnh trên mỗi mm mặt tem. Webcam 2K (2560 × 1440) đặt cách mặt băng 40 cm nhìn được vùng khoảng 305 × 171 mm, tức khoảng 8 điểm ảnh/mm: dư gấp đôi yêu cầu, đủ chỗ cho ảnh hơi mờ.

**Độ cao camera.** Thay vì tính lý thuyết, tôi chụp cùng một tem ở 6 độ cao, mỗi độ cao 10–20 ảnh, và đo độ nét sau khi nắn tem ([chi tiết](../capture_analysis_2026-09-22.md)). QR đọc được ở cả 70/70 ảnh. Độ nét toàn tem tăng dần và tốt nhất ở 35–40 cm, vì webcam lấy nét cố định ở khoảng đó.

<img src="../media/algorithm/camera_distance.png" alt="Độ nét của tem theo độ cao camera, tốt nhất ở 40 cm" width="560">

**Camera nhìn thẳng xuống.** Khi trục camera vuông góc mặt băng, tem gần như không bị méo phối cảnh. Điều này làm thuật toán nắn tem ở mục 7 đơn giản hơn nhiều.

**Khóa phơi sáng.** Ở chế độ tự động, camera nhìn thấy băng tải tối màu nên tăng thời gian phơi sáng, làm tem trắng bị cháy. Đo trên trạm: phơi sáng tự động chỉ đọc được QR ở 33–50 % khung, khóa ở mức −7 (khoảng 1/128 s) đọc được 93–100 %. Thời gian phơi sáng ngắn còn làm kiện đang chạy ít bị nhòe.

**Đèn cố định.** Đèn LED đặt cạnh camera. Ánh sáng ổn định thì các ngưỡng xử lý mới dùng được lâu dài. Mặt băng bóng phản chiếu đèn thành vệt sáng; vệt này được xử lý bằng phần mềm ở mục 4.

> **Nguyên tắc chung của thị giác công nghiệp:** cố định càng nhiều càng tốt (vị trí camera, ánh sáng, phơi sáng, lấy nét). Thuật toán khi đó chỉ phải xử lý phần thay đổi thật sự là kiện hàng.

## 3. Thu dữ liệu thật trước khi viết thuật toán

Mọi ngưỡng trong mã nguồn đều đo từ ảnh thật, không đoán. Ví dụ ở mục 4: kiện thật có độ sáng L khoảng 130–150, vệt chói chỉ 18–77; ngưỡng 80 và 100 được đặt vào khoảng trống giữa hai nhóm đó.

Để có dữ liệu, mỗi phiên chạy tự động đều tự ghi lại vào `logs/runs/<phiên>/` ([`ui/run_recorder.py`](../../src/machine_vision/ui/run_recorder.py)):

```
logs/runs/20261125_152136/
  background.png        ảnh nền băng trống lúc chạy
  settings.json         tham số bộ phát hiện lúc chạy
  p01/arrival/          các khung hình khi kiện chạy vào + thời điểm từng khung
  p01/burst/            15 ảnh chụp sau khi dừng
  p01/meta.json         kết quả, quyết định, thời điểm từng pha
```

Nhờ vậy mỗi lần sửa thuật toán, tôi phát lại đúng các khung hình cũ để xem kết quả thay đổi thế nào (mục 10). Ngày 25/11/2026 có 38 lượt kiểm tra với 570 ảnh 2K. Thư mục này không đưa lên GitHub vì tem có thông tin cá nhân.

## 4. Camera tự phát hiện kiện và dừng băng

**Cần giải quyết.** Băng đang chạy, phải dừng sao cho kiện nằm trọn dưới camera. Cách thường làm là đặt cảm biến quang chắn ngang băng. Trạm này dùng chính camera làm cảm biến: không cần thêm phần cứng, và camera biết kiện có nằm trọn trong khung hay không.

**Ý tưởng: trừ ảnh nền.** Trước khi chạy, bấm **Chụp nền trống** khi băng không có kiện. Phần mềm lấy trung vị của khoảng 10 khung làm ảnh nền (giảm nhiễu), và từ chối nếu vẫn đọc được QR trong ảnh (còn kiện). Sau đó mỗi khung hình mới được so với ảnh nền: chỗ nào khác nhiều là có vật.

Mã nguồn: [`services/arrival.py`](../../src/machine_vision/services/arrival.py), lớp `ArrivalDetector`. Hình dưới là một khung thật đi qua từng bước, đúng khung mà lệnh STOP được gửi:

<img src="../media/algorithm/arrival_stages.png" alt="Bảy bước của bộ phát hiện kiện trên một khung ảnh thật" width="100%">

| Bước | Làm gì | Vì sao |
|---|---|---|
| Cắt ROI, thu nhỏ | Chỉ xét dải giữa ảnh (35–65 % chiều ngang), thu về rộng 320 điểm ảnh, làm mờ Gauss 5 × 5 | Mỗi khung chỉ tốn vài mili giây, đủ nhanh cho 30 khung/s |
| Bù độ sáng | Xem hình bên dưới | Đèn phòng đổi không bị nhầm là kiện |
| Chênh lệch Lab (hình 3) | Đổi sang Lab rồi tính `max(ΔL, 2·max(Δa, Δb))` | Lab tách độ sáng (L) khỏi màu (a, b). Bóng mờ chỉ đổi L; thùng carton đổi cả màu nên được nhân 2 |
| Ngưỡng (hình 4) | Chênh > 25 là "thay đổi" | Đo trên ảnh thật |
| Lọc vệt chói (hình 5) | Bỏ điểm vừa tối (L < 80) vừa trơn (độ gồ ghề < 8). Một vùng chỉ là kiện nếu L trung vị ≥ 100 hoặc độ gồ ghề trung vị ≥ 30 | Vệt phản chiếu trên băng: tối và trơn. Kiện: sáng hoặc có chữ, có cạnh |
| Làm sạch (hình 6) | Phép mở rồi đóng hình thái học, gom vùng liên thông, chọn vùng lớn nhất ≥ 4 % ROI | Xóa chấm nhiễu, lấp lỗ do chữ trên tem |
| Bỏ vùng đứng yên | Vùng ≥ 90 % điểm không đổi trong 1 s bị bỏ qua; điểm không đổi quá 4 s được chép vào ảnh nền | Băng đang chạy thì kiện thật luôn di chuyển. Ảnh nền tự học những thay đổi lâu dài (vật lạ để quên, bóng cố định) |

**Bù độ sáng.** Khi phòng sáng lên hay tối đi, mọi điểm của nền cùng nhân với một hệ số. Phần mềm tính tỉ lệ sáng hiện tại / ảnh nền cho từng điểm và vẽ histogram: các điểm nền dồn vào một đỉnh, điểm của kiện thì trải ra. Đỉnh đó là hệ số ánh sáng, chia lại cho ảnh là xong. Cách này vẫn đúng khi kiện che nửa khung hình. Trong khung thật dưới đây, phòng sáng hơn lúc chụp nền khoảng 1,6 lần mà bộ phát hiện vẫn chạy đúng. Nếu hệ số ra ngoài 0,5–2,0 quá 2 s, phần mềm báo lỗi đèn và dừng chu trình.

<img src="../media/algorithm/brightness_gain.png" alt="Histogram tỉ lệ sáng, đỉnh là hệ số ánh sáng" width="560">

**Khi nào dừng.** Phần mềm ghi vị trí hai đầu kiện trong 8 khung gần nhất. Tốc độ là **trung vị** các bước dịch chuyển của từng đầu (bỏ đầu đang chạm mép), nên một bước nhảy bất thường như tay người rút khỏi kiện không làm sai. Từ lúc gửi lệnh tới lúc băng đứng yên mất khoảng 0,12 s (camera, mạng, động cơ), nên phần mềm dự đoán vị trí tâm kiện sau 0,12 s. Lệnh STOP được gửi khi cả hai điều kiện đúng:

- hai đầu kiện cách mép ROI ít nhất 2 % (kiện nằm trọn);
- tâm kiện dự đoán đã tới đường giữa.

<img src="../media/algorithm/stop_timing.png" alt="Vị trí kiện theo thời gian và thời điểm gửi STOP" width="680">

Nếu kiện vẫn trôi quá (băng nhanh, mạng trễ), chu trình cho băng chạy lùi đưa kiện về dưới camera.

<img src="../media/reverse_recovery.gif" alt="Khung hình đã ghi: kiện trôi qua camera, băng chạy lùi và camera dừng kiện trên đường quay về" width="760">

<sub>Ghi ngày 25/11/2026 (kiện thứ 4 của phiên): kiện trôi qua camera tới cảm biến gắp, băng chạy lùi, camera dừng kiện trên đường quay về, kiện đạt. Bên phải là mô hình 3D phát lại đúng các sự kiện đó.</sub>

**Đã thử và bỏ.** Ngưỡng chênh lệch xám đơn giản (không dùng Lab) nhầm bóng đổ thành kiện. Lấy tốc độ bằng trung bình (không phải trung vị) bị sai mỗi khi tay người rút khỏi kiện. Gộp chung chuyển động của hai đầu kiện bị sai khi một đầu dính vào vệt chói (xem mục 11).

## 5. Chụp loạt ảnh và chọn ảnh nét nhất

Băng dừng, chờ 0,4 s cho kiện hết rung, rồi chụp 15 ảnh 2K liên tiếp. Chụp nhiều ảnh vì một ảnh đơn lẻ có thể dính rung, nhiễu hay lóa. Mỗi ảnh được chấm điểm độ nét:

- **Phương sai Laplacian:** Laplacian là đạo hàm bậc hai, mạnh ở các cạnh sắc. Ảnh nét có nhiều cạnh sắc nên phương sai lớn.
- **Tenengrad:** trung bình bình phương gradient Sobel, đo "năng lượng cạnh".
- **Chuyển động:** chênh lệch giữa hai ảnh liên tiếp. Lớn nghĩa là kiện còn rung.

Ảnh được chọn có điểm `Laplacian + 0,02 × Tenengrad` cao nhất. Mã nguồn: [`imaging/focus.py`](../../src/machine_vision/imaging/focus.py), `choose_best_frame` trong [`services/pipeline.py`](../../src/machine_vision/services/pipeline.py).

<img src="../media/algorithm/burst_focus.png" alt="Điểm độ nét của 15 ảnh trong loạt" width="560">

Khi băng đã dừng hẳn, 15 ảnh nét gần như nhau như hình trên. Loạt ảnh có tác dụng thật ở mục 6: đọc lại QR trên cả 15 ảnh để biết kết quả có ổn định không.

## 6. Tìm và đọc mã QR

**Không tự viết bộ giải mã.** Phần khó nhất (dựng lưới ô, giải mã sửa lỗi) dùng thư viện đã kiểm chứng: ZXing-C++, dự phòng bằng OpenCV. Phần tự viết là chuẩn bị ảnh và kiểm tra kết quả. Mã nguồn: [`readers/qr_reader.py`](../../src/machine_vision/readers/qr_reader.py).

**Vì sao QR xoay hướng nào cũng đọc được.** Mỗi mã QR có ba ô vuông định vị ở ba góc. Kẻ một đường thẳng qua tâm ô định vị theo bất kỳ hướng nào cũng được chuỗi đen–trắng–đen–trắng–đen với độ dài tỉ lệ **1 : 1 : 3 : 1 : 1**. Tỉ lệ này không đổi khi mã xoay hay to nhỏ. Bộ dò quét từng hàng điểm ảnh tìm chuỗi đó, kiểm tra lại theo chiều dọc và chéo, lấy ba tâm. Góc không có ô định vị cho biết hướng của mã. Sau đó thư viện đọc từng ô thành bit và giải mã bằng mã sửa lỗi Reed–Solomon, nên mã bẩn hoặc rách một phần vẫn đọc được.

<img src="../media/algorithm/qr_finder.png" alt="Đường quét qua ô định vị QR cho tỉ lệ 1:1:3:1:1" width="680">

**Thử nhiều biến thể ảnh.** Ảnh thật có thể mờ, tương phản kém hoặc sáng không đều. Phần mềm thử lần lượt các biến thể dưới đây, biến thể nào đọc được thì dừng. ZXing chỉ được bảo tìm định dạng QR, nhanh hơn 10–40 lần so với dò mọi loại mã.

<img src="../media/algorithm/qr_variants.png" alt="Các biến thể ảnh thử khi đọc QR" width="100%">

| Biến thể | Tác dụng |
|---|---|
| CLAHE | Cân bằng histogram theo từng ô nhỏ, tăng tương phản cục bộ |
| Unsharp mask | Làm sắc cạnh |
| Phóng to 2 lần | Mã nhỏ có thêm điểm ảnh cho mỗi ô |
| Otsu, ngưỡng thích nghi | Đổi sang đen trắng; Otsu tự chọn một ngưỡng cho cả ảnh, ngưỡng thích nghi chọn theo vùng 31 × 31 |
| Đảo màu | Cho mã in trắng trên nền đen |

**Kiểm tra độ ổn định.** Đọc được trên ảnh tốt nhất chưa đủ. Phần mềm cắt vùng nhỏ quanh QR trên cả 15 ảnh và đọc lại; nội dung phải giống nhau trên ít nhất 50 % số ảnh. Chỉ đọc vùng nhỏ nên mỗi ảnh mất khoảng 20 ms thay vì khoảng 200 ms cho cả ảnh 2K. Từ nội dung, mã vận đơn được tách bằng biểu thức chính quy.

## 7. Nắn thẳng tem theo 4 góc QR

**Cần giải quyết.** Kiện đặt xoay bất kỳ. Để hiển thị cho người vận hành, lưu bằng chứng và kiểm tra logo, tem cần được xoay thẳng về một khung chuẩn 1050 × 1480 điểm ảnh.

**Cách làm.** Vị trí QR trên tem cố định theo thiết kế tem. Bộ đọc QR đã trả về 4 góc của mã trên ảnh, nên chỉ cần tìm phép biến đổi đưa 4 góc đó về đúng "chỗ của QR" trên tem chuẩn, rồi áp phép biến đổi đó cho cả ảnh. Mã nguồn: [`imaging/perspective.py`](../../src/machine_vision/imaging/perspective.py).

**Phối cảnh hay đồng dạng?** Lựa chọn đầu tiên là phép phối cảnh (homography, 8 bậc tự do), khớp chính xác 4 góc. Vấn đề: QR chỉ chiếm một góc nhỏ của tem. Góc QR lệch 1–2 điểm ảnh (bộ giải mã nào cũng có sai số này) bị phép phối cảnh khuếch đại thành méo lớn ở đầu kia của tem. Trên trạm, logo chỉ được nhận ở 26–34/42 khung.

Vì camera nhìn thẳng xuống, tem chỉ bị xoay, phóng to thu nhỏ và dịch chuyển. Phép **đồng dạng** (4 bậc tự do: góc xoay, tỉ lệ, dịch x, dịch y) đủ mô tả điều đó, và được khớp theo bình phương tối thiểu trên cả 4 góc nên sai số bị trung bình hóa. Kết quả: logo được nhận ở 42/42 khung. Hình dưới thử 400 lần, mỗi lần làm lệch ngẫu nhiên 4 góc QR tối đa 2 điểm ảnh, rồi xem các điểm xa QR trên tem bị lệch bao nhiêu:

<img src="../media/algorithm/similarity_vs_homography.png" alt="Sai lệch ở đầu xa của tem: phối cảnh trung vị 30 px, đồng dạng 3,6 px" width="100%">

Phép đồng dạng được tính bằng thuật toán Umeyama (1991): trừ trọng tâm hai bộ điểm, tính ma trận hiệp phương sai, phân tích SVD lấy ma trận xoay tốt nhất (chặn trường hợp lật gương), rồi suy ra tỉ lệ và độ dịch. Toàn bộ là 15 dòng trong `similarity_transform`.

> **Bài học:** mô hình nhiều bậc tự do hơn chưa chắc tốt hơn. Chọn mô hình vừa đủ cho điều kiện thật (ở đây là camera nhìn thẳng) thì kết quả ổn định hơn.

## 8. Ra quyết định

Mã nguồn: [`services/classifier.py`](../../src/machine_vision/services/classifier.py). Hiện trạm chỉ phân loại theo QR. Kiểm tra logo (SIFT + RANSAC) và hư hỏng bao bì đã viết nhưng tắt từ 23/11/2026.

```mermaid
flowchart TD
    A[Loạt 15 ảnh] --> B{Đọc được QR<br/>và tách được mã vận đơn?}
    B -- không --> R1[Chụp lại 1 lần] --> B2{Được?}
    B2 -- không --> REJ[REJECT]
    B2 -- có --> C
    B -- có --> C{Đọc ổn định<br/>trên ≥ 50 % ảnh?}
    C -- không --> REJ
    C -- có --> D{Tra bảng orders}
    D -- mất kết nối --> MR[MANUAL_REVIEW]
    D -- không có đơn --> REJ
    D -- có đơn, thiếu thùng đích --> MR
    D -- có đơn, có thùng đích --> PASS[PASS + thùng đích]
```

Hai nguyên tắc: không chắc thì không đoán (mất mạng là MANUAL_REVIEW, không phải REJECT), và mọi kết quả đều được ghi lại. Kết quả được ghi vào hàng đợi trên ổ đĩa trước rồi mới gửi lên cơ sở dữ liệu, nên mất mạng không làm mất bản ghi.

## 9. Ghép với băng tải: máy trạng thái

Thuật toán đúng mới là một nửa. Nửa còn lại là điều khiển băng tải sao cho không bao giờ treo hay chạy mất kiểm soát. Chu trình là một máy trạng thái ([`services/station_cycle.py`](../../src/machine_vision/services/station_cycle.py)):

```mermaid
stateDiagram-v2
    [*] --> RUNNING
    RUNNING --> SETTLING: camera thấy kiện nằm trọn, gửi STOP
    SETTLING --> INSPECTING: chờ 0,4 s hết rung
    INSPECTING --> RELEASING: PASS
    INSPECTING --> EJECTING: REJECT / MANUAL_REVIEW
    RELEASING --> PICKING: cảm biến quang thấy kiện, ESP32 chạy thêm 2,2 s rồi dừng
    PICKING --> RUNNING: robot hoặc người đã lấy kiện
    EJECTING --> RUNNING: kiện rơi xuống thùng lỗi cuối băng
```

Máy tính gửi lệnh tới ESP32 qua UDP trên Ethernet và chờ xác nhận (ACK); không có ACK thì gửi lại. ESP32 tự dừng băng khi mất liên lạc 3 s. Giao thức chi tiết ở [`esp32_contract.md`](../esp32_contract.md).

<img src="../media/demo_cycle.gif" alt="Một chu trình đầy đủ từ khung hình đã ghi, bên cạnh mô hình 3D" width="760">

<sub>Một chu trình đầy đủ từ dữ liệu ghi (kiện thứ 1). Video đầy đủ có thêm kiện bị loại: [../media/demo.mp4](../media/demo.mp4).</sub>

## 10. Kiểm chứng: phát lại dữ liệu và kiểm thử

- **Kiểm thử tự động:** 128 test, gồm một ESP32 giả lập qua UDP, chạy không cần phần cứng: `python -m pytest -q`.
- **Phát lại phiên chạy:** [`scripts/replay_station_runs.py`](../../scripts/replay_station_runs.py) đưa các khung hình đã ghi qua thuật toán hiện tại. Sửa bộ phát hiện xong thì phát lại để chắc chắn không làm hỏng những kiện trước đây đã dừng đúng.
- **Thử độ bền với thay đổi nền:** [`scripts/background_robustness.py`](../../scripts/background_robustness.py) làm tối, làm sáng, dịch, xoay khung hình thật và đặt thêm vật lạ, rồi đếm số kiện vẫn dừng đúng. Kết quả ở [README](../../README.vi.md#khi-cảnh-thật-không-còn-giống-ảnh-nền).

Kết quả trên băng tải thật ngày 25/11/2026: ảnh của kiện PASS đọc lại được QR ở 401/405 ảnh, tem lỗi không bị đọc nhầm thành mã hợp lệ ở 0/165 ảnh, chụp và kiểm tra một kiện mất 2,21 s (trung vị).

## 11. Những lỗi chỉ lộ ra khi chạy thật

Mỗi lỗi dưới đây đều không xuất hiện khi thử với ảnh tĩnh trên bàn. Chúng là lý do mục 3 (ghi dữ liệu) quan trọng.

| Lỗi trên trạm | Nguyên nhân | Cách sửa |
|---|---|---|
| Băng rỗng nhưng tự dừng | Vệt đèn phản chiếu trên băng di chuyển giống một kiện | Bộ lọc vệt chói theo độ sáng và độ gồ ghề (mục 4). Sau khi sửa: 0 lần dừng nhầm |
| Kiện trôi quá camera (11 lượt) | Độ trễ thật lớn hơn dự kiến ở tốc độ cao | Dự đoán vị trí sau độ trễ + cho băng chạy lùi. Sau khi sửa: 0/10 lượt |
| Ảnh nền sai sau một giờ (23/11) | Ánh sáng hai thời điểm chênh nhau 2 lần, cả khung hình bị coi là "thay đổi" | Bù độ sáng bằng đỉnh histogram tỉ lệ (mục 4) |
| Băng không bao giờ dừng (24/11) | Camera bị xê dịch, cả khung khác ảnh nền, không kiện nào "nằm trọn" | Phát hiện cả khung khác nền quá 6 s thì báo lỗi, yêu cầu chụp nền lại |
| Tưởng kiện đứng yên (25/11) | Đầu trước của kiện dính vào vệt chói 8 khung liền, trung vị chung ra gần 0 | Tính tốc độ riêng từng đầu, lấy đầu di chuyển nhiều hơn |
| Logo nhận không ổn định | Phép phối cảnh khuếch đại sai số góc QR | Đổi sang phép đồng dạng (mục 7) |

Chi tiết từng lần sửa ghi theo ngày trong [`logs/CHANGELOG.md`](../../logs/CHANGELOG.md) và [`station_auto_cycle.md`](../station_auto_cycle.md).

## 12. Tự làm lại trên máy của bạn

Không cần phần cứng để xem thuật toán chạy:

```powershell
python -m pytest -q                                  # toàn bộ kiểm thử
python scripts/replay_station_runs.py logs/runs/<phiên>   # phát lại dữ liệu bạn tự ghi
python scripts/make_algorithm_figures.py logs/runs/<phiên>/p01   # sinh lại các hình trong tài liệu này
python scripts/make_demo_video.py logs/runs/<phiên>              # video demo và ảnh động (camera + mô hình 3D)
```

Nếu muốn làm một khâu Vision tương tự cho bài toán khác, thứ tự nên theo là thứ tự các mục 1 đến 11 ở trên: viết yêu cầu bằng con số, cố định phần cứng và ánh sáng, thu dữ liệu thật, dùng thư viện cho phần khó, thêm luật "không chắc thì không đoán", ghép với máy trạng thái có ACK và thời gian chờ, rồi chạy thật và ghi lại mọi lần chạy.
