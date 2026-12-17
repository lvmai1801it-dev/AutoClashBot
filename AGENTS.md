# Hướng dẫn cho Agent

- AutoClashBot dùng **Python 3.12 x64**. Theo **Ponytail FULL**: đơn giản, dễ hiểu, mượt, nhẹ. Ưu tiên bỏ dư thừa và dùng lại code có sẵn; không thêm framework, dependency hoặc tính năng ngoài yêu cầu.
- Đọc [kiến trúc](docs/ARCHITECTURE.md) và [hướng dẫn sửa code](docs/DEVELOPMENT.md) trước khi sửa. Tham khảo triển khai thực tế của MyBot PHMOD và REKTBOT; không sao chép cả dự án/tài nguyên bên thứ ba. Giữ docstring nghiệp vụ tiếng Việt.
- Bắt đầu bằng kiểm tra Git, code, log và trạng thái thực tế. Không ghi đè thay đổi chưa commit, xóa dữ liệu người dùng hay đưa log/ảnh toàn màn chứa thông tin riêng lên Git.
- Kiểm thử chức năng trên **MEmu thật, Clash of Clans thật**, vào đúng production bằng `run.bat`. Không tạo mock, unit test giả, ảnh/dữ liệu OCR tổng hợp hoặc test runner mô phỏng. Giữ test Python không liên quan đang có; không lấy chúng làm tiêu chí nghiệm thu chức năng.
- Dùng đúng instance và kích thước nội dung 860×732. Không chiếm chuột, không ép foreground, không tự đổi độ phân giải, không restart MEmu hoặc đổi tài khoản. Không phát sinh giao dịch, tiêu Gems hay thao tác vượt phạm vi/ngân sách từng nhiệm vụ.
- Ghi bằng chứng đúng phiên, đối chiếu ảnh bằng mắt trước khi báo PASS. Không biến OCR lỗi thành số 0, không lặp thao tác chưa biết kết quả, không gộp kết quả nhiều SHA thành một chuỗi đạt.
- Nếu lỗi: tự tìm nguyên nhân, sửa tối thiểu, đối chiếu ảnh thật, thử lại thật, báo kết quả. Không kết thúc ở bước code xong hoặc một lần thử lỗi; chỉ dừng khi đạt, có blocker cần người dùng hoặc được yêu cầu dừng.
- Không push `main` trước khi đạt các điều kiện đã giao; không force push. Không đưa mốc/ngân sách của đợt kiểm thử cũ thành quyền mặc định.
