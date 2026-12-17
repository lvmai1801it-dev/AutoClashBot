# Kiến trúc AutoClashBot

AutoClashBot là ứng dụng console Python trên Windows. Một vòng lặp điều phối mỗi phiên; không cần dịch vụ nền, database hoặc thread nhận diện riêng.

```mermaid
flowchart TD
    A["run.bat / main.py"] --> L["Lifecycle + vòng lặp console"]
    L --> D["Device: khóa instance, kiểm HWND"]
    D --> C["Capture: BitBlt → frame BGRX"]
    C --> V["Screen: trạng thái + OCR trên vùng cần đọc"]
    V --> S["StorageScan: số hiện tại và Max"]
    V --> B["Attack: điều phối một trận"]
    B --> P["Deploy / Reward"]
    S --> G["GuestInput: MEMUC"]
    P --> G
    G --> M["MEmu / Android"]
```

| Khu vực | Trách nhiệm |
| --- | --- |
| [`main.py`](../main.py) / [`run.bat`](../run.bat) | Chọn chế độ, kiểm tra cấu hình, nối thao tác phím và đưa frame mới vào tính năng tương ứng. Mặc định chỉ capture. |
| [`core/`](../core) | `Lifecycle` giữ trạng thái STARTING/RUNNING/PAUSED/STOPPING/STOPPED/ERROR và quản lý bắt đầu/kết thúc; `run_loop` tham phím, xử lý một nhịp, truyền callback hủy cho thao tác có input. |
| [`state/session.py`](../state/session.py) | ID phiên, thời điểm và các bộ đếm. Q/Ctrl+C thoát, Stop không tắt giả lập. |
| [`device/memu.py`](../device/memu.py), [`window.py`](../device/window.py) | Tìm MEMUC, xác minh index/tên/PID và HWND render; hướng phục hồi chỉ tìm lại đúng instance. Khi MEMUC timeout, chỉ chấp nhận fallback Win32 thuộc đúng PID và main HWND đã ghim. |
| [`device/capture.py`](../device/capture.py) | BitBlt vào DIB BGRX top-down, stride 3.440 byte với 860×732. Giữ đệm theo HWND, frame có ID và thời điểm chụp. Bỏ qua frame đồng nhất tạm thời; lỗi kéo dài kết thúc phiên thay vì tái dùng ảnh cũ. |
| [`device/input.py`](../device/input.py) | Production `GuestInput` dùng MEMUC; trước và trong thao tác xác minh target, quyền thao tác, cancellation và mouse capture. Không đổi con trỏ/foreground. `InputController` Win32 cũ không phải backend mặc định. |
| [`vision/screen.py`](../vision/screen.py), [`vision/OCR_Clash_Bot.py`](../vision/OCR_Clash_Bot.py) | Phân loại màn hình từ ảnh thật; đối chiếu template, giải mã glyph TXT theo ROI. Profile dùng lại trong tiến trình; giá trị không chắc chắn không trở thành x0. |
| [`features/storage.py`](../features/storage.py) | Phiên đọc HOME và các bảng Max, không gọi luồng Battle. Số hiện tại và sức chứa là dữ liệu theo phiên, không ghi database. |
| [`features/attack.py`](../features/attack.py) | Một trạng thái trận và một thao tác chờ xác minh; kiểm lượt Find/Next, chuyển HOME/trinh sát/trận/kết quả và xác minh về làng. |
| [`features/deploy.py`](../features/deploy.py), [`vision/deployment.py`](../vision/deployment.py) | ONNX giới hạn điểm thả, nhận dạng thẻ, chọn Hero/quân/phép. Rage chọn một hàng song song đội hình, các ô có số lượng phải giảm sau thao tác. |
| [`features/reward.py`](../features/reward.py) | Chọn thưởng nhận diện được, kiểm popup đóng và quân mới thực sự xuất hiện. Quân sự kiện đã nhận phải được xác minh hết. |
| [`system/`](../system) | Cấu hình, đồng hồ wall/monotonic, logger console/tệp UTF-8 xoay tối đa 5 tệp × 5 MiB; DebugLogImg chỉ chạy khi được bật. |

## Recovery và ranh giới

Frame lỗi hoặc chưa rõ cảnh không được dùng để bấm. Tìm lại cửa sổ không chuyển thiết bị; Delay/timeout của một thao tác được theo dõi bằng `Pending`, xác nhận trên frame mới và không phát lại mù. Khi đổi render, làm mới điều kiện xác minh; khi đổi phiên, tạo trạng thái tính năng mới. Tính năng input chỉ có quyền khi Lifecycle ở RUNNING; Cancel được truyền vào thao tác đang chạy. Không coi mọi gián đoạn MEmu là có thể phục hồi.

Trong Battle, bot chỉ tính một trận đạt sau xác minh quân/nhân vật và đường Battle Result → HOME. Một lần không nhận ra thẻ hoặc không thấy popup không được suy ra từ log thành hoàn thành. Với OCR tài nguyên HOME, tài nguyên hiện tại và dung lượng kho là hai phép đọc khác nhau; không dùng Town Hall làm nguồn sức chứa.

Template đặt tại [`assets/templates/`](../assets/templates), dữ liệu OCR ở [`assets/OcrSamples/`](../assets/OcrSamples), ImgXML có thể bổ sung từ bản MyBot local hợp lệ. Mọi vùng ảnh và tọa độ dùng hệ client game 860×732.
