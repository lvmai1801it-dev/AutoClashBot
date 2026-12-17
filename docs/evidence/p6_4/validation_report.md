# P6.4: Audit và kiểm thử Auto Attack

**Kiểm thử thật:** đã qua preflight trên Windows/MEmu instance 2. Đợt Auto Attack chạy trực tiếp production, giới hạn 10 lượt Find + Next.

## Audit production

Baseline `bee22a6`. Tính dòng vật lý của file Python production, không tính venv, tests, tài liệu, assets hay evidence. Tổng **3.983 → 3.665 dòng**, **183 → 178 hàm**.

| File | LOC trước | LOC sau | Số hàm | Hàm dài nhất sau (dòng) |
| --- | ---: | ---: | ---: | --- |
| core/lifecycle.py | 88 | 88 | 9 → 9 | stop 14 |
| core/loop.py | 89 | 89 | 4 → 4 | run_loop 59 |
| device/capture.py | 147 | 147 | 6 → 6 | grab 38 |
| device/input.py | 268 | 269 | 19 → 19 | _guest 47 |
| device/memu.py | 193 | 218 | 8 → 10 | check 54 |
| device/window.py | 214 | 256 | 15 → 20 | _validate 35 |
| features/attack.py | 374 | 288 | 9 → 8 | step 101 |
| features/deploy.py | 253 | 238 | 10 → 9 | deploy_card 101 |
| features/reward.py | 100 | 100 | 2 → 2 | handle_reward 73 |
| features/search.py | 0 | 115 | 0 → 3 | search_step 77 |
| features/storage.py | 160 | 160 | 9 → 9 | step 96 |
| main.py | 185 | 242 | 6 → 7 | main 217 |
| state/session.py | 16 | 16 | 0 → 0 | — 0 |
| system/clock.py | 7 | 7 | 1 → 1 | wall_now 3 |
| system/config.py | 32 | 32 | 2 → 2 | __post_init__ 10 |
| system/logger.py | 33 | 33 | 1 → 1 | configure 26 |
| vision/OCR_Clash_Bot.py | 423 | 423 | 14 → 14 | read 157 |
| vision/army.py | 0 | 246 | 0 → 18 | deck 47 |
| vision/deployment.py | 141 | 173 | 6 → 8 | plan_deployment 57 |
| vision/evidence.py | 0 | 105 | 0 → 6 | scout_evidence 21 |
| vision/ocr_regions.py | 618 | 123 | 17 → 5 | _read_builders_raw 32 |
| vision/resources.py | 0 | 73 | 0 → 7 | resources 13 |
| vision/scout.py | 0 | 32 | 0 → 4 | scout_clear 9 |
| vision/screen.py | 642 | 192 | 45 → 6 | read 57 |

- `vision/screen.py` giữ frame, một bộ template/OCR/model và primitive `read`, `hit`, `locate`, `ocr_text`. Các hàm nhận diện được nhóm thành `vision/army.py` (thẻ quân/Hero/phép và thẻ lọc thưởng), `vision/resources.py` (HOME, Max, builder và loot), `vision/scout.py` (nút, HUD, phí Gold và dấu bản đồ), `vision/evidence.py` (ghi ảnh). `resource_hits()` và `drop_points()` về `vision/deployment.py`. Giữ API Screen, không thêm instance nhận diện hoặc ảnh copy.
- `features/search.py` nhận `search_step()`, `next_opponent()` từ Attack và `check_loot()` từ Deploy; không có vòng lặp con. `Attack._home()` tách phần về làng, thống kê và điều kiện mở Battle. `deploy.py` bỏ OCR loot lặp ở lần dựng đội hình; loot ổn định đã được ghi trong Search.
- Loại `scout_stamp()`, `ocr_region()`, registry ROI cũ và các hàm OCR không có caller sau khi đối chiếu repo. Giữ thuật toán, offset và profile Builder/Lab, OCR TXT và ONNX dùng chung. Giữ backend Win32 cũ mà test di sản còn import, không thay backend production; công cụ game vẫn BitBlt/MEMUC.
- Chưa tối ưu OCR vàng hay các lần xác minh popup Max; cần bằng chứng trước khi đổi. Dấu bản đồ là ảnh nhỏ 90×46 và đã giới hạn bằng số lượt Find/Next; 10 stamp int16 khoảng 81 KiB, giữ toàn bộ để chống đếm trùng trong phiên.
- Tham khảo MyBot PHMOD `CompareResources.au3`, `WaitForClouds.au3`, `SmartFarm.au3`, `DropOnEdge.au3`, `getBuilderCount.au3`; REKTBOT `attack/deploy_zone.py` và `vision/home_storage.py`. Giữ fail-closed và xác minh từng lần thả, không sao chép batch click/fallback nhiều cạnh.
- Không unit test/mock mới; audit AST, kiểm import và xác minh `git diff --check` là kiểm tra tĩnh, không thay bài MEmu thật.

## Hotfix: Background Restore và popup Welcome Back

- Device ghim index/PID/HWND và phân biệt cửa sổ thu nhỏ với mất danh tính. Chỉ tầng capture được yêu cầu restore; Guest Input ngừng gửi khi thu nhỏ.
- Win32 dùng ShowWindowAsync(SW_SHOWNOACTIVATE) và SetWindowPos(HWND_BOTTOM, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_ASYNCWINDOWPOS). Kiểm tra IsIconic, foreground, danh tính HWND, client 860×732 và BitBlt mới thay vì chỉ dựa vào kết quả gọi API. Chia trên các tick, timeout 4 giây, ưu tiên Pause/Stop/Quit. Không reset Session/ngân sách/pending, không gửi lại lệnh chưa xác minh.
- Sau khi reload game do không hoạt động, popup “Welcome Back Chief!” vẫn để lộ hai nút HOME, khiến code nhận HOME nhầm và OCR HUD thất bại. Dùng mẫu tiêu đề + nút Okay trên ảnh thật, chỉ bấm khi cả hai khớp; xác minh HOME frame sau. Không restart.
- MEMUC từng hết hạn 1,5 giây khi khởi tạo; dùng một lần thử lại chỉ đọc như đường đã ghim; không thêm dependency hoặc chuyển backend.

| Kiểm tra miễn phí | Kết quả MEmu thật |
| --- | --- |
| A. Thu nhỏ trước Start | IsIconic=True → frame 1 hợp lệ, khoảng 166 ms từ lúc yêu cầu restore |
| B. Thu nhỏ khi bot đang ở HOME | frame 162 hợp lệ sau khoảng 258 ms; cùng Session; log production ghi minimize/restore. Mẫu ngoài chỉ kịp đọc sau restore vì bot mở lại nhanh |
| C. Pause → thu nhỏ → Resume | Khi Pause vẫn thu nhỏ; Resume nhận frame 286 mới sau khoảng 265 ms |
| D. Cửa sổ khác đang foreground | Cùng foreground HWND 0x4930CFA trước/sau, PID 4836 và HWND chính 0x25079E không đổi |
| E. Bị che hoàn toàn | 25/25 điểm cùng thuộc cửa sổ foreground; hình chữ nhật che (0,0)–(1920,1040) bao trùm render (823,153)–(1683,885). Frame 860×732 hợp lệ, không có mẫu MEmu giữ chuột |
| HOME → Attack Menu → Back → HOME | Xác minh trên frame thật; không dùng Gold |
| HOME OCR / Max / Pause / Resume / Stop / Quit | Session c120464c: 2 lần cập nhật HOME, 3 mở Max lần đầu, sau Back pending=[], Stop sau 567 vòng, 0 lỗi |

Xem [ShowWindow](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-showwindow), [SetWindowPos](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowpos) và [mẫu cửa sổ](restore/windows.csv). Ảnh là crop HUD, không lưu danh tính. Chưa chủ động thu nhỏ giữa Find thật để tránh tiêu thêm lượt hoặc gửi lại lệnh không rõ kết quả.

## Auto Attack live

**9/10 PASS, 1/10 PARTIAL; chưa push.** Session 4776258b, 17:40–17:59 ICT, bản source trong [source.txt](source.txt). Dùng đúng OR Gold ≥ 500.000, Elixir ≥ 500.000 hoặc Dark ≥ 5.000. 10 Find + 0 Next, 10 đối thủ, 10 ACCEPT, 0 REJECT. Không mở lượt thứ 11. Chuỗi PASS dài nhất: **7 trận** cùng source. Trận PARTIAL không được tính thành công.

| Lượt | Gold / Elixir / Dark đọc bằng mắt | OCR live | Quyết định | Kết quả |
| ---: | --- | --- | --- | --- |
| [1](opponent_01/resources.png) | 416693 / 100926 / 6394 | 416693 / 100926 / 6394 | ACCEPT | PASS |
| [2](opponent_02/resources.png) | 1193863 / 1087051 / 1039 | 1193863 / — / 1039 | ACCEPT | PASS |
| [3](opponent_03/resources.png) | 135574 / 755446 / 2394 | 135574 / 755446 / 2394 | ACCEPT | PASS |
| [4](opponent_04/resources.png) | 531535 / 546819 / 6544 | 531535 / 546819 / 6544 | ACCEPT | PASS |
| [5](opponent_05/resources.png) | 609830 / 1340413 / 6171 | 609830 / 1340413 / 6171 | ACCEPT | PASS |
| [6](opponent_06/resources.png) | 396739 / 965141 / 6323 | 396739 / 965141 / 6323 | ACCEPT | PASS |
| [7](opponent_07/resources.png) | 1849121 / 481614 / 13962 | 1849121 / 481614 / 13962 | ACCEPT | PASS |
| [8](opponent_08/resources.png) | 849064 / 1285831 / 5881 | 849064 / 1285831 / 5881 | ACCEPT | PARTIAL |
| [9](opponent_09/resources.png) | 1037220 / 623465 / 13440 | 1037220 / 623465 / 13440 | ACCEPT | PASS |
| [10](opponent_10/resources.png) | 445156 / 798767 / 3454 | 445156 / 798767 / 3454 | ACCEPT | PASS |

- OCR live khớp ảnh gốc **29/30 ô**, 0 sai số đã đọc; Elixir đối thủ 2 không ổn định lúc chốt, báo không đọc được. Gold 1.193.863 đã xác minh đủ ngưỡng OR; đọc lại ROI thật sau trận ra 1.087.051 Elixir, không tính kết quả đọc lại thành PASS live. Trường retries trong log tăng dồn qua các lần Find; không phải mỗi đối thủ phải thử lại từng ấy lần.
- Cả 10 trận về làng; mỗi trận xác minh E-Dragon x9→0, Balloon x3→0, Freeze x1→0, Rage x5→0; xác minh triển khai Royal Champion và Minion Prince bằng thanh máu. Điểm Rage khác nhau trên một đường phía trong căn cứ cùng hướng thả quân; tọa độ và số lượng từng slot ở [results.csv](results.csv). Grand Warden không có trong thanh quân: NOT OBSERVED.
- Xác minh 12/12 lần popup đã gửi lựa chọn và đóng; ảnh chọn thưởng và kết quả theo từng trận. Có dùng lính sự kiện và chọn vật phẩm khi không lấy lính; ngưỡng phần trăm từng popup không nằm trong crop bằng chứng nên không khẳng định đủ 30/70/100. Mọi trận đọc lại HOME trong cùng Session; chỉ mở Max 3 lần đầu.
- 11084/11084 mẫu production có foreground khác MEmu, 11084/11084 mẫu 25/25 điểm bị che, 0 mẫu ghi nhận giữ chuột hoặc không xác minh được trạng thái giữ chuột. MEmu vẫn chạy đúng instance, không restart; không dùng Gem hoặc ADB. Xem [search_focus.csv](search_focus.csv) và [timeline.csv](timeline.csv).

### Trận 8: Ice Golem sót x1

Frame thật cho thấy thẻ Ice Golem còn màu, đang chọn, số x1 sau khi đã xác minh x4→x3→x2→x1. HUD chuyển UNKNOWN khoảng một giây; khi HUD trở lại, nhánh phục hồi bỏ qua ô đang thả và chuyển sang quét tổng. Mẫu Ice Golem khớp 0,738, đủ ngưỡng nhận lại đúng thẻ đã biết (0,72) nhưng dưới ngưỡng phân loại mới (0,79); ô thành unknown và bot không dám thả tiếp. Có [crop x1](battle_08/icegolem_x1.png).

Đã sửa ở local: nếu frame mới xác minh cùng ô đang chọn, đúng chân dung và số lượng dương, tiếp tục ô đang thả; mọi ô chưa rõ giữ nguyên đường quét lại. Replay trên frame thật bị lỗi đã giữ đúng ô Ice Golem x1, không có thao tác game. Bản sửa sau đợt đánh: features/attack.py SHA-256 5cd9c8fa6419236a82d09bd47dcfdbb759a02a59959284b3658e92abc477745a. Không dùng bản sửa này để tính lại kết quả live và chưa test lại tình huống chiến đấu sau khi hết 10 lượt. Smoke test miễn phí trên đúng bản sửa: run.bat --storage --auto-start, Session 7ab5a718, đọc HOME và cả ba Max, 19 vòng, 0 lỗi, exit 0. Không phải test lại thả Ice Golem.

### Benchmark

| Thao tác | Mẫu | P50 P6.3 (ms) | P50 P6.4 (ms) | P95 P6.4 (ms) |
| --- | ---: | ---: | ---: | ---: |
| Capture | 38 | 4.556 | 3.66 | 11.178 |
| Nhận diện màn hình | 38 | 32.35 | 24.84 | 32.934 |
| OCR ở frame chốt | 10 | 14.576 | 10.395 | 13.895 |
| Tick lập điểm ONNX + collector | 10 | — | 3914.0 | 4253.1 |
| Từ click thưởng đến xác minh đóng | 12 | — | 559.0 | 685.15 |
| Từ giao chiến tới HOME | 10 | — | 85166.5 | 169041.35 |

Xem thêm [benchmark.csv](benchmark.csv). P6.3 Search Only và P6.4 Auto Attack khác tải; không suy ra mức tăng tốc toàn phiên từ các mẫu scout. Tick lập điểm gồm capture/nhận diện, ONNX, collector và lưu ảnh; không phải thời gian ONNX riêng. Một mẫu Windows dài 10 giây: CPU bằng 25,14% của một lõi (khoảng 3,14% trên 8 luồng), working set 755,57 MiB, private 1.427,82 MiB. Không có cặp đo RAM đầu/cuối cùng điều kiện.

### Trạng thái nghiệm thu và Git

**Hotfix cửa sổ PASS trên MEmu thật. Auto Attack có 7 trận PASS liên tiếp; P6.4 chưa nghiệm thu đầy đủ.** Không phát sinh REJECT nên Next là NOT OBSERVED ở P6.4; không hạ hoặc nâng ngưỡng để ép một nhánh. Đã hết 10 lượt; không mua thêm lượt để xác minh lại lỗi Ice Golem. Giữ branch p6.2-validation ở baseline bee22a6 trên GitHub, chưa commit/push bản P6.4 và không động vào main.

## Retest sau hotfix Ice Golem — 17/12/2026

Chạy `run.bat --attack` trên MEmu instance 2 thật (860×732), cùng một bộ mã cho cả A và B. SHA-256 của `features/attack.py`: `5cd9c8fa6419236a82d09bd47dcfdbb759a02a59959284b3658e92abc477745a`. Đối chiếu hash của tất cả module có trong [source.txt](retest_a/source.txt) với B và working tree đều khớp. Cả hai tiến trình thoát mã 0, không ghi lỗi runtime.

| Đợt | Find | Next | ACCEPT | REJECT | Trận đánh đạt | Không đạt |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A – OR 500.000 / 500.000 / 5.000 | 8 | 0 | 8 | 0 | 8 | 0 |
| B – ngưỡng Dark 500.000 chỉ cho kiểm thử REJECT | 1 | 1 | 0 | 2 | 0 | 0 |
| Tổng | 9 | 1 | 8 | 2 | 8 | 0 |

- **Auto Attack:** 8 trận đạt liên tiếp, 8/8 Result → HOME và làm mới tài nguyên. Mỗi trận xác minh 9 Electro Dragon, 3 Balloon, 5 Rage ở 5 điểm riêng, 1 Freeze, Royal Champion và Minion Prince; Grand Warden không xuất hiện trên thanh quân. 7/7 popup thưởng xác minh đã đóng. Frostmites, Ice Hound, Yeti và Ram Rider được xác minh về x0 khi nhận; Ice Hound không phải Ice Golem. Xem [kết quả theo trận](retest_a/results.csv).
- **Next — PASS live:** B dùng đúng nhánh Auto Attack, không sửa ngưỡng mặc định. Đối thủ 1 dưới ngưỡng, phí Gold được xác minh, gửi Next một lần và xác minh đối thủ mới ở frame 66. Ở đối thủ 2, bot không tìm thêm khi hết ngân sách, thoát và xác minh HOME lúc 18:48:55, số lệnh triển khai bằng 0. Xem [kết quả](retest_b/results.csv) và [timeline](retest_b/timeline.csv).
- **OCR:** Đối chiếu trực quan cả 30 ô tài nguyên từ crop gốc. 27/30 ô được OCR xác minh và khớp; ba ô Gold của A05–A07 là UNREADABLE ở frame quyết định. Cả ba vẫn ACCEPT đúng theo Elixir đã xác minh; không lấy số đọc bằng mắt làm kết quả OCR. 10/10 quyết định khớp ngưỡng được cấu hình.
- **Không can thiệp desktop:** 6.533/6.533 mẫu theo dõi foreground nằm ngoài MEmu, đều bị che tại 25/25 điểm kiểm tra, không ghi nhận giữ chuột. Cả hai có preflight miễn phí HOME → Battle Menu → HOME. Không restart, ADB hoặc Gem. Xem CSV focus của [A](retest_a/search_focus.csv) và [B](retest_b/search_focus.csv).
- **Benchmark A, median:** Capture 4,686 ms; nhận diện 23,614 ms; OCR 10,305 ms; tải game đến OCR 2,391 s; từ IN_BATTLE đến HOME 67,403 s. Tách thời gian tải game khỏi xử lý của bot. Xem [benchmark A](retest_a/benchmark.csv) và [benchmark B](retest_b/benchmark.csv).
- **Ice Golem x1 lúc HUD gián đoạn — NOT OBSERVED live:** Đợt mới không nhận Ice Golem. Không có lần chạy nào trên bản sửa trực tiếp chứng minh Ice Golem x1 → x0 qua đúng nhánh phục hồi. Bản sửa vẫn chỉ chứng minh giữ đúng slot Ice Golem trên replay của trận lỗi thật; tám trận mới xác minh không có lỗi triển khai tái diễn với các loại quân đã gặp.

**Chốt review:** Đã dùng đủ 10/10 lượt mới. Auto Attack và Next đã đạt trên MEmu thật. Theo yêu cầu của người dùng, tình huống Ice Golem không chặn việc đưa P6.4 lên nhánh review; không đánh dấu PASS cho tình huống chưa gặp lại. Khi gặp, người dùng sẽ tự cắt template. GitHub chỉ lưu crop và bằng chứng cần cho review; ảnh chẩn đoán dư giữ tại máy. Không merge `main`.
