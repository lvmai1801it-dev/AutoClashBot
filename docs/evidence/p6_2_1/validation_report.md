# P6.2.1: Search Only chạy nền trên MEmu

**PASS: 10 đối thủ liên tiếp trên MEmu thật chạy nền; 30/30 giá trị đúng khi đối chiếu bằng mắt.**
Windows, Python, instance 2, render 860×732; 17/12/2026 ICT. Baseline `5cc254e`; source live là baseline cộng đúng bản sửa `features/attack.py` có SHA-256 `e9ac859353ee7571e03b8268c30295b2d9077af30818bb2bc30f86285b16d192`. Không đổi source, không khởi động lại hoặc can thiệp giữa phiên.

## Kiểm thử thực tế

- Trước khi dùng Gold: chụp HOME → [mở Battle Menu](free_menu.png) → [Back về HOME](free_home.png), frame 1 → 4 → 6, bằng BitBlt và GuestInput hiện có. Giữ cửa sổ đang phủ MEmu, không đổi focus người dùng.
- Dùng trực tiếp `run.bat --search-only --max-battles 10 --auto-start --debug-log --evidence-dir <thư mục>`. **1 Find + 9 Next**, đủ 10/10 đối thủ khác nhau; không bấm tìm lượt 11, không thả quân/Hero/Spell, không nạp ONNX hoặc dò collector, không dùng Gem.
- Production quan sát 550/550 mẫu background có 25/25 điểm phủ, gồm biên và góc của render. Không ghi nhận mouse capture hay di chuyển chuột; không nhập bàn phím vật lý. Khoảng cách mẫu lớn nhất 121,000 ms; đây là phép lấy mẫu Win32, không phải dấu vết liên tục từng sự kiện. [CSV focus](search_focus.csv) và [timeline](timeline.csv) có timestamp để đối chiếu từng Find/Next.
- Tự End Battle → [HOME](home_returned.png) → cập nhật current rồi dừng, exit 0. Cùng Session `2ab1b1c6` với [HOME đầu phiên](home_initial.png); 3 popup Max chỉ mở đầu phiên, về làng có `pending=[]`.
- Tổng phiên 55,165 giây (từ log khởi động tới Stop/Quit); 48,088 giây từ lần Find đến đóng chương trình. 10 lần đọc lại để xác minh khung hình, 0 recovery, 0 mẫu mất điều kiện focus/che, 0 input thất bại và 0 lỗi runtime.

## OCR từng đối thủ

Số đối chứng đọc bằng mắt từ ảnh HUD thật; các crop số riêng và ảnh debug dùng cùng frame. Không lưu tên người chơi, thông tin account hoặc ảnh desktop. Không dùng ảnh lịch sử thay cho bài live.

| # | Gold game / OCR | Elixir game / OCR | Dark game / OCR | Frame | Kết quả |
| --- | ---: | ---: | ---: | ---: | --- |
| 01 | 410.285 / 410.285 | 444.808 / 444.808 | 8.378 / 8.378 | 46 | [PASS](opponent_01/resources.png) |
| 02 | 919.044 / 919.044 | 973.328 / 973.328 | 9.825 / 9.825 | 95 | [PASS](opponent_02/resources.png) |
| 03 | 2.167.571 / 2.167.571 | 1.265.446 / 1.265.446 | 14.089 / 14.089 | 110 | [PASS](opponent_03/resources.png) |
| 04 | 488.279 / 488.279 | 217.290 / 217.290 | 6.473 / 6.473 | 157 | [PASS](opponent_04/resources.png) |
| 05 | 617.109 / 617.109 | 601.359 / 601.359 | 6.440 / 6.440 | 177 | [PASS](opponent_05/resources.png) |
| 06 | 1.737.217 / 1.737.217 | 749.822 / 749.822 | 11.358 / 11.358 | 225 | [PASS](opponent_06/resources.png) |
| 07 | 1.290.175 / 1.290.175 | 584.066 / 584.066 | 5.473 / 5.473 | 245 | [PASS](opponent_07/resources.png) |
| 08 | 970.331 / 970.331 | 695.901 / 695.901 | 13.466 / 13.466 | 290 | [PASS](opponent_08/resources.png) |
| 09 | 902.890 / 902.890 | 657.858 / 657.858 | 8.894 / 8.894 | 309 | [PASS](opponent_09/resources.png) |
| 10 | 734.591 / 734.591 | 285.436 / 285.436 | 5.813 / 5.813 | 359 | [PASS](opponent_10/resources.png) |


10/10 mỗi loại, 30/30 tổng. Kết quả cuối: `searches_started=10 opponents_seen=10 ocr_verified=10 ocr_unreadable=0 deployment=0 ocr_result=VERIFIED`.
[Kết quả CSV](results.csv).

## Benchmark cùng cách đo P6.2

| Metric | n | P6.2 median (ms) | P6.2.1 median (ms) | P95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| capture_ms | 10 | 4,158 | 3,218 | 5,186 | 5,557 |
| screen_detection_ms | 10 | 23,604 | 26,159 | 36,425 | 37,379 |
| loot_total_ms | 10 | 11,774 | 11,590 | 18,615 | 19,106 |
| gold_ocr_ms | 10 | 3,460 | 4,344 | 6,441 | 6,560 |
| elixir_ocr_ms | 10 | 3,566 | 3,378 | 6,990 | 7,827 |
| dark_ocr_ms | 10 | 3,074 | 2,495 | 4,854 | 5,587 |
| next_to_clear_hud_ms | 9 | 3.391,000 | 5.984,000 | 6.481,200 | 6.500,000 |


[Benchmark CSV](benchmark.csv). Các chỉ số capture/detection/OCR đo trên frame chốt từng đối thủ. Next gồm thời gian tải và tan mây, hai đợt có đối thủ và tải máy khác nhau; không suy ra hồi quy tốc độ từ chênh lệch một đợt.

## Nguyên nhân, thay đổi và Ponytail audit

- P6.2 trước đó không thiếu bằng chứng độ chính xác; thiếu bằng chứng Find/Next chạy nền vì MEmu ở foreground toàn bộ lượt có phí. P6.2.1 khắc phục bằng cách kiểm tra HOME/Menu/Back và mức che phủ trước Find, không sửa backend.
- Trước đây tổng số bản đồ đã thấy gồm cả OCR hết hạn nhưng không tách số verified. `features/attack.py` thêm một bộ đếm chỉ tăng khi ổn định; số unreadable suy ra từ số bản đồ trừ verified. Hạn mức Find/Next và chống trùng không đổi. Trạng thái `ocr_result` không tự xác nhận độ đúng theo mắt hay điều kiện chạy nền.
- Giữ BitBlt, MEMUC guest, luồng capture, dấu bản đồ, bộ lọc HUD/mây/Gold, mẫu ImgXML/OCR, cache Max và evidence sẵn có. Không thêm module production, dependency, mock, retry, thread, benchmark framework, logic click mới hoặc runtime Rust. Chỉ thay 1 file Python (+9/−4); còn lại là tài liệu và bằng chứng.
- Đợt này chỉ gặp giao diện Normal, không có UNREADABLE tự nhiên, phục hồi HWND, lỗi input hay vào trận bất ngờ để xác minh các nhánh đó bằng live. Không cố tình tạo lỗi hoặc tìm đối thủ thêm sau khi hết hạn mức.
