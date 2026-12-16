# P5.2: kiểm thử MEmu, đợt 16/12/2026

**Chưa đạt nghiệm thu 10 trận liên tiếp trên cùng bản.** 8/10 lượt đã được đặt ngân sách. Các source khác nhau; bảng dưới chỉ ghi những gì đã xác minh.

MEmu 9.5.6.1, instance 2, render 860×732, DPI 96, Python 3.12.10. Dùng Capture BitBlt và MEMUC guest touch. Không restart MEmu, không dùng ADB hoặc chuột Windows để phát thao tác.

| Trận | Source | Quân xác minh | Hero xác minh | Rage | Battle Result → Home | Trạng thái |
| --- | --- | --- | --- | --- | --- | --- |
| 01 | `39ad2fe` | edragon x9 | rc; minion_prince; barbarian_king | 4/4 | True → True | PARTIAL |
| 02 | `786f840` | balloon x2; edragon x9 | rc; minion_prince; duke; barbarian_king | 4/4 | True → True | PARTIAL |
| 03 | `786f840` | balloon x2; edragon x9 | rc; minion_prince; duke; barbarian_king | 4/4 | True → True | FULL PASS |
| 04 | `786f840` | edragon x1 | — | 0/4 | True → True | PARTIAL |
| 05 | `efd3735` | balloon x2; edragon x9; event_yeti x3 | rc; minion_prince; duke; barbarian_king | 4/4 | True → True | FULL PASS |
| 06 | `efd3735` | balloon x2; edragon x9 | rc; minion_prince; duke; barbarian_king | 4/4 | True → True | FULL PASS |
| 07 | `efd3735` | balloon x2; edragon x9 | rc; minion_prince; duke; barbarian_king | 4/4 | True → True | PARTIAL |
| 08 | `efd3735` | balloon x2; edragon x9; event_cookie x6 | rc; minion_prince; duke; barbarian_king | 4/4 | True → True | PARTIAL |

## Giới hạn kiểm thử

- Trận 1: Duke và Balloon chưa được triển khai; Rage x4 → x0 nhưng các điểm dùng gần nhau. Grand Warden không nằm trong đội hình này.
- Trận 2: tìm trên bản đầu trước khi dừng; nối vào chính đối thủ đó với bản sửa và bộ chặn mọi lượt tìm. Timer đã chạy nên không xác minh được zoom từ trạng thái trinh sát; không tính Full Pass.
- Trận 3 đạt; trận 4 đã dùng 1 Electro Dragon nhưng màn hình sau cú thả không được nhận diện. Bot dừng không bấm lặp; ảnh kết quả xác minh số quân đã dùng, và Return Home được xác minh riêng.
- Từ trận 5, bản sửa bổ sung hai dấu hiệu HUD (Surrender và Overall Damage), chờ xác minh không bấm lặp và lưu ảnh chẩn đoán nếu vẫn mất trạng thái. Chỉ dùng tối đa 6 lượt còn lại; kiểm tra lại đội hình trên Army Confirm trước mỗi lượt.
- Không ghép các tiến trình hoặc commit thành một bài chạy duy nhất.
- Đội hình ban đầu gồm 9 Electro Dragon, 2 Balloon, Royal Champion, Minion Prince, Dragon Duke, Barbarian King và 4 Rage. Chưa kiểm thử Grand Warden trong đợt này.
- Popup Ice Wizard x20 của trận #7 P5.1 đã được xác minh nhận diện trên ảnh lưu (replay). Không ghi nhận đây là nhận/thả Ice Wizard trực tiếp.
- Input trước/sau được lấy mẫu trong từng lần MEMUC. Cursor có thể do người dùng tự di chuyển; không lấy mẫu để suy ra đã chứng minh mọi chế độ che khuất.

## Thay đổi và bằng chứng

- MyBot PHMOD 17.6: dùng mẫu AttackBar ImgXML của Duke và Balloon, lấy tín hiệu thanh máu của Hero sau triển khai thay vì tín hiệu đổi ảnh. REKTBOT: giữ cơ chế pinch và ONNX, chờ khung hình ổn định, rải Rage trong danh sách điểm an toàn.
- Regression: 135 test PASS trên Windows; git diff --check PASS. Không dùng replay hoặc unit test thay cho MEmu.
- Bảng benchmark tách Capture, Vision, ONNX, collector matching, chọn cạnh và điểm spell; khác bản đồ và số mẫu nhỏ, không đủ để kết luận tăng tốc. P5.1 median toàn bộ ~3657,50 ms, ONNX riêng ~1828,28 ms. Dữ liệu lần này nằm trong benchmark.csv.
- Các ảnh đưa lên repo chỉ lấy từ thanh quân, vùng bản đồ không chứa HUD tài khoản, nút kết quả hoặc nút về làng. Tọa độ Rage được đánh dấu trên bản sao dùng làm bằng chứng.
- assets.csv ghi SHA-256 tài nguyên. Template ImgXML lấy từ bản MyBot của người dùng, không phân phối lại trong Git. Một số portrait cục bộ đã được người dùng chỉnh từ trước; không stage chung.

## Run stopped after match 08

- 8 of 10 authorized paid searches; no ninth or tenth search was sent. Three FULL PASS (#3, #5, #6), five PARTIAL. Eight confirmed Home returns: seven by the runner and one supervised (#4).
- Confirmed by post-action frames: 27 hero deployments, 28 Rage, 12 Balloons, 64 Electro Dragons (including one from the #4 result), and nine event troops (three Yeti, six Cookie).
- #7: unused slot 10 was incorrectly labeled occupied against bright terrain. All seven real cards on the bar were deployed; this is still marked PARTIAL.
- #8: one timed reward was missed; a subsequent Cookie grant was deployed x6. Battle Result and Home were confirmed, but the next free Battle menu open never reached ATTACK_MENU. The controller stopped before sending any further paid search. The latest separate capture confirms HOME. The exact reason the menu did not open was not verified.
- Planning P50: 3,845.525 ms (n=8), including ONNX 1,905.870 ms and collector matching 1,848.840 ms as separately calculated P50s. This is not a same-scene speedup comparison.
- 245/246 MEMUC actions had unchanged cursor and foreground samples. One had both values change, so non-interference is not established for every sample. Gameplay actions used MEMUC guest touch, not a Windows mouse injector.
