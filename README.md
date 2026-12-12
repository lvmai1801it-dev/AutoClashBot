# CoC Core: M1 Foundation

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

## Luồng chạy và file

`run.bat → main.py → cấu hình/log → Lifecycle → vòng lặp → Session`.
Mỗi nhịp kiểm tra phím; chỉ RUNNING mới chạy một vòng. Nhịp mặc định
500 ms, thăm phím tối đa 50 ms giữa hai lần xử lý khi console rảnh.
Lỗi một vòng chuyển ERROR và dừng chạy vòng mới. Nhấn T để kết thúc
phiên đang lỗi rồi S nếu muốn bắt đầu lại.

| File | Trách nhiệm |
| --- | --- |
| `main.py` | Điểm vào console, nối phím và xử lý Ctrl+C |
| `core/lifecycle.py` | Chuyển trạng thái và quản lý vòng đời phiên |
| `core/loop.py` | Xử lý một vòng và nhịp lặp, nhận phím |
| `state/session.py` | ID, thời điểm, bộ đếm và lỗi của phiên |
| `system/config.py` | Cấu hình và xác thực |
| `system/logger.py` | Log console, log UTF-8 xoay tối đa 5 tệp × 5 MiB |
| `system/clock.py` | Mốc thời gian có múi giờ và đồng hồ đơn điệu |
| `tests/` | Kiểm thử vòng đời/vòng lặp, không cần MEmu |

Sau khi chạy `run.bat`, kiểm thử bằng `.venv\Scripts\python.exe -B -m unittest discover -s tests -v`.
Xem [hướng dẫn test](tests/README.md) và [kế hoạch gốc](Ke_hoach_A_Core_v1.3.md).
Không đưa `.venv`, `__pycache__`, `coc_core.log*` lên Git.

Chưa triển khai Device, MEmu, ADB, Win32 capture, Vision, OCR, GUI,
nghiệp vụ game, lịch, lưu phiên hoặc watchdog. M1 dừng ở console.
