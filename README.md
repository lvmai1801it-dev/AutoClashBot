# AutoClashBot: M3 Screen Capture

Chạy trên Windows 10/11 với **Python 3.12 x64**. Script ưu tiên Python Launcher;
nếu launcher không thấy Python, thử đường dẫn cài theo người dùng mặc định.
Chạy `run.bat` từ console. Script tạo `.venv` khi chưa có, không cài
thư viện ngoài. Mở ứng dụng ở **STOPPED**.

| Phím | Hành động |
| --- | --- |
| S | Start, tạo phiên mới |
| P | Pause, giữ phiên |
| R | Resume phiên đang tạm dừng |
| T | Stop phiên, có thể Start lại |
| Q / Ctrl+C | Thoát sạch |

## MEmu

Mở sẵn MEmu và chỉnh vùng nội dung Android đúng **860×732**. Nhấn S để xác
minh giả lập; nếu lỗi, sửa điều kiện rồi thử lại. Nhấn P giữ nguyên phiên;
R xác minh cửa sổ trước khi tiếp tục; T không đóng MEmu. Nếu mất HWND,
ứng dụng thử tìm lại một lần cho đúng instance; nếu thất bại, nhấn T rồi S.

Chỉ cần đặt biến môi trường khi máy không tự tìm thấy MEMUC hoặc có nhiều
máy ảo đang chạy: `AUTOCLASH_MEMUC` là đường dẫn tuyệt đối tới `memuc.exe`;
`AUTOCLASH_MEMU_INDEX` là index từ `memuc listvms`. Không tự khởi động,
tắt, thu nhỏ hay đổi độ phân giải của MEmu.

## Luồng chạy và file

`run.bat → main.py → cấu hình/log → Lifecycle → vòng lặp → Session`.
Mỗi nhịp kiểm tra phím; chỉ RUNNING mới chạy một vòng. Nhịp mặc định
500 ms, thăm phím tối đa 50 ms giữa hai lần xử lý khi console rảnh.
Frame đồng nhất bị bỏ qua ở hai vòng đầu; lần thứ ba liên tiếp hoặc lỗi kỹ
thuật sẽ chuyển ERROR. Nhấn T rồi S để kết thúc phiên lỗi và bắt đầu lại.

| File | Trách nhiệm |
| --- | --- |
| `main.py` | Điểm vào console, nối phím và xử lý Ctrl+C |
| `core/lifecycle.py` | Chuyển trạng thái và quản lý vòng đời phiên |
| `core/loop.py` | Xử lý một vòng và nhịp lặp, nhận phím |
| `state/session.py` | ID, thời điểm, bộ đếm và lỗi của phiên |
| `system/config.py` | Cấu hình và xác thực |
| `system/logger.py` | Log console, log UTF-8 xoay tối đa 5 tệp × 5 MiB |
| `system/clock.py` | Mốc thời gian có múi giờ và đồng hồ đơn điệu |
| `device/memu.py` | Tìm MEMUC, chọn instance và quản lý bộ nhớ đệm HWND |
| `device/window.py` | Xác minh PID, cửa sổ render và vùng client bằng Win32 |
| `tests/` | Kiểm thử vòng đời, vòng lặp và Device, không cần MEmu |

Sau khi chạy `run.bat`, kiểm thử bằng `.venv\Scripts\python.exe -B -m unittest discover -s tests -v`.
Xem [hướng dẫn test](tests/README.md) và [kế hoạch gốc](Ke_hoach_A_Core_v1.3.md).
Không đưa `.venv`, `__pycache__`, `coc_core.log*` lên Git.

M3 chụp client render MEmu bằng BitBlt vào DIB 32-bit top-down trong RAM.
Mỗi frame BGRX có stride 3.440 byte; X không phải alpha đáng tin cậy.
Core giữ nhịp mặc định 500 ms, không ghi ảnh mỗi vòng, không chụp khi Pause.
Ứng dụng không gửi thao tác vào game, không dùng ADB, OCR, GUI hoặc watchdog.

## M4: Primitive input (chưa nghiệm thu)

Core hiện khóa input: MEmu Qt giữ quyền bắt chuột trong lúc nhận DOWN.
Console vẫn chỉ điều khiển vòng chụp, không gửi thao tác.
Xem [báo cáo M4](docs/M4_Input_Controller_Report.md) để biết điều kiện cần sửa.

Khi được nghiệm thu, `main.input_for(device, lifecycle)` sẽ cấp `click(x, y)`,
`long_press(x, y, duration_ms)` và `swipe(x1, y1, x2, y2, duration_ms)`
khi Core RUNNING và Device đã sẵn sàng. Input dùng tọa độ client 860x732
của Render HWND đã xác minh; không có lệnh input trong console.
Có thể truyền `cancelled` để kiểm tra yêu cầu hủy trong lúc giữ hoặc vuốt.
Kết quả `True` chỉ xác nhận Windows đã xử lý thông điệp, không xác nhận
Android hoặc game đã thực hiện hành động. Không tự gửi lại nếu kết quả chưa rõ.

Trong bước input đơn luồng, `run_loop(..., cooperative=True)` cấp callback
`cancelled` cho bước và bước chuyển callback đó vào thao tác. P/T/Q nhận
trong lúc giữ hoặc vuốt được thi hành sau khi đã thử thả trên HWND ban đầu;
Ctrl+C đi qua cùng đường dọn dẹp. Console chạy thường vẫn chỉ chụp ảnh.
Xem [báo cáo M4.1](docs/M4_1_Input_Reliability_Report.md).
