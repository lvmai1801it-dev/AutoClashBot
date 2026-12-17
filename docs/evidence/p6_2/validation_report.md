# P6.2 — Đối chiếu OCR đối thủ trên MEmu

**OCR và luồng Find/Next đạt mẫu; chưa nghiệm thu Find/Next chạy nền. Không push main.**
Source live `bb5717e9e4b1926abc6a69e7be479622479d7d2b`, baseline `91ee25d`.
Windows 10, Python, MEmu instance 2, BitBlt 860×732, MEMUC guest input, 17/12/2026 ICT.
Lệnh production: `run.bat --search-only --max-battles 10 --auto-start --debug-log --evidence-dir <thư_mục>`.
Không nạp ONNX, dò collector hay gọi deploy. Không kiểm thử bằng mock/unit test.

## Kết quả OCR

Game được đọc bằng mắt từ crop thật, không điền từ log OCR. Cả mười dùng giao diện Normal; Event ×2 chưa xuất hiện trong đợt nghiệm thu.

| # | Gold game / OCR | Elixir game / OCR | Dark game / OCR | Đối chiếu |
| --- | ---: | ---: | ---: | --- |
| 01 | 165.876 / 165.876 | 406.185 / 406.185 | 922 / 922 | [Đạt](opponent_01/resources.png) |
| 02 | 632.045 / 632.045 | 692.311 / 692.311 | 9.076 / 9.076 | [Đạt](opponent_02/resources.png) |
| 03 | 279.548 / 279.548 | 355.704 / 355.704 | 3.469 / 3.469 | [Đạt](opponent_03/resources.png) |
| 04 | 1.697.519 / 1.697.519 | 819.955 / 819.955 | 11.029 / 11.029 | [Đạt](opponent_04/resources.png) |
| 05 | 854.383 / 854.383 | 955.232 / 955.232 | 11.283 / 11.283 | [Đạt](opponent_05/resources.png) |
| 06 | 52.280 / 52.280 | 277.012 / 277.012 | 2.566 / 2.566 | [Đạt](opponent_06/resources.png) |
| 07 | 618.603 / 618.603 | 325.216 / 325.216 | 6.707 / 6.707 | [Đạt](opponent_07/resources.png) |
| 08 | 383.505 / 383.505 | 188.910 / 188.910 | 4.803 / 4.803 | [Đạt](opponent_08/resources.png) |
| 09 | 551.049 / 551.049 | 551.795 / 551.795 | 7.209 / 7.209 | [Đạt](opponent_09/resources.png) |
| 10 | 141.153 / 141.153 | 531.351 / 531.351 | 4.062 / 4.062 | [Đạt](opponent_10/resources.png) |

10/10 mỗi loại, tổng 30/30 giá trị; 0 chữ số sai trong kết quả cuối. 21 lần OCR ba ROI, gồm 11 lần lấy thêm frame để xác minh. Không đổi kết quả giữa source, không tính trùng. Production gửi 1 Find + 9 Next, tự End Battle và HOME, dừng đúng 10/10. 0 lần triển khai quân/Hero/Spell, 0 can thiệp thao tác trong đợt có phí, 0 restart MEmu/runner giữa đợt và 0 lỗi runtime trong phiên. [Kết quả CSV](results.csv) · [Timeline](timeline.csv).

## HOME, cache Max và chế độ hiển thị

| Trường hợp | Kết quả |
| --- | --- |
| Timeout HOME | Bài miễn phí `--attack --max-battles 0`: giữ [Battle Menu](free_menu.png) 11,047 giây, về HOME OCR lại trong cùng Session, mỗi Max chỉ mở 1 lần, không Search và không dừng do lỗi. [Ảnh HOME](timeout_home_refresh.png) · [Thời gian](home_timeout.txt). |
| HOME sau Search Only | Cùng Session của batch có hai lần cập nhật current; sau End, Max pending=[] và mỗi popup Max chỉ mở một lần. Đây là về từ trinh sát, không phải sau trận đánh. |
| Background Find/Next có phí | **Chưa đạt bằng chứng:** 193/193 mẫu foreground, 0 mẫu background, 0 mẫu mouse capture, 0 mẫu unknown, không ép focus. [CSV](search_focus.csv). |
| Thao tác miễn phí chạy nền | Sau khi MEmu tự mất focus, mở Battle Menu và Back về HOME đều thành công. 7/7 mẫu background, 25/25 điểm bị che mỗi mẫu, guard không báo mouse capture. [Menu](background_menu.png) · [HOME](background_home.png) · [CSV](free_background.csv). Không thay thế được Find/Next chạy nền. |

Đã hết ngân sách của đợt này. Không tự dùng lượt thứ 11. Event ×2, trạng thái mất HWND tự nhiên và trường hợp đang đánh ngoài dự kiến chưa được xác minh bằng tình huống live.

## Benchmark

| Phép đo | n | Median ms | P95 ms | Max ms |
| --- | ---: | ---: | ---: | ---: |
| Capture | 10 | 4,16 | 9,85 | 10,16 |
| Nhận diện màn hình | 10 | 23,60 | 30,71 | 32,26 |
| Gold OCR | 10 | 3,46 | 3,99 | 4,15 |
| Elixir OCR | 10 | 3,57 | 5,38 | 5,51 |
| Dark OCR | 10 | 3,07 | 3,71 | 3,96 |
| Tổng OCR | 10 | 11,77 | 14,27 | 14,63 |
| Next đến HUD đối thủ mới rõ | 9 | 3.391 | 6.284 | 6.953 |

[Benchmark CSV](benchmark.csv). OCR/capture lấy frame chốt từng đối thủ. Thời gian Next gồm guest input và game tải/mây tan tới frame đủ dấu hiệu, không phải thời gian OCR.

## Sửa lỗi và Ponytail audit

- Đồng hồ OCR HOME bắt đầu khi đọc frame HOME đầu tiên sau chuyển cảnh, tách khỏi thời hạn popup. Xóa probe khi đi khỏi HOME hoặc Resume, không xóa Max đã xác minh.
- Dùng lại `Attack._next`, pending action, `Screen.resources(enemy=True)`, OCR TXT và các template trinh sát. Next phải có nút End Battle, dấu hiệu HUD không bị mây phủ và phí Gold đã xác minh. Dấu bản đồ tạm giữ trong RAM để không đếm lại đối thủ; không lưu tên người chơi. ROI hẹp theo REKTBOT loại chữ số giả từ nền; thêm đúng một glyph Dark số 6 từ bản lưu thật trong Git Rust. Replay 10 crop thật lịch sử để chẩn đoán 27/30 với ROI cũ → 29/30 với ROI hẹp → 30/30 sau glyph; không tính replay vào nghiệm thu mới.
- MyBot PHMOD: `Search/GetResources.au3::GetResources`, `Search/VillageSearch.au3::_VillageSearch`, `Search/WaitForClouds.au3::WaitForClouds/_SearchEndBattleVisible`, `Read Text/getOcr.au3::getGoldVillageSearch/getElixirVillageSearch/getDarkElixirVillageSearch`, `Attack/ReturnHome.au3::ReturnHome`. REKTBOT: `source/vision/vision.py::_enemy_loot_regions/detect_loot`, `source/vision/autoit_ocr.py::read_loot`. Tái dùng mẫu UI ×2 và quy tắc icon/Gold đã lưu trong Git ở `3a3202b`, không đưa Rust runtime trở lại.
- Source: 4 module Python và 3 asset; +176/−24 dòng text (+152 ròng). Không module production mới, dependency, process OCR, thread, test runner hoặc framework. Auto Attack không đi qua nhánh Search Only; chưa chạy lại Battle thật theo phạm vi không triển khai.
