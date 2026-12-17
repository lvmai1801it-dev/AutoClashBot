# P6.3: Lọc tài nguyên đối thủ

**PARTIAL:** 10 đối thủ liên tiếp, 30/30 số OCR khớp ảnh, AND 10/10 live, OR 10/10 trên đúng dữ liệu phiên. Có một mẫu chưa xác nhận background nên không đạt yêu cầu chạy nền toàn phiên. Người dùng chấp nhận kết quả để push nhánh review (17/12/2026, 16:53 ICT); không đổi trạng thái nghiệm thu kỹ thuật. Không đánh thật.

## Phiên MEmu thật

- Windows, instance 2, 860×732, 17/12/2026 ICT. Baseline `e728a64` cộng bản sửa bốn file Python; [SHA-256 source live](source.txt). Không đổi bản chạy hay ghép phiên.
- Trước Find: HOME → [Battle Menu](free_menu.png) → [HOME](free_home.png), frame 1 → 4 → 7; BitBlt và MEMUC guest không phí, cửa sổ phủ đã sẵn có.
- Lệnh: `run.bat --search-only --max-battles 10 --min-gold 500000 --min-elixir 500000 --min-dark 5000 --loot-mode and --auto-start --debug-log --evidence-dir <thư_mục>`.
- **1 Find + 9 Next** đúng giới hạn. Bốn REJECT liền (#02–#05) không chặn #06. Search Only cũng Next sau ACCEPT. Không deploy/Hero/Spell, Gem, ONNX hoặc dò collector.
- 531/532 mẫu production xác nhận background; 1 mẫu không xác nhận lúc 2026-12-17T16:47:10.736 trong chuyển cảnh sau Next #7. Bộ quan sát cũ không lưu HWND thô nên không phân biệt GetForegroundWindow trả 0 hay MEmu có focus ở đúng mẫu đó. Mọi mẫu vẫn phủ 25/25 điểm, gồm góc/biên; khoảng cách mẫu lớn nhất 151,000 ms. 0 mouse capture; 101 mẫu có con trỏ thay đổi, không có lời gọi điều khiển chuột desktop, không ép focus hoặc gửi bàn phím vật lý. [Focus CSV](search_focus.csv) · [Timeline](timeline.csv).
- Tự End Battle, về [HOME](home_returned.png), đọc current lần hai trong Session `3c78f5bb`. Max chỉ mở 3 popup [đầu phiên](home_initial.png), sau về log `pending=[]`. Exit 0, 0 runtime error, 0 recovery, 0 lỗi input, 10 lượt đọc thêm để xác minh. Tổng phiên 53,955 giây; từ Find đến đóng 45,944 giây.

Kiểm tra lại miễn phí lúc 16:49 với bộ quan sát ghi riêng HWND foreground: 6/6 mẫu xác nhận cửa sổ khác có focus, phủ 25/25, không mouse capture. Bài kiểm tra này xác minh công cụ chẩn đoán đã phân biệt được trạng thái, nhưng không thay kết quả phiên có phí và không suy ra nguyên nhân của mẫu cũ.

## Kết quả từng đối thủ

Gold ≥ 500.000, Elixir ≥ 500.000, Dark ≥ 5.000. Số đọc bằng mắt từ HUD rồi xác nhận trùng OCR; OR dùng chính `check_loot()` trên cùng dữ liệu đối chiếu với điều kiện tính độc lập. Không Find thêm để chạy OR.

| # | Gold game = OCR | Elixir game = OCR | Dark game = OCR | AND live | OR cùng dữ liệu | Lý do AND |
| --- | ---: | ---: | ---: | --- | --- | --- |
| [01](opponent_01/decision.png) | 527.103 | 530.311 | 7.446 | ACCEPT | ACCEPT | Đạt cả ba |
| [02](opponent_02/decision.png) | 360.786 | 288.566 | 4.763 | REJECT | REJECT | Dưới ngưỡng: Gold, Elixir, Dark |
| [03](opponent_03/decision.png) | 417.417 | 394.292 | 3.064 | REJECT | REJECT | Dưới ngưỡng: Gold, Elixir, Dark |
| [04](opponent_04/decision.png) | 202.795 | 187.197 | 7.554 | REJECT | ACCEPT | Dưới ngưỡng: Gold, Elixir |
| [05](opponent_05/decision.png) | 209.729 | 712.775 | 4.833 | REJECT | ACCEPT | Dưới ngưỡng: Gold, Dark |
| [06](opponent_06/decision.png) | 864.880 | 868.145 | 10.401 | ACCEPT | ACCEPT | Đạt cả ba |
| [07](opponent_07/decision.png) | 1.826.777 | 866.789 | 10.267 | ACCEPT | ACCEPT | Đạt cả ba |
| [08](opponent_08/decision.png) | 308.745 | 446.715 | 6.928 | REJECT | ACCEPT | Dưới ngưỡng: Gold, Elixir |
| [09](opponent_09/decision.png) | 53.032 | 159.896 | 1.225 | REJECT | REJECT | Dưới ngưỡng: Gold, Elixir, Dark |
| [10](opponent_10/decision.png) | 776.068 | 914.355 | 10.716 | ACCEPT | ACCEPT | Đạt cả ba |


AND: 4 ACCEPT, 6 REJECT. OR: 7 ACCEPT, 3 REJECT. OCR UNREADABLE: 0. Đối chiếu thêm trên chính 10 số liệu thật: đặt Gold bằng 0, tắt hết ngưỡng và đặt Gold đúng bằng ngưỡng đều cho kết quả dự kiến. Không tạo unit test, mock hoặc runner game mới. [CSV chi tiết](results.csv) lưu frame, thời gian và lý do quyết định. Frame game 860×732 đã che HUD danh tính; không lưu ảnh desktop hoặc log thô.

## Benchmark so với P6.2.1

| Metric | n | P6.2.1 median (ms) | P6.3 median (ms) | P95 (ms) | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| capture_ms | 10 | 3,218 | 4,556 | 8,236 | 8,898 |
| screen_detection_ms | 10 | 26,159 | 32,350 | 59,087 | 64,761 |
| loot_total_ms | 10 | 11,590 | 14,576 | 40,779 | 43,290 |
| gold_ocr_ms | 10 | 4,344 | 5,002 | 12,206 | 13,182 |
| elixir_ocr_ms | 10 | 3,378 | 4,026 | 17,476 | 18,059 |
| dark_ocr_ms | 10 | 2,495 | 4,152 | 11,724 | 12,274 |
| next_to_clear_hud_ms | 9 | 5.984,000 | 4.156,000 | 6.421,600 | 6.484,000 |


[Benchmark CSV](benchmark.csv). Capture/detection/OCR lấy frame quyết định. Next gồm tải game và mây. Mỗi đợt chỉ 10 đối thủ, không kết luận nguyên nhân chênh lệch từ một lần đo.

## Nguyên nhân và Ponytail audit

- Bộ lọc cũ đòi cả dict OCR giống nhau, chỉ dùng AND và chặn sau hai skip để tránh kẹt. Search Only có Next an toàn nhưng chưa dùng bộ lọc. Chuyển `check_loot()` thành hàm không trạng thái; dùng chung xác minh từng số ổn định, quản lý Find/Next và kiểm tra giao diện. Không biến None thành 0 hay dùng số lượt trước. Không coi REJECT hợp lệ là lỗi; OCR thiếu dữ kiện vẫn ghi UNREADABLE.
- Dùng lại Pending, dấu bản đồ, HUD/mây và phí Gold. Chỉ xác minh Next trên frame trinh sát mới, rõ và đã đổi bản đồ. Hết lượt thì thoát nếu mục tiêu không đủ điều kiện. Không thêm sleep hay threshold mới, không sửa capture, input, cache Max hoặc chiến thuật.
- Tham khảo MyBot v17.6 `CompareResources.au3`, `WaitForClouds.au3` và REKTBOT `source/vision/vision.py` (loot/ROI). Không thêm module, framework, dependency, thread hay Rust.
- Mã: `features/attack.py` 365→374; `features/deploy.py` 264→253; `main.py` 182→185; `vision/screen.py` 637→642. Tổng Python +71/−65 dòng. Cập nhật README, ARCHITECTURE và DEVELOPMENT.
- Chưa chạy live Auto Attack (gồm REJECT/UNREADABLE hết lượt và triển khai), OR như phiên riêng, Event ×2, UNREADABLE tự nhiên, timeout Next hay mất HWND. Lượt cuối phiên này là ACCEPT; thoát HOME được kiểm bằng Search Only. Không tăng ngân sách để tạo các tình huống đó.
