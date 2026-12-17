# Lịch sử AutoClashBot

Kết quả dưới đây áp dụng cho phiên bản và máy đã thử, không phải SLA. Lượt tìm thật, trận thả đủ và kết quả về HOME là ba số khác nhau. Các báo cáo gốc đã hợp nhất vẫn đọc được ở commit lịch sử; giữ các crop/CSV và báo cáo bằng chứng P5 tại đường dẫn hiện có.

## Nền tảng Python: M1–M5

| Mốc | Thay đổi, xác minh và giới hạn |
| --- | --- |
| **M1 / M1.1** | Console S/P/R/T/Q, một Lifecycle và Session; chặn run loop lồng, ghi ID khi bắt đầu và tổng kết khi dừng. Xác minh phím thật trên Windows; không game input. [Kế hoạch gốc][plan] và `70b5528`. |
| **M2 / M2.2** | Tìm đúng instance, xác minh HWND render/PID/tên/cửa sổ cha/DPI và khóa 860×732. M2.2 ghi 865 vòng trong 432,375 s không lỗi; Qt render rỗng hiếm chưa thấy tự nhiên. [Báo cáo M2.2][m2]. |
| **M3 / M3.1** | BitBlt/DIB BGRX, đệm native theo HWND, không phát lại frame cũ; bổ sung kiểm tra BGR của frame nghi đồng nhất. M3 xác minh che cửa sổ và kiểm soát GDI. Soak M3.1 3.000/3.000 frame hợp lệ trong 5 phút; baseline loại 8 frame, không suy ra nguyên nhân. [M3][m3], [M3.1][m31]. |
| **M4 / M4.1–3** | Thử primitive Win32, đo đường việc hủy và mouse capture. Post/Send/ControlClick từng giữ capture; các phép đo lịch sử không mặc nhiên đạt điều kiện không chiếm chuột. M4.1 kiểm tra điều phối hủy nhưng giữ khóa. Production hiện đi qua MEMUC GuestInput, không tự hạ về Win32. [M4][m4], [M4.1][m41], [M4.2][m42], [M4.3][m43]. |
| **M5 / P5** | Battle thường opt-in: HOME → trinh sát → thả quân → kết quả → HOME. Ghép mẫu MyBot, pinch/ONNX và OCR TXT từ REKTBOT. Đợt M5 đầu 10 lượt, 5 chu kỳ hoàn tất; sau đó đợt Python ngày 15/12 đạt 4/10, trong đó bản sửa cuối 3/3. Ngưỡng loot, màn giữ reward và nhận diện x0 đều có giới hạn theo mẫu. [M5][m5], [đợt Python][python], `de81257`, `93ef4af`. |

## Giai đoạn Rust (đã kết thúc)

Rust thử nghiệm Device/Capture, input và OCR trên nhánh `rust-migration` (R1–R5). R4.1.3 từng đối chiếu 30/30 giá trị loot trên 10 đối thủ; không coi là số liệu cho Python hay xác nhận mọi tình huống cửa sổ. Sau thử nghiệm, Python tiếp tục là code production duy nhất. Trạng thái backup/xóa nhánh của đợt P6.1 nằm trong báo cáo nghiệm thu P6.1, không phải trạng thái suy ra từ lịch sử này.

## P5.1–P5.4.1

| Mốc | Kết quả chính |
| --- | --- |
| **P5.1** | Điểm thả dự phòng vẫn phải nằm dọc một cạnh ONNX đã xác minh; chờ popup thưởng đến khi rõ. Đợt đầu 6 lượt (4 đủ, 1 partial, 1 interrupted); đợt retest 10 lượt về HOME, 8 đủ và 2 partial. Chưa gặp Rage trong hai đợt. [Đợt đầu](evidence/p5_1/validation_report.md), [retest](evidence/p5_1_retest/validation_report.md). |
| **P5.2** | Nhận Hero qua thanh máu, điều chỉnh portrait, zoom và giãn Rage. 8 lượt trên nhiều SHA, 3 full và 5 partial; không nghiệm thu 10 trận liên tiếp. [Bằng chứng](evidence/p5_2/validation_report.md). |
| **P5.3** | Ổn định chuyển cảnh Battle và kiểm thẻ; 10/10 tự về HOME, 8 full và 2 partial. Các bước tiếp theo xử lý ô x0 compact, Hero dời vị trí sau khi nhận quà và HUD bị nhận UNKNOWN. [P5.3](evidence/p5_3/validation_report.md), [P5.3.1](evidence/p5_3_1/validation_report.md), [x0 retest](evidence/p5_3_1/retest_zero/validation_report.md). |
| **P5.3.2** | Đợt đầu 8 lượt (4 full, 3 partial, 1 interrupted), sửa vùng HUD và đối chiếu Hero trong đúng trận. 2/2 lượt ở SHA sửa đã xác minh đủ; không gộp thành một chuỗi cùng SHA. [Đợt đầu](evidence/p5_3_2/validation_report.md), [retest](evidence/p5_3_2/retest/validation_report.md). |
| **P5.3.3** | Chờ tái nhận cảnh an toàn khi HUD thoáng bất định; 10 lượt, 8 full, 1 partial và 1 interrupted. Chưa chứng minh khả năng xử lý mọi ca mất render. [Bằng chứng](evidence/p5_3_3/validation_report.md). |
| **P5.4** | Tách triển khai/quà khỏi điều phối, giảm thao tác thừa. Bản Rage `05e91df` xác minh 28/28 điểm thả song song hàng lính trong 7 trận; không đồng nghĩa mọi quân đã thả. Audit lại toàn bộ 10 lượt trên hai SHA cho 6 full, 3 partial và 1 interrupted. [Refactor](evidence/p5_4/validation_report.md), [log đợt đầu](evidence/p5_4/live/validation_report.md), [audit](evidence/p5_4_1/validation_report.md). |
| **P5.4.1** | Sửa Ice Wizard bị bỏ khi thẻ màu nhạt; không coi quân sự kiện mất khỏi scan là x0. Thêm đường tìm lại render của đúng PID/Window đã ghim. 9 lượt mới về HOME; trận đích thả Ice Wizard ×22 → ×0, đã đối chiếu crop. Không phải 10 PASS liên tiếp hay đảm bảo mọi sự kiện. `9c4fefb`, `4423d79`. [Bằng chứng thật](evidence/p5_4_1/live/validation_report.md). |

## P6.1 — OCR tài nguyên HOME và dọn dự án

Đọc 3 số hiện tại và 3 sức chứa tại HOME, không Find. MEmu 860×732: 30/30 phép đọc hiện tại trên 10 frame; 12/12 Max trong 4 chu kỳ có ảnh, Pause/Resume giữa popup Dark Max và Stop/Start đọc lại được. Python là production duy nhất; nhánh Rust đã lưu hai tip vào bundle xác minh trước khi xóa. [Nghiệm thu và ảnh P6.1](evidence/p6_1/validation_report.md).

## P6.1.1 — Đưa OCR tài nguyên vào luồng chính

Dùng một đường đọc HOME và dùng chung `StorageScan` với Battle. Lưu sáu giá trị vào Session, cập nhật số hiện tại khi về làng và chỉ mở lại Max còn thiếu hoặc đã mất xác minh. Thêm `--attack --max-battles 0` để kiểm tra tích hợp không nạp ONNX và không gửi thao tác Battle. Không mở rộng OCR đối thủ hay đổi tài khoản trong phiên. MEmu thật: 30/30 số khớp ảnh; ba lần Battle Menu → HOME cùng phiên không mở lại Max. Pause/Resume giữ popup đang đọc; Stop/Start đọc Max lại. Chưa test sau trận đánh thật. [Báo cáo P6.1.1](evidence/p6_1_1/validation_report.md).

## P6.2 — OCR đối thủ không đánh

Thêm `--search-only` để dò OCR trong số lượt Find/Next đã được phép, không nạp ONNX và không triển khai quân. Kiểm tra nút trinh sát, phí Gold, trạng thái mây và đối thủ trùng; xử lý ROI loot có huy hiệu x2. Giữ Battle Menu 11,047 giây rồi về HOME là ca kiểm tra hồi quy: trước bản sửa, đồng hồ timeout OCR tính cả thời gian chưa đọc màn làng. Sửa để chỉ bắt đầu tính khi thực sự đọc, không tăng timeout, và bỏ mẫu dở nếu frame rời HOME.

Trên MEmu thật, một phiên cùng SHA `bb5717e`: 1 Find + 9 Next, 10 đối thủ khác nhau, 30/30 số Gold/Elixir/Dark Elixir khớp đối chiếu bằng mắt, tự về HOME, không triển khai quân. Cả 193 mẫu quan sát của đợt có Find/Next đều là foreground; chưa nghiệm thu Find/Next chạy nền ở đợt này. [Báo cáo P6.2](evidence/p6_2/validation_report.md).

[plan]: https://github.com/lvmai1801it-dev/AutoClashBot/blob/4423d79df723b3784f90e6a515ad690103bef954/Ke_hoach_A_Core_v1.3.md
[m2]: https://github.com/lvmai1801it-dev/AutoClashBot/blob/4423d79df723b3784f90e6a515ad690103bef954/docs/M2_Device_Validation_Report.md
[m3]: https://github.com/lvmai1801it-dev/AutoClashBot/blob/4423d79df723b3784f90e6a515ad690103bef954/docs/M3_Screen_Capture_Report.md
[m31]: https://github.com/lvmai1801it-dev/AutoClashBot/blob/4423d79df723b3784f90e6a515ad690103bef954/docs/M3_1_Capture_Reliability_Report.md
[m4]: https://github.com/lvmai1801it-dev/AutoClashBot/blob/4423d79df723b3784f90e6a515ad690103bef954/docs/M4_Input_Controller_Report.md
[m41]: https://github.com/lvmai1801it-dev/AutoClashBot/blob/4423d79df723b3784f90e6a515ad690103bef954/docs/M4_1_Input_Reliability_Report.md
[m42]: https://github.com/lvmai1801it-dev/AutoClashBot/blob/4423d79df723b3784f90e6a515ad690103bef954/docs/M4_2_Mouse_Capture_Report.md
[m43]: https://github.com/lvmai1801it-dev/AutoClashBot/blob/4423d79df723b3784f90e6a515ad690103bef954/docs/M4_3_Input_Final_Report.md
[m5]: https://github.com/lvmai1801it-dev/AutoClashBot/blob/4423d79df723b3784f90e6a515ad690103bef954/docs/M5_Continuous_Attack_Report.md
[python]: https://github.com/lvmai1801it-dev/AutoClashBot/blob/4423d79df723b3784f90e6a515ad690103bef954/docs/Python_MEmu_10_Search_Report.md
