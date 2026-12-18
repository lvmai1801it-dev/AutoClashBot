# Hướng dẫn sửa code

Đọc [AGENTS.md](../AGENTS.md) và [kiến trúc](ARCHITECTURE.md). Dùng cách sửa ít nhất giải quyết nguyên nhân, tránh đổi hành vi ở chức năng khác.

| Muốn sửa | File và điểm bắt đầu |
| --- | --- |
| Cấu hình/điểm vào | [`main.py`](../main.py) `main()`; [`system/config.py`](../system/config.py) `Config.from_env()`; [`run.bat`](../run.bat) |
| Main loop/Pause/Stop | [`core/loop.py`](../core/loop.py) `run_once()`, `run_loop()`; [`core/lifecycle.py`](../core/lifecycle.py) `Lifecycle`; [`state/session.py`](../state/session.py) `Session` |
| Kết nối, mất HWND | [`device/memu.py`](../device/memu.py) `Device.check()`, `list_instances()`; [`device/window.py`](../device/window.py) `Windows.resolve()`, `Windows.validate()` |
| Chụp ảnh | [`device/capture.py`](../device/capture.py) `Capture.prepare()`, `grab()`, `close()`; điểm bắt `EmptyFrameError` và phục hồi nền ở `device/frame_source.py` |
| Input MEmu | [`device/input.py`](../device/input.py) `GuestInput.click()`, `zoom_out()`, `_guest()`; giữ callback hủy và kiểm tra capture |
| OCR glyph/ROI | [`vision/OCR_Clash_Bot.py`](../vision/OCR_Clash_Bot.py) `AutoItOcr.read()`, `profile()`; [`vision/ocr_regions.py`](../vision/ocr_regions.py) `read_builders()`, `read_lab_builder()`; [`assets/OcrSamples/`](../assets/OcrSamples) |
| OCR tài nguyên HOME, popup Max | [`features/storage.py`](../features/storage.py) `StorageScan.step()`; [`vision/screen.py`](../vision/screen.py) `Screen.home_resources()`, `storage_popups()`, `storage_capacity()`; `Session.resources` lưu số theo phiên |
| OCR đối thủ / Next an toàn | [`features/search.py`](../features/search.py) `search_step()`, `next_opponent()`, `check_loot()`; [`vision/scout.py`](../vision/scout.py), [`vision/resources.py`](../vision/resources.py) và [`vision/evidence.py`](../vision/evidence.py) |
| Nhận diện cảnh | [`vision/screen.py`](../vision/screen.py) `Screen.read()`, `locate()`, `MARKS`; xác nhận trên frame thực tế có đủ các mốc UI |
| Hero / số lượng thẻ | [`vision/army.py`](../vision/army.py) `deck()`, `hero_health()`, `troop_count()`, `remaining_cards()`, `find_slot()`; [`features/deploy_cards.py`](../features/deploy_cards.py) `deploy_card()`, `_read_count()`, `skip_card()`; [`features/deploy.py`](../features/deploy.py) `scan_army()` |
| Điểm Rage | [`vision/deployment.py`](../vision/deployment.py) `plan_deployment()`, `rage_line()`, `spread_spell_point()`; đối chiếu mặt nạ và điểm thực tế |
| Quà/quân sự kiện | [`features/reward.py`](../features/reward.py) `handle_reward()`, `confirm_event_troop()`; `Screen.reward_target()`, `event_slots()` |
| Timeout/hồi phục ở trận | [`features/attack.py`](../features/attack.py) `Attack.step()`, `_wait_for_action()`, `_wait_for_battle_screen()`; [`features/troop_batch.py`](../features/troop_batch.py) lifecycle batch READY→SENDING→SENT→VERIFYING và xác minh sau khi gửi xong |
| Input MEmu | [`device/input.py`](../device/input.py) `GuestInput.click()`, `click_batch()`, `zoom_out()`, `_guest()`; chuỗi evdev trong một lệnh guest, giữ callback hủy, kiểm tra capture và instance |
| Debug | [`system/logger.py`](../system/logger.py) `configure()`; `--debug-log` để tăng log, `--evidence-dir` để bật ảnh, `Screen.evidence()` để lưu vùng ảnh cần thiết |

## Thêm template hoặc chữ số

1. Dùng frame thật mới, xác định đúng trạng thái, độ phân giải và vị trí cần dò. Cắt vừa đủ vùng nhận dạng, loại tên người chơi và thông tin tài khoản. Dùng template từ thư mục tương ứng trong [`assets/templates/`](../assets/templates); chỉ đổi threshold khi thấy ảnh dương và ảnh dễ nhận nhầm. Nếu dùng ImgXML, chọn đúng PNG đã giải mã từ kho MyBot local được phép dùng, dưới `assets/imgxml/Attack/Home Village/AttackBar/`. Danh sách và fallback nằm ở `IMGXML_CARDS`; không commit nguyên bộ reference.
2. Khi sai số, đối chiếu ảnh gốc, ROI, glyph và profile đang chọn. Xem định dạng TXT qua `AutoItOcr._load()` và file hiện có. Chỉ bổ sung glyph từ ảnh thật nếu cắt ROI/định dạng profile vẫn chưa giải quyết được. Không nới ngưỡng để ép ra số hoặc suy số 0 khi nhận diện thất bại.
3. Ghi ngắn phạm vi tọa độ/threshold: màn nào, vùng nào, kích thước 860×732, căn cứ thay đổi (nếu có). Dùng docstring tiếng Việt để nói điều kiện, dữ liệu trả về, ngoại lệ và thao tác gửi vào game; không chép lại từng dòng.

## Luồng OCR HOME tích hợp

- Đọc và sửa ROI HOME ở `Screen.home_resources()` và `HOME_RESOURCE_ROIS`; không thêm bộ ROI thứ hai cho `Screen.resources(enemy=False)`. Gems và OCR loot đối thủ giữ đường riêng.
- `core/runtime.py` cấp cùng `StorageScan` cho phiên `--storage` hoặc `Attack`. Đọc/đóng popup dùng các pha trong `StorageScan.step()`; cờ hoàn tất mới cho phép gửi thao tác Battle. `Attack.step()` giao lại quyền đọc khi về HOME từ một màn rời làng đã xác minh, không vì popup Max vừa đóng.
- Hiện tại và Max cùng nằm trong `Session.resources`. Sau khi cập nhật mà giá trị không xác minh được, để `None`, không dùng số cũ như số mới. `left_home()` cho đọc lại số hiện tại nhưng giữ Max; `invalidate()` bỏ cả hai khi mất xác minh; Stop/Start tạo Session mới. Không xóa Max chỉ vì Pause/Resume.
- Timeout OCR HOME tính từ frame đầu tiên thực sự được đọc, không tính thời gian chờ màn chính mở sau Start. Khi đang đọc mà frame rời HOME, `suspend_ocr()` bỏ lượt đọc dở nhưng giữ trạng thái popup chờ và Max.
- Với log, tìm `[HOME] Resources updated` và các dòng `Mở Max` theo cùng session. DebugLog thêm kết quả OCR, thời gian chụp/đọc và danh sách Max còn thiếu. DebugLogImg lưu crop HOME/ROI và bảng Max, không lưu ảnh desktop.

## Smart Farm

Đặt phần trăm kho (1–100%) riêng với ngưỡng loot. Tab Tổng quan lấy trạng thái từ snapshot Session; không gọi OCR riêng. Kiểm tra không tốn Gold bằng chế độ Chỉ đọc tài nguyên và mục tiêu lần lượt thấp/cao hơn số đang thấy. Với Auto Attack, cần ngân sách riêng trước khi kiểm thử chuỗi Find/Next và kiểm tra lại Current sau trận. Log `[FARM]` và `[SEARCH]` cho biết mục tiêu và ngưỡng có hiệu lực, còn Max tiếp tục dùng cache của phiên.

## Xác minh sau thay đổi

- `git status` trước khi sửa, `git diff --check` và rà diff trước khi bàn giao. Không cộng thay đổi không liên quan vào commit.
- Với Search Only, chỉ chạy `run.bat --search-only --max-battles N --auto-start` nếu N lượt dò đã được phép (thay N bằng số thật). Dùng `--debug-log --evidence-dir <thư mục>` để đối chiếu frame, OCR từng dòng, thời gian tải, các lần thử lại và ảnh crop. Không dùng `--attack` để kiểm thử chỉ OCR. Kiểm tra Find + Next không quá N, không có deploy, đối thủ không trùng, số khớp ảnh, tự về HOME và Max không bị mở lại trong cùng phiên. Log `[SEARCH]` và crop chỉ hỗ trợ đối chiếu; số mắt đọc từ ảnh mới là đối chứng. Với bài chạy nền, xác minh HOME → Battle Menu → HOME khi render đã bị che trước khi dùng Gold. Dòng tổng kết tách lượt tìm, đối thủ thấy, OCR xác minh và OCR không đọc được.
- Chạy đúng chế độ qua `run.bat` trên MEmu thật. Với OCR độc lập chạy `--storage` tại HOME. Với OCR tích hợp chạy `--attack --max-battles 0` không cần model; khi kiểm tra refresh, đối chiếu lần tự đọc HOME sau một lượt mở menu miễn phí rồi quay về trong cùng phiên. Kiểm tra log không mở lại Max và ghi rõ đây không phải Return Home sau trận thật. Không Find, không mua/nâng cấp/tiêu Gems. Đối chiếu độc lập số nhìn thấy trên game với OCR từng mẫu. Chụp mới khi xác nhận kết quả sau sửa.
- Để điều tra lỗi, xem dòng log quanh chuyển cảnh và hành động đang chờ xác minh; so crop trước/sau, số OCR, HWND, thời điểm và commit đã chạy. Giữ ảnh lỗi thật để replay; kết quả replay không thay kiểm thử thật. Khi đo hiệu năng, ghi cỡ mẫu, median/P95/max và điều kiện foreground/background.
- Các bài test Python cũ trong [`tests/`](../tests) là di sản kỹ thuật; không dựa vào chúng để nghiệm thu tính năng mới và không tạo thêm mock. Nghiệm thu liên quan tới input cần kiểm tra không chiếm chuột hoặc ép focus và ghi riêng phần chưa quan sát.
- Giữ log chữ trong `logs/` và ảnh chẩn đoán trong `debug_images/<Session ID>/` (hoặc đích ảnh local đã chọn). Không commit log, ảnh, CSV benchmark, JSON runtime, dữ liệu tài khoản hoặc model local. Chỉ đưa source, tài liệu kỹ thuật cần thiết và template production vào Git.

### Kiểm tra khôi phục cửa sổ trên MEmu thật

Dùng chế độ attack với giới hạn 0 trước khi chạy Find/Next. Kiểm tra ba trường hợp thu nhỏ: trước Start, đang chạy ở HOME, và khi PAUSED. Sau khôi phục phải có frame mới 860×732, foreground khác MEmu, không giữ chuột, không restart. Giữ cùng Session, xác minh HOME → Battle Menu → Back, rồi Stop/Quit. Không thay các kiểm tra này bằng replay ảnh.

### GUI P6.5

Mở bằng `run.bat`, chọn đúng instance đang chạy. Kiểm miễn phí ở chế độ Chỉ đọc tài nguyên trước: đọc Current/Max, Pause, thu nhỏ MEmu, Resume để tự phục hồi, Stop và Start lại. Không nhân đôi capture hoặc OCR để làm mới GUI. Dùng [SESSION] Final đối chiếu số ở tab Tổng quan; ACCEPT không phải là một lần triển khai. Khi cần truy vết OCR đối thủ, bật Debug Log để so sánh raw, previous và verified trên cùng dòng; OR không chờ ô còn lại nếu đã đủ dữ kiện.
