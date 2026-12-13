# AutoClashBot M4.3: Nghiệm thu Input theo tiêu chí mới

**M4.3 chưa nghiệm thu; input production vẫn khóa.** Bài Android và hồi quy đạt. Các ca chuột thật đều có ít nhất một lượt đạt, nhưng ở ca bôi đen có thêm một cặp nhấn/thả thô không ghép được với ô chữ trong lượt đầu. Chưa xác định đó là thao tác ngoài ô hay thao tác bị mất. Dừng đo xác minh riêng theo yêu cầu của chủ dự án; không biến phép đo bị bỏ qua thành PASS.

- Baseline thử trên Windows: `95bbc1f0d788dc8e368e37705650209d9fa49a75`, khớp GitHub main và working tree sạch khi bắt đầu. Đối chiếu [M4](M4_Input_Controller_Report.md), [M4.1](M4_1_Input_Reliability_Report.md), [M4.2](M4_2_Mouse_Capture_Report.md).
- Windows 10 Pro 19045.6466, Python 3.12.10 x64, MEmu 9.5.6.1 / Android 9. Instance 2 / PID 18260; main `0xD0A12`, render Qt `0x20BD6`, client 860×732, DPI 96. Đây là số quan sát, không hardcode vào production.
- **REAL:** Windows, MEmu hoặc chuột của người dùng thật. **MOCK:** unit test với đối tượng giả. **INJECTED:** dùng công cụ gửi tín hiệu/lệnh riêng để kiểm thử, không thay chuột thật. **BLOCKED:** chưa đủ bằng chứng. **FAIL:** thử nhưng không đạt.

## Quyết định về capture và MyBot

Chủ dự án chấp nhận Qt có `hwndCapture` **trong** khoảng DOWN–UP. Không bỏ yêu cầu không di chuyển con trỏ, không đổi foreground, không mất thao tác chuột thật, không giữ capture hoặc kẹt nhấn sau UP, tọa độ đúng và hủy an toàn. Không ADB, không backend mới.

Đọc `Click.au3`, `ClickDrag.au3`, `Android.au3`, `AndroidMEmu.au3`, `MBR Global Variables.au3` của MyBot PHMOD v16.9. MyBot tìm `subWin` rồi chọn cửa sổ cha. ClickMode 0 gọi `ControlClick`, nhánh Send/Post có DOWN/UP riêng; delay mặc định 5/10 ms cộng nửa additional 10 ms thành 10/15 ms ở nhánh đó, không phải thời gian giữ của `ControlClick`. Nhánh kéo phát MOVE riêng qua Windows messages. Giữ `SendMessageTimeoutW` với timeout 70 ms/message, callback hủy, xác minh lại đúng HWND và một UP cleanup; đích trùng Render HWND nên không cần offset desktop. Không chạy MyBot/AutoIt trong production.

| Hold đặt (ms) | Đối chứng M4.2 Send | Android trung bình M4.2 (ms) |
| ---: | ---: | ---: |
| 3 | 20/20 | 4,960 |
| 5 | 20/20 | 5,695 |
| 10 | 20/20 | 10,260 |
| 15 | Không có mẫu cũ; không đo thêm vì không thể ngắn hơn ứng viên 3 ms | — |
| 20 | 20/20 | 19,885 |
| 40 | 20/20 | 39,650 |

3 ms là mức ngắn nhất trong danh sách, được kiểm lại với 100 click theo đường `InputController.click()`. Thời gian DOWN–UP phía Android trung bình **5,279 ms** (tối đa 10,100 ms), không đồng nhất với thông số host. Không rút ngắn để tránh quan sát capture. **Chọn 3 ms làm ứng viên** dựa trên độ chính xác và latency; **production giữ 40 ms** vì chưa chốt tiêu chí chuột thật.

## Benchmark nghiệm thu trên Android (REAL)

Trang Chrome Android cục bộ có dấu màu, xác minh bằng BitBlt trước mỗi lượt, chỉ có bề mặt thử; không thao tác game. Phản hồi dùng Pointer Events `isTrusted`, kiểm đủ DOWN/UP, 200 điểm MOVE của 20 swipe theo đúng thứ tự, và sai số Euclid trong client. Dùng `perf_counter_ns`, percentile nearest rank. Thao tác từ lúc gọi primitive đến khi trả kết quả, gồm chi phí lấy mẫu; ảnh phản hồi tính đến frame đầu tiên quan sát đèn đổi màu sau DOWN. Chỉ so thời gian hữu ích trong bài này, không tuyên bố tăng tốc 100×.

| Nhóm | Đúng / tổng | Mất / trùng | Sai lệch lớn nhất | Capture sau API UP / sau hoàn tất | Dịch cursor / đổi focus |
| --- | ---: | ---: | ---: | ---: | ---: |
| Click ứng viên 3 ms | 100/100 | 0 / 0 | 0,694 px | 0 / 0 | 0 / 0 |
| Long press 600 ms | 10/10 | 0 / 0 | 0,694 px | 0 / 0 | 0 / 0 |
| Swipe 300 ms | 20/20 | 0 / 0 | 0,897 px | 0 / 0 | 0 / 0 |

130/130 thấy đúng cặp WinEvent capture START/END, nhưng không thấy capture còn lại ở snapshot ngay sau UP hoặc sau hoàn tất. Clip rect không đổi. Một click đã nhận DOWN/UP và đúng tọa độ nhưng công cụ không thấy chuyển màu đúng lượt, nên bảng latency ảnh click báo n=99, không nội suy mẫu thứ 100.

| Chỉ số latency (ms) | n | AVG | P50 | P95 | P99 | MAX |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Click / thao tác | 100 | 8,214 | 8,106 | 9,612 | 10,559 | 20,898 |
| Click / ảnh phản hồi | 99 | 46,546 | 47,983 | 59,965 | 71,228 | 71,228 |
| Click / API DOWN | 100 | 0,231 | 0,211 | 0,313 | 0,627 | 0,688 |
| Click / API UP | 100 | 0,615 | 0,588 | 0,749 | 1,038 | 1,093 |
| Nhấn giữ / thao tác | 10 | 604,960 | 604,969 | 606,257 | 606,257 | 606,257 |
| Nhấn giữ / ảnh phản hồi | 10 | 50,931 | 51,551 | 52,667 | 52,667 | 52,667 |
| Nhấn giữ / API DOWN | 10 | 0,213 | 0,202 | 0,251 | 0,251 | 0,251 |
| Nhấn giữ / API UP | 10 | 0,620 | 0,610 | 0,779 | 0,779 | 0,779 |
| Vuốt / thao tác | 20 | 305,383 | 305,231 | 306,533 | 307,705 | 307,705 |
| Vuốt / ảnh phản hồi | 20 | 60,255 | 58,908 | 65,286 | 69,528 | 69,528 |
| Vuốt / API MOVE | 200 | 0,270 | 0,230 | 0,459 | 0,757 | 1,266 |
| Vuốt / API DOWN | 20 | 0,224 | 0,220 | 0,260 | 0,316 | 0,316 |
| Vuốt / API UP | 20 | 0,661 | 0,640 | 0,977 | 1,293 | 1,293 |

## Bốn ca chuột thật

Người dùng tự thao tác. Harness Tk tạm có nút riêng từng ca, hướng dẫn tiếng Việt, đếm ngược, đếm thao tác và chuyển từ đối chứng sang lượt MEmu khi đủ bằng chứng. Đối chiếu cạnh nút vật lý qua Windows Raw Input **chỉ trong lúc chính cửa sổ thử có foreground**, với sự kiện nút/drag/vùng chọn của widget tương ứng. Không hook chuột/bàn phím toàn cục, không di chuyển con trỏ thay người dùng, không thu văn bản do người dùng nhập. MEmu nhận gesture trên trang thử; kiểm tra chồng thời gian, Android DOWN/UP, chuột vật lý, focus và capture sau UP.

| Ca | Chuột thật → widget trong lượt so sánh | Chồng thời gian và Android | Đánh giá |
| --- | --- | --- | --- |
| REAL-02. Click liên tục | 11 DOWN + 11 UP thô, widget nhận đủ và ghi 11 click; đối chứng 5/5 click | 5 lần trùng, Android 5/5 | REAL PASS trong thử nghiệm |
| REAL-04. Bôi đen | Lượt đầu Raw Input ghi 2 DOWN/2 UP, ô chữ ghi 1/1 và giữ vùng chọn. Lượt tiếp theo 1 DOWN/1 UP khớp 1/1 và vùng chọn đúng. | Mỗi lượt có MOVE khi chồng thời gian; Android 1/1 mỗi lượt. | **BLOCKED để chốt**: lượt sau đạt; nguồn của cặp dư ở lượt đầu chưa được xác định. |
| REAL-05. Giữ chuột khi MEmu giữ | Raw Input 1 DOWN/1 UP, ô thử ghi đủ 1/1; giữ vật lý ít nhất 700 ms | 1 lần chồng thời gian, Android nhận long press 1/1 | REAL PASS trong thử nghiệm |
| REAL-06. Kéo thả khi MEmu vuốt | Raw Input 1 DOWN/1 UP, canvas ghi đủ 1/1 và thả ô đúng vùng; ghi 190 MOVE vật lý | Có MOVE cùng lúc vuốt; Android nhận vuốt 1/1 | REAL PASS trong thử nghiệm |

Không quan sát đổi foreground ngoài ý muốn hay capture tồn tại sau UP trong các lượt trên. Với ca 04, lượt đầu không phân biệt được cặp thô dư có bắt đầu trong ô chữ hay không, nên không kết luận MEmu làm mất thao tác. Chuẩn bị phép đo có lọc theo ô chữ và timestamp; lượt đo xác minh không hoàn tất và không dùng làm chứng cứ. Chủ dự án yêu cầu bỏ qua lượt đo này; yêu cầu đó không được diễn giải thành thay đổi tiêu chí nghiệm thu.

## Hồi quy

**REAL + INJECTED, 8/8:** P/T/Q ghi vào console thử Windows; Ctrl+C dùng sự kiện thật của console. Giữ/vuốt 2 giây đều kết thúc sớm, Android nhận đúng một DOWN và một UP, UP trước PAUSED/STOPPING và đóng Device. Không thêm MOVE sau khi đọc lệnh, Resume không phát lại DOWN. P→R giữ session; T→S tạo session mới. Capture BitBlt đọc đúng dấu trang ở vòng đầu và sau tiếp tục, không sửa M3.1.

| Thao tác | Lệnh | Gửi → đọc (ms) | Đọc → UP (ms) | Gửi → PAUSED hoặc STOPPING (ms) | MOVE cuối so với đọc (ms) |
| --- | --- | ---: | ---: | ---: | ---: |
| Nhấn giữ | P | 11,007 | 0,789 | 12,176 | — |
| Nhấn giữ | T | 13,024 | 0,934 | 14,359 | — |
| Nhấn giữ | Q | 11,770 | 0,884 | 13,334 | — |
| Nhấn giữ | Ctrl+C | 0,441 | 1,260 | 1,859 | — |
| Vuốt | P | 7,998 | 0,851 | 9,845 | -21,137 |
| Vuốt | T | 10,002 | 0,982 | 11,524 | -21,252 |
| Vuốt | Q | 10,089 | 1,119 | 12,174 | -21,340 |
| Vuốt | Ctrl+C | 0,431 | 1,145 | 2,733 | -9,752 |

**MOCK / unit suite chạy trên Windows:** `py -3.12 -B -m unittest discover -s tests -v`: **78 PASS, 0 FAIL, 0 ERROR, 0 SKIP**. Giữ kiểm tra timeout không retry, UP đúng một lần, không gửi nhầm HWND, không che lỗi cleanup và không ảnh hưởng Capture/lifecycle.

## Ponytail Review và phạm vi

Chỉ thêm `docs/M4_3_Input_Final_Report.md` (**+88/−0**); **0 dòng production**, **0 dependency**. `_M4_INPUT_ACCEPTED = False` vẫn nguyên. Không đổi `InputController`, `CLICK_MS`, AutoIt runtime, Core, Device, Capture, Action Queue, thread hoặc framework. Console Start vẫn chỉ bắt đầu chụp.

Chỉ một máy/instance, DPI 96 và trang thử; kết luận không khái quát cho mọi ứng dụng Windows, cấu hình giả lập hay gánh tải khác. Không sửa cấu hình hoặc restart MEmu; không ADB, không thao tác game. Không commit harness, log thô hoặc nội dung riêng. Dừng tại M4.3 để review, không triển khai M5.
