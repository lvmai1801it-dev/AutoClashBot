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

## M4: Primitive input

Console mặc định vẫn chỉ chụp hình. M5 dùng `main.input_for(device, lifecycle)`
sau khi chủ dự án cho phép Win32 mouse capture tạm thời giữa DOWN/UP.
Controller vẫn yêu cầu RUNNING, đúng instance/Render HWND và tọa độ client 860×732.
Các báo cáo [M4](docs/M4_Input_Controller_Report.md), [M4.1](docs/M4_1_Input_Reliability_Report.md)
và [M4.3](docs/M4_3_Input_Final_Report.md) giữ nguyên kết quả cũ.
Có thể truyền `cancelled` để kiểm tra yêu cầu hủy trong lúc giữ hoặc vuốt.
Kết quả `True` chỉ xác nhận Windows đã xử lý thông điệp, không xác nhận
Android hoặc game đã thực hiện hành động. Không tự gửi lại nếu kết quả chưa rõ.

Trong bước input đơn luồng, `run_loop(..., cooperative=True)` cấp callback
`cancelled` cho bước và bước chuyển callback đó vào thao tác. P/T/Q nhận
trong lúc giữ hoặc vuốt được thi hành sau khi đã thử thả trên HWND ban đầu;
Ctrl+C đi qua cùng đường dọn dẹp. Console chạy thường vẫn chỉ chụp ảnh.
Xem [báo cáo M4.1](docs/M4_1_Input_Reliability_Report.md).


## M5: Battle thường, All Troops

Từ thư mục dự án trên Windows:

```bat
run.bat
.venv\Scripts\python.exe -m pip install -r requirements-m5.txt
run.bat --observe
set AUTOCLASH_MEMU_INDEX=2
run.bat --attack --model "F:\ForkCOC\Clashofclans-REKTBOT\runtime\models\deploy_zone.onnx" --max-battles 2
```

- Lần `run.bat` đầu tạo môi trường; dùng `Q` để thoát trước khi cài dependency M5.
  Bỏ `--max-battles` nếu chạy đến lúc người dùng Pause/Stop/Quit.
  `--observe` chỉ nhận diện. `S` bắt đầu, `P` tạm dừng, `R` tiếp tục,
  `T` kết thúc phiên, `Q` thoát. Không tự chạy khi mở cửa sổ.
- Dùng MEmu 860×732, giao diện tiếng Anh, làng chính. Không bật Ranked,
  đổi tài khoản, dùng Gems, chỉnh game hay tự đầu hàng. Battle thường có thể
  trừ phí tìm trận bằng Gold và thay đổi trạng thái tài khoản.
- `--attack` / `--storage`: đặt `AUTOCLASH_MEMU_INDEX` theo `memuc listvms` (2 chỉ là ví dụ).
  Các chế độ này bấm qua MEMUC guest input, không gửi sự kiện chuột Windows.
- Model CPU `deploy_zone.onnx` phải là model 3 lớp đã thử (vùng thả, vùng cấm, UI).
  Không tải hoặc nhúng model vào repo. Điểm thả chỉ lấy từ vùng hợp lệ gần cụm Mỏ Vàng, Máy Thu Elixir hoặc Máy Khoan Dầu Đen nhận diện được;
  thiếu cụm đáng tin thì chỉ bấm Next khi nút đã được xác minh ở màn trinh sát.
  Lượt Next tính vào giới hạn tìm trận; tối đa hai lần bỏ liên tiếp, không tự đầu hàng.
- Ảnh mẫu được tách `assets/templates/ui`, `troops`, `heroes`, `popups`, `collectors` và `storages`.
  Đặt mẫu quân theo tên; bot nhận dạng theo ô hiện tại. Thẻ lạ có thể làm bot
  dừng an toàn. Hiện chạy không lọc tài nguyên, không cần OCR.
- Popup ưu tiên vật phẩm sự kiện, thẻ báo đầy thì chọn thẻ lính đã nhận diện.
  Không xác định được thẻ thì không bấm. Dùng `--manual-rewards` để tự chọn.
- Khi clear màn hình chính, bot bấm **Claim** nếu nhận diện được **Star Bonus Received!**.
  Nếu rương hiện **Tap!**, bot chờ nút **Skip** xuất hiện, rồi bấm **Skip** và xác nhận
  **Yes** trên hộp thoại vẫn nhận thưởng. Bot xác minh về làng trước khi mở trận
  tiếp theo. Ở chế độ `--manual-rewards`, bot để người chơi xử lý màn rương.
- Chỉ tính trận hoàn tất sau khi thấy kết quả và về HOME.
  Xem [báo cáo M5](docs/M5_Continuous_Attack_Report.md) để phân biệt kết quả
  thật với giới hạn chưa kiểm chứng.

### OCR_Clash_Bot (860×732)

Dùng lại bộ OCR AutoIt/MyBot được port sang Python trong REKTBOT.
Toàn bộ 122 profile gốc nằm ở `assets/OcrSamples`; profile `coc-autoclash-empty`
được bổ sung riêng cho ô quân x0 màu tối. Không cần DLL OCR hay Tesseract.

- `Screen.troop_count(slot)`: đọc số của ô quân; không khớp thì trả `None`,
  không coi là x0. Sau mỗi lần thả, xác nhận số giảm đúng một trên frame mới.
- `Screen.resources(enemy=False)`: Vàng, Elixir, Dầu đen, Gems của làng;
  `enemy=True` đọc loot do thám (không gồm Gems). Giá trị không đọc được là `None`.
- `Screen.ocr_text(box, profile)` đọc vùng tùy chọn; `Screen.ocr_region(name)`
  dùng các vùng đã có trong REKTBOT. Các màn khác chưa được xác minh ở đây.

### Sức chứa và ngưỡng loot

- `run.bat --storage` rồi **S**: đọc HUD, mở từng bảng **Max** của Vàng,
  Elixir, Dầu đen, rồi tự đóng bảng. Dòng **Builder/Lab/Pet** dùng `None`
  nếu mục chưa xác minh trên màn làng.
- `--attack` mặc định đòi **ít nhất 50.000 Vàng và 50.000 Elixir**,
  không kiểm ngưỡng Dầu đen. Tùy chỉnh bằng `--min-gold`, `--min-elixir`,
  `--min-dark` (0 = bỏ qua chỉ tiêu đó). Hai khung hình OCR phải khớp;
  không đạt hoặc không đọc được thì không thả quân.
- Một lần **Next** vẫn tính vào giới hạn tìm đối thủ `--max-battles`.
  Mức Max của kho là số đọc trực tiếp từ bảng game, không mặc định theo tài khoản khác.


### Optional MyBot AttackBar assets

AutoClashBot ships its own tracked portrait fallbacks. To enable the extra
ImgXML matches, use the decoded PNG files your local MyBot distribution
permits you to use. Place them in
`assets/imgxml/Attack/Home Village/AttackBar/` relative to the checkout:

- `Drag_100_92.png` (Dragon)
- `King_100_92.png` (Barbarian King)
- `Prince_100_92.png` (Minion Prince)
- `Warden_100_92.png` (Grand Warden)

Packed ImgXML is not a drop-in PNG. Attack mode logs any missing PNG and
continues using the project's tracked portrait; no external installation path
is required at runtime. Do not redistribute the complete third-party pack.
