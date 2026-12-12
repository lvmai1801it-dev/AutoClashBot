# M3 – Nghiệm thu Screen Capture Engine

**Kết luận: M3 = NOT ACCEPTED. Capture và benchmark đạt; chưa nghiệm thu hết vì chưa thử di chuyển/thu nhỏ trên cửa sổ đang được dùng.**

- Baseline M2.2: `3b21da7cc1ec873133526d31ee7b318eace326d4` (45 unit test).
- Commit code được kiểm thử: `12133714c4c3701237a3255c8a7989988b6adf21`. Commit báo cáo không sửa code chạy.
- Đo ngày 12/12/2026, UTC+07. Windows 10 Pro build 19045.6466, Python 3.12.10 x64, Ryzen 5 PRO 3400GE 4C/8T, RAM Windows báo 29,93 GiB, Radeon Vega 11, MEmu 9.5.6.1.
- REAL = đo trên Windows/MEmu thật; MOCK = unit test mô phỏng; BLOCKED = chưa kiểm; FAIL = đã kiểm nhưng không đạt.

## 1. Nguồn ảnh và lựa chọn

Instance 2, PID MEmu 18260. Device M2 xác minh wrapper render Qt `0x20BD6` (`RenderWindowWindow`, `Qt5152QWindowIcon`), cha `CenterWidgetWindow` `0x30B06`. Direct `subWin` `0x20B20` nằm dưới wrapper; nested `subWin` `0x30B22` nằm dưới direct; hai surface đều thuộc MEmuHeadless PID 15568. Cả ba client 860×732 cùng origin (997,80) và DPI 96 lúc đo. HWND, PID và desktop origin là quan sát tại lúc thử, không hardcode trong production. Nhánh chọn Qt không đổi quy tắc PID của M2.

Đã đọc đường chụp MyBot: chọn bitmap vào memory DC, `PrintWindow(0)` rồi `BitBlt`, khôi phục object cũ và trả DC. Trên bản MEmu này, `PrintWindow(0)` báo thành công nhưng tạo ảnh đen ở cả ba nguồn. So trực tiếp cùng bitmap trước/sau: BitBlt ghi đè ảnh đen bằng ảnh game; gọi PrintWindow trước không cần thiết cho chụp nền ở cấu hình đã đo. `PrintWindow(2)` cho ảnh đúng nhưng chậm hơn. Chọn **BitBlt độc lập trên wrapper Qt**: đúng client, cập nhật khi mất focus/bị che, không cần thêm logic PID hoặc surface. Không đưa các backend đo thử vào production.

## 2. Benchmark Win32 thực tế

### Sàng lọc 12 tổ hợp

Warmup 10, đo 100 frame/tổ hợp, ms. Đo từ trước gọi API đến sau đồng bộ GDI; chưa gồm bản sao thông qua API frame. Fail tính theo pixel hoặc API, không chỉ kiểm mã trả về. Số frame đều đo ở baseline mất focus, có lượt thử che toàn phần riêng.

| Phương pháp | Nguồn | N | Min | Avg | P50 | P95 | P99 | Max | Fail |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CAP-01 PrintWindow(0) → BitBlt | Qt | 100 | 3.288 | 5.931 | 5.238 | 9.530 | 11.378 | 12.801 | 0 |
| CAP-02 BitBlt | Qt | 100 | 0.807 | 1.369 | 1.159 | 3.152 | 3.513 | 3.719 | 0 |
| CAP-03 PrintWindow(0) | Qt | 100 | 1.973 | 2.820 | 2.610 | 3.858 | 4.416 | 4.839 | 100 |
| CAP-04 PrintWindow(2) | Qt | 100 | 13.001 | 15.901 | 15.922 | 16.769 | 18.120 | 19.648 | 0 |
| CAP-01 | direct | 100 | 2.820 | 4.806 | 4.327 | 7.344 | 8.260 | 9.807 | 0 |
| CAP-02 | direct | 100 | 0.871 | 2.027 | 1.629 | 5.453 | 5.691 | 5.867 | 0 |
| CAP-03 | direct | 100 | 1.821 | 2.851 | 2.658 | 4.223 | 4.724 | 5.033 | 100 |
| CAP-04 | direct | 100 | 9.985 | 17.192 | 15.895 | 21.801 | 34.261 | 106.974 | 0 |
| CAP-01 | nested | 100 | 2.556 | 5.572 | 4.806 | 9.523 | 10.653 | 10.785 | 0 |
| CAP-02 | nested | 100 | 0.799 | 1.413 | 1.168 | 3.640 | 3.961 | 4.007 | 0 |
| CAP-03 | nested | 100 | 1.609 | 2.393 | 2.165 | 3.717 | 4.223 | 5.193 | 100 |
| CAP-04 | nested | 100 | 11.779 | 15.648 | 15.632 | 17.707 | 19.177 | 27.935 | 0 |

### Vòng cuối

Qt, warmup 50 và 1.000 frame/phương pháp; `perf_counter_ns()`, ms. Gồm xóa DIB, capture, GDI flush, kiểm mẫu ảnh và copy bộ đệm sẵn cho Vision. Không in từng frame hoặc ghi file trong phép đo.

| Phương pháp | Nguồn | N | Min | Avg | P50 | P95 | P99 | Max | Fail |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CAP-02 | Qt | 1000 | 1.784 | 3.348 | 2.870 | 5.882 | 7.347 | 18.880 | 0 |
| CAP-04 | Qt | 1000 | 11.761 | 16.816 | 16.593 | 18.533 | 24.995 | 61.718 | 0 |

CAP-02 trung bình GDI lấy/trả DC + API + flush 1,948 ms và copy 0,765 ms trong vòng so sánh; CAP-04 lần lượt 15,443 ms và 0,761 ms. Lượt đo tách trên mã production, 200 mẫu sau warmup 20: GetDC 0,052 ms, BitBlt 1,581 ms, GdiFlush 0,012 ms, ReleaseDC 0,031 ms, copy 0,583 ms (AVG). Tổng từ lúc bắt đầu đến frame của production AVG 2,664 ms, P95 4,432 ms; phần chênh gồm xóa DIB, mẫu xác minh và overhead. Khởi tạo GDI trên cùng HWND: 10 vòng thật, 0,032–0,160 ms, không gồm Device discovery (một lần đo 241,614 ms). Không suy FPS hình ảnh từ nghịch đảo latency.

## 3. Tần suất và tài nguyên (REAL)

Chạy đúng `Device.check()` và `Capture.grab()` của production trong harness độc lập; Core chạy mặc định vẫn giữ 500 ms. CPU chuẩn hóa theo **một luồng logic = 100%**; CPU MAX là đỉnh mẫu khoảng 1 giây. RAM là working set MiB. Thay đổi nội dung đo trên mẫu RGB nhỏ, bỏ X, không phải FPS render gốc của game. Mỗi pha tính số frame thành công / thời gian thực; lần gọi đầu bắt đầu ở t=0. Không ghi PNG trong lúc đo.

| Target FPS | Giây | Actual FPS | CPU AVG % | CPU MAX % | RAM peak MiB | GDI peak | OK | Error | Thay đổi / cặp trùng |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 2 | 30.008 | 2.033 | 0.625 | 3.101 | 21.727 | 2 | 61 | 0 | 60 / 0 |
| 5 | 30.006 | 5.032 | 0.573 | 1.570 | 21.730 | 2 | 151 | 0 | 150 / 0 |
| 10 | 30.105 | 10.032 | 1.246 | 4.686 | 21.676 | 2 | 302 | 0 | 301 / 0 |
| 15 | 30.137 | 15.032 | 2.126 | 4.703 | 21.684 | 2 | 453 | 0 | 452 / 0 |
| 30 | 30.206 | 30.027 | 3.724 | 9.376 | 21.684 | 2 | 907 | 0 | 905 / 1 |

**Endurance 10 FPS:** 304,903 s, **3.050 frame thành công**, **0 lỗi**, 10,003 capture FPS. CPU Python AVG **1,394%**, MAX **4,701%**. RAM đầu/cuối/đỉnh **21,660 / 21,664 / 21,684 MiB**. GDI **2→2**, USER **1→1**, process handles **162→162**, không tăng đỉnh; 3.049 cặp mẫu RGB khác nhau, 0 trùng. Lúc đóng, RAM 19,262 MiB, GDI **0**, USER 1, handles 162. Toàn harness có đúng một `listvms` và một `EnumChildWindows` lúc init; 0 lời gọi trong các pha ấm. Các lượt đo ngắn không chứng minh không có leak dài hạn.

Đo REAL 10 lượt khởi tạo/đóng: GDI 0→0, USER 1→1 và process handles 156→156 sau mỗi loạt. Console Stop và Ctrl+C cũng thấy GDI 2→0. Không thấy mức tăng GDI kéo dài trong các lượt này; chưa đủ để kết luận hoàn toàn không rò rỉ bộ nhớ. Audit và bộ đếm quanh API thật không ghi nhận ADB, subprocess hoặc liệt kê cửa sổ lặp khi HWND còn hợp lệ.

## 4. Kiểm thử chất lượng (REAL trừ khi ghi khác)

| Mã | Kết quả | Bằng chứng |
| --- | --- | --- |
| 01 | PASS | Frame 860×732, 2.518.080 byte BGRX, stride 3.440. |
| 02 | PASS | PNG cục bộ đúng viền game, không có title bar. |
| 03 | PASS | Không có toolbar MEmu; chỉ phần client render. |
| 04 | PASS | Không chứa viền giả lập, origin và kích thước client đúng. |
| 05 | PASS | DIB height âm; đọc PNG thực tế đúng hướng chữ và HUD. |
| 06 | PASS | PNG RGB đổi từ BGRX đúng kênh; màu UI thực quan sát đúng; không dùng X làm alpha. |
| 07 | PASS | Không ảnh đen bất thường trong các lượt CAP-02 đo; CAP-03 bị loại riêng. |
| 08 | PASS | Không ảnh trắng rỗng trong các lượt CAP-02 đo. |
| 09 | PASS | Win32 hit-test xác minh cửa sổ che ở trên game; ảnh BitBlt vẫn là nội dung MEmu, không lấy cửa sổ che. |
| 10 | PASS | Dữ liệu đúng game từ render HWND đã xác minh, không lấy launcher/toolbar cùng process. |
| 11 | PASS | Nội dung mẫu RGB đổi liên tục trong benchmark; không suy từ frame ID. |
| 12 | PASS | Win32 báo foreground khác MEmu; vẫn nhận ảnh đúng. |
| 13 | PASS | Cửa sổ che nửa trái, nửa phải không bị che. 4/4 mẫu có nội dung khác nhau; mẫu ít giống baseline nhất vẫn khớp 92,99% RGB ở các điểm kiểm tra. |
| 14 | PASS | Hit-test trái và phải đều trúng cửa sổ che toàn bộ. 10/10 mẫu khác nhau; độ khớp RGB mẫu thấp nhất với baseline 92,06%. Chuỗi ảnh thật vẫn thay đổi. |
| 15 | BLOCKED | MEmu có focus trong lượt an toàn cuối, nên không chủ động thu nhỏ. Guard M2 xác minh IsIconic trước capture vẫn nguyên; không dùng kết quả đó thay kiểm thử minimized của M3. |
| 16 | BLOCKED | Win32 báo MEmu đang là cửa sổ foreground trong hai lượt kiểm tra. Không giành focus hay tự dời cửa sổ đang được dùng. |
| 17 | PASS | `run.bat` PAUSED khoảng 4,04 s không tạo frame. |
| 18 | PASS | Frame sau Resume ID 8, sau ID 7 trước Pause; cùng phiên. |
| 19 | PASS | Stop thực tế đưa GDI 2→0. |
| 20 | PASS | Start tiếp tạo phiên mới và frame ID 15 trở đi, Quit mã 0. |
| 21 | PASS | Ctrl+C đóng vòng lặp, GDI 2→0 trước câu hỏi batch của CMD. |
| 22 | PASS | Vị trí chuột và clip rect trước/sau không đổi trong lượt che một phần/toàn phần; overlay không đổi focus, production không gọi API chuột. |
| 23 | PASS | Luồng chụp chỉ dùng Win32; audit không có ADB. |
| 24 | PASS | Đo resource có 0 listvms/EnumWindows/EnumChildWindows khi đang chụp. |

PNG bằng chứng ở thư mục kiểm thử tạm **trên máy local**. Không commit ảnh, tên tài khoản hay log thô. Không tự thao tác game, không restart MEmu. Crop đúng quan sát theo HWND client, không theo tọa độ desktop.

## 5. Bộ đệm, test và giới hạn

- Một memory DC và một DIB top-down tái sử dụng theo HWND. DC nguồn được Get/Release từng frame; flush GDI trước đọc. Khi lỗi, Stop, Quit, Ctrl+C hoặc đổi HWND, hủy tài nguyên cũ; khôi phục bitmap cũ trong DC trước khi hủy. Không phát frame cũ khi lỗi. ID tăng trên mỗi capture thành công trong cùng tiến trình.
- Chỉ **một copy bắt buộc** sang immutable `bytes`, để consumer giữ frame độc lập không đọc bộ nhớ bị ghi đè/giải phóng. Không lưu lịch sử frame; Main chỉ dùng metadata của frame vừa chụp. Không PNG/decode trong production.
- 52 PASS (45 cũ + 7 mới), 0 FAIL/ERROR/SKIP; 0,065 s. MOCK kiểm timestamp/ID/độ phân giải, buffer không đổi sau close, không dùng stale frame, lỗi tạo GDI giữa chừng, exception/Ctrl+C, đổi HWND và Pause/Resume/Stop. Console dùng tăng DEBUG tạm để quan sát từng frame, không thay mặc định.
- Code +259/−7: `device/capture.py` +123; `tests/test_capture.py` +110; `main.py` +21/−4; `README.md` +5/−3. Không dependency mới, thread, framework, factory, ADB, OCR, Vision, GUI hay gameplay; giữ nguyên M1/M2 ngoại trừ nối vòng capture trong Main. Docs là commit riêng.
- Giới hạn: chỉ kiểm máy, phiên bản MEmu, cấu hình GPU/DPI này. MEmu thu nhỏ không bắt buộc trả ảnh; lỗi render không được trả frame cũ. Không ép MEmu tái tạo HWND; đường đổi HWND được unit test. Bộ kiểm tra ảnh đồng nhất không phải bộ nhận diện nội dung tổng quát. Không sửa câu hỏi batch CMD sau Ctrl+C.
- Còn TEST-15/16 BLOCKED. Lượt thử lại cần MEmu đang chạy ở kích thước thật, để nguyên không thu nhỏ nhưng chuyển focus sang cửa sổ khác; sau đó kiểm dời vị trí và thu nhỏ tạm rồi khôi phục. Không gọi milestone này PASS chỉ dựa trên kết quả part đã đạt. Dừng M3 để review, không triển khai M4.
