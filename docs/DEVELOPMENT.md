# Hướng dẫn sửa code

Đọc [AGENTS.md](../AGENTS.md) và [kiến trúc](ARCHITECTURE.md). Dùng cách sửa ít nhất giải quyết nguyên nhân, tránh đổi hành vi ở chức năng khác.

| Muốn sửa | File và điểm bắt đầu |
| --- | --- |
| Cấu hình/điểm vào | [`main.py`](../main.py) `main()`; [`system/config.py`](../system/config.py) `Config.from_env()`; [`run.bat`](../run.bat) |
| Main loop/Pause/Stop | [`core/loop.py`](../core/loop.py) `run_once()`, `run_loop()`; [`core/lifecycle.py`](../core/lifecycle.py) `Lifecycle`; [`state/session.py`](../state/session.py) `Session` |
| Kết nối, mất HWND | [`device/memu.py`](../device/memu.py) `Device.check()`, `list_instances()`; [`device/window.py`](../device/window.py) `Windows.resolve()`, `Windows.validate()` |
| Chụp ảnh | [`device/capture.py`](../device/capture.py) `Capture.prepare()`, `grab()`, `close()`; điểm bắt `EmptyFrameError` ở `main.py` |
| Input MEmu | [`device/input.py`](../device/input.py) `GuestInput.click()`, `zoom_out()`, `_guest()`; giữ callback hủy và kiểm tra capture |
| OCR glyph/ROI | [`vision/OCR_Clash_Bot.py`](../vision/OCR_Clash_Bot.py) `AutoItOcr.read()`, `profile()`; [`vision/ocr_regions.py`](../vision/ocr_regions.py) `read_region()`; [`assets/OcrSamples/`](../assets/OcrSamples) |
| OCR tài nguyên HOME, popup Max | [`features/storage.py`](../features/storage.py) `StorageScan.step()`; [`vision/screen.py`](../vision/screen.py) `Screen.home_resources()`, `storage_capacity()` |
| Nhận diện cảnh | [`vision/screen.py`](../vision/screen.py) `Screen.read()`, `locate()`, `MARKS`; xác nhận trên frame thực tế có đủ các mốc UI |
| Hero / số lượng thẻ | `Screen.deck()`, `hero_health()`, `troop_count()`, `remaining_cards()`; [`features/deploy.py`](../features/deploy.py) `deploy_card()`, `scan_army()` |
| Điểm Rage | [`vision/deployment.py`](../vision/deployment.py) `plan_deployment()`, `rage_line()`, `spread_spell_point()`; đối chiếu mặt nạ và điểm thực tế |
| Quà/quân sự kiện | [`features/reward.py`](../features/reward.py) `handle_reward()`, `confirm_event_troop()`; `Screen.reward_target()`, `event_slots()` |
| Timeout/hồi phục ở trận | [`features/attack.py`](../features/attack.py) `Attack.step()`, `_wait_for_action()`, `_wait_for_battle_screen()` |
| Debug | [`system/logger.py`](../system/logger.py) `configure()`; `--debug-log` để tăng log, `--evidence-dir` để bật ảnh, `Screen.evidence()` để lưu vùng ảnh cần thiết |

## Thêm template hoặc chữ số

1. Dùng frame thật mới, xác định đúng trạng thái, độ phân giải và vị trí cần dò. Cắt vừa đủ vùng nhận dạng, loại tên người chơi và thông tin tài khoản. Dùng template từ thư mục tương ứng trong [`assets/templates/`](../assets/templates); chỉ đổi threshold khi thấy ảnh dương và ảnh dễ nhận nhầm. Nếu dùng ImgXML, chọn đúng PNG đã giải mã từ kho MyBot local được phép dùng, dưới `assets/imgxml/Attack/Home Village/AttackBar/`. Danh sách và fallback nằm ở `IMGXML_CARDS`; không commit nguyên bộ reference.
2. Khi sai số, đối chiếu ảnh gốc, ROI, glyph và profile đang chọn. Xem định dạng TXT qua `AutoItOcr._load()` và file hiện có. Chỉ bổ sung glyph từ ảnh thật nếu cắt ROI/định dạng profile vẫn chưa giải quyết được. Không nới ngưỡng để ép ra số hoặc suy số 0 khi nhận diện thất bại.
3. Ghi ngắn phạm vi tọa độ/threshold: màn nào, vùng nào, kích thước 860×732, căn cứ thay đổi (nếu có). Dùng docstring tiếng Việt để nói điều kiện, dữ liệu trả về, ngoại lệ và thao tác gửi vào game; không chép lại từng dòng.

## Xác minh sau thay đổi

- `git status` trước khi sửa, `git diff --check` và rà diff trước khi bàn giao. Không cộng thay đổi không liên quan vào commit.
- Chạy đúng chế độ qua `run.bat` trên MEmu thật. Với OCR tài nguyên thì chạy `--storage` tại HOME; không Find, không mua/nâng cấp/tiêu Gems. Đối chiếu độc lập số nhìn thấy trên game với OCR từng mẫu. Chụp mới khi xác nhận kết quả sau sửa.
- Để điều tra lỗi, xem dòng log quanh chuyển cảnh và hành động đang chờ xác minh; so crop trước/sau, số OCR, HWND, thời điểm và commit đã chạy. Giữ ảnh lỗi thật để replay; kết quả replay không thay kiểm thử thật. Khi đo hiệu năng, ghi cỡ mẫu, median/P95/max và điều kiện foreground/background.
- Các bài test Python cũ trong [`tests/`](../tests) là di sản kỹ thuật; không dựa vào chúng để nghiệm thu tính năng mới và không tạo thêm mock. Nghiệm thu liên quan tới input cần kiểm tra không chiếm chuột hoặc ép focus và ghi riêng phần chưa quan sát.
- Báo cáo/ảnh an toàn đặt cùng [`docs/evidence/`](evidence). Chỉ commit crop cần thiết và CSV đã bỏ dữ liệu thật không liên quan; không commit file model, ảnh desktop, toàn màn game, log thô hoặc dữ liệu tài khoản.
