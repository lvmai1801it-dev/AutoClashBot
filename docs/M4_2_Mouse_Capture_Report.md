# AutoClashBot M4.2: Điều tra Win32 Mouse Capture

**M4.2 = NOT ACCEPTED.** ControlClick cũng phát sinh Win32 capture trên MEmu, ngay cả khi hai sự kiện được Windows đóng cùng một tick. Chưa có phương pháp loại A; Core giữ `_M4_INPUT_ACCEPTED = False`. Không triển khai M5.

- Baseline/commit kiểm thử: `330eb2462cd44933723b7a9c758a99ea626ac1ce`, khớp `origin/main`, working tree sạch trước khi thử. Đối chiếu báo cáo [M4](M4_Input_Controller_Report.md) và [M4.1](M4_1_Input_Reliability_Report.md).
- Windows 10 Pro 19045.6466, Python 3.12.10 x64, MEmu/MEMUC 9.5.6.1, Android 9, AutoIt 3.3.18 x64 đã cài. Instance 2, PID 18260; main `0xD0A12`, render Qt `0x20BD6` / `RenderWindowWindow`, TID 15740, client 860×732, DPI 96, origin (997,80) khi bắt đầu. Giá trị quan sát, không hardcode trong production.
- **REAL**: chạy trên Windows/MEmu thật; **MOCK**: điều kiện mô phỏng trong unit test; **INJECTED**: tình huống tạo bằng công cụ, không thay thao tác vật lý; **BLOCKED**: chưa có đủ điều kiện/bằng chứng; **FAIL**: đã thử nhưng không đạt tiêu chí.

## 1. Đối chứng công cụ quan sát

Dùng `ctypes`, `SetWinEventHook` OUTOFCONTEXT chỉ cho `EVENT_SYSTEM_CAPTURESTART` / `EVENT_SYSTEM_CAPTUREEND`, lọc PID và TID của Render HWND. Luồng đăng ký bơm message; gỡ hook trong cleanup. Dùng `GetGUIThreadInfo`, `GetForegroundWindow`, `GetCursorPos`, `GetClipCursor` để đối chiếu. Không keyboard hook, DLL injection, sửa message handler của MEmu, đọc bộ nhớ, hay cưỡng ép thả capture của MEmu. `ReleaseCapture` chỉ dùng trong đối chứng của cửa sổ thử do công cụ tạo và tự giữ.

| Đối chứng INJECTED, Win32 thật | Host QPC từ gọi giữ đến lúc gọi thả | START/END | Hiệu timestamp sự kiện |
| --- | ---: | ---: | ---: |
| 0 ms danh nghĩa | 1,846 ms | 1 / 1 | 0 ms |
| 3 ms | 3,286 ms | 1 / 1 | 16 ms |
| 20 ms | 20,588 ms | 1 / 1 | 16 ms |
| 80 ms | 80,508 ms | 1 / 1 | 78 ms |

Bốn ca đều có `hwndCapture` ở cửa sổ đối chứng khi giữ, rỗng sau thả; foreground, con trỏ và clip rect giữ nguyên. Thời gian Windows ghi trong callback (`dwmsEventTime`) và lúc callback thực sự được nhận (QPC/counter) được ghi riêng, không trừ trực tiếp giữa hai hệ đồng hồ. Hiệu 0 ms chỉ nghĩa là cùng tick, **không** nghĩa là không capture. Callback có thể bị giao trễ; hiệu QPC tiếp nhận cũng không phải thời lượng capture thật. Tài liệu: [SetWinEventHook](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwineventhook), [WinEventProc](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nc-winuser-wineventproc), [Event Constants](https://learn.microsoft.com/en-us/windows/win32/winauto/event-constants), [độ phân giải GetTickCount](https://learn.microsoft.com/windows/win32/api/sysinfoapi/nf-sysinfoapi-gettickcount).

## 2. M4.2-B: Đối chứng MyBot và thời gian giữ REAL

MyBot PHMOD v16.9 mặc định ClickMode 0 dùng `ControlClick`; nhánh MEmu tìm `subWin`, chọn cha là wrapper làm đích, và nhánh drag Win32 sử dụng `PostMessage` (xem `Click.au3`, `ClickDrag.au3`, `Android.au3`, `MBR Global Variables.au3`). Thử đúng đích Qt sau khi Device xác minh, không chạy bot MyBot. [API ControlClick](https://www.autoitscript.com/autoit3/docs/functions/ControlClick.htm) cung cấp click, không có đối số thời lượng giữ; chỉ thử một cấu hình mặc định, không gán hold 0 ms cho AutoIt.

Chỉ gửi vào trang thử Android trong Chrome sau khi BitBlt kiểm dấu màu; Android đếm touch tin cậy tại tọa độ thử. Không thao tác game, không ghi ảnh hay nội dung cá nhân. Host hold = QPC giữa gọi DOWN và lúc gọi UP; với Post đây là khoảng cách **đưa vào hàng đợi**, không suy ra thời điểm xử lý. Android hold = hiệu timestamp nhận DOWN/UP trong trang. Các giá trị hold/capture trong bảng là **trung bình (min–max)**, ms. Không dùng kết quả Android 20/20 làm cam kết ổn định nói chung. Các lượt trùng lúc người dùng đổi focus/di chuyển chuột không đưa vào bảng đối chứng yên tĩnh. Mốc release/cleanup cụ thể nằm ở phần regression.

| Phương pháp | Hold yêu cầu | Host hold | Android hold | Android đúng / n | START / END | Capture theo tick | Đổi con trỏ / focus | Trùng / mất |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| AutoIt ControlClick | Mặc định | — | 2.765 (1.300–5.300) | 20/20 | 20 / 20 | 0.000 (0.000–0.000) | 0 / 0 | 0 / 0 |
| SendMessageTimeoutW | 0 | 0.224 (0.157–0.415) | 2.970 (1.400–5.000) | 20/20 | 20 / 20 | 0.000 (0.000–0.000) | 0 / 0 | 0 / 0 |
| SendMessageTimeoutW | 3 | 3.256 (3.167–3.584) | 4.960 (3.000–9.700) | 20/20 | 20 / 20 | 2.350 (0.000–16.000) | 0 / 0 | 0 / 0 |
| SendMessageTimeoutW | 5 | 5.225 (5.183–5.325) | 5.695 (4.300–7.300) | 20/20 | 20 / 20 | 7.800 (0.000–16.000) | 0 / 0 | 0 / 0 |
| SendMessageTimeoutW | 10 | 10.222 (10.153–10.321) | 10.260 (7.700–13.000) | 20/20 | 20 / 20 | 10.050 (0.000–16.000) | 0 / 0 | 0 / 0 |
| SendMessageTimeoutW | 20 | 20.344 (20.169–21.922) | 19.885 (18.100–21.200) | 20/20 | 20 / 20 | 21.100 (15.000–31.000) | 0 / 0 | 0 / 0 |
| SendMessageTimeoutW | 40 | 40.243 (40.194–40.355) | 39.650 (37.900–40.900) | 20/20 | 20 / 20 | 42.100 (31.000–47.000) | 0 / 0 | 0 / 0 |
| SendMessageTimeoutW | 80 | 80.250 (80.172–80.407) | 79.960 (75.900–84.800) | 20/20 | 20 / 20 | 82.000 (78.000–94.000) | 0 / 0 | 0 / 0 |
| PostMessageW | 0 | 0.023 (0.018–0.036) | 2.415 (1.100–4.500) | 20/20 | 20 / 20 | 0.800 (0.000–16.000) | 0 / 0 | 0 / 0 |
| PostMessageW | 3 | 3.026 (3.019–3.060) | 4.460 (1.300–7.500) | 20/20 | 20 / 20 | 4.650 (0.000–16.000) | 0 / 0 | 0 / 0 |
| PostMessageW | 5 | 5.024 (5.019–5.030) | 6.225 (4.200–8.800) | 20/20 | 20 / 20 | 3.950 (0.000–16.000) | 0 / 0 | 0 / 0 |
| PostMessageW | 10 | 10.645 (10.026–22.304) | 10.355 (8.000–21.700) | 20/20 | 20 / 20 | 13.250 (0.000–16.000) | 0 / 0 | 0 / 0 |
| PostMessageW | 20 | 20.039 (20.025–20.097) | 19.690 (17.800–21.900) | 20/20 | 20 / 20 | 19.650 (15.000–32.000) | 0 / 0 | 0 / 0 |
| PostMessageW | 40 | 40.077 (40.024–40.341) | 39.155 (32.700–42.900) | 20/20 | 20 / 20 | 39.850 (31.000–47.000) | 0 / 0 | 0 / 0 |
| PostMessageW | 80 | 80.049 (80.027–80.075) | 79.295 (76.800–80.500) | 20/20 | 20 / 20 | 80.600 (78.000–94.000) | 0 / 0 | 0 / 0 |

Ví dụ AutoIt: START/END có tick 103867484 / 103867484, callback QPC 103867519.402 / 103867519.543 ms. Windows nhận ý định qua lời gọi ControlClick nguyên khối, không có timestamp gọi riêng từng DOWN/UP của AutoIt; Android đo 1,4 ms ở lượt đó. Con trỏ trước/sau (857,481) / (857,481), foreground `0x3050C` không đổi. Với Send 40 ms, QPC lúc gọi DOWN/UP 104332285.090 / 104332325.352 ms. START/END có tick 104332250 / 104332296, callback QPC 104332285.489 / 104332325.987 ms. Tất cả sự kiện thu trong bảng đều thuộc đúng Render HWND/PID/TID. Tổng 300/300 lượt có START. Tại 0 ms yêu cầu, thao tác vẫn vào Android trong mẫu đo và vẫn có capture. Không chọn click cực ngắn để né đo. Hàng Send 80 ms dùng 20 mẫu yên tĩnh ở **foreground MEmu**, các hàng còn lại ở nền; không coi đây là so sánh latency cùng điều kiện foreground. Mẫu nền ở 80 ms bị dừng vì đổi focus, không trộn vào hàng này.

## 3. M4.2-C: Chuột vật lý phối hợp

Người dùng xác nhận sẵn sàng và thao tác trong cửa sổ Tk riêng. Công cụ không phát chuột vật lý; chỉ đếm sự kiện trong vùng thử, nút và dòng mẫu chỉ đọc, không ghi nội dung người dùng nhập. Lượt đối chứng không gửi sang MEmu; lượt thử dùng nhánh SendMessageTimeoutW hiện hữu trên đúng Render HWND. Cặp DOWN/UP trong app thử là sự kiện **nhận được**, không phải bộ đếm nút toàn hệ thống; không suy số click mất từ chênh lệch đếm giữa hai lượt thao tác tự do. Một drag có thể được tính theo số lần thả ô và các MOVE trong vùng; số MOVE không thể so trực tiếp khi tay người di chuyển khác tốc độ. Với ca 07–10, người dùng chỉ bố trí cửa sổ, không yêu cầu click/drag đồng thời; dùng HWND foreground và lấy mẫu che vùng render. Quan sát `hwndCapture` tách độc lập với mất click/drag vật lý. Thay đổi foreground có chủ đích không quy cho controller.

| Ca | Kết quả / chứng cứ | Android DOWN/UP / lệnh | WinEvent START/END | Foreground |
| --- | --- | ---: | ---: | --- |
| REAL-01. Di chuyển chuột khi MEmu click | **REAL:** vùng thử ghi 3.903 MOVE (đối chứng 1.526), có MOVE lân cận cả 4 click Android. Không thấy dừng nhận MOVE trong phép thử này; không dùng lượt này để kết luận click/drag do người dùng cũng thử kéo. | 4/4 trên 4 | 4/4 | Cửa sổ thử, không đổi |
| REAL-02. Bấm nhiều lần vào nút | **BLOCKED phần đồng thời:** chỉ nhận 1 DOWN, 1 UP và 1 click trên đúng nút ở mỗi lượt; không trùng thời điểm các click MEmu theo cửa sổ đo. Chưa xác định mất click; cần bấm lặp đúng nút trong lượt MEmu. | 4/4 trên 4 | 4/4 | Cửa sổ thử, không đổi |
| REAL-03. Kéo thả khi MEmu click | **REAL:** 5 DOWN, 5 UP, 5 lần thả ô xanh (đối chứng 4/4/4), trong đó có một click MEmu trùng lần kéo. Không thấy mất lần thả trong mẫu; vẫn FAIL tiêu chí không capture. | 4/4 trên 4 | 4/4 | Cửa sổ thử, không đổi |
| REAL-04. Bôi đen văn bản | **BLOCKED phần chọn chữ:** có MOVE ở ô chữ nhưng không có DOWN/UP hay chọn vùng chữ; DOWN/UP 4/4 quan sát được là ở canvas, không thay cho ca này. Cần bôi đen dòng mẫu chính xác khi có thao tác MEmu. | 4/4 trên 4 | 4/4 | Cửa sổ thử, không đổi |
| REAL-05. Giữ chuột trái khi MEmu nhấn giữ | **REAL một phần / BLOCKED cặp đồng thời:** ở canvas, lượt MEmu nhận 0 DOWN, 1 UP, 1 lần thả; đối chứng 1 DOWN/1 UP. Không có cặp DOWN/UP đã ghi chồng lên một long press, không kết luận mất DOWN do MEmu. Cần bắt đầu giữ sau khi lượt MEmu mở và thả trước khi hết giờ. | 4/4 trên 4 | 4/4 | Cửa sổ thử, không đổi |
| REAL-06. Kéo khi MEmu vuốt | **REAL một phần / BLOCKED cặp đồng thời:** có 4.540 MOVE trong trạng thái kéo ở canvas trong lượt vuốt (đối chứng 4.936), nhưng không có DOWN/UP hoặc lần thả trong cùng lượt để kiểm tra đủ một chuỗi kéo-thả. | 4/4 trên 4 | 4/4 | Cửa sổ thử, không đổi |
| REAL-07. MEmu có focus | **REAL kỹ thuật:** lượt phối hợp đầu không đạt điều kiện foreground nên không gửi ở ca đó. Đo lại khi quan sát main MEmu thật sự đang foreground, không gọi activate hoặc tự đưa MEmu lên. Android nhận; Render HWND giữ capture trong lúc DOWN. | 1/1 trên 1 | 1/1 | Main MEmu, không đổi |
| REAL-08. MEmu không focus | **REAL:** cửa sổ thử giữ foreground, Android nhận cả cặp; phép đo độc lập xác nhận hwndCapture trong lúc nhấn. | 1/1 trên 1 (thêm 1/1 đo độc lập) | 1/1 mỗi lượt | Cửa sổ khác, không đổi |
| REAL-09. Che một phần | **REAL kỹ thuật:** lần đo lại với lớp che không kích hoạt; 4/6 điểm desktop chuyển đồng nhất, 2 điểm ngoài giữ nguyên. BitBlt vẫn thấy trang đánh dấu và Android nhận click trong vùng bị che. | 1/1 trên 1 | 1/1 | Main MEmu, không đổi |
| REAL-10. Che toàn bộ | **REAL kỹ thuật:** lớp thử phủ render 860×732, cả 6/6 điểm đổi sang màu đồng nhất. BitBlt vẫn valid và Android nhận click. | 1/1 trên 1 | 1/1 | Main MEmu, không đổi |

Lượt đầu 09/10 đã được người dùng chạy, nhưng lớp che của harness làm đổi foreground khi **bố trí**, trước lúc gửi, nên bị chặn; không dùng mẫu lỗi đó để quy trách nhiệm cho InputController. Lượt kỹ thuật đo lại dùng cửa sổ che không kích hoạt, giữ focus và con trỏ trước/trong/sau. Ca 07 xác minh được điều kiện foreground trong lượt kỹ thuật, nhưng không gán thời điểm chuyển của người dùng cho lần đo lại. Không thấy đổi clip rect ở các lượt hợp lệ. Chưa đủ dữ liệu để loại trừ mất click, drag, chọn chữ hoặc gián đoạn trên toàn desktop; riêng điều kiện **không capture** đã FAIL bằng phép đo trực tiếp. Người dùng được báo và phối hợp; các ca BLOCKED là do bằng chứng thao tác chưa đủ, không phải chưa được mời thử.

## 4. M4.2-D: MEMUC và API được hỗ trợ

- [Tài liệu MEMUC chính thức](https://www.memuplay.com/blog/memucommand-reference-manual.html) và `memuc -h` bản cài 9.5.6.1 liệt kê `input` cho **văn bản**, `sendkey` cho phím, `execcmd` cho lệnh trong guest. Không tìm thấy API native công khai được hỗ trợ để điều khiển riêng từng pha DOWN/MOVE/UP hay hủy gesture đang chạy. [Macro key mapping](https://www.memuplay.com/blog/how-to-use-macro-in-key-mapping.html) là cấu hình/phím kích hoạt trong UI, không phải API MEMUC cho client và không chứng minh hủy an toàn; không sửa cấu hình để thử.
- **REAL, chỉ đọc trợ giúp**: `memuc -i 2 execcmd input` trên Android 9 liệt kê `tap`, `swipe`, `draganddrop`, `press` (trackball), `roll`, `text`, `keyevent`; không có primitive DOWN, MOVE, UP độc lập hoặc cancel. Đây là phạm vi tài liệu và CLI quan sát được, không tuyên bố không tồn tại giao diện nội bộ.
- M4.1 đã xác nhận **FAIL** hủy guest swipe đang chạy: host dừng ở 356,395 ms sau khi đã xác nhận hình ảnh DOWN; Android vẫn chạy 2.010,4 ms và đến đúng điểm cuối. M4.2 không lặp lại phép thử kill, không chia swipe thành tap và không dùng ADB, root, driver, APK hay reverse engineering. Tap MEMUC là thao tác click nguyên khối có thể cân nhắc **chỉ** nếu chủ dự án đổi phạm vi sau review; không đưa vào production trong milestone này.

## 5. M4.2-E: Quyết định phương pháp

| Phương pháp | Click | Hold / Swipe | Hủy | Nền | Chuột vật lý | hwndCapture | CPU | Latency quan sát | Phụ thuộc | Kết luận |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SendMessageTimeoutW | Có | Có / Có | Có, UP cùng HWND đã xác minh | Có | Xem ca REAL | Có | Không đo riêng | Hold/timestamp ở bảng; giới hạn 70 ms mỗi lời gọi | Win32 | Không A: FAIL capture, không nâng thành B nếu chưa chứng minh không ảnh hưởng vật lý |
| PostMessageW | Có | Có / Có (M4.1) | Có thể dừng phát thêm; return không xác nhận hàng đợi đã xử lý | Có | Không kiểm riêng | Có | Không đo riêng | Host chỉ enqueue; hold Android ở bảng | Win32 | D cho nghiệm thu: FAIL capture, thiếu bằng chứng hủy triệt để |
| AutoIt ControlClick | Có | Không / Không | Không có API tương đương | Có | Không kiểm riêng | Có, cả click rất ngắn | Không đo riêng | Hold Android ở bảng; không đồng nhất với thời gian gọi process | AutoIt sẵn có, chỉ trong đối chứng | D: không thay được controller, FAIL capture |
| MEMUC execcmd | Có | Có / Có (M4.1) | Không hủy được một cử chỉ đã bắt đầu | Có (M4.1) | Không kiểm riêng | M4.1 không quan sát thấy | Không đo riêng | M4.1 click ~318 ms operation, ~248 ms phản hồi ảnh | MEMUC có sẵn + công cụ `input` của guest | C theo bằng chứng M4.1, không phải A |

A = đủ yêu cầu; B = không thấy ảnh hưởng vật lý nhưng vẫn có capture; C = không thấy capture nhưng không hủy được; D = không đủ bằng chứng hoặc không đáng tin cậy. Dù một ca Send không mất click/drag, nếu có capture nó vẫn **không đạt** tiêu chí kỹ thuật này. Không thay đổi tiêu chí và không trộn backend.

## 6. Hồi quy cancellation, unit test và Capture

**REAL + INJECTED (chỉ bơm tín hiệu/phím vào console thử): 8/8.** Dùng lại Core/InputController hiện có, console Windows riêng và trang test Android. Lệnh P/T/Q được gửi vào hàng đợi console, Ctrl+C bằng sự kiện Windows. Mỗi ca có đúng một DOWN và một UP; UP trước PAUSED/STOPPING/cleanup Device. Kiểm tra không MOVE sau khi đọc lệnh. P→R giữ session, T→S có session mới, cả hai không có DOWN phát lại. Tránh gửi sang HWND khác/không che lỗi cleanup được xác minh ở unit test; không làm mất HWND hoặc cố tạo lỗi UP trên MEmu thật.

| Cử chỉ | Lệnh | Gửi → đọc (ms) | Đọc → UP (ms) | Gửi → PAUSED hoặc STOPPING (ms) | MOVE cuối so với đọc (ms) | Android hold (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Nhấn giữ | P | 10.966 | 1.089 | 12.485 | — | 205.5 |
| Nhấn giữ | T | 10.992 | 0.772 | 12.180 | — | 204.5 |
| Nhấn giữ | Q | 13.921 | 0.748 | 15.045 | — | 206.2 |
| Nhấn giữ | Ctrl+C | 0.434 | 0.784 | 1.334 | — | 192.0 |
| Vuốt | P | 12.002 | 1.056 | 13.596 | -20.631 | 203.8 |
| Vuốt | T | 9.972 | 0.806 | 11.580 | -21.227 | 204.4 |
| Vuốt | Q | 6.080 | 0.868 | 7.715 | -21.197 | 204.2 |
| Vuốt | Ctrl+C | 0.412 | 0.736 | 1.431 | -12.905 | 194.3 |

Không dùng độ trễ hồi quy là SLA cho mọi máy/timeout. Mốc STOPPING và PAUSED đo trực tiếp; không đánh tráo thành thời gian đến khi tiến trình thoát.

- **MOCK / unit suite chạy thật trên Windows:** `py -3.12 -B -m unittest discover -s tests -v`: **78 PASS, 0 FAIL, 0 ERROR, 0 SKIP**. Có kiểm mục tiêu HWND bị đổi, không gửi cleanup sang HWND mới, không che lỗi cleanup, không retry UP không rõ kết quả, thứ tự UP trước đổi trạng thái, và gate Core vẫn khóa.
- Capture M3.1 không có diff. Trong kiểm thử REAL, chính Capture hiện hữu đọc dấu màu trên frame 860×732 trước các thao tác và trong harness console khi bắt đầu / tiếp tục phiên. Không dùng việc đó để tuyên bố kết quả soak mới.
- Benchmark cuối 100 click / 10 long press / 20 swipe và P50/P95/P99 tài nguyên 5 phút: **không đủ điều kiện chạy** vì chưa có loại A và không sửa production. Các lượt sàng lọc trên không thay benchmark cuối.

## 7. Ponytail Review và quyết định còn lại

- Thay đổi production: **0 dòng**. Không đổi Core, Device, Capture, gate, input controller, test hoặc dependency. Chỉ commit báo cáo này. Hook, giao diện thử, log thô và script benchmark không ở trong repo. Không chỉnh cấu hình, đóng hay restart MEmu; giữ nguyên VM đang chạy.
- Giới hạn: một máy, một instance, một render/DPI; bài thử chỉ có trang cảm ứng, không thao tác trong game. WinEvent xác nhận sự kiện rất ngắn nhưng không cung cấp thời lượng dưới một tick chính xác. Không dùng việc không đổi cursor/foreground để suy ra không giữ capture hoặc không gián đoạn toàn desktop.
- Đề nghị review với gate giữ nguyên: chỉ mở lại đánh giá backend nếu có giao diện **được hỗ trợ** cho cả điều khiển và hủy cử chỉ, đồng thời vượt phép thử thu chuột và vật lý. MEMUC tap-only chỉ là một thay đổi phạm vi cần chủ dự án quyết định riêng, không phải cách chốt M4 hiện tại.
- **Kết luận: NOT ACCEPTED. Dừng ở M4.2, không triển khai M5.**
