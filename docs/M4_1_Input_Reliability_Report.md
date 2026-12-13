# AutoClashBot M4.1: Input Reliability

**M4.1 = NOT ACCEPTED.** Đã sửa và kiểm chứng hủy thao tác dài trong Core đơn luồng. Chưa có phương pháp nhập vượt tất cả điều kiện; `_M4_INPUT_ACCEPTED = False` giữ nguyên. Không triển khai M5.

- Baseline trên `origin/main`: `b9caa12bab348bba45fdc86fa46e3fb138073964`; mã M4: `8ffcef987faefbce29f149f41e6623c186bcc16b`. Working tree sạch trước khi bắt đầu.
- Commit sửa và đã thử: `cddab8ef620e59801c539e3f83063d9ddc45e52d`. Báo cáo là commit riêng.
- Thử ngày 13/12/2026 trên Windows 10 Pro 19045.6466, Python 3.12.10 x64, MEmu/MEMUC 9.5.6.1, Android 9, Ryzen 5 PRO 3400GE / Radeon Vega 11. Instance 2, PID 18260; render `0x20BD6` (`RenderWindowWindow`, Qt) 860×732, DPI 96, origin (997,80). HWND, PID, TID chỉ là kết quả đo; không hardcode production.
- **REAL**: Windows/MEmu thật; **MOCK**: unit test; **INJECTED**: cố ý tạo điều kiện/thời hạn; **BLOCKED**: chưa thể xác minh; **FAIL**: đã thử nhưng không đạt.

## Tái hiện trước khi đổi mã

- Trang chạm Android tạm trong Chrome, mở bằng MEMUC `execcmd`. Kiểm dấu màu trước khi gửi, nhận cặp touch có `isTrusted`, và kiểm chứng màu đổi bằng Capture M3.1. Không thao tác game, tài khoản, cấu hình, không cài APK hay restart MEmu.
- `GetGUIThreadInfo` đọc hai GUI thread khác nhau (TID 12376 và 15740 tại lần đo): lấy trước DOWN, trong nhấn/giữ, khi MOVE và sau UP. Kết quả khớp M4: **8/12 mẫu** giữ 130 ms có `hwndCapture=0x20BD6`; trước và sau thao tác trở về rỗng. Không đổi cửa sổ foreground, vị trí con trỏ hoặc clip rect (0,0,1920,1080). Đây là quyền capture trên luồng GUI MEmu, không chứng minh MEmu khóa cả desktop. Xem [GUITHREADINFO](https://learn.microsoft.com/en-us/windows/win32/api/winuser/ns-winuser-guithreadinfo) và [SetCapture](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setcapture).
- Hủy giữ qua callback ở phương án Win32 tạo đúng một UP, Android ghi giữ khoảng 89,9 ms thay vì 600 ms. Đối chứng timeout **INJECTED trên Win32 thật**, ở cửa sổ riêng: DOWN trả 1460 sau **72,456 ms**, một UP cleanup sau **33,483 ms**, không thử lại DOWN. Không cố làm treo MEmu để suy diễn capture dưới timeout Android.

## MyBot và lý do không chọn backend

Tham chiếu MyBot PHMOD v16.9: `Android.au3` tìm control theo cấu hình, rồi chọn HWND cha làm `g_hAndroidControl`. `MBR Global Variables.au3` cấu hình MEmu bắt đầu từ `[CLASS:subWin; INSTANCE:1]`; mặc định ClickMode 0 là AutoIt ControlClick, ClickWindow 0 chọn control. `Click.au3` dùng offset chuột và offset cửa sổ nếu cần. Nhánh SendMessage dùng DOWN 5 ms và UP 10 ms cộng một nửa additional delay 10 ms, tương ứng 10/15 ms theo default source; đây không phải timing của đường ControlClick hay cấu hình runtime riêng. `ClickDrag.au3` tham chiếu dùng PostMessage cho nhánh Win32, không mặc định ControlClick có khả năng giữ/vuốt. Không chạy cả bot MyBot; chỉ chạy binary AutoIt 3.3.18 đã có với `ControlClick` trên wrapper Qt đã xác minh, không cài gì.

| Phương pháp | Kết luận sàng lọc |
| --- | --- |
| INPUT-01 SendMessageTimeoutW | Android nhận đủ thao tác, có timeout và hủy với UP; Qt vẫn giữ capture. FAIL tiêu chí không giữ chuột. |
| INPUT-02 AutoIt ControlClick | Click nhận đủ, không thấy capture ở các mẫu, nhưng khoảng DOWN/UP trung bình chỉ 3,07 ms nên không loại trừ capture rất ngắn. API ControlClick không cung cấp hold/swipe/cancel tương đương; không ghép với API di chuyển chuột. Không chọn. |
| INPUT-03 PostMessageW | Hàng đợi trả nhanh và Android nhận đủ, nhưng capture vẫn có. Không có cam kết thời điểm cửa sổ xử lý từ return của PostMessage; không chọn. |
| INPUT-04 MEMUC execcmd | Android nhận đủ click/giữ/vuốt, không thấy capture Windows. Một subprocess cho mỗi thao tác; chấm dứt subprocess không hủy được gesture đã chạy phía guest. FAIL tiêu chí hủy an toàn. |

MEMUC chạy `execcmd` với `input tap/swipe` của Android 9 trên đúng index đã xác minh, không gọi `memuc adb` hoặc ADB từ dự án. Không thấy tiến trình `adb.exe` khi kiểm tra trên Windows. Tài liệu [MEMUC](https://www.memuplay.com/blog/memucommand-reference-manual.html) mô tả đường này độc lập ADB server; không kết luận thêm về mọi triển khai nội bộ của MEmu. Android bản này không liệt kê primitive tách DOWN/MOVE/UP; không thử tách swipe thành nhiều tap hoặc cưỡng ép phá capture. Đối chứng `input swipe` 2.000 ms vẫn ghi khoảng 2.009 ms và 84 MOVE sau khi host dừng ở khoảng 220 ms. Đối chứng lại sau khi ảnh xác nhận DOWN: host dừng ở **356,395 ms**, nhưng Android vẫn ghi **2.010,4 ms**, 99 MOVE và UP ở đích cuối. Cả bốn phương pháp đều gửi click Android thành công khi che một phần và toàn bộ. Với che toàn bộ, visual lần lượt khoảng **47,9 / 46,6 / 79,6 / 245,2 ms** (Send, Post, AutoIt, MEMUC); Post vẫn có capture, AutoIt/MEMUC không thấy capture ở những mẫu đó.

## TEST-01 đến TEST-20

| Ca | Kết quả | Bằng chứng hoặc giới hạn |
| --- | --- | --- |
| 01. MEmu không focus | REAL: touch PASS, capture FAIL với Send | Android DOWN/UP và ảnh phản hồi, giữ foreground; MEmu vẫn có hwndCapture. |
| 02. Bị che một phần | REAL: touch PASS | Lớp che rộng 470 px, RGB desktop đổi tại 4 điểm; Android nhận click. |
| 03. Bị che toàn bộ | REAL: touch PASS | Lớp che rộng 860 px, RGB desktop đổi; Android nhận click và ảnh phản hồi. |
| 04. MEmu có focus | BLOCKED | MEmu không giữ foreground trong các lượt này; không tự chuyển nó lên foreground hoặc coi kết quả M4 cũ là phép thử mới. |
| 05. Người dùng di chuyển chuột | BLOCKED | Chưa có người thao tác thật trong cửa sổ thử. |
| 06. Người dùng click | BLOCKED | Như trên. |
| 07. Người dùng kéo thả | BLOCKED | Như trên. |
| 08. Người dùng chọn văn bản | BLOCKED | Như trên. |
| 09. Người dùng giữ trong khi Android Long Press | BLOCKED | Như trên. |
| 10. Người dùng thao tác trong khi Swipe | BLOCKED | Như trên. |
| 11. Giữ + P | REAL PASS điều phối | UP trước PAUSED. |
| 12. Giữ + T | REAL PASS điều phối | UP trước STOPPING/STOPPED, rồi đóng Device. |
| 13. Giữ + Q | REAL PASS điều phối | UP, Stop, đóng Device, tiến trình thử thoát mã 0. |
| 14. Vuốt + P | REAL PASS điều phối | Không MOVE sau ghi nhận P, UP rồi PAUSED. |
| 15. Vuốt + T | REAL PASS điều phối | Không MOVE sau ghi nhận T, UP trước Stop/close. |
| 16. Vuốt + Q | REAL PASS điều phối | Không MOVE sau ghi nhận Q, UP rồi đóng và thoát mã 0. |
| 17. Ctrl+C giữa giữ | REAL PASS điều phối | Ctrl+C qua console Windows riêng, UP rồi Stop/close. |
| 18. Ctrl+C giữa vuốt | REAL PASS điều phối | Không MOVE mới, UP rồi Stop/close. |
| 19. Resume | REAL PASS điều phối | Giữ cùng Session ID ở cả giữ và vuốt; frame tiếp tục, không phát lại DOWN. |
| 20. Stop rồi Start | REAL PASS điều phối | Session ID mới ở cả giữ và vuốt; có frame mới, không kế thừa thao tác. |

Không sử dụng dữ liệu giả cho TEST-05–10, không điều khiển chuột vật lý. TCP Pointer Events của Android và số đo Win32 không chứng minh click, drag hay chọn văn bản mà người dùng thực hiện trong ứng dụng khác không bị gián đoạn.

## Điều phối hủy đơn luồng

Bước chủ động chọn `cooperative=True` nhận callback trong chính `run_loop`. Callback chỉ ghi nhớ P/T/Q, không tự chuyển Lifecycle. Sau khi InputController dừng phát sinh MOVE và thử UP đúng HWND ban đầu, Core áp dụng phím qua cùng bảng điều khiển. Ctrl+C đi qua cleanup của gesture và `finally` của vòng lặp. Không coi hủy hợp lệ là ERROR hay vòng hoàn thành; nếu UP cleanup thất bại thì không che lỗi kỹ thuật. Không tự retry hoặc khởi động thao tác khi Resume. Console bình thường vẫn chạy bước chụp theo đường không cooperative.

Dùng console Windows riêng và bơm P/T/Q vào **hàng đợi console thử** (không gọi trực tiếp Lifecycle làm thế vai phím), Ctrl+C phát sự kiện Windows vào chính console thử. Trên Android, 8/8 lượt ghi đúng một DOWN và UP, thời gian giữ 192,8–207,8 ms thay vì 2.000 ms. Không có MOVE sau thời điểm nhận phím. Số đo dưới đây dùng phương án SendMessageTimeoutW thử nghiệm, **không phải backend được bật**.

| Ca | Thao tác | Gửi phím → đọc phím | MOVE cuối so với đọc phím | Đọc phím → UP | Đọc phím → PAUSED/STOPPED | Tổng gửi phím → PAUSED/STOPPED |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| TEST-11 | Giữ P | 13.914 | — | 0.700 | 1.001 | 14.916 |
| TEST-12 | Giữ T | 11.904 | — | 0.623 | 0.988 | 12.892 |
| TEST-13 | Giữ Q | 15.966 | — | 0.753 | 1.140 | 17.106 |
| TEST-17 | Giữ CTRL | 0.451 | — | 0.762 | 0.981 | 1.432 |
| TEST-14 | Vuốt P | 8.775 | -21.156 | 0.909 | 1.461 | 10.236 |
| TEST-15 | Vuốt T | 8.928 | -21.065 | 0.596 | 1.093 | 10.021 |
| TEST-16 | Vuốt Q | 7.028 | -21.102 | 0.743 | 1.294 | 8.322 |
| TEST-18 | Vuốt CTRL | 0.518 | -9.378 | 0.883 | 1.745 | 2.263 |

Đơn vị ms; số âm là MOVE đã kết thúc trước khi nhận lệnh. Với Q hoặc Ctrl+C, từ lúc đọc phím tới mốc Harness chuẩn bị thoát: 1,554–2,405 ms. Các mẫu đều dưới mục tiêu 100 ms trong điều kiện bình thường. SendMessageTimeoutW có ngân sách 70 ms mỗi thông điệp; thao tác đang chờ API và UP cleanup có thể làm chậm đường phản hồi. Không cam kết các số này trong sự cố hoặc khi hệ điều hành bị tải.

## Benchmark sàng lọc REAL

Mỗi đường hỗ trợ đủ gesture chạy 20 click, 5 giữ và 5 vuốt; ControlClick chỉ chạy 20 click. Dùng `perf_counter_ns()`, ms, percentile nearest rank. Thao tác được tính là tới Android từ cặp Pointer Events có `isTrusted`, không suy từ Win32 hay mã thoát. Cột Visual đo ảnh BitBlt đầu tiên thấy ô đổi màu sau DOWN, không phải xác nhận UP. Không chạy benchmark cuối 100/10/20 vì chưa có ứng viên qua đủ tiêu chí bắt buộc.

| Phương pháp | Android DOWN/UP | Ảnh đổi màu | Thao tác có capture | Mẫu capture ≠ 0 / tổng | Đổi foreground / con trỏ / clip | Hủy |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| SendMessageTimeoutW | 30/30 | 28/30 | 30/30 | 440/777 | 0 / 0 / 0 | UP gửi một lần; có capture |
| PostMessageW | 30/30 | 30/30 | 30/30 | 450/628 | 0 / 0 / 0 | UP gửi một lần; có capture |
| AutoIt ControlClick | 20/20 | 20/20 | 0/20 | 0/155 | 0 / 0 / 0 | N/A: click nguyên khối |
| MEMUC execcmd | 30/30 | 30/30 | 0/30 | 0/1179 | 0 / 0 / 0 | FAIL: guest tiếp tục |

Không có touch trùng, mất sự kiện DOWN/UP hoặc timeout trong lượt sàng lọc bình thường. Hai click SendMessageTimeoutW có đủ cặp Android nhưng phép lấy mẫu ảnh không ghi được đổi màu; không gọi đó là hai click bị mất. Sai lệch Euclid tối đa lần lượt **0,831 / 0,831 / 0,737 / 1,000 px** (Send / Post / AutoIt / MEMUC). Một lần timeout chủ động được đo riêng ở mục trên.

### API Dispatch Latency

Với Send/Post, đo riêng từng lời gọi Win32. Với AutoIt/MEMUC, số dưới đây chỉ là thời gian khởi chạy tiến trình Windows, không phải thời gian AutoIt dispatch hay Android nhận input. Post trả thành công khi đưa vào hàng đợi, không chứng minh đã xử lý. Xem [PostMessageW](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-postmessagew).

| Method | Samples | AVG | P50 | P95 | P99 | MAX | Fail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| SendMessageTimeoutW click DOWN | 20 | 0.275 | 0.246 | 0.519 | 0.564 | 0.564 | 0 |
| SendMessageTimeoutW click UP | 20 | 0.498 | 0.466 | 0.667 | 0.703 | 0.703 | 0 |
| SendMessageTimeoutW giữ 600 ms DOWN | 5 | 0.209 | 0.189 | 0.328 | 0.328 | 0.328 | 0 |
| SendMessageTimeoutW giữ 600 ms UP | 5 | 0.483 | 0.456 | 0.660 | 0.660 | 0.660 | 0 |
| SendMessageTimeoutW vuốt 300 ms MOVE | 50 | 0.300 | 0.241 | 0.732 | 1.086 | 1.086 | 0 |
| SendMessageTimeoutW vuốt 300 ms DOWN | 5 | 0.243 | 0.242 | 0.323 | 0.323 | 0.323 | 0 |
| SendMessageTimeoutW vuốt 300 ms UP | 5 | 0.510 | 0.440 | 0.695 | 0.695 | 0.695 | 0 |
| PostMessageW click DOWN | 20 | 0.031 | 0.024 | 0.059 | 0.077 | 0.077 | 0 |
| PostMessageW click UP | 20 | 0.033 | 0.029 | 0.056 | 0.077 | 0.077 | 0 |
| PostMessageW giữ 600 ms DOWN | 5 | 0.037 | 0.022 | 0.099 | 0.099 | 0.099 | 0 |
| PostMessageW giữ 600 ms UP | 5 | 0.021 | 0.022 | 0.022 | 0.022 | 0.022 | 0 |
| PostMessageW vuốt 300 ms MOVE | 50 | 0.025 | 0.023 | 0.034 | 0.045 | 0.045 | 0 |
| PostMessageW vuốt 300 ms DOWN | 5 | 0.036 | 0.021 | 0.070 | 0.070 | 0.070 | 0 |
| PostMessageW vuốt 300 ms UP | 5 | 0.024 | 0.015 | 0.057 | 0.057 | 0.057 | 0 |
| AutoIt ControlClick click spawn | 20 | 1.815 | 1.532 | 2.151 | 6.837 | 6.837 | 0 |
| MEMUC execcmd click spawn | 20 | 1.534 | 1.465 | 1.885 | 2.349 | 2.349 | 0 |
| MEMUC execcmd giữ 600 ms spawn | 5 | 1.724 | 1.401 | 3.020 | 3.020 | 3.020 | 0 |
| MEMUC execcmd vuốt 300 ms spawn | 5 | 1.605 | 1.621 | 1.712 | 1.712 | 1.712 | 0 |

### Operation Latency và Visual Response Latency

Operation bao gồm chuẩn bị và giữ; với AutoIt/MEMUC, kết thúc khi tiến trình Windows trả về. Việc lấy mẫu ảnh diễn ra cùng luồng đo. Các trị số này không phải thông lượng gameplay.

| Method | Samples | AVG | P50 | P95 | P99 | MAX | Fail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| SendMessageTimeoutW click operation | 20 | 48.666 | 48.473 | 51.405 | 51.629 | 51.629 | 0 |
| SendMessageTimeoutW click visual | 18 | 44.606 | 47.454 | 50.509 | 50.509 | 50.509 | 2 |
| SendMessageTimeoutW giữ 600 ms operation | 5 | 605.588 | 605.403 | 606.740 | 606.740 | 606.740 | 0 |
| SendMessageTimeoutW giữ 600 ms visual | 5 | 51.654 | 51.876 | 53.536 | 53.536 | 53.536 | 0 |
| SendMessageTimeoutW vuốt 300 ms operation | 5 | 306.924 | 307.109 | 308.076 | 308.076 | 308.076 | 0 |
| SendMessageTimeoutW vuốt 300 ms visual | 5 | 54.568 | 60.915 | 61.490 | 61.490 | 61.490 | 0 |
| PostMessageW click operation | 20 | 48.197 | 48.075 | 50.203 | 50.559 | 50.559 | 0 |
| PostMessageW click visual | 20 | 46.832 | 47.505 | 49.450 | 49.950 | 49.950 | 0 |
| PostMessageW giữ 600 ms operation | 5 | 605.659 | 604.574 | 609.839 | 609.839 | 609.839 | 0 |
| PostMessageW giữ 600 ms visual | 5 | 38.234 | 33.306 | 51.830 | 51.830 | 51.830 | 0 |
| PostMessageW vuốt 300 ms operation | 5 | 304.960 | 305.453 | 306.133 | 306.133 | 306.133 | 0 |
| PostMessageW vuốt 300 ms visual | 5 | 58.390 | 58.966 | 59.498 | 59.498 | 59.498 | 0 |
| AutoIt ControlClick click operation | 20 | 77.569 | 74.015 | 87.615 | 130.281 | 130.281 | 0 |
| AutoIt ControlClick click visual | 20 | 89.686 | 89.713 | 99.358 | 133.831 | 133.831 | 0 |
| MEMUC execcmd click operation | 20 | 318.143 | 303.332 | 330.183 | 572.489 | 572.489 | 0 |
| MEMUC execcmd click visual | 20 | 248.396 | 235.132 | 255.191 | 496.223 | 496.223 | 0 |
| MEMUC execcmd giữ 600 ms operation | 5 | 905.679 | 890.216 | 972.454 | 972.454 | 972.454 | 0 |
| MEMUC execcmd giữ 600 ms visual | 5 | 257.880 | 240.088 | 330.111 | 330.111 | 330.111 | 0 |
| MEMUC execcmd vuốt 300 ms operation | 5 | 616.381 | 617.104 | 620.352 | 620.352 | 620.352 | 0 |
| MEMUC execcmd vuốt 300 ms visual | 5 | 237.816 | 236.237 | 255.982 | 255.982 | 255.982 | 0 |

## Regression Capture và tài nguyên (REAL)

Lượt không input theo nhịp 10 FPS của harness, **300,0009 giây**, một tiến trình/một luồng, dùng Capture và Device production. Console thường vẫn giữ chu kỳ 500 ms; đây không phải thay đổi cấu hình production.

| Chỉ số | Kết quả M4.1 |
| --- | ---: |
| Capture hợp lệ / lượt | 3.000 / 3.000 |
| Capture AVG / P95 | 3,241 / 4,760 ms |
| Lỗi frame / lỗi thao tác | 0 / 0 (không gửi input trong lượt soak) |
| CPU AVG / MAX, một luồng logic = 100% | 2,260% / 7,095% |
| Working set đầu / cuối / đỉnh | 25,297 / 25,484 / 25,484 MiB |
| GDI | 2 → 2, sau close về 0 |
| USER | 1 → 1 |
| Handles | 156 → 156 |
| Discovery/tiến trình con sau khởi tạo | 0 / 0 |
| MEMUC khi khởi tạo | 1 lượt listvms |

Báo cáo M4 ghi AVG/P95 2,821/3,785 ms, GDI 2→0 và 158 handle trong một lượt khác có 5 click. Hai lượt không chạy xen kẽ cùng điều kiện tải, nên không quy chênh lệch latency cho mã M4.1. Không có diff Device/Capture; đường capture thường không gọi callback polling trong bước. Không quan sát tăng liên tục GDI, USER hay handles trong thời gian đo; không suy ra không thể leak ở thời gian dài hơn.

## Unit test, phạm vi và Ponytail Review

`python -B -m unittest discover -s tests -v` / `-q`: **78 PASS, 0 FAIL, 0 ERROR, 0 SKIP**. Giữ đủ phạm vi 75 test gốc, thêm ba nhóm hồi quy (P/T/Q × giữ/vuốt, Ctrl+C × giữ/vuốt, lỗi UP không bị nuốt khi hủy). Đổi đích, timeout DOWN/UP, MOVE lỗi, cleanup đúng một lần và gate vẫn có kiểm thử cũ. Kiểm tra console thật độc lập với MOCK.

| File | Thêm | Xóa |
| --- | ---: | ---: |
| `core/loop.py` | 27 | 6 |
| `tests/test_input.py` | 93 | 0 |
| `README.md` | 6 | 0 |
| Tổng commit mã | 126 | 6 |
| `docs/M4_1_Input_Reliability_Report.md` | 173 | 0 |

Không thay Device, Capture, InputController, Lifecycle, hoặc gate. Giữ một bảng phím và một chỗ lưu lệnh đang hủy; không thêm thread, vòng lặp nghiệp vụ thứ hai, manager, queue, dependency hoặc backend production. Không thực thi input lúc khởi động Core. Không commit harness, script benchmark, ảnh, log thô hoặc thông tin tài khoản.

**Kết luận:** nhánh hủy bằng console đã kiểm chứng. Send/Post vẫn giữ capture, ControlClick chưa có primitive dài phù hợp, MEMUC không chặn được thao tác guest sau khi dừng host. Các ca cần chuột thật và ca foreground MEmu chưa được xác minh ở M4.1. Giữ khóa input và dừng để review.
