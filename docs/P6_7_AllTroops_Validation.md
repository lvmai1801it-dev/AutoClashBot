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
