# P6.1 — Nghiệm thu OCR tài nguyên HOME

Baseline `4423d79`. Windows 10, Python 3.12 x64, MEmu instance 2, vùng game 860×732. Kiểm ngày 17/12/2026 ICT. Không chạy unit test, mock, ảnh giả, Find hoặc Battle. Thao tác game chỉ là Reload Game khi hết phiên và popup tài nguyên miễn phí.

| Tài nguyên | Hiện tại trên game / OCR | Max trên game / OCR |
| --- | ---: | ---: |
| Gold | 9.382.102 / 9.382.102 | 12.500.000 / 12.500.000 |
| Elixir | 9.941.911 / 9.941.911 | 13.000.000 / 13.000.000 |
| Dark Elixir | 160.000 / 160.000 | 160.000 / 160.000 |

- **HOME:** 10 frame mới, 30/30 số khớp ảnh đọc độc lập. Số không đổi tự nhiên trong cửa sổ đo; đây là một bộ giá trị trên một tài khoản, không phải 10 trường hợp khác nhau.
- **Max:** 4 chu kỳ production có ảnh, 12/12 Max khớp. Một chu kỳ nữa tắt DebugLogImg đọc cùng ba giá trị và về HOME, không có ảnh nên không tính vào 12 phép đo có đối chiếu. Không click nhầm.
- **Lifecycle:** Start, Pause khi Dark Max thật đang mở, Resume sau khoảng 14 giây, đọc và đóng popup không gửi lại nút mở. Stop bằng phím T khi phiên đang chạy, Start mới đọc lại đủ ba Max, Q đóng console; không restart MEmu.
- **Background:** trong chu kỳ có observer, 16/17 mẫu MEmu mất focus, 25/25 điểm kiểm tra bị che ở cả 17 mẫu; 16 mẫu liên tiếp ghi nhận con trỏ đổi vị trí, 0 mẫu mouse capture. Đây là mẫu điểm, không chứng minh mọi pixel hay mọi thời điểm. Bot không gọi API di chuyển chuột hoặc ép focus; dùng MEMUC guest input. Lần preflight ban đầu thấy focus đổi lúc quan sát, không quy nguyên nhân chỉ từ mẫu đó.
- **Lỗi môi trường:** hai lần discovery đầu bị MEMUC listvms quá hạn (preflight và một lần khởi động debug-off). Chưa bấm nút tài nguyên ở các lần lỗi; thử lại trên cùng instance đã chạy được. Không nâng timeout, không restart. Trạng thái startup gián đoạn vẫn có thể xảy ra.
- **Giới hạn:** chưa có tình huống live số 0, số đổi tự nhiên hoặc hiện tại vượt Max. Hàm không dùng Max để sửa hoặc chặn số hiện tại. Không nghiệm thu lại Battle vì ngoài phạm vi và không được Find.

[Ảnh 10 lần đọc](home_10_frames.png) · [4 chu kỳ Max](capacity_4_cycles.png) · [ROI và kết quả](home_resources_debug.png) · [Kết quả CSV](results.csv) · [Mẫu focus/chuột](focus.csv)

## Benchmark thật

| Phép đo | n | Median ms | P95 ms | Max ms |
| --- | ---: | ---: | ---: | ---: |
| Capture | 10 | 5,83 | 14,68 | 16,36 |
| Gold OCR | 10 | 4,36 | 8,49 | 10,87 |
| Elixir OCR | 10 | 3,72 | 5,17 | 5,60 |
| Dark OCR | 10 | 4,01 | 5,28 | 6,04 |
| Tổng OCR ba số | 10 | 12,18 | 18,66 | 21,57 |
| OCR Max + kiểm nhãn | 15 | 3,97 | 10,09 | 12,76 |
| Mở popup → đọc ổn định, không gồm lần Pause | 14 | 664 | 750 | 750 |
| DebugLogImg bật, 5 PNG trên cùng frame | 5 | 11,66 | xem CSV | 14,52 |
| DebugLogImg tắt, cùng frame | 5 | 0,0021 | xem CSV | 0,0033 |

[CSV benchmark đầy đủ](benchmark.csv). Đo DebugLogImg xen kẽ trên cùng một frame HOME thật, không gồm capture. Thời gian mở popup gồm thao tác guest và chờ đủ hai frame khớp; không tính thời gian đóng popup vào số đó.

## Cleanup và tài liệu

- Không có tệp Rust/Cargo/CI Rust được track trên main. Đã chuyển 263 tệp Cargo build trong `target/` sang kho lưu trữ cục bộ, không xóa dữ liệu. Giữ nguyên ba tệp báo cáo/benchmark Rust local chưa track và tất cả asset Python.
- `rust-migration` đã xóa đúng tên trên local và origin. SHA cuối remote `3a3202b690dbc01d5f75fdfe94ea8988a113e8cb`; tip local `0fc6d353d958f0808cbcab3ca85b53116af5e0a0`. Bundle đặt ngoài checkout, chứa cả hai tip và đầy đủ lịch sử, `git bundle verify` đạt; SHA-256 `5589f5b0bedc2df9def5074379bf18561f16c95a5ab6cf15882d4aceaa98fc1e`.
- Tài liệu first-party quản lý bằng Git: 25 → 19 Markdown, gồm báo cáo này; hợp nhất 11 file cũ vào README, hướng dẫn, kiến trúc và changelog. Tài liệu lịch sử còn truy cập theo commit gốc; ảnh và CSV cũ không xóa.
- AST Python production: 19/19 module, 22/22 lớp, 172/172 hàm/phương thức có docstring tiếng Việt (gồm hàm lồng); 0 thiếu. Baseline: 12/19 module, 5/22 lớp, 31/167 hàm. LOC Python logic (không tính trắng, comment riêng, docstring): 2.851 → 2.913; dòng docstring: 198 → 332.

## Ponytail audit

Dùng lại `--storage`, template Max, OCR TXT `coc-ms` có cache và guest input. Không thêm framework, dependency, model, database, thread hay module nghiệp vụ mới. Scan chỉ đọc HUD khi bắt đầu, đọc Max một lượt theo hàng xác minh, chờ đóng trước khi chuyển hàng và không so hiện tại với Max để suy đoán. Giữ chỉ số Builder/Lab/Pet đã có. Phần code ngoài OCR chỉ thêm docstring; AST sau khi bỏ docstring giữ nguyên.

Tham khảo MyBot PHMOD `VillageReport.au3` (đọc theo hàng HUD) và `getOcr.au3::getResourcesMainScreen` (glyph `coc-ms`); REKTBOT `vision/home_storage.py::_max_anchor, read_max` (xác minh Max theo hàng, xác nhận đóng trước hành động khác). Không sao chép ràng buộc hiện tại ≤ Max hay đường ADB. `vision/OCR_Clash_Bot.py::AutoItOcr.profile/read` nạp và tái dùng glyph; các ROI và tọa độ được đối chiếu trên MEmu thật.

**Kết luận:** đạt các phép đọc và luồng HOME đã nêu trên tài khoản này; không khẳng định chính xác cho số chưa xuất hiện hoặc mọi bố cục khác.
