# AutoClashBot M3.1: Capture Reliability Fix

**Kết luận: M3.1 PASS trên cấu hình đã kiểm thử.**

- Baseline đã đối chiếu với `origin/main`: `1bee8d1acc6166fd420390b799bf7d012455bbf6`.
- Commit code được kiểm thử: `047b4623007582a1eba3c83011a42db5137ac1cf`. Commit báo cáo không thay đổi code.
- Kiểm thử ngày 12/12/2026, UTC+07, trên Windows 10 Pro 19045.6466, Python 3.12.10 x64, Ryzen 5 PRO 3400GE / Radeon Vega 11, MEmu/MEMUC 9.5.6.1.
- **REAL**: Windows/MEmu thật. **MOCK**: unit test mô phỏng. **INJECTED**: chủ động tạo dữ liệu lỗi bằng harness. **BLOCKED**: chưa thể thử. **FAIL**: đã thử nhưng không đạt.

## Nguyên nhân và bản sửa

1. M3 kiểm tra mỗi 503 pixel. Ca hồi quy chỉ đặt R=123 tại pixel thứ hai (byte 6) và giữ các điểm mẫu màu đen. Trên baseline, test lỗi với `RuntimeError: Frame MEmu trống hoặc đồng nhất.` (7 test capture cũ đạt, 1 test hồi quy lỗi). Sau sửa, ảnh được nhận và byte màu đúng.
2. Vẫn lấy mẫu nhanh. Chỉ khi tất cả điểm mẫu trùng nhau mới dùng `bytes.count` trên ba kênh BGR; không xét X. Đường bình thường có một bản sao immutable, không quét từng pixel bằng Python.
3. `Capture.grab()` báo riêng `EmptyFrameError`, giữ DIB/DC và không tăng ID. Main bỏ qua hai lần đầu, trả về trước các bước phụ thuộc ảnh; mỗi vòng chỉ gọi chụp một lần. Frame hợp lệ khôi phục cùng Session và ghi một log. Lần thứ ba đóng Capture và để Core hiện có chuyển ERROR. Hai lần bỏ qua vẫn là hai vòng Core hoàn thành; vòng thứ ba không được đếm là hoàn thành. ID chỉ đếm frame thật.
4. Reset chuỗi lỗi khi Stop, Start, Resume, đổi HWND hoặc tái tạo nguồn sau khi đóng Capture. Lỗi kỹ thuật không đi qua chính sách bỏ qua; khi RUNNING, lỗi được đưa ngay tới Core. Lỗi chuẩn bị lúc Start/Resume vẫn chặn chuyển RUNNING như M3.

## Diff và kiểm thử tự động

| File | Thêm | Xóa |
| --- | ---: | ---: |
| `README.md` | 2 | 2 |
| `device/capture.py` | 21 | 5 |
| `main.py` | 25 | 3 |
| `tests/test_capture.py` | 182 | 3 |
| Tổng commit code | 230 | 13 |
| `docs/M3_1_Capture_Reliability_Report.md` | 124 | 0 |

`python -B -m unittest discover -s tests -v`: **61 PASS, 0 FAIL, 0 ERROR, 0 SKIP**. Giữ đủ phạm vi 52 bài cũ; ca chống dùng lại ảnh cũ được siết để đòi đúng kiểu lỗi và kiểm tra không hủy DIB.

| Nhóm | Kiểm tra | Kết quả |
| --- | --- | --- |
| A01–A08 | Đen/trắng/màu đồng nhất, X thay đổi, điểm khác biệt ngoài lưới và hai đầu, vùng nhỏ | MOCK PASS |
| A09 | Nội dung game thật, không chỉ pattern kiểm thử | REAL, xem dưới |
| B01–B10 | Chuỗi 1/2/3 frame, khôi phục, ID, không phát ảnh cũ, giữ GDI, reset Stop/Start/Resume/đổi HWND/tái tạo nguồn | MOCK PASS |
| C01–C07 | GetDC, BitBlt, GdiFlush, ReleaseDC, HWND, DIB/buffer lỗi; không retry nội vòng; Ctrl+C và cleanup | MOCK PASS |

## Windows và MEmu thật

- **REAL PASS, ảnh và mất focus:** MEMUC chọn instance **2**, PID **18260**. Main HWND `0xD0A12`, render `0x20BD6` (`RenderWindowWindow`, `Qt5152QWindowIcon`), client **860×732**, DPI **96**. Win32 xác nhận foreground không phải MEmu. Kiểm tra ảnh cắt vùng giữa cho thấy nội dung làng đúng chiều; ảnh chỉ dùng cục bộ.
- **REAL PASS, che toàn bộ:** Cửa sổ thử nghiệm không lấy focus và cho chuột đi xuyên. Kiểm tra RGB desktop ở 4 góc và tâm: 5/5 điểm chuyển sang màu lớp che. BitBlt vẫn trả 10/10 ảnh game, 10/10 mẫu BGR khác nhau; độ khớp điểm ảnh với ảnh trước khi che thấp nhất **91,37%**. Foreground và tọa độ chuột không đổi; đã hủy lớp che thử.
- **REAL PASS, `run.bat` S → P → R → T → S → Q:** Pause **1,262 s** không chụp, Resume cùng phiên và ID 3 → 4; Stop đưa GDI 2 → 0; Start tạo phiên mới với ID 5, Quit mã 0 và GDI 2 → 0.
- **REAL PASS, Ctrl+C:** phát sự kiện Ctrl+C thật của Windows trong console riêng chạy `run.bat`, không thay bằng exception giả. `RUNNING → STOPPING → STOPPED`, GDI **2 → 0**, log `Đã nhận Ctrl+C` và `Đã đóng CoC Core`. CMD sau đó hỏi `Terminate batch job (Y/N)?`.
- Không click game, không gọi ADB, không đổi cấu hình, không đóng game hay restart MEmu.

### Frame tạm lỗi và ngưỡng ERROR (INJECTED)

Không quan sát frame đồng nhất tự nhiên ở lượt M3.1. Harness chèn bitmap đen bằng cách bỏ ghi trong BitBlt ở vòng 2, 3, 6, 7, 8; production vẫn xóa DIB như bình thường. Các vòng 1, 4, 5 chụp MEmu thật với ID 1, 2, 3. Chỉ có một lần tạo DIB trong phiên; lúc vào nhánh chèn có thêm một DC nguồn tạm thời (3 GDI), sau khi nhả DC là 2; đạt ngưỡng thì giải phóng về 0. Không có traceback cho hai frame bị bỏ qua. Trích nội dung log (bỏ timestamp và traceback của ERROR):

```text
[WARNING] [coc.CAPTURE] Frame bất thường (1/3), bỏ qua.
[WARNING] [coc.CAPTURE] Frame bất thường (2/3), bỏ qua.
[INFO] [coc.CAPTURE] Đã nhận lại frame hợp lệ.
[DEBUG] [coc.CORE] Frame 2, ...
[DEBUG] [coc.CORE] Frame 3, ...
[WARNING] [coc.CAPTURE] Frame bất thường (1/3), bỏ qua.
[WARNING] [coc.CAPTURE] Frame bất thường (2/3), bỏ qua.
PROOF_GDI_CLOSE 2->0
[INFO] [coc.LIFECYCLE] RUNNING → ERROR
[ERROR] [coc.CORE] Vòng xử lý gặp lỗi
RuntimeError: 3 frame bất thường liên tiếp: Frame MEmu trống hoặc đồng nhất.
[INFO] [coc.SESSION] ... | Vòng hoàn thành: 7 | Lỗi: 1 | ...
```

## Benchmark trên MEmu

Cả hai phiên bản chạy với cùng instance 2, PID 18260, HWND `0x20BD6` và DPI 96. Baseline nạp nguyên `device/capture.py` từ commit gốc; không ghi đè checkout. Đo bằng `perf_counter_ns()` từ đầu `Capture.grab()` đến frame sẵn sàng (không tính `Device.check()`, khởi tạo, log từng ảnh hay ghi ảnh). P95/P99 dùng nearest rank. CPU là CPU của tiến trình đo, một luồng logic = 100%; MAX lấy theo khoảng mẫu khoảng một giây. RAM là working set cao nhất quan sát, không phải số byte Python cấp phát.

### A. Capture bình thường (REAL)

Mỗi lượt đầu warmup 50 và đo 1.000 frame thật/phiên bản. Lượt đầu AVG/P95 là **2.744/4.626 ms** (M3) và **3.215/6.173 ms** (M3.1). Chênh lệch vượt 10%, nhưng foreground đã đổi và số màu BGR khác nhau tại các điểm mẫu đổi từ 982 lên 1.209. Không dùng hai lượt đó để kết luận bản sửa làm chậm.

Đo lại tám nhóm xen kẽ ABBA/BAAB trong cùng tiến trình, cùng HWND và foreground; cảnh tương đương (1.209–1.210 màu mẫu, khác ngay ở điểm mẫu thứ hai). Mỗi nhóm warmup 50, đo 250 frame; **1.000/1.000 frame hợp lệ mỗi phiên bản**. Không tái hiện suy giảm trên đường frame bình thường.

| Chỉ số | M3 | M3.1 | Chênh lệch |
| --- | ---: | ---: | ---: |
| Capture AVG (ms) | 2.258 | 2.248 | -0.5% |
| Capture P50 (ms) | 2.134 | 2.116 | -0.9% |
| Capture P95 (ms) | 3.343 | 3.325 | -0.5% |
| Capture P99 (ms) | 4.662 | 4.498 | -3.5% |
| Capture MAX (ms) | 5.751 | 4.966 | -13.6% |

### B. Bitmap nghi đồng nhất (INJECTED, dữ liệu tổng hợp)

Thay riêng BitBlt của harness bằng buffer định sẵn. Vẫn chạy luồng thật từ các API còn lại đến kiểm tra bitmap. Mỗi bộ 120 mẫu/phiên bản, đơn vị ms; luồng M3 hủy và phải tạo lại GDI sau khi loại ảnh, nên đây là tổng thời gian gọi, không phải thời gian riêng của bộ lọc.

| Buffer | M3 AVG / P95 | M3.1 AVG / P95 | Kết quả M3 → M3.1 |
| --- | ---: | ---: | --- |
| BGR đen, X thay đổi | 2.013 / 2.810 | 6.078 / 8.171 | Nhận 0/120 → 0/120 |
| Một điểm R khác ngoài lưới | 2.121 / 2.973 | 5.918 / 8.222 | Nhận 0/120 → 120/120 |

Đo riêng phần quét chính xác, 150 lần/buffer sau khi đã có bytes (không gồm GDI, lấy mẫu hay bản sao nguyên frame): buffer đen AVG **2.488 ms**, P95 **4.673 ms**; một điểm đỏ ngoài lưới AVG **3.123 ms**, P95 **4.626 ms**. Đây là chi phí của nhánh nghi đồng nhất, không chạy trên frame bình thường.

### C. Endurance 10 FPS, tối thiểu 5 phút mỗi bản (REAL)

Harness gọi `Device.check()` và `Capture.grab()` cách 100 ms, không đổi nhịp 500 ms của Core. Cột latency chỉ tính frame hợp lệ.

| Chỉ số | M3 | M3.1 | Chênh lệch |
| --- | ---: | ---: | ---: |
| Capture AVG (ms) | 4.047 | 4.545 | +12.3% |
| Capture P50 (ms) | 3.265 | 3.648 | +11.7% |
| Capture P95 (ms) | 8.719 | 9.738 | +11.7% |
| Capture P99 (ms) | 16.839 | 15.672 | -6.9% |
| Capture MAX (ms) | 65.820 | 31.036 | -52.8% |
| CPU AVG (%) | 1.771 | 1.615 | -0.156 điểm % |
| CPU MAX (%) | 5.686 | 6.112 | +0.427 điểm % |
| RAM peak | 26.02 MiB | 26.23 MiB | +0.210 |
| GDI Objects | 2 | 2 | Mỗi tiến trình giữ nguyên trong lúc đo |
| USER Objects | 1 | 1 | Mỗi tiến trình giữ nguyên trong lúc đo |
| Handle Count | 152 | 153 | Mỗi tiến trình giữ nguyên trong lúc đo |
| Thời gian (s) | 300.0002 | 300.0006 | Cả hai ≥ 300 s |
| Tổng lượt chụp | 3000 | 3000 | 0 |
| Frame hợp lệ | 2992 | 3000 | +8 |
| Frame báo bất thường | 8 | 0 | -8 |
| Frame lỗi kỹ thuật | 0 | 0 | 0 |

M3 loại 8 frame ở lượt thật; baseline chỉ lấy mẫu, không lưu ảnh nên không xác định được chúng thực sự đồng nhất hay bị loại nhầm. Không ghi nhận frame đồng nhất tự nhiên trong lượt M3.1. M3.1 vẫn dưới AVG 5 ms và P95 10 ms trong lượt dài. Mức chênh AVG/P95 ở hai lượt dài không tái hiện khi xen kẽ cùng foreground/cảnh ở phần A; không quy cho riêng thay đổi code. RAM mẫu đầu/cuối 25.859/26.02 MiB (M3), 25.938/26.23 MiB (M3.1). Không có xu hướng tăng GDI, USER hay handle: GDI 2 trong suốt các điểm lấy mẫu và về 0 sau close ở cả hai bản. Chênh một handle giữa hai tiến trình đã có từ trước prepare; không tăng theo thời gian.

## Ponytail Review và giới hạn

- Không thêm dependency, module production, thread, queue, watchdog, retry manager hoặc config. Chỉ thêm một loại lỗi dữ liệu và property đọc HWND đang gắn; chính sách chuỗi lỗi nằm ở Main. Core/Lifecycle và Device M2 không đổi.
- Giữ BitBlt, DIB top-down BGRX, không ghi ảnh trong production. Một bản sao immutable trên đường thường; quét bổ sung chỉ ở đường nghi đồng nhất. `close()` idempotent: Stop sau ERROR không giải phóng native handle lần hai. Log phục hồi chỉ ghi khi chuỗi lỗi vừa kết thúc.
- Phép thử chỉ bao phủ một máy/GPU/DPI/MEmu. Không ép MEmu tạo HWND mới hay gây lỗi API thật; các trường hợp đó dùng MOCK. Không có dữ liệu xác định nguyên nhân của 8 cảnh báo của baseline; không suy ra tỉ lệ lỗi tự nhiên của game. Bộ lọc phát hiện đúng BGR đồng nhất, không phát hiện ảnh đứng, ảnh sai cảnh hoặc mọi dạng ảnh hỏng.
- Không quan sát leak trong cửa sổ đo 5 phút; không khẳng định cho thời gian dài hơn. CMD vẫn có thể hỏi `Terminate batch job (Y/N)?` sau khi Python đã thoát sạch.
- Không commit ảnh tài khoản, log thô hoặc script benchmark. Không còn tiêu chí bắt buộc BLOCKED trên cấu hình đo. Dừng ở M3.1 để review, không triển khai M4.
