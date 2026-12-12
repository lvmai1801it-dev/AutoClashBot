# AutoClashBot M4: Input Controller

**M4 = NOT ACCEPTED.** Android nhận thao tác, nhưng wrapper Qt giữ quyền bắt chuột Win32 trong lúc nhấn. Core giữ khóa input.

- Baseline `origin/main`: `b838ce8b24a8f1cbbe56b19924eefb3f54b6d138`. Working tree ban đầu sạch.
- Commit code được kiểm thử: `8ffcef987faefbce29f149f41e6623c186bcc16b`. Commit báo cáo không thay đổi production.
- Windows 10 Pro 19045.6466, Python 3.12.10 x64, MEmu/MEMUC 9.5.6.1, Android 9; Ryzen 5 PRO 3400GE, Radeon Vega 11; render 860×732 và DPI 96.
- **REAL**: đo trên Windows/MEmu thật. **MOCK**: unit test. **INJECTED**: chủ động tạo điều kiện kiểm thử. **BLOCKED**: chưa thử được. **FAIL**: đã thử nhưng không đạt.

## Đích nhận thao tác và triển khai

| Cửa sổ | HWND | Parent | PID | Class / title | Kích thước client | Origin |
| --- | --- | --- | ---: | --- | --- | --- |
| Main | `0xD0A12` | desktop | 18260 | `Qt5152QWindowIcon` / `(MEmu)` | 901×765 | (996,48) |
| Center | `0x30B06` | `0x30B46` | 18260 | `Qt5152QWindowIcon` / `CenterWidgetWindow` | 899×732 | (997,80) |
| Render và Input | `0x20BD6` | `0x30B06` | 18260 | `Qt5152QWindowIcon` / `RenderWindowWindow` | 860×732 | (997,80) |
| Surface trực tiếp | `0x20B20` | `0x20BD6` | 15568 | `subWin` / `sub` | 860×732 | (997,80) |
| Surface lồng | `0x30B22` | `0x20B20` | 15568 | `subWin` / `sub` | 860×732 | (997,80) |

Instance **2**, chọn bằng MEMUC/M2, không hardcode index/PID/HWND trong production. Lượt probe khởi đầu tại Render HWND: Win32 báo gửi thành công dù kết quả xử lý của cửa sổ là 0; Android Chrome thật ghi một cặp `pointerdown/up` kiểu `touch`, `isTrusted=true`; ô trạng thái đổi màu khi đọc bằng BitBlt. Wrapper Qt là ứng viên duy nhất đã đưa sự kiện vào Android. Sau khi phát hiện nó giữ chuột, đã thử hai surface con để đối chứng; xem TEST-09. Không có backend thay thế trong production.

- `SendMessageTimeoutW`, tối đa **70 ms/message** với BLOCK, ABORTIFHUNG và ERRORONEXIT. Phân biệt timeout, mã Win32 lỗi (kể cả HWND không hợp lệ) và trả về 0 không có mã lỗi (chưa rõ kết quả). Không tự retry; không lặp UP nếu chính UP hết hạn. Tham khảo [Win32 SendMessageTimeoutW](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendmessagetimeoutw).
- Input HWND trùng Render HWND, nên tọa độ client không cần MapWindowPoints, offset desktop hay nhân DPI. Chỉ chấp nhận số nguyên trong vùng; không nhận các HWND fallback chưa được thử để tránh gửi nhầm. Trường hợp **mapping hai HWND khác nhau không áp dụng**, không có code chuyển đổi chưa dùng.
- Click giữ chủ động **40 ms**; gọi giữ hoặc vuốt với **1–10.000 ms**. Vuốt nội suy tuyến tính tới đúng điểm cuối; 300 ms gửi 10 MOVE. Kiểm tra hủy giữa các lần chờ, mỗi lần sleep tối đa 20 ms và mỗi Windows message có giới hạn riêng. Nếu DOWN có thể đã đến, chỉ cố thả một lần trên đúng HWND/PID hợp lệ ban đầu và giữ nguyên lỗi gốc. Không có cách bảo đảm UP khi HWND đã mất.
- Điểm nối `main.input_for()` bị khóa ở cấu hình mặc định; khi phương án đạt nghiệm thu mới cấp primitive và kiểm tra Lifecycle RUNNING/Device sẵn sàng. Không có lệnh console input, không gọi tự động lúc Start/RUNNING, không đụng đường Capture. Đọc tham chiếu MyBot `Click.au3` / `ClickDrag.au3` để đối chiếu thứ tự DOWN/MOVE/UP; không chuyển code AutoIt hay sử dụng thao tác di chuyển chuột của MyBot.

## Phương pháp xác minh Android

Trang thử cảm ứng tạm trong Chrome Android, server HTTP chỉ trên loopback, không cài APK hay thao tác game. Chỉ gọi MEMUC `execcmd` để mở URL trang thử trên đúng instance, không dùng làm backend thao tác. [Tài liệu MEMUC](https://www.memuplay.com/blog/memucommand-reference-manual.html) phân biệt nhóm lệnh Android của MEMUC với ADB. Harness chỉ gửi khi BitBlt nhận đúng dải màu đánh dấu trang. Android ghi sự kiện chạm tin cậy và timestamp; BitBlt đọc ô thay đổi màu độc lập. Đo độ lệch theo tọa độ client MEmu đã cộng đúng gốc viewport Chrome; DPR quan sát là 1.

## TEST-01 đến TEST-24

Các kết quả dưới đây là của phương án thử, trước khi chốt khóa ở Core. Không suy từ mã trả Win32 rằng Android đã nhận thao tác.

| Ca | Kết quả | Bằng chứng |
| --- | --- | --- |
| 01. Đích nhận input | REAL PASS | `0x20BD6`, đúng instance 2/PID 18260; Android ghi sự kiện chạm tin cậy và ảnh đổi màu. |
| 02. Click giữa | REAL PASS | (430,366), có một DOWN/UP. |
| 03. Click nhiều điểm | REAL PASS | Năm vị trí, toàn bộ 100 click nhận đủ. |
| 04. Mất focus | REAL PASS | Cửa sổ thử độc lập có foreground; một DOWN/UP Android, ảnh phản hồi, foreground không đổi khi gửi. |
| 05. Che một phần | REAL PASS | Lớp che rộng 470 px; bốn pixel desktop ở phần che đổi màu. Android vẫn nhận DOWN/UP tại điểm bị che. |
| 06. Che toàn bộ | REAL PASS | Lớp che phủ 860×732; bốn điểm desktop đổi màu. Android vẫn nhận DOWN/UP và BitBlt đọc ô phản hồi. |
| 07. Di chuyển cửa sổ | REAL PASS | Origin (997,80) → (962,91), HWND không đổi; click đúng; đã trả về vị trí ban đầu. |
| 08. Sai lệch tọa độ | REAL PASS | Sai lệch Euclid lớn nhất 0,988 px; bốn góc render đã kiểm bằng MOCK, không click bừa vào Chrome hoặc game. |
| 09. Con trỏ và quyền giữ chuột | **REAL FAIL** | Con trỏ không dịch chuyển, nhưng Win32 `hwndCapture` là `0x20BD6` ở 8/12 mẫu khi giữ, cả khi MEmu có và không có focus. UP đưa trường này về rỗng. |
| 10. Foreground | REAL PASS | Kiểm tra trước/sau 130/130 thao tác không đổi; click nền cũng không đưa MEmu lên foreground. |
| 11. Nhấn giữ | REAL PASS chức năng | Android nhận 10/10 cặp DOWN/UP; thời lượng ở benchmark. |
| 12. Vuốt ngang | REAL PASS chức năng | 7/7, Android nhận MOVE. |
| 13. Vuốt dọc | REAL PASS chức năng | 7/7, Android nhận MOVE. |
| 14. Vuốt chéo | REAL PASS chức năng | 6/6, Android nhận MOVE. |
| 15. Tọa độ ngoài biên | REAL PASS | Ba điểm sai bị chặn trước dispatch; kiểu sai và các trường hợp biên có thêm MOCK. |
| 16. Minimized | REAL PASS | Device từ chối trước dispatch; khôi phục cùng hình học/HWND. |
| 17. Pause | REAL PASS | Gọi primitive sau Pause không gửi message. |
| 18. Stop | REAL PASS | Gọi primitive sau Stop không gửi message. |
| 19. Hủy giữa lúc giữ | REAL PASS chức năng | Thử giữ 600 ms, hủy khoảng 90 ms. Android có một DOWN/UP, thực đo 88,6 ms trong lần đối chứng hình học. |
| 20. Không ADB | REAL PASS | Audit ứng dụng chỉ thấy `memuc.exe listvms`; không ADB trong production hoặc phương án thử. |
| 21. Không discovery mỗi click | REAL PASS | Sau khởi tạo: 0 `listvms`, 0 EnumWindows, 0 EnumChildWindows trong toàn benchmark. |
| 22. Capture vẫn chạy | REAL PASS | 3.000/3.000 frame trong bài 5 phút, bao gồm 5 thao tác có phản hồi. |
| 23. Không gửi sang instance khác | REAL + MOCK PASS | Tất cả dispatch thật đúng HWND của instance duy nhất đang bật; MOCK đổi PID/HWND giữa chừng không gửi sang đích mới. Không khởi động VM thứ hai. |
| 24. Không tự gửi lại khi timeout | INJECTED trên Win32 thật PASS | Cửa sổ Windows thử riêng làm DOWN hết hạn với mã 1460 sau 69,997 ms. Đúng một UP cleanup (36,304 ms), không lặp DOWN; không cố làm treo MEmu. |

## Lỗi chặn nghiệm thu: MEmu giữ chuột Win32

Đo `GetGUIThreadInfo` trên luồng GUI MEmu và luồng foreground: khi giữ 130 ms bằng wrapper Qt, trường `hwndCapture` trỏ về `0x20BD6`; sau UP về rỗng. Khi MEmu ở nền, ô capture vẫn được thiết lập trên luồng MEmu; Windows giới hạn việc nhận mouse event ở nền, nhưng điều đó không đạt yêu cầu không giữ chuột. Không suy diễn rằng MEmu chặn toàn bộ chuột desktop ở nền. Xem [GUITHREADINFO](https://learn.microsoft.com/en-us/windows/win32/api/winuser/ns-winuser-guithreadinfo) và [SetCapture](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setcapture).

| Đối chứng thật | API DOWN/UP | Chạm Android / phản hồi ảnh | Win32 capture |
| --- | --- | --- | --- |
| Qt wrapper, DOWN wParam=1 | Thành công | Có | Có trong lúc giữ |
| Qt wrapper, DOWN wParam=0 | Thành công | Không | Vẫn có |
| `subWin` trực tiếp và lồng (thử riêng từng HWND) | Thành công cả hai | Không ở cả hai | Không thấy |

Không chuyển sang backend khác hoặc cố giải phóng capture của luồng MEmu. Commit giữ primitive để review nhưng `main.input_for()` chặn trước khi khởi tạo controller. Không có switch runtime để vô tình bật. Cần một phương án đã chứng minh được **cả** Android nhận thao tác **và** không giữ chuột rồi mới mở chốt.

## Benchmark REAL, đơn vị ms

Dùng `perf_counter_ns()`, percentile nearest rank. **Dispatch** chỉ bọc lời gọi Windows API. **Operation** tính từ trước gọi primitive tới khi kết thúc UP; có kiểm tra Device, thời gian giữ và chi phí lấy mẫu hình ảnh (cùng luồng, không ghi file frame). **Visual** là từ bắt đầu thao tác đến frame BitBlt đầu tiên thấy ô phản hồi đổi màu, xác nhận bên cạnh sự kiện Android. Visual ở đây là phản hồi cho **DOWN**, không phải xác nhận gesture đã kết thúc.

### Kiểm tra HWND, mapping và API dispatch

| Method | Samples | Min | Avg | P50 | P95 | P99 | Max | Fail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Validate input HWND | 1000 | 0.0448 | 0.0504 | 0.0459 | 0.0618 | 0.1333 | 0.3479 | 0 |
| Kiểm tra tọa độ và pack LPARAM (cùng HWND) | 1000 | 0.0009 | 0.0010 | 0.0010 | 0.0012 | 0.0018 | 0.0036 | 0 |
| Click DOWN | 100 | 0.1445 | 0.2272 | 0.2028 | 0.3859 | 0.5229 | 0.6138 | 0 |
| Click UP | 100 | 0.3368 | 0.4412 | 0.4105 | 0.6196 | 0.7918 | 0.8440 | 0 |
| Long press DOWN | 10 | 0.1862 | 0.2129 | 0.2035 | 0.2453 | 0.2453 | 0.2453 | 0 |
| Long press UP | 10 | 0.2861 | 0.4462 | 0.4064 | 0.6886 | 0.6886 | 0.6886 | 0 |
| Swipe DOWN | 20 | 0.1435 | 0.1989 | 0.1882 | 0.2438 | 0.4502 | 0.4502 | 0 |
| Swipe MOVE | 200 | 0.1395 | 0.2181 | 0.2051 | 0.3116 | 0.4249 | 0.6434 | 0 |
| Swipe UP | 20 | 0.2880 | 0.4261 | 0.4028 | 0.6266 | 0.6486 | 0.6486 | 0 |

### Toàn bộ thao tác và phản hồi ảnh

| Method | Samples | Min | Avg | P50 | P95 | P99 | Max | Fail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Click operation | 100 | 42.9795 | 46.9549 | 47.1245 | 49.3043 | 49.5941 | 49.6463 | 0 |
| Click visual | 100 | 24.6269 | 43.0019 | 46.2418 | 48.4301 | 48.6175 | 48.6476 | 0 |
| Long press operation | 10 | 603.4264 | 604.5974 | 604.4937 | 606.1323 | 606.1323 | 606.1323 | 0 |
| Long press visual | 10 | 49.1263 | 50.3831 | 49.9868 | 53.2579 | 53.2579 | 53.2579 | 0 |
| Swipe operation | 20 | 303.3116 | 304.6827 | 304.5000 | 306.0012 | 306.9160 | 306.9160 | 0 |
| Swipe visual | 20 | 25.5944 | 48.2937 | 56.2467 | 59.2656 | 59.6809 | 59.6809 | 0 |

Android tiếp nhận **100/100 click, 10/10 long press, 20/20 swipe**. Không bỏ sót, không lặp, không timeout trong benchmark. Sai lệch Euclid lớn nhất **0,988 pixel** (tọa độ sự kiện Android có phần lẻ). 130/130 thao tác không đổi foreground hoặc vị trí con trỏ trước/sau. Thời lượng yêu cầu → trung bình đo giữa DOWN/UP phía Android: click 40 → **43,044 ms**, long press 600 → **600,370 ms**, swipe 300 → **303,260 ms**. Giữ 10 sự kiện MOVE cho mỗi vuốt 300 ms, Android nhận đủ ở cả 20 lượt. Đây không phải số liệu throughput của game.

## Tài nguyên và hồi quy Capture (REAL)

Capture và 5 click của phương án thử chạy cùng một luồng và cùng tiến trình trong **300,0003 s**, nhịp 10 FPS ngoài console. Cấu hình Core và chu kỳ capture mặc định 500 ms không đổi. CPU chuẩn hóa theo một luồng logic = 100%; MAX theo khoảng lấy mẫu xấp xỉ một giây. Các bộ đếm tài nguyên là của tiến trình Python, không cộng MEmu.

| Chỉ số | M4 |
| --- | ---: |
| Frame hợp lệ / lượt chụp | 3.000 / 3.000 |
| Capture AVG / P95 | 2,821 / 3,785 ms |
| Lỗi Capture / lỗi Input (trong bài 5 phút) | 0 / 0 |
| Lượt Input có phản hồi | 5 / 5 |
| Discovery khi đã warm | 0 |
| CPU AVG / MAX | 1,839% / 6,226% |
| Working set đầu / cuối / peak | 27,234 / 27,188 / 27,254 MiB |
| GDI Objects | 2 → 2; về 0 sau close |
| USER Objects | 1 → 1 |
| Handle Count | 158 → 158 |

Báo cáo M3.1 trong lượt 10 FPS trước đó ghi AVG/P95 4,545/9,738 ms, CPU AVG 1,615%, GDI 2 → 0. M4 thử trên trang chạm thay vì cảnh game, nên không dùng hai lượt để tuyên bố tăng tốc. Không có diff `device/capture.py` hoặc kiểm tra Input nào trên đường lặp chụp khi không có yêu cầu Input; không quan sát tăng tài nguyên kéo dài trong bài này.

## Unit test, thay đổi và Ponytail Review

`python -B -m unittest discover -s tests -v` / `-q`: **75 PASS, 0 FAIL, 0 ERROR, 0 SKIP**. Giữ 61 bài cũ, thêm 14 bài. Bao phủ tọa độ, cập nhật origin không cần offset, từ chối HWND/PID khác/chưa xác minh, thứ tự thông điệp, thời lượng với clock giả, hủy, lỗi, timeout, Ctrl+C và khóa ở Core. Cổng trạng thái RUNNING cũng được kiểm khi mô phỏng đã mở chốt.

| File | Thêm | Xóa |
| --- | ---: | ---: |
| `device/input.py` | 112 | 0 |
| `tests/test_input.py` | 185 | 0 |
| `main.py` | 9 | 1 |
| `README.md` | 14 | 0 |
| Tổng commit code | 320 | 1 |
| `docs/M4_Input_Controller_Report.md` | 139 | 0 |

- Một class bọc native, tái sử dụng Device/Windows M2; không tạo manager/queue/thread/asyncio, không thêm dependency. Không chạm Core vòng lặp, Capture hoặc Device M2. Không thêm chuyển đổi giữa HWND, fallback gửi, hay chiếm vị trí chuột.
- Kiểm thử một máy, một MEmu đang chạy, một DPI. Không ép lỗi cửa sổ Android thật để lấy timeout; đối chứng ở cửa sổ Win32 riêng. Không đo phản hồi của gameplay, không mua hay thay đổi tài khoản. Không commit ảnh, log, script benchmark hoặc thông tin tài khoản.
- **Không nghiệm thu do TEST-09 FAIL.** Các số liệu phản hồi chỉ có giá trị cho phương án thử đã đo, không phải backend đạt yêu cầu. Dừng ở M4, không triển khai M5.
