# P6.1.1 — Tích hợp OCR HOME theo phiên

Source chạy thật: `9a2101fe45455ec7dbf4f77726c5d1620fa40a0c`. Baseline: `23c031d`. Windows 10, MEmu index 2, BitBlt 860×732, kiểm thử ngày 17/12/2026 ICT. Chỉ điều hướng miễn phí; không tìm đối thủ, mở trận, dùng Gems hay đổi tài khoản. Không chạy hoặc thêm unit test/mock.

| Chỉ tiêu | Game | OCR | Match |
| --- | ---: | ---: | --- |
| Gold | 4.506.060 | 4.506.060 | Có |
| Gold Max | 16.000.000 | 16.000.000 | Có |
| Elixir | 5.668.401 | 5.668.401 | Có |
| Elixir Max | 17.000.000 | 17.000.000 | Có |
| Dark | 34.576 | 34.576 | Có |
| Dark Max | 310.000 | 310.000 | Có |

Đọc độc lập bằng mắt từ [10 frame mới](home_10.png) và [Gold Max](gold_capacity.png), [Elixir Max](elixir_capacity.png), [Dark Max](dark_capacity.png). 30/30 số hiện tại trùng ảnh. Các frame cùng một bộ giá trị, không có thay đổi tự nhiên trong thời gian đo; không coi chúng là 10 bộ dữ liệu độc lập.

| Trường hợp | Kết quả | Bằng chứng |
| --- | --- | --- |
| Start production | 6 số đúng, đóng cả ba popup Max trước khi ghi snapshot. | [HOME ban đầu](home_initial.png), [sự kiện](session_events.csv) |
| HOME refresh | Ba lần mở Battle Menu miễn phí rồi về HOME cùng phiên, thêm đúng ba lần cập nhật current. | [HOME mới](home_refresh.png), [sự kiện](session_events.csv) |
| Max cache | Phiên 556c5d9b có 4 snapshot, chỉ 1 lần mở mỗi popup Max, không OCR liên tục khi đứng HOME. | [sự kiện](session_events.csv) |
| Pause / Resume | Dark Max vẫn mở khi Pause. Resume cùng Session, đọc đúng 310.000 và đóng popup; Dark chỉ mở 1 lần. | [Pause](pause_popup.png), [Resume](resume_popup.png) |
| Stop / Start | Stop rồi Start tạo Session 3d11a41d, mở lại cả ba popup đúng một lần. | [sự kiện](session_events.csv) |
| Background | 44 mẫu của 3 lượt menu và 10 khung HOME: 44 background, 0 foreground, 25/25 điểm bị che mỗi mẫu, không ghi nhận mouse capture; 31 mẫu con trỏ đổi vị trí. Pause/Resume với popup Dark cũng quan sát được MEmu mất focus. | [ảnh HOME](background_validation.png), [CSV](menu_focus.csv) |
| Debug OFF | `--storage --auto-start` hoàn tất riêng, 0 dòng DEBUG và không gửi ảnh debug. | [sự kiện](session_events.csv) |
| Debug ON | `--attack --max-battles 0 --debug-log --evidence-dir ...`: log số, Max, phần trăm; chỉ ghi crop HUD. | [ROI](home_resources_debug.png) |

### Thời gian và lỗi

- 10 frame thật: OCR ba ROI median 17.91 ms, P95 39.43 ms, max 45.25 ms. Capture median 5.04 ms, P95 8.69 ms, max 8.97 ms. [CSV](results.csv).
- Bản đầu thấy HUD tối, OCR trả None và guard dừng khi Windows báo mouse capture; không tự gửi lại thao tác. Giữ nguyên guard, bổ sung đọc tối đa theo cửa sổ 5 giây, giãn 250 ms, không mở popup nếu chưa có số hiện tại ổn định. Tách bằng chứng [HUD tối](error_dim_hud.png) khỏi lượt đã đạt.
- Không có Shop/Find hay chuyển tài khoản. Không thử thật nhánh Return Home từ **trận đánh**, đặc biệt Chest/Reward và mất HWND tự nhiên; ba vòng chỉ quay từ Battle Menu. Khi đổi làng hoặc tài khoản thủ công, Stop/Start để phiên không tái dùng Max cũ. Cache không ghi ra đĩa. Không điều khiển focus/chuột Windows; số liệu quan sát là mẫu, không phải đo liên tục.

### Ponytail và phạm vi

- Dùng lại `StorageScan`, `Screen.home_resources()`, OCR TXT và `Session.resources`. Bỏ bộ ROI HOME thứ hai; `resources(enemy=True)` không đổi, `resources()` vẫn có Gems. Giữ nhận diện Builder/Lab/Pet. Không thêm runtime file, dependency, AI model, runner, thread hay database.
- Nhánh Attack chỉ nhường quyền tại HOME sau xử lý popup và lệnh đang chờ. Giới hạn 0 chặn mọi thao tác Battle, không cần ONNX. `--storage` vẫn chạy riêng. Thay đổi source ở 5 tệp; +115/−56 dòng theo Git so với baseline (+59 ròng, tính cả comment/docstring).
- MyBot PHMOD: `VillageReport.au3::VillageReport` đọc current ở làng, `ReturnHome.au3::ReturnHome/ReturnHomeMainPage` và `checkMainScreen.au3::checkMainScreen` xác minh đã về đúng màn. REKTBOT: `vision/home_storage.py::read_current/read_max` tách Max và current, chờ popup đóng. Không bê framework hoặc ADB.
