# Kiến trúc AutoClashBot

AutoClashBot là ứng dụng Python trên Windows, chạy qua GUI hoặc console. Một vòng lặp điều phối mỗi phiên; không cần dịch vụ nền, database hoặc thread nhận diện riêng.

```mermaid
flowchart TD
    A["run.bat / main.py: GUI hoặc CLI"] --> L["Runtime + Lifecycle + run_loop"]
    L --> D["Device: khóa instance, kiểm HWND"]
    D --> C["Capture: BitBlt → frame BGRX"]
    C --> V["Screen: trạng thái + OCR trên vùng cần đọc"]
    V -->|"--storage"| S["StorageScan: số hiện tại và Max"]
    V --> B["Attack: điều phối một trận"]
    B -->|"HOME, trước Battle"| S
    S --> R["Session.resources: số hiện tại và Max"]
    B --> O["features/search.py: đối chiếu loot, Next hoặc End Battle"]
    O -->|"ACCEPT + Auto Attack"| P["Deploy → xác minh quân/Hero/phép"]
    P --> E["Reward → Battle Result → Return Home"]
    E --> S
    S --> G["GuestInput: MEMUC"]
    P --> G
    O --> G
    G --> M["MEmu / Android"]
```

| Khu vực | Trách nhiệm |
| --- | --- |
| [`main.py`](../main.py) / [`run.bat`](../run.bat) | Chọn GUI mặc định hoặc CLI theo tham số. GUI không tự Start. |
| [`core/runtime.py`](../core/runtime.py) • [`device/frame_source.py`](../device/frame_source.py) | Một runtime, một Vision và một nguồn frame cho mỗi phiên; tầng Device chịu trách nhiệm phục hồi nền có hạn. |
| [`gui/app.py`](../gui/app.py) + bốn tab | Tk ở luồng chính, một worker dùng lại Core; màn hình đọc snapshot Session, không chạy OCR bổ sung. |
| [`core/`](../core) | `Lifecycle` giữ trạng thái STARTING/RUNNING/PAUSED/STOPPING/STOPPED/ERROR và quản lý bắt đầu/kết thúc; `run_loop` tham phím, xử lý một nhịp, truyền callback hủy cho thao tác có input. |
| [`state/session.py`](../state/session.py) | ID, thời điểm, bộ đếm và `Session.resources` trong RAM. Pause/Resume giữ phiên; Stop giải phóng phiên và không tắt giả lập. |
| [`device/memu.py`](../device/memu.py), [`window.py`](../device/window.py) | Tìm MEMUC, xác minh index/tên/PID và HWND render; hướng phục hồi chỉ tìm lại đúng instance. Khi MEMUC timeout, chỉ chấp nhận fallback Win32 thuộc đúng PID và main HWND đã ghim. |
| [`device/capture.py`](../device/capture.py) | BitBlt vào DIB BGRX top-down, stride 3.440 byte với 860×732. Giữ đệm theo HWND, frame có ID và thời điểm chụp. Bỏ qua frame đồng nhất tạm thời; lỗi kéo dài kết thúc phiên thay vì tái dùng ảnh cũ. |
| [`device/input.py`](../device/input.py) | Production `GuestInput` dùng MEMUC: một lệnh guest ghi chuỗi sự kiện evdev cho batch tap, trước và trong thao tác xác minh target, quyền thao tác, cancellation và mouse capture. Không đổi con trỏ/foreground; mặc định batch 8 tap, khoảng cách 20 ms. |
| [`vision/screen.py`](../vision/screen.py), [`vision/OCR_Clash_Bot.py`](../vision/OCR_Clash_Bot.py) | Phân loại màn hình từ ảnh thật; đối chiếu template, giải mã glyph TXT theo ROI. Profile dùng lại trong tiến trình; giá trị không chắc chắn không trở thành x0. |
| [`features/storage.py`](../features/storage.py) | Dùng chung cho `--storage` và Battle. Đọc HOME, mở/đóng bảng Max thiếu, cập nhật `Session.resources` và trả quyền cho Battle khi xong. |
| [`features/attack.py`](../features/attack.py) | Một trạng thái trận và một thao tác chờ xác minh; kiểm lượt Find/Next, chuyển HOME/trinh sát/trận/kết quả. Tại HOME, chờ `StorageScan` rồi mới gửi input Battle; giới hạn 0 chỉ cho đọc tài nguyên. |
| [`features/deploy.py`](../features/deploy.py), [`features/deploy_cards.py`](../features/deploy_cards.py), [`vision/deployment.py`](../vision/deployment.py) | ONNX giới hạn điểm thả, PrepareAttack, kế hoạch theo điểm kiểu DropOnPixel, chọn/thả/xác minh từng loại thẻ trên frame mới. Cho phép đợt đầu tại `OPPONENT_FOUND` khi loot, camera, ONNX và thanh quân đã xác minh; CC/Siege cần bằng chứng dương hai frame mới. Rage chọn một hàng song song đội hình, các ô có số lượng phải giảm sau thao tác. |
| [`vision/army.py`](../vision/army.py), [`resources.py`](../vision/resources.py), [`scout.py`](../vision/scout.py), [`evidence.py`](../vision/evidence.py) | Các hàm dùng chung ảnh hiện tại, template và OCR do Screen giữ; không tạo capture mới hoặc thêm tầng kế thừa. |
| [`features/search.py`](../features/search.py) | Áp dụng điều kiện loot đã xác minh, giữ Next trong hạn mức và chờ đổi đối thủ, hoặc tự thoát về làng khi hết lượt. |
| [`features/reward.py`](../features/reward.py) | Chọn thưởng nhận diện được, kiểm popup đóng và quân mới thực sự xuất hiện. Quân sự kiện đã nhận phải được xác minh hết. |
| [`system/`](../system) | Cấu hình, đồng hồ wall/monotonic, logger console/tệp UTF-8 xoay tối đa 5 tệp × 5 MiB; DebugLogImg chỉ chạy khi được bật. |

## Recovery và ranh giới

Frame lỗi hoặc chưa rõ cảnh không được dùng để bấm. Tìm lại cửa sổ không chuyển thiết bị; Delay/timeout của một thao tác được theo dõi bằng `Pending`, xác nhận trên frame mới và không phát lại mù. Khi đổi render, làm mới điều kiện xác minh; khi đổi phiên, tạo trạng thái tính năng mới. Tính năng input chỉ có quyền khi Lifecycle ở RUNNING; Cancel được truyền vào thao tác đang chạy. Không coi mọi gián đoạn MEmu là có thể phục hồi.

Trong Battle, bot chỉ tính một trận đạt sau xác minh quân/nhân vật và đường Battle Result → HOME. Một lần không nhận ra thẻ hoặc không thấy popup không được suy ra từ log thành hoàn thành. Với OCR tài nguyên HOME, tài nguyên hiện tại và dung lượng kho là hai phép đọc khác nhau; không dùng Town Hall làm nguồn sức chứa.

## Tài nguyên HOME

`Screen.home_resources()` là đường đọc chung Gold, Elixir và Dark Elixir từ ROI của một frame HOME; `resources(enemy=False)` dùng kết quả đó và đọc thêm Gems cho nơi cần. OCR trinh sát vẫn đi đường riêng.

Trong phiên có input, `StorageScan` kiểm tra HOME, đọc số hiện tại trên các frame mới và chỉ mở popup của Max còn thiếu. Sau khi đọc mỗi popup, đóng và xác minh trước khi chuyển sang ô khác. Trong Battle, các màn quà/rương HOME đã nhận diện được xử lý theo cấu hình thưởng trước bước này. Khi về làng, đọc lại số hiện tại, không mở các Max đã xác minh. Đứng yên ở HOME không lặp OCR. Các pha dùng chung vòng lặp, không chờ blocking và không cho Battle bấm đồng thời.

`Session.resources` giữ sáu số trong RAM. Giá trị `None` là chưa xác minh, khác 0; log hiển thị `N/A`. Đồng hồ timeout OCR chỉ bắt đầu khi đọc frame HOME đầu tiên. Nếu mất trạng thái HOME giữa lượt đọc, bỏ mẫu và đồng hồ của lượt đó, giữ Max và không phát lại thao tác popup đang đợi. Thử lại có giới hạn, không bấm đoán nếu popup không đúng. Pause/Resume giữ cả phiên và pha đang chờ xác minh. Stop/Start xóa cache bằng phiên mới; khi render đổi hoặc nguồn màn làng không còn tin cậy thì hủy dữ liệu phiên trước khi đọc lại. Không hỗ trợ đổi tài khoản trong phiên.

### Smart Resource Farming

Smart Farm mặc định tắt. Tab Tấn công đặt mục tiêu 1–100% của kho cá nhân, độc lập với loot đối thủ. Sau mỗi lần đọc HOME, StorageScan phân loại kho đầy, đạt mục tiêu, chưa đạt, chưa xác minh hoặc không chọn. Một kho chưa xác minh chặn tìm mới; không dùng Current cũ. Gate HOME trong Attack ưu tiên mục tiêu trước giới hạn và lặp đợt. Khi cần, bộ lọc hiệu lực bỏ ngưỡng kho đã đạt, đi qua cùng `check_loot()` của AND/OR và không ghi đè cấu hình loot. Chỉ tìm đối thủ vẫn dùng bộ lọc gốc. Chỉ đọc tài nguyên có thể kiểm tra mục tiêu mà không vào Battle.

## OCR và chọn đối thủ

`features/search.py::search_step()` dùng chung cho Search Only và Auto Attack có lọc; chờ cả Next/End Battle và HUD không bị mây rồi so từng giá trị trên hai frame. `check_loot()` chỉ nhận số ổn định, bỏ qua ngưỡng 0 và trả ACCEPT, REJECT hoặc UNREADABLE theo AND/OR. Bản đồ mới được xác minh trên frame rõ sau Next; không dùng lại số cũ. Search Only ghi quyết định nhưng không gọi deploy hoặc nạp ONNX. Auto Attack chỉ chuyển sang deploy khi ACCEPT, hoặc khi mọi bộ lọc đều tắt. Tính đủ lượt Find/Next thay vì giới hạn hai lần REJECT liên tiếp.

Chỉ bấm Next ở nút đã nhận diện khi còn ngân sách Find/Next và thấy dấu hiệu phí Gold. Hết lượt hoặc phí chưa xác minh thì bấm End Battle đã nhận diện, đợi Result/HOME theo trạng thái thực. Nếu đồng hồ đưa game vào trận, chỉ thoát khi thấy nút thoát đã xác minh; không thao tác thanh quân. Khi thấy HOME, nhường `StorageScan` đọc lại tài nguyên hiện tại và dùng Max của cùng Session trước khi dừng.

### Thả quân theo nhóm

Quân thường và quân sự kiện dùng cùng một kế hoạch điểm ONNX, chia số tap theo từng điểm như MyBot DropOnPixel. Mỗi batch mặc định 8 tap trong một lệnh guest evdev, gửi xong mới bắt đầu chờ cập nhật giao diện và xác minh trên frame mới. Popup/Pause/Stop có quyền ngắt sau batch hiện hành; không phát lại batch chưa chốt, quét lại thanh quân theo chân dung và số lượng mới, không dùng lại slot cũ. Hero và phép vẫn xác minh từng lần.

Template đặt tại [`assets/templates/`](../assets/templates), dữ liệu OCR ở [`assets/OcrSamples/`](../assets/OcrSamples), ImgXML có thể bổ sung từ bản MyBot local hợp lệ. Mọi vùng ảnh và tọa độ dùng hệ client game 860×732.

### MEmu thu nhỏ

Device chỉ khôi phục HWND chính thuộc instance đã ghim. Win32 hiện cửa sổ không kích hoạt và đặt nó xuống dưới; vòng production chờ có giới hạn giữa các tick, để Pause/Stop vẫn được xử lý. Input không khôi phục cửa sổ từ một lệnh chạm. Khi có render 860×732 và BitBlt mới, bot nhận diện lại trạng thái và đối chiếu pending. Session và hạn mức Find/Next không đổi.
