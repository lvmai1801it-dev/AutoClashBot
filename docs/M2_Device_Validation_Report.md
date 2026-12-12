# AutoClashBot – Báo cáo nghiệm thu M2.2

**Kết luận: M2 PASS. Đủ tiêu chí bắt buộc cho cấu hình thực tế bên dưới.**

- Commit nền đã review: `3cf55fbdaaebea0afb61fb62053e612e408abb33`.
- Commit code được thử: `fc0d8a6d97c3d4808d0ca25b5ce5318f807a794f`. Commit báo cáo kế tiếp không sửa code sản phẩm.
- Kiểm thử: **12/12/2026, UTC+07**, từ **17:19:39** đến **17:29:05**.
- **REAL** = chạy trên Windows/MEmu thật; **MOCK** = mô phỏng, không dùng để thay thế nghiệm thu thật; **BLOCKED** = chưa thực hiện được.

## 1. Máy và môi trường thực tế

- Windows 10 Pro, build **19045.6466**; Python **3.12.10 x64**.
- AMD Ryzen 5 PRO 3400GE, 4 nhân/8 luồng; RAM vật lý Windows báo 29,93 GiB; AMD Radeon Vega 11.
- MEmu/MEMUC **9.5.6.1**, đường dẫn `F:\Microvirt\MEmu\memuc.exe`.
- Instance **2**, tên `MEmu`, PID **18260**; render **860×732**, DPI 96, mức scaling màn hình **100%** (cửa sổ thăm dò per-monitor cũng báo DPI 96).

Đầu ra trực tiếp `memuc listvms`:
```text
2,MEmu,854546,1,18260
```
Đối chứng `memuc listvms --render` (không thêm vào production):
```text
2,MEmu,854546,1,18260,134102
```

## 2. Cây cửa sổ MEmu (REAL)

Rect dùng thứ tự trái–trên–phải–dưới; WindowRect là tọa độ desktop, ClientRect là tọa độ cục bộ. Parent từ `GA_PARENT`; main báo desktop parent.

| Vai trò | HWND | Parent HWND | PID | ClassName | Title | WindowRect | ClientRect | Client origin | Visible | Minimized | DPI |
| --- | --- | --- | ---: | --- | --- | --- | --- | --- | --- | --- | ---: |
| Main | `0xD0A12` | `0x10010` | 18260 | `Qt5152QWindowIcon` | `(MEmu)` | (996,48,1897,813) | (0,0,901,765) | (996,48) | Có | Không | 96 |
| Khung chính | `0x30B46` | `0xD0A12` | 18260 | `Qt5152QWindowIcon` | `MainWindowWindow` | (997,49,1896,812) | (0,0,899,763) | (997,49) | Có | Không | 96 |
| Cha render | `0x30B06` | `0x30B46` | 18260 | `Qt5152QWindowIcon` | `CenterWidgetWindow` | (997,80,1896,812) | (0,0,899,732) | (997,80) | Có | Không | 96 |
| Toolbar | `0x70BB0` | `0x30B06` | 18260 | `Qt5152QWindowIcon` | `shapeToolBarWindow` | (1857,80,1896,812) | (0,0,39,732) | (1857,80) | Có | Không | 96 |
| Launcher | `0xA0BC2` | `0x30B06` | 18260 | `Qt5152QWindowIcon` | `LaunchWidgetClassWindow` | (997,80,1857,812) | (0,0,860,732) | (997,80) | Không | Không | 96 |
| Render | `0x20BD6` | `0x30B06` | 18260 | `Qt5152QWindowIcon` | `RenderWindowWindow` | (997,80,1857,812) | (0,0,860,732) | (997,80) | Có | Không | 96 |
| Surface trực tiếp | `0x20B20` | `0x20BD6` | 15568 | `subWin` | `sub` | (997,80,1857,812) | (0,0,860,732) | (997,80) | Có | Không | 96 |
| Surface lồng | `0x30B22` | `0x20B20` | 15568 | `subWin` | `sub` | (997,80,1857,812) | (0,0,860,732) | (997,80) | Có | Không | 96 |

`_find_main()` đối chiếu HWND top-level và PID; `_find_render()` chọn render theo tên/class; `resolve()` và `_validate()` xác minh owner, cha, title và hình học. `validate()` kiểm tra lại cache mà không liệt kê cây. Render decimal 134102 từ MEMUC đúng với Win32 `0x20BD6`, không nhầm launcher cùng kích thước hoặc hai surface của MEmuHeadless.

**Qt fallback:** Render thật có title `RenderWindowWindow`; không thấy render tự nhiên với title rỗng ở bản này. Fallback chỉ dành cho wrapper không có tên render đã biết. Không cấm title rỗng; thay vì blacklist Settings, yêu cầu bằng chứng dương: wrapper dưới `CenterWidgetWindow` phải có con trực tiếp `subWin` / `sub` hiển thị, phủ cùng origin và 860×732. Nhánh resolve và validate dùng cùng kiểm tra. Win32 thật trả surface `0x20B20`; Settings giả và ca mất surface được regression bằng **MOCK**.

## 3. TEST-01 đến TEST-20

| Mã | Kết quả | Bằng chứng |
| --- | --- | --- |
| 01 | REAL PASS | Tìm `memuc.exe` từ môi trường hiện tại. |
| 02 | REAL PASS | Lệnh MEMUC thật trả CSV nêu trên. |
| 03 | REAL PASS | Chọn đúng instance đang chạy duy nhất, index 2. |
| 04 | REAL PASS | PID 18260 khớp MEMUC và Win32 main/render. |
| 05 | REAL PASS | Main HWND `0xD0A12` khớp MEMUC. |
| 06 | REAL PASS | Render `0x20BD6` khớp `listvms --render`. |
| 07 | REAL PASS | Parent trực tiếp `0x30B06`, `CenterWidgetWindow`. |
| 08 | REAL PASS | Class `Qt5152QWindowIcon` và title `RenderWindowWindow`. |
| 09 | REAL PASS | ClientRect render (0,0,860,732), không lấy kích thước main. |
| 10 | REAL PASS | DPI 96 trên render lẫn cửa sổ probe theo monitor. |
| 11 | REAL PASS | Vùng render bắt đầu tại (997,80). |
| 12 | REAL PASS | 1.000 lần dùng cache giữ đúng instance và HWND. |
| 13 | REAL PASS | 0 `listvms` trong lượt đếm có cache. |
| 14 | REAL PASS | 0 `EnumWindows` trong lượt đếm có cache. |
| 15 | REAL PASS | 0 `EnumChildWindows` trong lượt đếm có cache. |
| 16 | REAL PASS | Clip rect, vị trí chuột giữ nguyên; trước/sau không có capture HWND. |
| 17 | REAL PASS | SHA-256 trước/sau của hai tệp `MEmu_2.memu` và `MemuHyperv.xml` đều không đổi; MEmu vẫn PID 18260. |
| 18 | REAL PASS | Audit lượt nóng không có subprocess; lượt đối chứng chỉ dùng `memuc listvms`; production không có đường gọi ADB. |
| 19 | REAL PASS | Cửa sổ thử phủ toàn render, đứng trên main theo Z-order và hit-test trả cửa sổ che. Device vẫn Ready; cửa sổ thử không lấy focus và đã được hủy. |
| 20 | REAL PASS | Foreground thực nằm ngoài MEmu; Device vẫn Ready với cùng HWND. |

**Minimized (bổ sung):** REAL PASS. Chỉ thử khi MEmu ở trạng thái bình thường và không có focus. Khi thu nhỏ, Device từ chối Ready. Đã khôi phục và xác minh cùng vị trí, focus không đổi, đúng instance/PID/render ban đầu; không đóng hoặc restart giả lập.

## 4. Benchmark MEmu thật

`perf_counter_ns()`, ms, log tắt; nearest-rank. Resolve warmup 10; validate/check cache warmup 50 mỗi lượt. Cold init tạo Device mới, không khởi động lại MEmu. Không thay API bằng dữ liệu giả.

| Function | Samples | Min | Avg | P50 | P95 | P99 | Max | Pass | Fail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| find_memuc | 20 | 12.713800 | 13.610245 | 13.404500 | 14.640700 | 14.765500 | 14.765500 | 20 | 0 |
| list_instances | 20 | 217.461900 | 222.514395 | 221.797000 | 227.526800 | 229.002100 | 229.002100 | 20 | 0 |
| Windows.resolve | 100 | 0.466700 | 0.577122 | 0.505300 | 0.941700 | 1.202200 | 1.371800 | 100 | 0 |
| Windows.validate | 1.000 | 0.042500 | 0.051796 | 0.043900 | 0.084800 | 0.139400 | 0.314500 | 1.000 | 0 |
| Device.check, cache | 1.000 | 0.042500 | 0.052446 | 0.044300 | 0.077000 | 0.152000 | 0.418400 | 1.000 | 0 |
| Device init | 10 | 233.536400 | 236.326650 | 236.662500 | 237.759400 | 237.759400 | 237.759400 | 10 | 0 |

Lượt đếm tách khỏi thời gian: 1.000 lượt cache = **0 / 0 / 0** cho `listvms` / `EnumWindows` / `EnumChildWindows`, 0 subprocess. Kiểm tra dương gọi API thật sau đó = **1 / 1 / 1**.

## 5. Tài nguyên và console (REAL)

**Soak bằng `run.bat`:** RUNNING từ 17:20:51,656 đến 17:28:04,038, **432,375 giây**. Chu kỳ 500 ms; hoàn thành **865 vòng**, **0 lỗi**, **0 rediscovery**, **1 lần gọi MEMUC** khi vào phiên. Đếm MEMUC theo log sản phẩm: mỗi lượt gọi thành công ghi một dòng “Phát hiện”, chỉ có 1 dòng trong cửa sổ soak và không có lỗi; không dùng bộ đếm tiến trình WMI cho con số này. Lượt đếm riêng ở mục 4 xác nhận không có subprocess khi warm.

PowerShell lấy **302 mẫu trong 302,554 giây** ổn định của tiến trình Python thực, không tính launcher hoặc MEmu. CPU tính theo một luồng logic = 100%; peak theo khoảng mẫu khoảng một giây.

| Chỉ số | Kết quả |
| --- | --- |
| CPU trung bình / cao nhất | 0,0207% / 1,556% |
| Working set đầu / cuối / cao nhất | 18,42 / 18,46 / 18,46 MiB |
| Handle đầu / cuối / cao nhất | 139 / 139 / 139 |

Không thấy dấu hiệu busy-wait, spam log hay tăng handle trong cửa sổ đo. Working set tăng nhẹ; một lượt ngắn không chứng minh không có memory leak. Đây là máy Windows đang hoạt động; benchmark riêng chạy trong thời gian lấy mẫu nhưng ở tiến trình khác, không cộng CPU của nó vào Python được theo dõi.

**Console trực tiếp:** mặc định STOPPED, S xác minh Ready, P/R giữ phiên `23514e1e`, T về STOPPED, S mở phiên mới `df0e8d86`, Q thoát mã 0. Ctrl+C thực tế cũng ghi stop và đóng app; CMD vẫn hiện `Terminate batch job (Y/N)?`. Với đường dẫn MEMUC không tồn tại trong môi trường test riêng, nhấn S hai lần đều báo lỗi, không vào RUNNING, nhấn Q thoát mã 0. Không cố tình làm treo MEMUC thật.

Trích log thực tế, rút gọn ID kết thúc phiên:
```text
[17:20:51.655] [INFO] [coc.DEVICE] Giả lập đã sẵn sàng: MEmu (index 2, PID 18260).
[17:20:51.656] [INFO] [coc.SESSION] Bắt đầu phiên 79ba93a4
[17:28:04.038] [INFO] [coc.SESSION] Kết thúc phiên 79ba93a4… | Vòng hoàn thành: 865 | Lỗi: 0 | Thời gian: 432.375 giây
[17:28:15.987] [INFO] [coc.LIFECYCLE] RUNNING → PAUSED
[17:28:16.038] [INFO] [coc.LIFECYCLE] PAUSED → RUNNING
[17:28:16.379] [INFO] [coc.SESSION] Bắt đầu phiên df0e8d86
[17:28:34.388] [ERROR] [coc.DEVICE] Đường dẫn MEMUC đã cấu hình không phải tệp memuc.exe hợp lệ.
[17:28:37.631] [INFO] [coc.CORE] Đã nhận Ctrl+C
```

## 6. Unit test, Ponytail và giới hạn

- `python -B -m unittest discover -s tests -v`: **45 tổng, 45 PASS, 0 FAIL, 0 ERROR, 0 SKIP**, 0,039 giây. Giữ 44 bài cũ; fixture Qt bổ sung dấu hiệu surface; thêm hồi quy Settings và mất surface.
- Code: `device/window.py` +10/−1; `tests/test_device.py` +19/−0. Một binding Win32 và một hàm dùng chung. Không thêm module production, dependency, thread, benchmark framework, cache mới, subprocess hay API thừa; không thay Core M1.1. Nhánh render có tên không thêm lookup surface vào mỗi nhịp.
- Không thấy render tiêu đề rỗng tự nhiên trên bản MEmu này. Không ép tái sử dụng HWND, không restart/tắt MEmu, không thay độ phân giải. Chưa bao phủ nhiều máy/màn hình/DPI hay lỗi timeout tự nhiên; bài timeout là MOCK.
- Không còn tiêu chí bắt buộc BLOCKED trong phạm vi M2.2. Câu hỏi thoát batch sau Ctrl+C là hành vi còn lại của CMD, không phải app vẫn chạy. Dừng để review, không làm M3.
