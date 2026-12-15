# AutoClashBot Python: kiểm thử MEmu ngày 15/12/2026

## Kết quả

- **10/10 lượt tìm đã sử dụng**, không tìm thêm. Cả đợt có **4 trận đạt trọn quy trình**; 6 lượt trước khi sửa không tính đạt. Trong phiên kiểm tra bản sửa cuối, **3/3 trận đạt**, bot tự về làng và dừng đúng giới hạn. Đạt quy trình không đồng nghĩa thắng trận.
- Windows, MEmu 860×732, Battle thường. Cú bấm thử nền qua lệnh guest của MEmu không ghi nhận giữ chuột, đổi vị trí con trỏ hay đổi cửa sổ đang dùng. Bot không dùng ADB.
- **119/119 unit test đạt** trên Windows. Phiên cuối ghi 2.867 vòng, 0 lỗi trong khoảng 6 phút 47 giây.

| Lượt cả đợt | Quân và phép xác nhận | Quà ghi nhận / xử lý | Yeti đã thả | Kết cục |
| --- | --- | --- | ---: | --- |
| 8 | 6 Rồng Điện, 1 Rồng, 2 Hero, 4 Rage, 1 Freeze | 1/1 | 2 | Kết quả → làng |
| 9 | 6 Rồng Điện, 1 Rồng, 2 Hero, 4 Rage, 1 Freeze | 2/2 | 4 | Kết quả → làng |
| 10 | 6 Rồng Điện, 1 Rồng, 2 Hero, 4 Rage, 1 Freeze | 0/0 | 0 | Kết quả → làng; dừng đúng giới hạn |

Cả ba trận xác nhận Rage và Freeze về x0 bằng ảnh mới sau thao tác. Phiên cuối không ghi nhận bỏ lượt Next. Lượt 10 không có sự kiện popup trong log; không kết luận về một mốc thưởng mà game không hiện hoặc bot không ghi được. Log đôi lúc nhận diện khung chuyển cảnh là UNKNOWN nhưng tự nhận lại, không khiến phiên cuối dừng.

## Các lỗi phát hiện trước bản sửa cuối

| Lượt | Hiện tượng | Thay đổi |
| --- | --- | --- |
| 1 | Dừng tại ô Rage/Freeze chưa có mẫu. | Thêm mẫu phép, thả vào phía trong căn cứ theo ONNX và xác nhận số lượng giảm. |
| 2 | Ô Rồng đã chọn nhưng viền trắng làm mất xác nhận và đọc x1 thành x11. | Tìm đúng viền và loại cạnh sáng khỏi vùng OCR. |
| 3 | Không nhận ra màn trinh sát với nút Next có giá. | Nhận Next có giá kèm End Battle hoặc đồng hồ trinh sát. |
| 4 | Ảnh chân dung Rồng bị cắt mép sau khi chọn. | Nới vùng so khớp; có ảnh hồi quy từ đúng ô đã lỗi. |
| 5 | Đã thả hết Yeti nhưng không đọc được x0 xám. | Thêm mẫu x0 từ trận thật; không coi mọi ô không đọc được là hết quân. |
| 6 | Đạt trọn quy trình. | Xác nhận quà, Yeti và tự về làng. |
| 7 | Sau quà cuối trận, màn Victory 100% đặt nhãn thấp hơn vùng dò cũ. | Dò nhãn Victory ở đúng vùng và xác nhận nút Return Home trước khi bấm. |

Bản này cũng phân biệt hộp thoại ngắt do không hoạt động với màn làng. Không đưa log thô, tên đối thủ, ảnh toàn màn, cấu hình tài khoản hoặc model ONNX vào commit.
