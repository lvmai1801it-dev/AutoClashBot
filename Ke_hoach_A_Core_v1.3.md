# Kế hoạch A — Core với một vòng lặp và trạng thái riêng cho từng tính năng

**Dự án** · Clash of Clans Auto Farm / REKTBOT  
**Ngày** · 12/12/2026 · **Phiên bản tài liệu** · 1.3  
**Phạm vi** · Thiết kế kiến trúc cho MEmu 860 × 732. Chưa triển khai mã nguồn.

**Bản 1.3** · Mục 2.2 bổ sung quy trình kiểm tra vùng game theo kinh nghiệm MyBot. Chưa có kết quả đo trên MEmu.

**Bản 1.2** · Mục 2.1 ưu tiên MEmu và Windows API theo từng chức năng. ADB là phương án cuối.

**Bản 1.1** · Đọc mục 0 trước khi thiết kế vòng đời ứng dụng. Các ngưỡng trong bản này là giả định để thử nghiệm, chưa đo trên MEmu.

## 0. Vòng đời một hành động

**Quy tắc quyết định** · Khi chưa rõ lệnh trước có tác dụng hay chưa, Core khóa các thao tác mới. Hết hạn xác minh chỉ cho biết đã hết thời gian chờ. Muốn gửi lại cần bằng chứng rằng lần trước không có tác dụng và điều kiện hiện tại vẫn phù hợp.

~~~mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> CANCELLED : Bị từ chối trước khi gửi
    CREATED --> SENDING : Đã giữ quyền gửi
    SENDING --> SENT : Device nhận lệnh
    SENDING --> FAILED : Chắc chắn chưa gửi
    SENDING --> UNCERTAIN : Mất phản hồi
    SENT --> VERIFIED : Đủ bằng chứng thành công
    SENT --> FAILED : Có bằng chứng thất bại
    SENT --> TIMED_OUT : Đến hạn
    UNCERTAIN --> TIMED_OUT : Đến hạn
    UNCERTAIN --> VERIFIED : Xác nhận có tác dụng
    UNCERTAIN --> FAILED : Xác nhận không có tác dụng
    TIMED_OUT --> VERIFIED : Đối chiếu muộn thành công
    TIMED_OUT --> FAILED : Đối chiếu muộn xác nhận thất bại
~~~

### Dữ liệu tối thiểu của PendingAction

| Nhóm | Dữ liệu cần giữ | Công dụng |
|---|---|---|
| Nhận dạng | ID hành động, phiên, thiết bị, tài khoản, Feature, bước và đối tượng | Tránh gán kết quả cho sai lệnh |
| Bằng chứng | Mã ảnh trước khi gửi, giá trị ban đầu, dấu hiệu thành công và thất bại | Phân biệt thay đổi thật với trạng thái vốn có |
| Thời gian | Lúc bắt đầu gửi, lúc Device phản hồi nếu có, hạn xác minh | Đo bằng thời gian trôi qua, độc lập với FPS |
| Kết quả | Trạng thái, lý do, mã ảnh đối chiếu, số lần kiểm tra | Theo dõi quyết định và phục hồi sau gián đoạn |

### Thời hạn và quyền gửi

- Từ SENDING chỉ có một hành động giữ quyền gửi. Ghi dấu hành động chưa giải quyết trước khi gọi Device. Nếu không ghi được, dừng trước khi gửi.
- Mốc thử ban đầu là 5 giây từ lúc bắt đầu gửi, kể cả thời gian chờ Device. Giới hạn thời gian gọi Device trong cùng ngân sách. Nếu chưa có phản hồi khi hết hạn, xử lý qua UNCERTAIN rồi TIMED_OUT. Từng bước có thể khai báo hạn riêng.
- Chỉ xác minh bằng quan sát đúng ngữ cảnh, bắt đầu chụp sau phản hồi gửi. Nếu mất phản hồi, cần kết nối lại và đối chiếu bằng chứng đủ phân biệt kết quả. Ảnh chưa thay đổi, popup che khuất hay mất kết nối Device đều chưa đủ để kết luận FAILED.
- TIMED_OUT chuyển trách nhiệm sang Watchdog. Cho phép tối đa 2 lượt đối chiếu chỉ đọc trong 10 giây tiếp theo. Nếu vẫn chưa rõ, chuyển ERROR và giữ hồ sơ chưa giải quyết. Ghi lịch sử hết hạn ngay cả khi xác minh muộn thành công.
- Chỉ VERIFIED, FAILED hoặc CANCELLED giải phóng quyền của hành động. FAILED yêu cầu lập đề xuất mới nếu muốn thử lại. CANCELLED chỉ áp dụng trước khi gửi.

### Gián đoạn giữa chừng

| Tình huống | Xử lý |
|---|---|
| Popup che kết quả | Vẫn quan sát, không bấm đóng khi có lệnh chưa rõ. Nếu chính popup là dấu hiệu thành công đã khai báo và đúng ngữ cảnh, xác minh xong mới xét popup |
| Pause | Chặn gửi mới, giữ hồ sơ. Thời hạn xác minh vẫn trôi nhưng không phục hồi tự động trong lúc Pause. Resume lấy ảnh mới, đối chiếu rồi mới xét hết hạn |
| Stop hoặc ứng dụng đóng đột ngột | Hủy đề xuất chưa gửi. Giữ dấu lệnh có thể đã gửi trên đĩa. Lần Start sau kiểm tra đúng phiên nghiệp vụ trước khi mở quyền gửi |
| Khởi động lại | Không dùng lại mốc đồng hồ đơn điệu của tiến trình cũ. Xử lý lệnh dang dở như UNCERTAIN và đối chiếu theo ngân sách phục hồi |

**Ví dụ** · Giây 0 gửi lệnh. Giây 1 popup che màn hình. Giây 5 vẫn bị che nên chuyển TIMED_OUT. Giây 7 popup tự mất và ảnh mới chứng minh thành công. Core ghi VERIFIED muộn cho đúng ID rồi mới cho phép bước tiếp theo. Nếu popup buộc phải bấm mới đóng và không đủ bằng chứng, bản đầu dừng để người dùng kiểm tra. Đây là đánh đổi có chủ đích để tránh gửi trùng.

## 1. Mục tiêu và nguyên tắc

Người đọc có thể lần theo từng vòng và biết chương trình đã thấy gì, vì sao chọn một việc, đã thực hiện gì và kết quả ra sao. Xây phần lõi trước, chỉ thêm nghiệp vụ khi đã kiểm tra được luồng cơ bản.

**Mô hình A có trạng thái** dùng một vòng lặp nghiệp vụ do Core điều phối. Mỗi lần được chọn, một tính năng (Feature) đọc trạng thái hiện tại, xử lý một bước có giới hạn thời gian rồi trả quyền điều khiển. Session giữ tiến trình giữa các vòng. Nhờ đó Core có thể kiểm tra lệnh dừng và popup trước bước kế tiếp.

- Mỗi vòng dùng chung một ảnh và thực thi tối đa một hành động logic. Có thể không làm gì.
- Feature đề xuất hành động và thay đổi trạng thái. Feature không tự chụp ảnh, điều khiển giả lập, chờ dài hoặc chạy vòng lặp riêng.
- Chỉ Action Executor được gửi thao tác qua Device. Lệnh đã gửi vẫn phải được xác minh.
- Một vòng lặp nghiệp vụ không quyết định số luồng xử lý của ứng dụng.

Quy tắc một hành động logic mỗi vòng là chính sách mặc định. Nếu đo thực tế cho thấy tác vụ nhịp cao cần chế độ độc quyền, có thể xem xét cấp quyền có thời hạn cho một tác vụ chuyên biệt. Action Executor vẫn là đường duy nhất tới Device. Stop và Pause vẫn có hiệu lực. Chưa triển khai ngoại lệ này.

## 2. Bảy thành phần lớn

| Thành phần | Trách nhiệm | Kết quả giao cho phần khác |
|---|---|---|
| GUI | Nhận lệnh người dùng, hiển thị trạng thái và log | Yêu cầu Start, Pause, Resume, Stop hoặc đổi cấu hình |
| Core | Điều phối vòng chạy, xét ưu tiên và kiểm soát hành động | Quyết định cho vòng hiện tại, cập nhật trạng thái |
| State / Session | Giữ trạng thái ứng dụng, quan sát mới nhất và tiến trình từng tính năng | Dữ liệu nhất quán cho vòng kế tiếp |
| Device | Quản lý kết nối, chụp ảnh và thực thi lệnh thiết bị | Ảnh, thông tin kết nối, kết quả gửi lệnh |
| Vision | Phân tích ảnh | Màn hình nền, popup, đối tượng phát hiện và dữ liệu đọc được |
| Features | Áp dụng quy tắc nghiệp vụ cho một bước | Đề xuất hành động, điều kiện chờ hoặc kết quả hoàn thành |
| System | Quản lý cấu hình, thời gian, lưu trữ và nhật ký | Cấu hình, mốc thời gian, dữ liệu đã lưu và log |

Core có sáu trách nhiệm logic. Việc chia file, lớp và luồng sẽ quyết định sau.

| Trách nhiệm trong Core | Phạm vi |
|---|---|
| Lifecycle | Quản lý vòng đời ứng dụng và lệnh người dùng |
| Main Loop | Điều phối thứ tự các bước và nhịp chạy |
| Scheduler | Chọn tính năng đủ điều kiện theo ưu tiên |
| Interruption | Phát hiện tình huống cần ngắt từ kết quả Vision, đề xuất xử lý |
| Action Executor | Kiểm tra quyền thao tác, gửi lệnh và ghi nhận kết quả |
| Watchdog | Theo dõi tiến triển, phát hiện lặp vô ích và yêu cầu phục hồi |

### 2.1. Device trên Windows với MEmu 860 × 732

**Mục tiêu** · Luồng chính chạy được khi ADB Server không hoạt động. Device chọn cách giao tiếp riêng cho từng chức năng. Core và Feature chỉ nhận kết quả chung.

| Chức năng | Ưu tiên thử | Khi không đạt |
|---|---|---|
| Tìm đúng máy ảo | MEMUC listvms lấy chỉ số máy, PID và mã cửa sổ HWND | Đối chiếu cửa sổ bằng Win32. Dừng nếu không xác định được duy nhất một máy |
| Quản lý máy ảo | MEMUC của MEmu | Báo lỗi nếu không thể xác nhận trạng thái máy |
| Chụp ảnh | Lấy PrintWindow + BitBlt của MyBot làm mốc, so với Windows Graphics Capture | Chọn theo kết quả mục 2.2, ADB cuối cùng |
| Chạm và vuốt | Thử lệnh Android qua MEMUC execmd | Thử gửi thông điệp Win32 tới cửa sổ hiển thị nếu MEmu hỗ trợ, cuối cùng mới xét ADB |

MEMUC là công cụ dòng lệnh của MEmu. Tài liệu hãng nêu execmd không phụ thuộc ADB Server. Lệnh memuc adb, adbutils và uiautomator2 dùng kết nối ADB đều thuộc nhóm dự phòng cuối. Không yêu cầu ADB để khởi động luồng chính.

**Đổi cách giao tiếp** · Chỉ đổi chức năng gặp lỗi. Ghi log phương thức cũ, mới và lý do. Xác định lại đúng máy, cửa sổ và vùng game, lấy ảnh mới trước khi thao tác. Nếu chưa rõ lệnh trước đã có tác dụng hay chưa, giữ khóa ở mục 0. Không gửi lại bằng cách khác. Không tự chiếm chuột hoặc chuyển cửa sổ đang dùng.

**Điều kiện nghiệm thu trên máy thật**

- Chạy thử khi không có ADB Server. Xác nhận phát hiện máy, chụp và thao tác từng bước. Ghi phiên bản MEmu và Windows đã thử.
- Phân biệt kích thước cửa sổ với vùng nội dung Android 860 × 732. Kiểm tra thanh công cụ, viền cửa sổ và tỉ lệ DPI. Dừng thao tác nếu chưa khớp tọa độ.
- Thử riêng khi cửa sổ hiện, bị che, mất tiêu điểm và thu nhỏ. Kiểm tra ảnh đen, ảnh đứng khi nội dung thay đổi, thao tác sai cửa sổ và ảnh hưởng tới chuột. Không mặc định hỗ trợ chạy nền.
- Đo độ trễ chụp và gửi lệnh, tỉ lệ xác minh thành công và CPU. Khi MEmu khởi động lại, tìm lại HWND và PID. Thử mất phản hồi để xác nhận không gửi trùng qua ADB.

**Tài liệu tham chiếu** · [MEmu Command Reference Manual](https://www.memuplay.com/blog/memucommand-reference-manual.html) · [Microsoft CreateForWindow](https://learn.microsoft.com/windows/win32/api/windows.graphics.capture.interop/nf-windows-graphics-capture-interop-igraphicscaptureiteminterop-createforwindow)

### 2.2. Áp dụng kinh nghiệm MyBot cho Device

**Mục tiêu** · Device chỉ trả ảnh dùng được khi xác nhận đúng máy ảo, đúng vùng game và đúng hệ tọa độ 860 × 732. Khi không chắc chắn, Device báo lý do để Core khóa thao tác. Các quy tắc dưới đây là đề xuất cho kế hoạch A, dựa trên việc đọc MyBot.zip của dự án.

#### Tìm vùng hiển thị game

1. Dùng MEMUC xác định máy ảo đã chọn, PID và HWND của cửa sổ chính. HWND là mã Windows cấp cho một cửa sổ và có thể thay đổi trong lúc chạy.
2. Tìm cửa sổ con hiển thị nội dung Android trong đúng cửa sổ chính. Nếu cách tìm thông thường thất bại, dùng lớp cửa sổ Qt và kích thước để lọc ứng viên thuộc đúng tiến trình. Không chọn chỉ vì trùng tên hoặc kích thước.
3. Kiểm tra ảnh thực tế, loại trừ viền, thanh tiêu đề và thanh công cụ. Nếu không xác định duy nhất vùng game, giữ khóa thao tác.
4. Lưu riêng HWND chính, HWND vùng hiển thị và đích nhận thao tác. Ghi lại gốc vùng game, kích thước thực, DPI và số phiên bản của phép ánh xạ. Dùng lại khi còn hợp lệ để tránh tìm lại toàn bộ cửa sổ ở mỗi vòng.

#### Chụp nền và kiểm tra ảnh mới

- Dùng đường chụp nền của MyBot làm mốc. Khi tắt ADB Screencap, MyBot gọi PrintWindow với cờ 0 rồi BitBlt từ DC của vùng hiển thị. Đo riêng từng lời gọi và cả chuỗi để biết có cần giữ cả hai hay không.
- So với Windows Graphics Capture trên cùng cảnh và cùng chế độ render. Nếu ảnh chứa cả cửa sổ, chỉ lấy vùng game đã xác nhận. Đo đến lúc ảnh 860 × 732 sẵn sàng cho Vision.
- Tách riêng các trường hợp mất tiêu điểm, bị che, thu nhỏ và ẩn. MyBot ghi nhận SW_HIDE có thể làm MEmu ngừng vẽ và dùng độ trong suốt gần bằng 0 để thay thế. Đây là kinh nghiệm cần thử lại. Bản đầu không tự đổi độ trong suốt hoặc trạng thái cửa sổ của người dùng.
- Dùng cảnh có chuyển động biết trước để kiểm tra ảnh đen, đứng hình và khung trùng. Cảnh tĩnh giống nhau chưa đủ kết luận lỗi. Khi không chứng minh được ảnh mới sau thao tác, giữ trạng thái chưa xác minh theo mục 0.

#### DPI và tọa độ

Phân biệt độ phân giải Android, vùng nội dung thực trên Windows và tọa độ của cửa sổ nhận thao tác. Ưu tiên kiểm tra nội dung đang hiển thị khi thông số cấu hình MEmu bị ảnh hưởng bởi DPI. Không tự thay đổi độ phân giải máy ảo.

- Dùng cùng một phép ánh xạ cho ảnh và thao tác theo hai chiều ngược nhau. Chỉ cộng phần lệch viền khi đích nhận thao tác yêu cầu. Không nhân DPI lần thứ hai.
- Bản đầu chỉ chấp nhận vùng nội dung thực 860 × 732 pixel sau khi loại viền. Nếu không khớp, ghi kích thước đo được và dừng thao tác. Không kéo giãn ảnh để bỏ qua lỗi.
- Khi đổi màn hình, DPI, kích thước hoặc vị trí cửa sổ, đo lại trước khi dùng tọa độ. Thử ở 100%, 125% và 150% bằng cảnh kiểm thử có mốc ở tâm và bốn góc. Mục tiêu thử là sai lệch tối đa 1 pixel và không chạm ra ngoài vùng game.

#### Khi mất HWND hoặc cửa sổ được tạo lại

~~~mermaid
flowchart TD
    A[Phát hiện HWND hoặc vùng game thay đổi] --> B[Khóa thao tác và bỏ ảnh cũ]
    B --> C[Tìm lại đúng máy và vùng game]
    C --> D{Ảnh mới và tọa độ hợp lệ?}
    D -->|Không| E[Thử có giới hạn rồi báo lỗi]
    D -->|Có| F[Đối chiếu hành động còn chờ]
    F --> G{Đã rõ kết quả hoặc không có lệnh?}
    G -->|Có| H[Trả quyền xét bước tiếp theo cho Core]
    G -->|Không| I[Giữ khóa theo mục 0]
~~~

Tăng phiên bản ánh xạ khi liên kết cửa sổ thay đổi. Loại bỏ ảnh và đề xuất thuộc phiên bản trước, nhưng giữ bằng chứng của PendingAction. Kiểm tra lại chủ sở hữu HWND ngay trước khi gửi. Nếu PID thay đổi, xác nhận lại máy ảo và tài khoản. Không chuyển sang cửa sổ khác chỉ vì cửa sổ đó có cùng tiêu đề. Áp dụng giới hạn phục hồi ảnh lỗi ở mục 6. Nếu đang Pause hoặc Stop, việc tìm lại HWND không tự khởi động nghiệp vụ.

#### Tiêu chí chọn phương pháp chụp

Loại phương pháp trả sai cửa sổ, ảnh cũ khi cảnh đang thay đổi hoặc tọa độ sai trong chế độ cần hỗ trợ. Với các phương pháp còn lại, so sánh P50, P95, tỉ lệ khung mới, CPU và GPU ở cùng nhịp yêu cầu. Ghi riêng kết quả cho từng trạng thái cửa sổ. ADB chỉ dùng làm đối chứng và dự phòng cuối.

#### Vị trí đối chiếu trong MyBot.zip

Các đường dẫn dưới đây tính từ MyBot/COCBot/functions. Số dòng áp dụng cho bản đã đọc.

| Tệp | Chi tiết cần xem |
|---|---|
| Android/Android.au3 | GetAndroidControlClass từ dòng 268 và tìm cửa sổ Qt theo PID quanh dòng 640 |
| Pixels/_CaptureRegion.au3 | _CaptureGameScreen từ dòng 92, tìm lại vùng hiển thị và chụp nền ở dòng 115–147 |
| Android/AndroidMEmu.au3 | Kích thước vùng hiển thị và DPI quanh dòng 403, 451. Cách xử lý cửa sổ ẩn từ dòng 608 |
| Other/Click.au3 | _ControlClick từ dòng 69, chọn đích nhận thao tác và tính phần lệch tọa độ |

## 3. Một vòng chạy

~~~mermaid
flowchart TD
    A[Kiểm tra lệnh và vòng đời] --> B{Được chạy?}
    B -->|Không| C[Tạm dừng hoặc kết thúc]
    B -->|Có| D[Kiểm tra Device và lấy ảnh]
    D --> E{Ảnh hợp lệ?}
    E -->|Không| F[Xử lý lỗi có giới hạn]
    E -->|Có| G[Vision phân tích ảnh]
    G --> H[Đối chiếu hành động trước]
    H --> R[Kết quả xác minh hoặc chưa có lệnh]
    R --> I[Xét quyền gửi và ưu tiên]
    R --> J
    I --> J[Chọn bước dựa trên kết quả xác minh]
    J --> K{Có hành động hợp lệ?}
    K -->|Có| L[Kiểm tra lại quyền và gửi lệnh]
    K -->|Không| M[Cập nhật Session và log]
    L --> M
    F --> T[Kiểm tra hạn kể cả khi mất ảnh]
    T --> M
    M --> N[Chờ đến vòng tiếp theo]
    N --> A
~~~

**Đầu vào của Feature** gồm kết quả quan sát, trạng thái riêng, cấu hình liên quan, thời điểm hiện tại và kết quả hành động trước. **Đầu ra** gồm đề xuất cho bước tiếp theo, lý do và điều kiện xác minh hoặc thời điểm cần đánh giá lại. Core quyết định có chấp nhận đề xuất và cập nhật Session hay không.

Mỗi ảnh có mã và thời điểm chụp. Ảnh dùng để xác minh phải được chụp sau khi gửi lệnh. Nếu chưa thể xác minh, giữ trạng thái chờ hoặc chưa rõ kết quả. Không coi gửi lệnh thành công là nghiệp vụ đã hoàn tất.

### Hợp đồng đề xuất và phản hồi

Mỗi bước trả về **các trường cần thay đổi trong trạng thái riêng** kèm phiên bản trạng thái đã đọc, mã ảnh, hành động nếu có, điều kiện xác minh và lý do. Core kiểm tra phiên bản trước khi ghi. Tách thay đổi khi được nhận, khi đã gửi và khi đã xác minh. Không cập nhật bước hoàn tất khi chỉ mới gửi lệnh.

| Phản hồi cho Feature ở vòng kế tiếp | Khi nào dùng | Hệ quả |
|---|---|---|
| ACCEPTED | Đề xuất hợp lệ | Ghi đúng phần thay đổi tương ứng với giai đoạn đã đạt |
| DEFERRED | Có lệnh chưa giải quyết, ưu tiên cao hơn hoặc chưa đến hạn | Giữ bước cũ, trả lý do và điều kiện được xét lại |
| REJECTED | Sai phiên bản, sai ngữ cảnh hoặc bước không cho phép | Bỏ đề xuất, đọc lại trạng thái trước khi lập đề xuất mới |

**Kiểm tra cuối trước khi gửi** · Executor chỉ cho phép thao tác khi tất cả điều kiện sau đều đúng.

1. Ứng dụng RUNNING, không có yêu cầu Pause hoặc Stop vừa đến.
2. Device còn kết nối, đúng tài khoản và phiên, đúng 860 × 732.
3. Ảnh thuộc vòng hiện tại, còn hiệu lực, màn hình đã xác định và không có lớp phủ cản thao tác dự kiến.
4. Scheduler chọn đúng tác vụ, bước hiện tại cho phép hành động, phiên bản trạng thái chưa thay đổi.
5. Chưa gửi thao tác trong vòng này, không có lệnh khác giữ quyền và không còn kết quả chưa rõ. Việc kiểm tra và giữ quyền diễn ra liền nhau trước khi gửi.

### Ví dụ theo dõi một tính năng qua nhiều vòng

| Vòng | Trạng thái khi vào | Quyết định | Trạng thái tiếp theo |
|---|---|---|---|
| 1 | IDLE | Bắt đầu kiểm tra | SEARCHING |
| 2 | SEARCHING | Ghi nhận đối tượng | COLLECTING |
| 3 | COLLECTING | Kiểm tra lại đối tượng và đề xuất thao tác | VERIFYING nếu đã gửi |
| 4 | VERIFYING | Quan sát ảnh mới để xác nhận kết quả | SEARCHING nếu thành công |
| 5 | SEARCHING | Không còn đối tượng phù hợp | COMPLETED |

Nếu popup xuất hiện ở vòng 4, Core giữ lại bước VERIFYING. Sau khi popup biến mất, Core quan sát lại trước khi quyết định tiếp tục. Không tự động gửi lại thao tác ở vòng 3.

## 4. Trạng thái và quyền cập nhật

| Nhóm | Dữ liệu |
|---|---|
| Ứng dụng | STOPPED, STARTING, RUNNING, PAUSED, RECOVERING, STOPPING, ERROR |
| Màn hình nền | HOME, BUILDER_BASE, ATTACK_SEARCH, IN_BATTLE, BATTLE_RESULT, LOADING, UNKNOWN |
| Lớp phủ | Popup hoặc thông báo đang hiện, độc lập với màn hình nền |
| Tính năng | Bước hiện tại, số lần thử, điều kiện chờ, thời điểm chạy tiếp và hành động chờ xác minh |
| Phiên chạy | Tài khoản, giả lập, tính năng hiện hành, lịch sử gần đây, lỗi và thống kê |

Ví dụ, ứng dụng có thể đồng thời ở RUNNING, màn hình IN_BATTLE, popup CHEST_REWARD và tính năng ATTACK. Nếu popup che khuất màn hình nền, phân biệt quan sát hiện tại với trạng thái đã biết ở vòng trước.

**Core điều phối cập nhật State.** GUI gửi yêu cầu. Device và Vision trả kết quả. Feature chỉ đề xuất thay đổi phần trạng thái của mình. System lưu và khôi phục dữ liệu theo yêu cầu.

- Trong RAM giữ ảnh, kết quả nhận diện, trạng thái chạy và lịch sử gần đây có giới hạn.
- Trên đĩa lưu cấu hình, thống kê và log chọn lọc. Chỉ lưu ảnh khi cần chẩn đoán. Tiến trình và thời điểm chạy tiếp được lưu tùy nghiệp vụ.
- Sau khởi động lại, kiểm tra đúng tài khoản, thiết bị và màn hình thực tế trước khi tiếp tục.

## 5. Chính sách ưu tiên đề xuất

| Mức | Nhóm | Ví dụ |
|---|---|---|
| P0 | Lệnh người dùng | Stop trước Pause |
| P1 | Lỗi hệ thống nghiêm trọng | Mất kết nối, ảnh không hợp lệ |
| P2 | Gián đoạn bắt buộc | Thông báo chặn màn hình |
| P3 | Sự kiện có thời hạn | Popup nhận thưởng |
| P4 | Nghiệp vụ đang thực hiện | Tiếp tục bước còn dở |
| P5 | Nghiệp vụ theo lịch | Donate, nâng cấp |
| P6 | Nghiệp vụ thông thường | Thu thập tài nguyên |
| P7 | Idle | Chờ đến thời điểm đánh giá tiếp |

Tác vụ thông thường chờ tính năng hiện tại hoàn thành. Gián đoạn được phép tạm giữ tiến trình. Sau gián đoạn, chỉ tiếp tục khi điều kiện thực tế còn phù hợp. Kiểm tra lại lệnh Stop và Pause ngay trước khi gửi thao tác.

Khi Pause, ngừng phát thao tác mới và vẫn nhận lệnh người dùng. Watchdog không tính thời gian tạm dừng là thời gian mắc kẹt. Khi Resume, lấy ảnh mới. Khi Stop, ngăn hành động mới và ghi nhận thao tác còn chưa rõ kết quả.

### Chống bỏ đói tác vụ

Chỉ tính cơ hội mà tác vụ thực sự đủ điều kiện chạy. Không tính lúc Pause, bị popup chặn, chờ xác minh hoặc chưa đến lịch. Cùng mức ưu tiên thì luân phiên, ưu tiên tác vụ chờ lâu nhất.

Mốc thử là 5 cơ hội bị hoãn. Tại điểm có thể chuyển việc an toàn, dành một bước cho tác vụ P4–P6 đã chờ lâu nhất trước P3 tùy chọn tiếp theo. Nếu P3 sắp hết hạn hoặc chặn màn hình, không ép thao tác nền. Giữ số lần hoãn và ghi cảnh báo. P0–P2 luôn được bảo toàn. Nếu không xuất hiện cơ hội an toàn thì không thể bảo đảm thời gian chờ tối đa.

## 6. Chính sách lỗi đề xuất

| Tình huống | Cách xử lý |
|---|---|
| Không tìm thấy mẫu hoặc OCR không đọc được | Phân biệt không tìm thấy với chưa xác định. Không thay dữ liệu thiếu bằng số 0 |
| Vision trả UNKNOWN | Không gửi thao tác nghiệp vụ. Chụp lại có giới hạn, ghi chẩn đoán nếu kéo dài |
| Mất kết nối Device giữa thao tác | Đánh dấu kết quả chưa rõ, kết nối lại và xác minh trước khi cân nhắc thử lại |
| Sai độ phân giải | Dừng nghiệp vụ và báo yêu cầu 860 × 732 |
| Chụp ảnh thất bại | Thử lại có giới hạn, không dùng ảnh cũ để hành động |
| Một Feature lỗi liên tiếp | Đề xuất tạm tắt sau 3 lần nếu trạng thái chung an toàn. Nếu chưa an toàn, dừng để kiểm tra |
| Phục hồi thất bại quá giới hạn | Chuyển ERROR, dừng thao tác và báo lý do |

### Khi nào được cô lập lỗi?

Sau 3 lỗi liên tiếp của cùng tính năng, chỉ tạm tắt tính năng đó khi **đồng thời** đang RUNNING, Device kết nối đúng phiên, ảnh mới xác nhận HOME không có popup chặn, không còn lệnh chưa giải quyết và mọi tính năng đều ở điểm có thể dừng an toàn. Thiếu bất kỳ điều kiện nào thì chặn thao tác và chuyển sang đánh giá phục hồi. Không tính DEFERRED hoặc chờ hợp lệ là lỗi.

### Watchdog đo tiến triển

Mỗi Feature khai báo dấu hiệu tiến triển, thời hạn bước và điều kiện chờ hợp lệ. Ví dụ, thu thập tính theo số đối tượng khác nhau đã xác minh xong. Donate tính theo yêu cầu đã xác nhận xử lý. Đổi tên bước qua lại hoặc gửi lại lệnh không tạo tiến triển.

Trong 10 lần được chọn gần nhất của một Feature, nếu cùng màn hình, bước, loại hành động và đối tượng lặp 3 lần mà không có dấu hiệu tiến triển mới, Watchdog yêu cầu chẩn đoán. Đặt lại bộ đếm khi có tiến triển. Không tính Pause, gián đoạn, chờ lịch hoặc chờ xác minh hợp lệ. Đồng hồ hạn hành động ở mục 0 vẫn hoạt động độc lập.

### Phạm vi phục hồi của bản đầu

| Tình huống | Được phép | Điều kiện ra khỏi RECOVERING |
|---|---|---|
| UNKNOWN hoặc ảnh lỗi | Chụp lại tối đa 3 lần trong 5 giây | Ảnh mới hợp lệ, nhận diện được ngữ cảnh |
| Mất kết nối Device | Kết nối lại tối đa 2 lần trong 10 giây, kiểm tra thiết bị và tài khoản | Đúng ngữ cảnh, đã đối chiếu lệnh dang dở |
| Lệnh hết hạn | Chỉ đọc theo mục 0, không cộng dồn ngân sách khác | Có kết luận VERIFIED hoặc FAILED |
| Popup đã nhận diện | Chỉ xử lý như gián đoạn khi RUNNING, không còn pending và biết rõ tác dụng của nút | Xác minh lại màn hình sau khi xử lý |
| Kẹt không rõ nguyên nhân | Ghi bằng chứng, chuyển ERROR khi hết ngân sách | Người dùng kiểm tra trước khi tiếp tục |

Trong RECOVERING không gửi thao tác vào game. Nếu nhiều giới hạn cùng áp dụng, dùng hạn đến trước. Bản đầu chưa tự khởi động lại game, MEmu hoặc tự quay về làng. Khởi động lại không xóa dấu lệnh chưa rõ kết quả.

## 7. Thời gian, log và kiểm thử

Dùng Clock chung để theo dõi khoảng chờ, thời hạn và lịch chạy. Vòng lặp có giới hạn tốc độ. Đo trên MEmu trước khi chốt nhịp chụp hoặc cơ chế lập lịch bổ sung.

Mỗi vòng cần cho người đọc thấy mã vòng, thời điểm, mã ảnh, màn hình, popup, tính năng và bước hiện tại, lý do chọn hoặc bỏ qua hành động, kết quả xác minh và thời gian xử lý.

**Giới hạn thử nghiệm** · RAM giữ 1.000 bản ghi gần nhất, chỉ gồm dữ liệu mô tả, không giữ ảnh trong từng bản ghi. Trên đĩa xoay log khi đạt 5 MiB, tối đa 5 tệp kể cả tệp đang ghi. Hồ sơ hành động chưa giải quyết lưu riêng để việc xoay log không làm mất dấu. Đo lại mức dùng RAM và tốc độ ghi trước khi chốt.

| Kịch bản cần kiểm thử | Điều kiện đạt |
|---|---|
| Chạy bình thường | Theo dõi được quyết định qua log, tối đa một hành động logic mỗi vòng |
| Pause hoặc Stop đến trước lúc gửi | Không gửi hành động mới |
| Popup xuất hiện giữa các bước | Giữ tiến trình, quan sát lại trước khi tiếp tục |
| Ảnh cũ hoặc UNKNOWN | Không dùng làm căn cứ xác nhận thành công |
| Mất kết nối sau khi gửi lệnh | Không tự động gửi trùng |
| Tính năng lỗi lặp lại | Cô lập lỗi khi an toàn, phục hồi có giới hạn |
| Hết hạn rồi thấy bằng chứng muộn | Cùng ID có TIMED_OUT rồi VERIFIED, không gửi trùng |
| Popup không tự biến mất khi còn pending | Không bấm xen ngang, hết ngân sách thì ERROR |
| Đề xuất dùng phiên bản cũ | REJECTED, giữ nguyên trạng thái nghiệp vụ |
| P3 tùy chọn liên tục khi P6 đủ điều kiện | Sau 5 lần hoãn, P6 được xét trước ở cơ hội an toàn tiếp theo |
| Lặp lại cùng đối tượng không tiến triển | Watchdog cảnh báo theo ngưỡng, không báo khi đang chờ hợp lệ |
| Cô lập khi còn pending | Không chuyển sang tính năng khác |
| Xoay log và mở lại ứng dụng | Giữ đủ hồ sơ lệnh chưa rõ dù log cũ đã bị thay thế |
| Kiểm thử thực tế trên MEmu | Đo thời gian chụp, thời gian phản ứng và tải CPU, đối chiếu log với diễn biến thật |

Có thể dùng Device phát lại ảnh, Vision trả trạng thái theo kịch bản, Action Executor chỉ ghi lệnh và Clock giả để kiểm tra logic. Các kịch bản trên là tiêu chí nghiệm thu dự kiến, chưa phải kết quả chạy thử.

## 8. Thứ tự phân tích tiếp theo

0. Rà soát vòng đời hành động ở mục 0 bằng các tình huống mất phản hồi, popup kéo dài và Stop giữa lúc gửi.
1. Vẽ vòng đời từ mở ứng dụng đến Start, Pause, Resume, Stop và đóng ứng dụng. Làm rõ cách xử lý lệnh đang gửi và tài nguyên cần giải phóng.
2. Rà soát riêng hợp đồng đề xuất, dữ liệu Session, dấu hiệu tiến triển, điểm chuyển việc an toàn và chính sách phục hồi. Đo để hiệu chỉnh các ngưỡng thử nghiệm.
3. Chốt tiêu chí kiểm thử cho Core, Device và System cơ bản. Dùng thành phần giả khi chưa có GUI, Vision hoặc Features thật.
4. Sau khi thống nhất luồng mới quyết định cấu trúc thư mục, số file, lớp, đa luồng, thư viện GUI và thuật toán nhận diện.
