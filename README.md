# AutoClashBot

Công cụ Python cá nhân cho Clash of Clans trên MEmu: chụp vùng game, quan sát màn hình, đọc tài nguyên tại làng chính (HOME), và chạy Battle thường khi được bật riêng.

## Cài đặt

- Windows 10/11, **Python 3.12 x64**, MEmu đang chạy Clash of Clans với giao diện tiếng Anh.
- Vùng nội dung Android phải đúng **860×732**, không tính viền Windows. Có thể để cửa sổ mất focus hoặc bị che. Nếu cửa sổ đã ghim bị thu nhỏ, bot thử khôi phục ở nền và chỉ tiếp tục khi xác minh được khung hình mới. Bot không đổi độ phân giải, không ép foreground hay chiếm chuột vật lý.
- Chạy bằng CMD hoặc terminal Windows. `run.bat` tạo `.venv` nếu chưa có; không tự cài thư viện.

```bat
run.bat
rem Nhấn Q, rồi cài thư viện nếu dùng nhận diện, OCR hoặc Battle:
.venv\Scripts\python.exe -m pip install -r requirements-m5.txt
```

Nếu tự tìm MEMUC không được, đặt `AUTOCLASH_MEMUC` thành đường dẫn tuyệt đối tới `memuc.exe`. Lấy index từ `memuc listvms` và thay `2` bằng index của bạn. Chế độ có thao tác vào game bắt buộc đặt index.

## Cách chạy

```bat
set "AUTOCLASH_MEMU_INDEX=2"
run.bat --observe
run.bat --storage --debug-log --evidence-dir "%TEMP%\AutoClashBot-OCR"
run.bat --attack --max-battles 0 --debug-log
```

Chạy từng lệnh riêng và nhấn **S** để bắt đầu. `run.bat` không tham số mở GUI tiếng Việt; chọn đúng MEmu và bấm Bắt đầu khi sẵn sàng. Mặc định Chỉ đọc tài nguyên, không tìm trận. Trong Cài đặt có thể lưu một tệp JSON trong thư mục người dùng. GUI và các lệnh CLI dưới đây chạy cùng runtime. `--observe` nhận diện mà không bấm. `--storage` đọc số hiện tại và sức chứa tối đa của Gold, Elixir, Dark Elixir tại HOME bằng các bảng thông tin miễn phí, không tìm trận. Số không đọc được không được xem là 0. Phiên `--storage` kết thúc sau một chu kỳ; muốn đọc lại, nhấn S để mở phiên mới. Có thể dùng `--storage --auto-start` để chạy một chu kỳ rồi tự thoát.

`--attack --max-battles 0` kiểm tra OCR tích hợp qua luồng Battle nhưng không nạp ONNX, không bấm mở menu/tìm trận hoặc thả quân. Bot chỉ tự bấm vào bảng thông tin tài nguyên tại HOME và chờ trong cùng phiên cho đến khi dừng. Khi game trở lại HOME từ Battle Menu, bot đọc lại số hiện tại, dùng lại Max còn hợp lệ.

| Phím | Thao tác |
| --- | --- |
| S | Start: bắt đầu một phiên |
| P | Pause: tạm dừng, giữ phiên |
| R | Resume: kiểm tra lại cửa sổ, tiếp tục phiên |
| T | Stop: kết thúc phiên, không tắt MEmu |
| Q / Ctrl+C | Thoát |

Battle là chế độ riêng, chỉ chạy khi đã được phép tìm trận. Cần model ONNX 3 lớp đã xác minh, đặt ngoài repo: `run.bat --attack --model "D:\models\deploy_zone.onnx" --max-battles 2`. Số 2 chỉ là ví dụ; cả Find và Next đều tính vào giới hạn tìm đối thủ. Bot đọc tài nguyên đầu phiên và khi về làng trước khi tiếp tục; Pause/Resume giữ Max đã xác minh, Stop rồi Start tạo phiên và dữ liệu mới. Bot không dùng Gems, không chạy Ranked. Có thể dùng `--manual-rewards` để tự chọn thưởng. Xem `run.bat --help` cho các tham số đang hỗ trợ.

## Chỉ dò OCR đối thủ, không đánh

Chỉ dùng khi đã được phép dùng Gold tìm đối thủ. `--search-only` không nạp model ONNX, không thả quân/phép, không bật tự nhận thưởng. Đặt `--max-battles` thành số lượt dương đã được phép; lượt Find và các lần Next đều tính vào số này.

```bat
set "AUTOCLASH_MEMU_INDEX=2"
run.bat --search-only --max-battles 10 --auto-start --debug-log --evidence-dir "%TEMP%\AutoClashBot-Scout"
```

Số 10 là ví dụ; thay cả index và giới hạn cho phù hợp. Bỏ `--auto-start` nếu muốn nhấn S để bắt đầu. Search Only và Attack dùng chung bộ lọc: `--min-gold`, `--min-elixir`, `--min-dark` (mặc định 50.000 / 50.000 / 0). Ngưỡng 0 bỏ qua, bằng ngưỡng là đạt. `--loot-mode and` mặc định yêu cầu tất cả tài nguyên bật đạt; `--loot-mode or` chỉ cần một. Search Only ghi quyết định nhưng vẫn Next cả khi ACCEPT để thu mẫu. Attack chỉ triển khai khi đạt bộ lọc; cả hai chế độ yêu cầu giới hạn lượt và chỉ Next khi xác minh phí Gold. Không đủ ngân sách hoặc phí chưa rõ thì thoát bằng End Battle đã nhận diện và về làng. DebugLogImg lưu frame game đã che HUD danh tính và crop OCR.

## Nhật ký và lỗi thường gặp

- **DebugLog**: thêm `--debug-log` để bật chi tiết trên console và `logs/coc_core.log`. Kết quả HOME ghi một lần mỗi lượt đọc: số hiện tại / Max, phần trăm khi đủ dữ liệu và `N/A` khi chưa xác minh. **DebugLogImg**: GUI lưu vào `debug_images/` khi không chọn đường dẫn; CLI bật qua `--evidence-dir <thư mục>`. Ảnh crop HUD, ROI và bảng Max không được ghi vào `logs/`. Giữ dữ liệu thô riêng tư.
- **Không thấy MEmu / sai index**: kiểm tra game đã mở và giá trị từ `memuc listvms`.
- **Sai kích thước / ảnh đen**: xác nhận client game là 860×732. Nếu khôi phục nền không trả ảnh mới trong thời hạn, bot dừng gửi lệnh thay vì dùng frame cũ.
- **OCR chưa xác minh hoặc popup lạ**: kiểm tra màn hình và log, không bấm đoán. Chạy lại tại HOME sau khi tình trạng đã rõ.
- **Thiếu module**: chạy pip từ đúng `.venv` Python 3.12 x64. Với Battle, kiểm tra đường dẫn ONNX riêng.

Mã nhận diện tách theo nhóm màn hình, thanh quân, tài nguyên, trinh sát và ảnh bằng chứng. Mỗi phiên chỉ dùng một bộ template, OCR và frame hiện tại. Đọc thêm: [Kiến trúc](docs/ARCHITECTURE.md), [Hướng dẫn sửa code](docs/DEVELOPMENT.md), [Lịch sử và bằng chứng](docs/CHANGELOG.md).
