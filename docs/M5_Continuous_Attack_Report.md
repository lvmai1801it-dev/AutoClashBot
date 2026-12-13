# AutoClashBot M5: Vòng Battle thường liên tục

**M5 chạy được vòng thật liên tục, nhưng chưa đủ 10 chu kỳ nghiệm thu.** Trong đợt đầu 10 lượt được duyệt, **5 chu kỳ tự động hoàn tất**, 5 lượt hiệu chỉnh/dừng/lỗi không tính PASS. Bản cuối đã chạy một chu kỳ `run.bat` từ HOME, thả theo collector, xem kết quả và tự về HOME. Không triển khai M6.

- Baseline `967e4607d4ece31ab6bee42446635fc02948ede4`; code nghiệm thử qua run.bat lần lượt `165cc519c533b4bee92efd01c28e2414d1051431`, `091e64e23686b1db42a1f11065f5809735a71f7d`, `fb49509269dba1012317d5248208c23e1bc60967`, `a1252a38cf66a789a77a8809191cf61187678f1c`. Windows 10, Python 3.12 x64, MEmu 9.5.6.1 / Android 9, instance 2, render 860×732, DPI 96. Không đổi cấu hình, dùng ADB, tiêu Gems, đổi tài khoản, chơi Ranked hoặc chủ động đầu hàng.
- **REAL**: hành động/ảnh trên MEmu thật. **MOCK**: kiểm bằng fixture/đối tượng giả. **BLOCKED**: chưa đủ dữ liệu hoặc đã dừng an toàn. **FAIL**: đã chạy nhưng điều kiện cần không đạt. Một API Win32 trả thành công không tự tính là kết quả game.

## Luồng có chạy

`HOME → ATTACK_MENU → ARMY_CONFIRM → SEARCHING/OPPONENT_FOUND → IN_BATTLE → BATTLE_RESULT → HOME → trận sau`.

Một frame BGRX chung cho mỗi vòng, một thao tác logic tối đa, không thread; xác minh bằng frame có ID và QPC sau hành động. Chờ timeout rồi dừng, không bấm lại khi không biết kết quả. Popup cắt ngang và không reset deck hay điểm đã thả. Đếm chu kỳ ở HOME sau khi đã nhận kết quả. P/T/Q dùng callback Core đã có. Khi Resume bỏ các điểm ONNX cũ; nếu HWND đổi giữa trận thì dừng, không chuyển đích. Bản cuối nhờ đối chiếu thêm một frame thật đã phục hồi lần đầu không thấy collector và tiếp tục triển khai mà không gửi Next nhầm. Nếu thiếu dấu hiệu màn hình, thẻ quân hoặc kho thì dừng thay vì bấm đoán.

## MyBot, REKTBOT và dữ liệu

- MyBot PHMOD v16.9: đọc `checkMainScreen`, `PrepareSearch`, `VillageSearch`, `GetResources`, `AttackCycle`, `algorithm_AllTroops`, `GetAttackBar`, `DropTroop`, `ReturnHome`, `checkObstacles`. Kế thừa tách pha tìm/xác minh/triển khai/về làng, nhận diện vùng nhỏ, chỉ thả quân ở vùng được kiểm, không port MyBot hay DLL.
- REKTBOT compact 860×732 (checkout tham chiếu `71ec3d1`): dùng kinh nghiệm `fixed_points`, `attacklogic`, `alltroops`, `deploy_zone`, các mẫu thẻ và popup vừa dùng. Không import project cũ hay backend ADB.
- PNG sở hữu theo nhóm `ui/`, `troops/`, `heroes/`, `popups/`, `collectors/`, `storages/`. UI trực tiếp cắt nút/nhãn xác minh từ MEmu; thẻ Dragon, Barbarian King, Minion Prince đã đối chiếu trực tiếp. Một số tên lính/hero/event khác có mẫu compact nhưng chưa thử deploy thật; module tìm theo tên và vị trí hiện tại, không gắn cứng ba loại quân. Các lớp hạng khác chưa hỗ trợ không có route bấm đoán.
- Hướng cuối theo yêu cầu là **collector**: Mỏ Vàng, Máy Thu Elixir, Máy Khoan Dầu Đen. Có 30 mẫu từ polygon người dùng đã có, tách khỏi 27 mẫu kho của thử nghiệm trước. Khớp mẫu màu có mask, loại ngoài vùng no-deploy; một match đơn độc không đủ. Chọn điểm hợp lệ ONNX ở cùng phía cụm khai thác. Nếu không thấy cụm, đọc lại một khung mới đúng một lần. Bản cuối chỉ cho phép `Next` nếu còn trinh sát và xác minh được nút; lượt đó tính vào ngân sách, tối đa hai lần bỏ liên tiếp. Không tự đầu hàng và không có tọa độ thả dự phòng.
- Dùng `deploy_zone.onnx` do người dùng đã có, CPU; input BGRX → RGB chuẩn hóa, pad 736×864; 3 lớp vùng thả/cấm thả/UI. Co vùng an toàn tránh mép vùng cấm và HUD. Một lượt đo trên đúng ảnh trinh sát đã phân ra ba lớp; suy luận riêng khoảng 2,26 giây, gồm khớp hướng collector khoảng 5,19 giây ở mẫu đối chiếu. Model SHA-256 `10FD58F9D6A21CCE00B69CCBFA4228C16246BEFA3B7FDB503959D5BEA87A4391`. Không tải/train/lưu model vào repo. Không OCR tài nguyên vì chạy chế độ không lọc; có đọc cơ chế và bộ `coc-loot.txt` của REKTBOT làm đối chiếu nhưng không import.
- Popup: ưu tiên vật phẩm sự kiện, nếu chính thẻ báo đầy mới xét thẻ lính đã nhận diện; thiếu mẫu thì không click. Dùng `--manual-rewards` nếu tự chọn. Popup chưa thấy không dự đoán bằng % phá hủy. Popup 30% đã xuất hiện thật. Bản đầu bấm nhãn; bản sau bấm thân thẻ nhưng popup còn hiện quá ngưỡng 8 giây. Bot không bấm lặp. Bản cuối theo dõi khung hình/thanh đếm ngược tối đa 24 giây, không chặn phím và không gửi click lần hai. Trận cuối không hiện popup; **chưa nghiệm thu thao tác thưởng mới trên MEmu thật**, chưa có mẫu 70%/100% hay trường hợp vật phẩm đầy. Unit test có kiểm tra ưu tiên và fallback.

## Bằng chứng tích hợp và ngân sách

| Trận/lượt | Tìm đối thủ | Bắt đầu/thả | Kết quả | Về làng / lặp | Can thiệp | Kết luận |
| --- | --- | --- | --- | --- | --- | --- |
| Hiệu chỉnh | Có | 1 quân, kiểm đếm | Có | Về làng thủ công qua InputController | Có, chỉ thu mẫu | REAL hiệu chỉnh, không tính chu kỳ tự động |
| Tích hợp trước ưu tiên kho | Có | 8 Dragon + 2 hero; đối chiếu màn kết quả | Có | Dừng để đổi hướng theo yêu cầu, về làng riêng | Có | REAL chứng minh triển khai, không tính chu kỳ tự động |
| Tích hợp hướng kho 1 | Có | Có, phía kho | Có | HOME rồi tự bắt đầu trận 2 | Không | REAL PASS |
| Tích hợp hướng kho 2 | Có | Có, phía kho | Có | HOME, tự dừng ở giới hạn 2 | Không | REAL PASS |
| run.bat trước sửa popup | Có | Có, 8 Dragon + 2 hero | Game kết thúc sau khi bot dừng | Về làng riêng | Có | FAIL: popup còn sau 4 giây, không phát lại |
| run.bat collector 1 | Có | Có, phía collector | Có | HOME rồi tự tìm trận 2 | Không | REAL PASS |
| run.bat collector 2 | Có | Có, phía collector | Có | HOME rồi tự tìm trận 3 | Không | REAL PASS |
| run.bat collector 3 | Có | Không, không thấy cụm đủ chắc trên frame đầu | Đợi game tự kết thúc | Về HOME sau đó | Có | BLOCKED triển khai; trước bản đọc lại frame |
| run.bat đối chiếu lại collector | Có | Frame đầu không đạt, frame mới nhận được; 8 Dragon + 2 hero | Game tiếp tục sau khi bot dừng | Chờ kết quả rồi về riêng | Có | FAIL vòng: popup còn sau 8 giây, không phát lại |
| run.bat bản cuối `a1252a3` | Có | Có, 8 Dragon + 2 hero theo cụm khai thác | Có | HOME, tự dừng 1/1 | Không | REAL PASS; không có popup để chấm |

Đợt đầu: **10 lượt đã mở**, **5 chu kỳ tự động hoàn tất**, **3 lượt dừng vì lỗi/thiếu xác minh**, **1 lượt dừng khi đổi hướng theo yêu cầu** và **1 lượt hiệu chỉnh**. Hai chuỗi liên tiếp được xác minh riêng (hai trận hướng kho và hai trận hướng collector). Luồng Next sau đối chiếu đã được test đơn vị; ở lượt thật bản sửa đã tìm được collector từ khung mới, nên không cần bấm Next. Thao tác đưa về HOME sau các lượt dừng không tính là chu kỳ tự động.

- `run.bat --observe`: **REAL** nhận diện trên MEmu, S→P→R→T→Q, console thoát 0, không input game. Bộ hồi quy hủy Win32 và không lặp UP vẫn có trong suite, các lần Windows trước đã kiểm timeout, cleanup vào đúng HWND, và P/T/Q + Ctrl+C trong gesture; không lặp benchmark chuột đã chốt. Không dùng kết quả này để tuyên bố đã thực hành mọi phím khi đang thi đấu M5.
- `.venv\Scripts\python.exe -B -m unittest discover -s tests -q`: **89 PASS / 0 FAIL / 0 ERROR / 0 SKIP**. 78 trường hợp nền giữ phạm vi; 11 mới cho điều phối, timeout không gửi lại, UNKNOWN, giới hạn, HWND/Resume, không reset vì quà, vị trí thẻ thay đổi, dấu hiệu HOME, ưu tiên thẻ khi đầy, Next có giới hạn và không bấm Next sau đếm ngược.
- Code/schema: `features/attack.py`, `vision/screen.py`, chế độ opt-in ở `main.py`/`run.bat`, ảnh nhỏ và test. Nhánh mặc định giữ capture, không tự đăng ký chạy trận. Không viết lại Core/Lifecycle, Device, Capture hoặc InputController.
- Dependency riêng M5: NumPy, OpenCV headless, ONNX Runtime CPU. Không AutoIt runtime, PyTorch, CUDA, cloud AI, GUI hay framework. Diff code `+737/−25` (chưa tính báo cáo). Ponytail: một feature, một detector, một pending nhỏ, tái dùng Capture/Input/Core; giữ phần xác minh và timeout, không có backend dự phòng.

## Giới hạn còn lại

Chỉ test một máy, giao diện Anh, đúng 860×732, một đội hình thực tế và số trận ghi trên. Nhận kho bằng mẫu, không cam kết mọi lớp, level hay zoom; thay máy/giao diện/zoom cần đối chiếu. Popup “đầy → thẻ lính” và các mốc % chưa xuất hiện không được công nhận là REAL. Hạn mức được chủ dự án cấp là 10 lượt thật, kể cả các lượt hiệu chỉnh, dừng hoặc lỗi. Không vượt hạn mức để bù cho các lần chưa hoàn tất, và không đánh đồng hạn mức này với 10 chu kỳ PASS. Dừng ở M5 để review.

Mỗi lần tính ONNX và đối chiếu mẫu là một bước CPU đồng bộ ở màn trinh sát; lần đọc lại có thể kéo dài thêm vài giây. Đây không phải cam kết độ trễ phím trong lúc đang tính toán; trước input vẫn kiểm tra lệnh dừng và frame mới.
