# P5.4 — Simplify & Clean Code

**Refactor: PASS. Regression: 153 PASS. MEmu smoke miễn phí: PASS. Đánh trận thật sau refactor: NOT VERIFIED (0 lượt tìm trận).**

Baseline `835e75a`; source gồm `5c8e720` và `56a282d`. Không thay đội hình, tài nguyên, cấu hình MEmu, độ phân giải hoặc backend. Không thêm dependency, framework, thread hay runner production. Thư mục untracked Rust/benchmark có sẵn giữ nguyên.

## A. Luồng và cấu trúc

Trước: `features/attack.py` vừa điều phối màn hình vừa chọn thưởng, thả quân và xác minh. Sau: `attack.py` giữ duy nhất object trạng thái trận, đọc frame → đợi thao tác cũ nếu có → xử lý thưởng/phục hồi → điều phối theo màn đã xác minh. `features/deploy.py` xử lý đội hình và thả; `features/reward.py` xử lý popup trận và xác minh quân sự kiện mới. Hai module dùng lại object hiện có, không có lớp hoặc bộ trạng thái phụ. Reset trận gom tại một chỗ; nhánh Next vẫn bảo toàn bộ đếm lượt tìm liên tiếp.

- Nhận diện màn, thanh quân, OCR TXT, mẫu ảnh: `vision/screen.py`, `vision/OCR_Clash_Bot.py`. Giữ một Screen vì các bộ đọc dùng chung frame và catalog; không tạo lớp bọc AttackBar chỉ để đạt LOC.
- Thả quân/Hero và xác minh: `features/deploy.py`. Điểm Rage và mặt nạ ONNX: `vision/deployment.py`; danh sách đã thử và danh sách đã xác minh tách riêng.
- Chọn thưởng: `features/reward.py` (luồng), `vision/screen.py` (nhận diện). Popup ở làng và Return Home: `features/attack.py`.
- Tìm MEmu và xác minh cửa sổ: `device/memu.py`, `device/window.py`; chụp BitBlt `device/capture.py`; gửi thao tác guest `device/input.py`.
- Start/Pause/Resume/Stop: `main.py`, `core/loop.py`, `core/lifecycle.py`.

## B. LOC production

| File | Trước | Sau | Chênh lệch |
|---|---:|---:|---:|
| features/attack.py | 582 | 257 | −325 |
| features/deploy.py | 0 | 250 | +250 |
| features/reward.py | 0 | 98 | +98 |
| vision/screen.py | 500 | 489 | −11 |
| vision/deployment.py | 121 | 113 | −8 |
| device/input.py | 246 | 247 | +1 |
| main.py | 164 | 168 | +4 |
| **Tổng Python production** | **3489** | **3498** | **+9 (+0,26%)** |

Không tính test/report. `step()` 239 → 99 dòng; `_deploy()` 196 dòng được tách thành `deploy()` 49 dòng, `deploy_card()` 97 dòng và các bước nhỏ cho loot, zoom, quét cuối. Không tuyên bố tổng LOC giảm.

## C. Audit Ponytail FULL và phần đã bỏ

- **delete:** bỏ bộ đếm `skipped` không có nơi đọc và reset trùng; giữ giới hạn Find/Next đang dùng.
- **delete:** không nạp mẫu kho tài nguyên chưa có nơi gọi; chỉ chuẩn bị mẫu Collector khi có model đánh. Không xóa asset. Không lấy lại ảnh hoặc chuyển màu thêm trong một vòng.
- **delete:** bỏ đọc chiều rộng thanh đếm ngược chỉ dùng log. Điều kiện xác minh popup/timeout giữ nguyên. Bỏ alias Screen chỉ có test gọi; test nay gọi trực tiếp hàm hình học.
- **stdlib:** tap không còn tạo file kết quả tạm vốn bị bỏ; dùng đường output tạm cũ khi thực sự cần đọc kết quả, ví dụ truy vấn touchscreen. Giữ nguyên kiểm tra pinned instance, HWND, kích thước, cancel, và việc từ chối mouse capture.
- **shrink:** không hardcode 4 Rage. Chọn từng điểm chưa thử bên trong vùng ONNX dọc hướng tiến quân, với khoảng cách ưu tiên; chỉ tính Rage đã thả khi OCR giảm đúng. Không đổi chiến thuật một cạnh.
- DebugLog tắt mặc định, bật bằng `--debug-log`. DebugLogImg tắt nếu không có `--evidence-dir`; có thư mục thì ghi crop theo trận. Khi tắt không xử lý/encode ảnh debug. Lỗi ghi không dừng bot.
- Giữ backend Win32 cũ còn regression/đối chiếu, không nối vào đường guest production. Không nới kiểm tra Device hoặc thêm cache để chạy nhẹ giả tạo.

Tham khảo MyBot PHMOD local: `AttackCycle.au3`/AttackCycle, `Other/IsPage.au3`/IsMainPage và IsAttackPage, `GetAttackBar.au3`/GetAttackBar, `Troops/SelectDropTroop.au3`, `Troops/CheckHeroesHealth.au3`, `ReturnHome.au3`, `Other/SetLog.au3` và `SaveDebugImage.au3`. Áp dụng cách tách luồng, xác minh màn trước thao tác và ghi crop nhỏ, không port AutoIt.

## D. Regression

153/153 trên Windows/Python 3.12 x64. Replay qua test: P5.2 trận 07 slot trống; P5.3 trận 08 Ram Rider x6; P5.3.1 Balloon x0 và Warden đổi vị trí; P5.3.2 trận 05–07 Warden và trận 08 HUD. Replay riêng ảnh P5.3 trận 07: Gold fallback chọn (431,352). Giữ regression Home event, Chest, reward, trận chưa đủ bằng chứng, UNKNOWN chờ thụ động và tránh gửi lại động tác. Hai regression thêm: DebugLogImg OFF không gọi writer; Rage chỉ được ghi nhận khi số lượng giảm, không dùng lại điểm đã thử.

P5.3.3 trận 04 và 10: regression mặt nạ hẹp và timeout pinned hiện có đều qua. Không có scout frame/mặt nạ gốc trận 04 hoặc tái hiện timeout live trận 10; báo NOT VERIFIED cho replay đúng hai tình huống này và cho sửa Rage/MEMUC trên trận thật.

## E. MEmu thật và benchmark

MEmu index 2, BitBlt 860×732 DPI 96. Lần đầu render bị thu nhỏ, bot từ chối capture thay vì ép focus. Khi cửa sổ hiện lại: bắt đầu ở background, nhận HOME, mở Battle Menu bằng MEMUC, rồi quay về HOME bằng Android Back qua MEMUC. Foreground không đổi ở cả hai thao tác; kiểm tra mouse capture của guest không báo lỗi. Không dùng chuột/bàn phím Windows. Mở menu 1,39 s; quay lại và xác minh HOME 0,95 s (gồm frame xác minh).

Dùng `run.bat --observe --debug-log --evidence-dir <thư_mục>` kiểm tra S → P → R → T → Q: 37 vòng, 0 lỗi, dừng và thoát đúng. Chạy `run.bat --observe` với cả hai tắt: 20 vòng, 0 lỗi, không có log DEBUG. Từ frame HOME thật, xác minh DebugLogImg bật ghi crop và khi tắt không gọi writer. Không đẩy log, ảnh cá nhân hoặc crop thử lên Git.

- Cùng máy, xen kẽ hai phiên bản trên cùng ảnh thật đã lưu; n=6 lần tạo Screen không ONNX: trung vị 98,23 → 40,73 ms. n=50 lần đọc Vision mỗi bản: 28,87 → 28,39 ms. Không suy ra FPS trận thật từ ảnh tĩnh.
- Smoke MEmu bản mới, n=37 khi bật DebugLog: capture trung vị 4,20 ms, max 8,53 ms; vòng xử lý trung vị 31 ms, max 109 ms. Chưa đo đối chứng capture/loop, RAM/CPU hoặc chi phí ghi ảnh theo trận. Không tuyên bố cải thiện các phần đó.

Khi được cấp lượt mới, runner thật vẫn là `run.bat --attack --model "<deploy_zone.onnx>" --max-battles <lượt_đã_duyệt>` với `AUTOCLASH_MEMU_INDEX=2`. P5.4 chưa chạy lệnh đánh và chưa nghiệm thu 10 trận.

## Live follow-up

See [the 2026-12-17 live batch](live/validation_report.md): 3/10 searches, 2 PASS, 1 INTERRUPTED.
