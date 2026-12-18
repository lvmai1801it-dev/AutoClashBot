# P6.7 — MyBot AllTroops Port

**PARTIAL — đã chạy đủ 10 lượt, 8 hoàn tất, 2 partial.** HEAD nền `88fa7f7`, nhánh `p6.2-validation`. Bản port và bản sửa chưa commit/push. Không gộp kết quả từ các bản đang sửa thành một đợt đạt.

## Đối chiếu luồng

| MyBot PHMOD v17.6 | AutoClashBot Python |
|---|---|
| PrepareAttack / GetAttackBar / SetSlotSpecialTroops | `prepare_attack` và `vision/army.py`: ảnh thanh quân ổn định, phân biệt quân, tướng, CC, siege, phép; không coi OCR lỗi là x0 |
| algorithm_AllTroops / listInfoDeploy / LaunchTroop2 | `features/all_troops.py`: thứ tự theo loại quân, cạnh, slots, log wave 1/1. `MatchTroopWaveNb` của Standard trả 1 và MaxWave cố định 1; không tự đặt phần chia nhiều wave khác chiến thuật gốc |
| GetPixelDropTroop / GetVectorPixelOnEachSide2 / _FindPixelCloser | `vision/deployment.py`, `vision/geometry.py`: biên mask ONNX, bốn cạnh, điểm Further, chọn điểm gần tâm từng đoạn; mặc định một cạnh gần cụm tài nguyên |
| DropOnPixel / KeepClicks / ReleaseClicks | `GuestInput.click_batch`: một lệnh MEMUC cho nhóm tap, không capture giữa các tap; dung lượng batch độc lập wave |
| VerifyStandardTroopDeployment / HasRemainingRegularTroops | `troop_batch.py` và Final Army Scan: OCR sau lệnh, chỉ tính phần thực giảm; quét phần còn lại có giới hạn |
| dropHeroes / dropCC | Chung điểm an toàn gần giữa đội hình, xác minh lại đúng vai trò; chưa đủ bằng chứng CC và Siege |
| AttackReport / ReturnHome | Giữ luồng kết quả về làng hiện hành; giữ xử lý event và phép Rage |

## Sửa trong đợt này

- Sau popup, tìm **duy nhất** chân dung event theo thanh mới; nếu ô di chuyển thì dùng ô mới. Không lấy lại số lúc vừa nhận nếu OCR khung hiện tại chưa đọc được.
- Mất HUD tạm thời không liên tục mở lại lượt quét cuối đã chốt. Popup mới vẫn có đường quét lại riêng.
- Pause/Stop chờ lệnh MEMUC hiện hành kết thúc rồi mới chuyển trạng thái; không gửi nhóm mới. Tap **trong nhóm đang chạy** có thể tiếp tục trước khi Stop được xác nhận. Nếu lệnh timeout thì kết quả không xác định, không tự phát lại.
- Bỏ nối bằng dấu chấm phẩy trong batch để lệnh sau không tự chạy khi đoạn trước trả lỗi.
- Giữ nguyên nhánh review và thư mục debug local; không commit log/ảnh trận.

## Bằng chứng, chưa phải nghiệm thu

- Đợt phát triển trước: 10 lượt, log ghi 4 hoàn tất, 4 partial, 2 không hoàn tất (trong đó một lượt test Stop). Các lượt từ nhiều phiên bản khác nhau.
- Replay 16 frame MEmu đã lưu của run8: bản hiện tại đọc lại Ice Minion ô 1 x2 ở cả 16. Không tính là đã thả hết hoặc PASS trận mới.
- Probe miễn phí trên chính MEmu 2: yêu cầu hủy khoảng 150 ms sau khi gửi lệnh guest vô hại dài 600 ms; lệnh được xác nhận đã kết thúc và trả về sau 723,9 ms. Không gửi thao tác game trong phép đo này.
- Phiên live mới: bắt đầu 17:08:31 ngày 18/12/2026 ICT, cap 10 Find+Next; ảnh `debug_images/p6_7_acceptance_20261218/406145d328a844558792f0dab2e20083/`. Lượt đầu xác minh Dragon x8 → x0 bằng một batch 2.308,8 ms. Đã tổng kết theo đúng Session ở bảng dưới.
- Chưa đủ benchmark đối chứng cùng điều kiện cho toàn trận, CC/Siege, các chế độ nhiều cạnh và điều kiện che hoàn toàn. Trường hợp không xuất hiện phải ghi NOT OBSERVED, không suy ra PASS.

## Kết quả đợt mới

17:08:31 đến 17:37:55 ICT. 10 Find + 0 Next; 10 đối thủ đạt điều kiện, 10 trận có triển khai và về làng. Bot ghi 8 hoàn tất, 2 partial, kết thúc STOPPED; không chạy thêm lượt. P6.7 chưa đạt 10/10.

| Lượt | Quân xác minh | Tap đã gửi | Batch | MEMUC | Frame | OCR | Deploy (s) | Còn lại | Kết quả |
|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| 1 | 16 | 16 | 3 | 16 | 1607 | 87 | 149.624 | 0 | Hoàn tất theo log |
| 2 | 13 | 13 | 2 | 12 | 753 | 48 | 77.243 | 0 | Hoàn tất theo log |
| 3 | 26 | 26 | 4 | 14 | 1150 | 111 | 144.040 | 0 | Hoàn tất theo log |
| 4 | 10 | 10 | 2 | 12 | 919 | 32 | 65.415 | 0 | Hoàn tất theo log |
| 5 | 8 | 8 | 1 | 9 | 548 | 9 | 38.105 | 0 | Hoàn tất theo log |
| 6 | 12 | 12 | 2 | 12 | 995 | 41 | 89.574 | 0 | Hoàn tất theo log |
| 7 | 8 | 16 | 2 | 12 | 1611 | 131 | 85.747 | unreadable=1 | EVENT_TROOP_UNRESOLVED |
| 8 | 31 | 31 | 5 | 17 | 1564 | 157 | 146.008 | 0 | Hoàn tất theo log |
| 9 | 46 | 46 | 7 | 19 | 1591 | 298 | 137.363 | 0 | Hoàn tất theo log |
| 10 | 8 | 16 | 2 | 12 | 1604 | 140 | 79.256 | unreadable=1 | EVENT_TROOP_UNRESOLVED |

Trận 7 và 10: đã nhận dạng Ice Minion lần lượt x21 và x16 trước khi gửi batch 8 tap. Sau batch và tại quét cuối, số quân trả N/A. Không thể suy ra số quân thực đã xuống hay còn lại chỉ từ số tap.

Đợt này xác minh bằng OCR 178 quân thường/sự kiện trên 194 tap ghi nhận. Trung vị thời gian chạy lệnh batch cộng dồn mỗi trận: 4514.74 ms. Thời gian deploy tính cả chờ popup; không dùng để tuyên bố tốc độ tăng so với bản cũ khi thiếu đối chứng.

NOT OBSERVED hoặc chưa đủ bằng chứng nghiệm thu riêng: CC/Siege, nhiều cạnh, đo Stop giữa batch tap thực (đợt này), và chạy khi MEmu bị che hoàn toàn.

---

## P6.7.1 — Performance & Reliability Fix

**PARTIAL.** Đã điều tra root cause, sửa mã, refactor, benchmark an toàn trên MEmu thật và đưa evidence chẩn đoán/benchmark lên Git. **Chưa chạy trận thật nào cho P6.7.1 vì chưa có ngân sách trận mới được cấp**, nên chưa thể nghiệm thu 10 trận liên tiếp, chưa xác minh live Ice Minion/CC/Siege/Pause giữa trận. Không gộp kết quả P6.7 cũ thành kết quả P6.7.1.

### Git

- Baseline: nhánh `p6.2-validation`, commit `8189cca`.
- Revision mã thực tế dùng để kiểm tra/benchmark: `c16a0112aee8d34825804abf00b3504acae04a9c` (commit tạo từ `8189cca`, gồm toàn bộ thay đổi mã, docs kiến trúc và evidence trong `docs/evidence/p6_7_1/`).
- Commit báo cáo này chỉ thêm mục P6.7.1 vào tài liệu; SHA cuối được cung cấp cùng báo cáo.
- Không thay đổi ONNX, OCR engine hay giao diện ngoài phạm vi lỗi. Mặc định `--tap-gap-ms` đổi 40 → 20 ms theo kết quả benchmark (CLI, GUI default, `troop_batch.py`).

### Root cause và thay đổi

**P0.1 — Immediate first deployment**

- Nguyên nhân: `deploy.py::deploy_card()` và `troop_batch.py::_send_batch()` chặn mọi thao tác thả khi `battle.screen != "IN_BATTLE"`. Log P6.7 cho thấy chọn ô lúc 19:29:46 nhưng `IN_BATTLE` chỉ đến 19:30:03 (~17 s chờ hết trinh sát).
- Sửa: `drop_allowed()` cho phép `OPPONENT_FOUND` khi đã có loot chấp nhận (`loot_ok`), camera ổn định (`zoomed` hoặc không cấu hình zoom), `points` ONNX khác rỗng, `prepared` thanh quân ổn định, không `pending`, không popup; instance/cancel vẫn do `GuestInput` kiểm tra. Batch đầu đánh dấu `group.scout`; xác minh chờ chuyển `IN_BATTLE` tối đa 1,5 s **và** số quân giảm thực tế. Kết quả chưa rõ → `_finish_unverified`, `scout_drop_failed` chặn thả thêm tại màn trinh sát, không phát lại batch đầu.
- Ghi mốc `opponent_accepted_at`, `camera_ready_at`, `army_ready_at`, `first_tap_at`, `battle_started_at`; log `[BENCH]` in `first_drop_ms` và các mốc tương đối (`*_ms`).

**P0.2 — Ice Minion OCR root cause**

- Trận 7: Ice Minion x21, gửi 8 tap, OCR sau batch luôn `None`, final scan `None`, `EVENT_TROOP_UNRESOLVED`.
- Trận 10: Ice Minion x16, gửi 8 tap, OCR sau batch luôn `None`, final scan `None`, `EVENT_TROOP_UNRESOLVED`.
- Đối chiếu ảnh thật đã lưu (`debug_images/p6_7_acceptance_20261218/406145d328a844558792f0dab2e20083/diagnostics/remaining-army-*.png`):
  - Battle 7: slot 1 đang chọn, chân dung `event_ice_minion` khớp 0,891; độ bão hòa vùng chân dung 22,45 < ngưỡng 24 → `remaining()` trả False → rơi vào nhánh pale của `troop_count()`. ROI dương (74,635)-(99,652): `coc-t-b='13'`, `coc-t-s='11'`, `coc-troopcount='13-'`, `coc-ms='11'`.
  - Battle 10: cùng hiện tượng; `coc-t-b='8'`, `coc-t-s='11'`, `coc-troopcount='8-'`, `coc-ms='11'`.
- Root cause: nhánh pale dành cho Ice Minion chỉ chấp nhận khi `coc-t-b == coc-t-s`. Hai profile đó lệch ở đúng số `8` và `13` do `coc-t-s` đọc nhầm thành `11`, trong khi `coc-troopcount` đồng ý với `coc-t-b`. Vì vậy OCR trả `None` dù số hiển thị rõ. Thêm nữa, `scan_army()` cũ chỉ retry ô có `count is not None`, nên ô OCR `None` lần đầu không bao giờ được đọc lại ở Final Army Scan và bị chốt unresolved.
- Sửa: `vision/army.py::_positive_count()` đọc `coc-t-b`, `coc-t-s`, tận dụng đường nhanh 2 lượt khi khớp, và dùng `coc-troopcount` làm trọng tài khi lệch; chỉ nhận giá trị có ít nhất 2/3 profile hợp lệ trùng nhau. Dùng chung cho cả nhánh thường và nhánh pale, giữ nguyên ngưỡng cũ, không hardcode số quân, không coi `None` là 0. Tách `quantity_roi()`, `find_slot()`; `deploy_cards::_read_count()` và `troop_batch::_verify()` đọc lại trên frame mới, xác minh chân dung/ô, tính lại ROI, di chuyển ô nếu thanh quân dịch; `scan_army()` retry cả ô `None` của quân thường/sự kiện/phép (tối đa 2 rescan, trừ CC/Siege/Hero).
- Replay ảnh thật cũ sau sửa (chỉ dùng điều tra, không phải nghiệm thu live): battle 7 đọc **13**, battle 10 đọc **8**, `event_slots("event_ice_minion")` = `(0,)`. Chi tiết: `docs/evidence/p6_7_1/ice_minion/ocr_profiles.txt`.
- **Chưa kiểm chứng live Ice Minion trên P6.7.1** (không có ngân sách trận).

**P0.3 — Real input performance**

- Baseline P6.7: 8 Dragon trong 1 batch = 2308,8 ms (~288,6 ms/tap, 3,46 quân/s). Đo lại trên MEmu thật với lớp cũ A/B (`input tap` x8 gap 40 trong 1 lệnh MEMUC): **2235,1 ms** (~3,58 tap/s).
- Nút thắt: mỗi `input tap` khởi động tiến trình Java/Android `input` (~233 ms), cộng sleep 40 ms giữa tap; MEMUC startup ~85–106 ms/lệnh; 1 lệnh MEMUC cho cả batch.
- Benchmark các phương án trên MEmu thật (điểm nước trống (12,450), 860×732, không tiêu lượt đánh):
  - **C — Win32 SendMessageTimeoutW tới Render HWND**: gửi 2 message mất median **1,89 ms/cú chạm**; `dumpsys input` ghi nhận 2 MotionEvent mới trong `RecentQueue`; cursor/foreground Windows không đổi. Đã xác minh tương thích trong probe nhưng **không chọn làm backend production** vì phụ thuộc Windows message pump/Qt window state (backend cũ đã bị thay thế trong kiến trúc), chưa xác minh khi thu nhỏ/occlusion sâu; `GuestInput` evdev đã đạt mục tiêu và cô lập khỏi desktop.
  - **D — evdev qua một lệnh MEMUC guest** (chọn): dò `/dev/input/event6` bằng `getevent -pl`, ghi thẳng chuỗi `input_event` (24 byte x86_64, fallback 16 byte theo arch) vào thiết bị cảm ứng, mở FD một lần, `printf` builtin, `trap` luôn nhả cảm ứng khi lỗi/thoát, giữ 20 ms mỗi tap, gap 20 ms, một lệnh MEMUC/batch. Có `uname -m; getevent -pl` một lần/phiên.
  - Kết quả đo D (median/samples trong `docs/evidence/p6_7_1/benchmarks/input_benchmark.txt`): batch 8 tap gap 40: **741,1/746,3 ms** (~10,8 tap/s); batch 8 gap 20: **594,4/625,8 ms** (**12,8–13,5 tap/s**); gap 0: 433,6/463,5 ms; batch 4/12/16 gap 20: 10,9/13,8/14,4 tap/s; single click cached median 195,8 ms; click đầu có discovery 762 ms.
  - Chọn mặc định **batch 8, gap 20 ms, hold 20 ms** (nhanh ~3,8× so với 3,46 quân/s mẫu, đồng thời giới hạn thời gian batch/popup và độ trễ hủy).
  - Hủy batch: trước khi gửi 1,7 ms (0 MEMUC); đang chạy batch 8/20, yêu cầu hủy sau 50 ms → lệnh guest chạy hết rồi trả `InterruptedError completed=True`, tổng 613,5 ms, request→return **554,5 ms**; batch 16/60: 1655,4 ms. Đây là giới hạn có chủ đích: không kill tiến trình MEMUC giữa lệnh Android (tránh tap còn chạy ngầm), batch ngắn nên trễ bị chặn.
  - Không chiếm chuột Windows, không di chuyển con trỏ, không kéo foreground: kiểm tra cursor/foreground trước–sau bằng nhau; `GuestInput._check_capture()` từ chối nếu có mouse capture; sau đo `dumpsys input` có `TouchStates: <no displays touched>`. Không dùng PyAutoGUI, không đổi cấu hình giả lập, không gửi nhầm instance.
  - Smoke test thật qua production `GuestInput.click`: đóng popup "Anyone there?" và mở `ATTACK_MENU` rồi trở lại `HOME` bằng phím Back; không tiêu lượt Find/Next.

**P0.4 — Batch verification timing**

- Nguyên nhân: `group.verify_at = clock() + VERIFY_DELAY` được đặt trước `click_batch()`. Với batch 2,3 s, thời gian chờ UI đã trôi qua trước khi lệnh gửi xong; khi batch nhanh hơn, xác minh có thể đọc frame cũ hoặc chưa chụp frame mới sau batch.
- Sửa: lifecycle `TroopGroup` dùng `ready → sending → sent → verifying`, kết quả `verified/partial` theo wave hoặc `unresolved`; chỉ đặt `sent_at` và `verify_at = sent_at + VERIFY_DELAY (0,15 s)` sau khi `click_batch()` trả về; bắt buộc `frame.id > sent_frame` và `tick >= verify_at`; lưu riêng `sent_at`, `verify_at`, `verify_frame_ns`, `verify_done_ns`, `verify_ms`. `VERIFY_DELAY=150 ms` chọn từ log P6.7 (nhiều batch thấy số mới trên frame kế tiếp sau 33–39 ms kể từ lúc lệnh kết thúc), không thêm sleep dài che lỗi OCR.
- Timeout/cancel: `InterruptedError` trước khi spawn → trả batch về `planned/ready`, không đếm tap; lệnh đã chạy xong trước khi cancel → chốt `sent` và chờ xác minh sau Resume; timeout/exception → đánh dấu `uncertain`, không phát lại, đọc lại màn hình/số quân thực tế.

**P0.5 — CC / Siege false positive**

- Nguyên nhân: `deploy_card()` cũ coi CC/Siege đã thả nếu `not (known(i) and remaining(i) and troop_count(i) != 0)`; chỉ cần mất template một frame (hoặc nhận diện trượt/ô dịch) là chốt thành công.
- Sửa: `deploy_cards::deploy_special()` ghi trạng thái trước thao tác (`slot`, `selected`, `known`), xác minh đúng ô trước khi gửi, sau đó chỉ chấp nhận khi frame mới `IN_BATTLE`, không còn `known(i)`, `remaining(i)` false, không có ô nào khác còn nhận ra cùng `role/name` (phát hiện dịch slot), và có bằng chứng dương (`empty_slot` hoặc `_zero_badge` hoặc x0 xác nhận) ổn định trên **hai frame mới khác nhau**. Không xác nhận được → unresolved, không thả lại; `scan_army()` không retry CC/Siege. **NOT OBSERVED** trong trận thật.

**P1.1 — DropOnPixel**

- Nguyên nhân: `drop_sequence()` dùng `pts[i % len(pts)]` (ví dụ 12 quân/4 điểm → P1 P2 P3 P4 lặp lại), khác MyBot.
- Đối chiếu `DropOnPixel.au3`: MyBot chia theo điểm, mỗi điểm gửi cụm `Floor(count/points)` tap, phần dư rải theo bước offset; nếu ít quân hơn điểm thì rải đều theo bước `points/count`; 1 quân lấy điểm giữa do `GetVectorPixelOnEachSide2`.
- Sửa `features/all_troops.py::drop_sequence()`: 12/4 → **P1×3, P2×3, P3×3, P4×3**; 10/4 → 3,2,3,2 (phần dư tại 0,2 như MyBot); tổng tap luôn bằng số quân; giữ `SlotsPerEdge`, Giant động, mask ONNX, Further Points, Single Side, đảo chiều Event Troop, Hero Anchor. Tách rõ chính sách (`drop_sequence`), thứ tự tọa độ (`plan_wave`/`vector_points`) và kích thước batch (`TroopGroup.batch_size`).

**P1.2 — Wave và input batch**

- Đã bỏ metadata giả `wave_number/max_waves` khỏi `TroopPlan`, `wave_meta`, log `[WAVE]`; giữ đúng chiến thuật Standard một wave/thẻ, một wave gồm nhiều input batch (mặc định 8 tap/batch). Không xây hệ Multi-Wave.
- OCR sau mỗi batch vẫn giữ (giờ ổn định với 2/3 profile); không bỏ qua ngắt Popup/Event reward/Pause/Stop/Lost HWND/Battle Result. Khi popup reward xuất hiện, `handle_reward()` đánh dấu batch đang chờ là `uncertain`, xoá pending/troop_group, bỏ slot cũ, quét lại thanh quân và chỉ ghép lại quân sự kiện qua ô duy nhất mới.
- Rủi ro còn lại: không thể hủy các tap còn lại bên trong một lệnh guest đã nhận. Giảm thiểu bằng batch ngắn (8/20 ms ≈ 0,6 s, dưới chờ hitbox thẻ thưởng 1,6 s trong `handle_reward`); **trường hợp popup xuất hiện giữa lúc guest đang chạy chưa quan sát live**.

**P1.3 — Hero và Event reliability**

- Giữ xác minh Hero bằng vạch máu xanh trên 2 frame mới (`hero_health`), không dùng mất template; trước và sau khi chọn lại đều kiểm tra `hero_health` để không kích hoạt nhầm kỹ năng; Hero Anchor giữ nguyên; `deploy_hero()` thêm chặn `IN_BATTLE`/điểm an toàn, xác minh có thể giữ slot sau khi thanh quân dịch.
- Event Troop: sau popup `confirm_event_troop()` chỉ nhận ô duy nhất ổn định qua 2 lần đọc, reset toàn bộ deck/slot; `plan_wave` đảo chiều trên cùng cạnh ONNX đã chọn; Rage dùng hàng song song và xác minh số giảm 1; xử lý popup 30/70/100% giữ nguyên. Không có thay đổi hành vi ngoài tầng deploy/verify.
- P6.7 cũ chỉ quan sát Hero `minion_prince`, `queen`, `warden`, Event `event_ice_hound/ice_minion/icegolem/ramrider/yeti`; **chưa quan sát live trên P6.7.1**, và King/RC/Duke/Rage/CC/Siege vẫn **NOT OBSERVED**.

**P1.4 — Benchmark accuracy**

- Bỏ `deploy_s` gộp thời gian chờ; `[BENCH]` (trong `Attack._log_bench`) ghi riêng:
  - Mốc: `opponent_accepted_at` và các mốc tương đối `camera_ready_ms`, `army_ready_ms`, `first_tap_ms`, `battle_started_ms`, `first_drop_ms`, `battle_total_ms`.
  - Thời gian ms: `onnx_ms`, `geometry_ms`, `prepare_ms`, `planning_ms`, `selection_ms`, `batch_exec_ms`, `verify_ms`, `event_wait_ms`, `event_deploy_ms`, `hero_deploy_ms`, `spell_deploy_ms`, `special_deploy_ms`, `final_scan_ms`, `initial_army_deploy_ms`.
  - Bộ đếm: `verified_troops`, `verified_initial_troops`, `initial_troops_per_s`, `requested_taps`, `confirmed_command_taps`, `uncertain_taps`, `batch_count`, `memuc_processes`, `frame_count`, `ocr_calls`, `remaining_troops`, `unreadable_slots`, `reward_interrupts`.
- Tốc độ quân ban đầu = `verified_initial_troops / (initial_army_deploy_ms/1000)`; `initial_army_deploy_ms` trừ `event_wait_ms` (thời gian popup/quân sự kiện), chỉ tính quân thường đã OCR xác minh; `verified_troops` chỉ tăng từ chênh lệch OCR thực. `requested_taps` không dùng làm số quân đã thả; `confirmed_command_taps` chỉ tăng sau khi lệnh MEMUC trả về thành công; `uncertain_taps` cho batch unresolved/timeout/lỗi giao nhận.

**P1.5 — Pause / Resume / Stop**

- `GuestInput._guest` giữ `drain=True`: khi Pause/Stop giữa batch đang chạy, lệnh guest hiện hành chạy hết rồi mới báo `InterruptedError` kèm `completed=True`; không kill giữa Android shell, không gửi batch mới, không báo STOP trước khi lệnh kết thúc (log `[INPUT] key=...` ghi sau khi cleanup).
- `Attack._send()` xử lý `InterruptedError`: chưa gửi → xoá pending, không đếm tap; đã gửi xong → giữ pending để xác minh khi Resume. `TroopGroup` khi `fresh()` giữ batch `sent` để xác minh lại (`verify_at=0`), không phát lại; batch `ready` chưa gửi tiếp tục sau Resume. Batch bị timeout/hủy → `uncertain`, không phát lại.
- Đo an toàn trên MEmu thật: hủy trước khi gửi **1,7 ms**; hủy giữa batch 8/20 → **554,5 ms** request→return (batch chạy hết), 16/60 → 1655,4 ms; không gửi lệnh nào sau khi cancel, `TouchStates` rỗng sau đo. **Chưa đo Pause/Resume/Stop trong trận thật** (không có ngân sách); chưa kết luận PASS cho P1.5.
- Trong phiên đo, MEmu có lúc bị thu nhỏ tự nhiên; thử đường phục hồi `FrameSource.restore` (không gửi input) nhưng không nhận được frame trong 4 s và foreground đổi sang MEmu → ghi nhận **chưa xác minh**, không phát input khi chưa có frame.

**P1.6 — Clean code / Ponytail**

- Đã xóa: `InputController` Win32 cũ, các hằng số/hàm chỉ phục vụ backend cũ trong `device/input.py`; nhánh retry một điểm cũ (`can_retry`, `retry_card`) không còn dùng; các field metric giả (`waves`, `batches`, `taps_sent`, `verified_batches`, `final_remaining`, `remaining_unreadable`, `deploy_done_ns`) đã bỏ; `direction`/`batch` không dùng trong `TroopGroup`.
- Tách `features/deploy_cards.py` (chọn ô, đọc số lượng, thả quân/tướng/CC-Siege/phép, skip ô) khỏi `features/deploy.py` (ONNX/zoom/PrepareAttack/kế hoạch/Final Army Scan); bỏ vẽ ảnh khỏi deploy/attack, chuyển vào `vision/evidence.py` (`field_evidence`, `plan_evidence`, `positions_evidence`, `ocr_failure_evidence`); gom `ensure_selected`, `_read_count`, `_move_card`, `find_slot`, `quantity_roi`.
- Line count trước → sau:
  - `features/deploy.py`: 608 → 333
  - `features/deploy_cards.py`: mới → 415
  - `features/attack.py`: 545 → 591
  - `features/troop_batch.py`: 348 → 453
  - `device/input.py`: 305 → 267
  - `features/all_troops.py`: 162 → 173
  - `vision/army.py`: 285 → 318
  - `vision/evidence.py`: 219 → 343
  - `features/reward.py`: 168 → 190
  - `features/search.py`: 124 → 126
- Hàm nghiệp vụ mới/chỉnh chủ yếu dưới 50 dòng; còn `deploy_special` 54, `deploy_spell` 53 dòng (luồng chọn/thả/xác minh riêng), và `handle_reward`/`search_step` cũ đã >50 dòng từ trước. Các file >300 dòng được giữ do trách nhiệm rõ ràng (state machine trận/batch, 4 loại thẻ deploy, OCR/card recognition, evidence drawing) và không tạo thêm framework hay wrapper.
- Docstring tiếng Việt cho hàm nghiệp vụ mới; `git diff --check` sạch; các module compile thành công. Test Python cũ trong `tests/` là di sản (nhiều test đã fail từ baseline 8189cca vì API `main.input_for`/`docs/evidence` cũ), không dùng làm nghiệm thu và không tạo mock mới.

**P1.7 — Debug image evidence**

- `vision/evidence.py::_unique_path()` thêm hậu tố `_02`, `_03`… khi tên đã tồn tại: không ghi đè ảnh trước bằng ảnh sau; `ocr_failure_evidence()` lưu bộ ảnh trước/sau batch, crop chân dung, ROI số lượng, ROI viền chọn, ảnh frame Final Scan và file kết quả từng profile OCR, có suffix tránh trùng.
- `plan_layers()` gộp các tap trùng tọa độ thành số quân tại từng điểm, đánh số thứ tự, hiển thị trạng thái `PLANNED/SENT/UNCERTAIN/FAILED` ở điểm và `VERIFIED/PARTIAL` ở wave; không tô `VERIFIED` cho từng điểm khi OCR chỉ chứng minh tổng nhóm. Ảnh plan có biên ONNX (`boundary`), cạnh chọn, điểm thả, mũi tên hướng, vị trí Hero/Rage.
- Khi `DebugLogImg` tắt (`evidence_dir is None`), mọi hàm evidence thoát trước khi cắt/vẽ/OCR chẩn đoán.
- Evidence trên Git: `docs/evidence/p6_7_1/ice_minion/` (ảnh thanh quân P6.7 trận 7/10, crop portrait/ROI/border, `ocr_profiles.txt`) và `docs/evidence/p6_7_1/benchmarks/input_benchmark.txt`. Ảnh cũ chỉ là bằng chứng chẩn đoán lỗi P6.7, không phải nghiệm thu P6.7.1.

### So sánh với MyBot

| MyBot PHMOD v17.1 | AutoClashBot P6.7.1 |
|---|---|
| `DropOnPixel.au3`: chia quân theo điểm, dư rải theo bước, ít quân hơn điểm rải đều | `all_troops.drop_sequence`: cụm theo từng điểm, ví dụ 12/4 = 3,2,3,2 kiểu MyBot; tổng tap = số quân; 1 quân lấy giữa |
| `GetVectorPixelOnEachSide2`, `GetPixelDropTroop`, `_FindPixelCloser`: slots/Further Points | `vision/geometry.vector_points`, `plan_wave`: giữ SlotsPerEdge, Giant động, Further Points, ONNX valid mask, cạnh Event đảo chiều |
| `SelectDropTroop` kiểm tra attack page; `AttackClick` che vùng y>555 | `select_card` xác minh viền+chân dung trên frame mới; mask ONNX giới hạn y<535 nên không chạm thanh quân |
| `KeepClicks`/`ReleaseClicks`: gom click rồi release một lần qua minitouch, nhóm giới hạn | `GuestInput.click_batch`: một lệnh guest evdev cho cả batch (mặc định 8, gap 20 ms), giới hạn 16, drain có kiểm soát |
| `VerifyStandardTroopDeployment`: chờ 200 ms rồi OCR small/big, không coi OCR rỗng là 0 | `troop_batch._verify` sau khi gửi xong, chờ `VERIFY_DELAY=0.15 s`, OCR 3 profile trên frame mới, retry None có giới hạn, không coi None là 0 |
| `LaunchTroop2`: Standard `MatchTroopWaveNb=1`, `MaxWave=1` | Bỏ metadata multi-wave giả; mỗi thẻ một wave nhiều batch |
| `dropHeroes`/`CheckHeroesHealth`: thả + kiểm tra vạch máu; `dropCC`: thả không kiểm chứng | Hero xác minh vạch máu 2 frame mới; CC/Siege xác minh dương 2 frame (ô trống/x0), từ chối mất template đơn lẻ |
| `ReturnHome`/`AttackReport`: giữ luồng kết quả về làng | Giữ nguyên luồng reward/result/home, bổ sung mốc và bộ đếm benchmark |

### Benchmark

Điều kiện: MEmu thật index 2, 860×732, cửa sổ bị che, điểm nước trống (12,450), không tiêu lượt trận. Các số P6.7 lấy từ báo cáo P6.7 cùng đợt; chỉ so sánh các số đo tương đương, số N/A không suy thành 0.

| Metric | P6.7 | P6.7.1 | Improvement |
|---|---:|---:|---:|
| First drop ms | chưa tách; log có ~17 s từ chọn ô đến `IN_BATTLE` (19:29:46→19:30:03) | N/A — không chạy trận thật; đã thêm mốc và cho phép thả tại `OPPONENT_FOUND` | — |
| Initial deployment ms | gộp trong `deploy_s` 38,1–149,6 s (có chờ popup) | N/A trận thật; đã tách `initial_army_deploy_ms` loại `event_wait_ms` | — |
| 8 troop batch ms | 2308,8 (Dragon, gap 40) | **743,7** cùng gap 40 (741,1; 746,3); **610,1** mặc định gap 20 (594,4; 625,8) | **3,1×** cùng gap 40; **3,8×** mặc định |
| Verified troops/s | 3,46 (mẫu 8/2,3088) | N/A verified live (chưa có trận); throughput tap đo an toàn 13,1 tap/s tại 8/20, 10,8 tap/s tại 8/40 | ~3,8× throughput tap (chưa phải verified live) |
| MEMUC processes | trung vị 12/trận (bảng P6.7) | 1 lệnh/batch + 1 discovery/phiên; chưa đo trận thật | không tăng |
| Captures | trung vị 1357/trận | N/A trận thật | — |
| OCR calls | trung vị 99/trận | N/A trận thật; thêm tối đa 1 profile khi `coc-t-b`/`coc-t-s` lệch | — |
| Remaining troops | 8/10 trận = 0; 2 trận `unreadable=1` | N/A trận thật; replay ảnh cũ trận 7/10 đọc 13/8 thay vì `None` | — |
| Pause latency | probe guest vô hại P6.7: 723,9 ms (600 ms command, hủy ~150 ms) | hủy batch đang chạy 8/20: **554,5 ms** request→return; hủy trước khi gửi 1,7 ms (probe an toàn, không phải trận thật) | ~1,3× so với probe P6.7; trận thật N/A |
| Stop latency | chưa đo trận thật | N/A trận thật; cùng đường drain, dừng sau khi batch hiện hành kết thúc; probe hủy batch 554,5 ms | — |

### Kết quả từng trận

Không có trận nào được chạy cho P6.7.1 vì chưa có ngân sách trận mới; không công nhận kết quả P6.7 cũ cho phiên bản mới.

| Battle | Troops | Event | Hero | Rage | CC | Time | Result |
|---|---|---|---|---|---|---|---|
| — | — | — | — | — | — | — | Chưa chạy trận P6.7.1 (chưa có ngân sách); P6.7 nền vẫn là 8/10 hoàn tất, 2 `EVENT_TROOP_UNRESOLVED` |

### Ảnh và log bằng chứng

- `docs/evidence/p6_7_1/ice_minion/ocr_profiles.txt`: đối chiếu profile OCR và kết quả replay sau sửa của trận 7/10.
- `docs/evidence/p6_7_1/ice_minion/battle_07_10_army_after_8taps.png`, `battle_07_11_army_final.png`, `battle_07_portrait.png`, `battle_07_quantity_roi.png`, `battle_07_selected_border.png`: bằng chứng trận 7.
- `docs/evidence/p6_7_1/ice_minion/battle_10_*`: bằng chứng trận 10.
- `docs/evidence/p6_7_1/benchmarks/input_benchmark.txt`: log benchmark input đã lọc, gồm baseline P6.7, legacy A/B, probe Win32 C, evdev D, batch/gap, hủy batch, kiểm tra cursor/foreground và touch state.
- Chưa có ảnh đại diện trận P6.7.1 trên Git vì chưa chạy trận; không đưa ảnh P6.7 cũ lên để giả làm bằng chứng nghiệm thu mới.

### Lỗi chưa giải quyết / chưa quan sát được

- **Chưa nghiệm thu live P6.7.1** (không có ngân sách trận mới): chưa xác minh Ice Minion trong trận MEmu thật, chưa chạy 10 trận liên tiếp, chưa có `First drop ms`, `Initial deployment ms`, verified troops/s, captures/OCR thực chiến của phiên bản mới.
- **Ice Minion live: NOT OBSERVED** trên phiên bản P6.7.1 (chỉ replay ảnh cũ và review code).
- **CC/Siege: NOT OBSERVED** (chưa có trận thật; code xác minh dương nhưng chưa qua thực chiến).
- **Hero King, Royal Champion, Dragon Duke; Rage Spell; CC/Siege; nhiều cạnh** trên P6.7.1: NOT OBSERVED (P6.7 cũ chỉ thấy Queen, Minion Prince, Warden, một số quân sự kiện).
- **Pause/Resume/Stop giữa trận thật và popup xuất hiện giữa lúc guest command đang chạy: NOT OBSERVED.** Đo an toàn cho thấy batch 8/20 không thể hủy tức thời (tối đa ~0,6 s) nhưng không phát batch mới và không báo Stop trước khi lệnh xong.
- **Mất HWND/thu nhỏ tự nhiên:** trong phiên đo có gặp MEmu bị thu nhỏ; đường phục hồi `FrameSource` không trả frame trong 4 s và foreground đổi sang MEmu, nên ghi nhận chưa xác minh; không gửi input trong trạng thái chưa có frame. (Không phải thay đổi mã P6.7.1; cần kiểm chứng lại riêng.)
- **File lớn còn lại:** `features/attack.py` 591 dòng (state machine trận), `features/troop_batch.py` 453 dòng (lifecycle batch), `features/deploy_cards.py` 415 dòng (4 luồng thẻ), `vision/evidence.py` 343 dòng, `vision/army.py` 318 dòng; đã tách theo trách nhiệm, không tạo framework/wrapper mới.
- Test Python di sản trong `tests/` không được dùng làm tiêu chí nghiệm thu; baseline đã có test fail và còn import API cũ (`InputController` đã xóa theo dọn dead code).

### Definition of Done — trạng thái

- Đã sửa thời điểm bắt đầu triển khai: **mã xong**, chưa đo live (PARTIAL).
- Ice Minion kiểm chứng thực tế: **chưa** (replay ảnh cũ PASS logic; live NOT OBSERVED) → PARTIAL.
- Sửa verification timing: **xong** (mã + test logic/compile).
- CC/Siege không xác minh sai do mất template: **mã xong**, live NOT OBSERVED.
- DropOnPixel phù hợp MyBot: **xong**.
- Benchmark tốc độ thực tế: **đo an toàn trên MEmu thật**, chưa đo trong trận.
- Không chiếm chuột, không mất tap ngoài kiểm soát: kiểm tra cursor/foreground/`TouchStates` đạt trong probe an toàn; chưa xác minh số tap/quân trong trận thật.
- Pause/Resume/Stop: **mã + probe hủy batch đạt**, chưa kiểm chứng trận thật → PARTIAL.
- Ảnh/log trên Git: **đã có** evidence chẩn đoán lỗi + benchmark; chưa có ảnh trận mới.
- Dọn code: **xong** (dead code xóa, tách file/hàm, docstring).
- Tiêu chí 10 trận thật liên tiếp: **chưa thực hiện** → **PARTIAL**, cần ngân sách trận P6.7.1 trước khi nghiệm thu.
