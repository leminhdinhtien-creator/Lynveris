# Lynveris

Ứng dụng Android giúp người trong gia đình kiểm tra đường link nhận qua tin nhắn trước khi mở. Lynveris hiển thị tên miền thực, giải thích dấu hiệu đáng ngờ và có thể báo cho người thân khi phát hiện rủi ro cao.

**Đồ án chuyên ngành · Lê Minh Đình Tiến · 2380602224 · HUTECH**

[Hướng dẫn cài đặt trên Windows](HUONG_DAN_CAI_DAT.md) · [Bản nộp v1.0](https://github.com/leminhdinhtien-creator/Lynveris/releases/tag/v1.0) · [Kết quả kiểm thử](https://github.com/leminhdinhtien-creator/Lynveris/actions/workflows/ci.yaml)

Tag `v1.0` đánh dấu lần nộp đồ án. Phiên bản hiển thị trên ứng dụng và API là **2.1.0**.

## Kiểm tra một đường link

Người dùng dán link, chia sẻ từ ứng dụng khác hoặc cấp quyền để Lynveris nhận diện link trong thông báo tin nhắn. Khi người dùng bật tính năng theo dõi, Android chuyển link tìm được tới máy chủ để kiểm tra.

- **Địa chỉ** — chuẩn hóa URL, kiểm tra tên miền giả mạo, phân tích ký tự và đường dẫn bằng mô hình học máy.
- **Nguồn cảnh báo** — đối chiếu với các nguồn đã cấu hình. Phiếu kết quả cho biết từng nguồn phản hồi thế nào.
- **Trang đích** — khi bật Sandbox, máy chủ dùng Chromium để theo dõi chuyển hướng, chụp trang và hiển thị phiên quan sát trực tiếp.
- **Gia đình** — các thiết bị trong cùng phòng có thể nhận cảnh báo rủi ro cao và gửi SOS.

Ứng dụng cũng hỗ trợ quét ảnh, mã QR và tra cứu phản ánh cộng đồng. Khi chưa phát hiện dấu hiệu đáng ngờ, hãy xác minh người gửi trước khi đăng nhập, cung cấp thông tin hoặc chuyển tiền.

## Giới hạn của Docker Compose ở tag v1.0

Cấu hình mặc định của Lynveris 2.1.0 khởi động PostgreSQL 18, cập nhật lược đồ cơ sở dữ liệu rồi chạy API. Dù `/ready` trả về HTTP 200, hai chức năng sau vẫn cần cấu hình thêm.

| Chức năng | Thành phần còn thiếu | Cách chạy và kiểm tra |
| --- | --- | --- |
| Chấm điểm URL bằng mô hình v2.1 | Compose dựng ảnh từ `./backend`. Trọng số trong [artifacts/model-url-v2](artifacts/model-url-v2) nằm ngoài thư mục này và Compose mặc định chưa gắn thư mục đó vào container. | Tạo `compose.model.yaml` theo [hướng dẫn Docker và PostgreSQL](docs/van-hanh-dacn.md#docker-và-postgresql) để gắn thư mục ở chế độ chỉ đọc. Sau khi khởi động lại với cấu hình này, kiểm tra `ml_model_v2` ở [`/v2/capabilities`](http://127.0.0.1:8000/v2/capabilities). Giá trị cần thấy là `ready`. |
| Chụp trang đích và xem trực tiếp trong Sandbox | Ảnh Docker mặc định chưa cài trình duyệt Chromium. | Chạy API theo hướng dẫn Windows bên dưới và cài Chromium theo mục [Cấu hình bổ sung](#cấu-hình-bổ-sung). Bật Sandbox khi kiểm tra trang HUTECH, rồi kiểm tra ảnh chụp và khung hình trực tiếp. |

## Chạy trên Windows

Cần Python 3.10–3.12 và Git. Để chạy ứng dụng Android cần thêm Flutter 3.47.4, Android SDK và máy ảo. Có thể thử giao diện web ngay sau khi khởi động API.

### 1. Khởi động API

Mở PowerShell trong thư mục muốn lưu dự án. Nếu đã tải và giải nén mã nguồn, mở thư mục chứa `README.md` rồi bắt đầu từ lệnh tạo môi trường Python.

```powershell
git clone --branch v1.0 https://github.com/leminhdinhtien-creator/Lynveris.git
Set-Location Lynveris
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.lock
.\.venv\Scripts\python.exe -m pip install --no-deps -e backend
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head
.\.venv\Scripts\python.exe -m uvicorn lynveris.api:app --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers
```

Giữ cửa sổ PowerShell này mở. Vào [trang kiểm tra](http://127.0.0.1:8000/) và nhập `https://www.hutech.edu.vn/`. Lần đầu có thể bỏ chọn tra nguồn ngoài và Sandbox. Cấu hình mặc định dùng SQLite.

### 2. Kiểm tra mô hình

Tại [trạng thái tính năng](http://127.0.0.1:8000/v2/capabilities), kiểm tra ba trường sau.

| Trường | Giá trị của bản nộp |
| --- | --- |
| `version` | `2.1.0` |
| `ml_model_v2` | `ready` |
| `ml_model_v2_version` | `20261212T024310Z` |

Thư mục [artifacts/model-url-v2](artifacts/model-url-v2) đã có trọng số và thông tin kiểm tra tính toàn vẹn. Mô hình kết hợp các bộ phân loại n-gram với HistGradientBoosting. Có thể chấm URL mà không cần khóa Gemini. Trường `ml_model` dành cho mô hình v1 cũ, có thể hiện `unavailable` trong khi v2 vẫn hoạt động.

### 3. Chạy Android

Mở máy ảo trong Android Studio. Tại cửa sổ PowerShell thứ hai, từ thư mục gốc dự án chạy các lệnh sau.

```powershell
Set-Location mobile
flutter pub get
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
```

Địa chỉ `10.0.2.2` dành cho máy ảo Android. Cách chạy trên điện thoại qua USB và cách tạo APK có trong [hướng dẫn cài đặt](HUONG_DAN_CAI_DAT.md).

## Cấu hình bổ sung

Chỉnh `.env` trên máy chạy API và khởi động lại dịch vụ. Giữ khóa và mật khẩu ngoài Git và APK.

| Chức năng | Cách cấu hình |
| --- | --- |
| Sandbox | Cài Chromium bằng `.\.venv\Scripts\python.exe -m playwright install chromium`, sau đó bật Sandbox khi quét. |
| Google Safe Browsing | Đặt `LYNVERIS_GOOGLE_API_KEY` và `LYNVERIS_THREAT_PROVIDER=google`. |
| OpenPhish Community | Với mục đích học thuật phù hợp, đặt `LYNVERIS_OPENPHISH_ACADEMIC_USE=true` và chọn `LYNVERIS_THREAT_PROVIDER=openphish` hoặc `combined` nếu đã cấu hình Google. |
| PhishTank | Đặt `LYNVERIS_PHISHTANK_SNAPSHOT_PATH` tới bản xuất CSV hợp lệ. |
| Gemini | Đặt `LYNVERIS_GEMINI_API_KEY` khi cần phân tích bổ sung. |
| Quản trị | Đặt `LYNVERIS_ADMIN_PASSCODE` để dùng trang `/admin`. |

Máy chủ có thể tra cứu chứng chỉ TLS và thông tin đăng ký tên miền kể cả khi tắt Sandbox. Tùy cấu hình, địa chỉ, ảnh trang hoặc ảnh tải lên có thể được gửi đến dịch vụ bên ngoài. Tránh thử với link đặt lại mật khẩu, mã OTP hoặc ảnh có dữ liệu cá nhân.

## Kết quả thực nghiệm

Trong [lượt kiểm định ngày 18/12/2026](artifacts/h1-prospective-20261218/report.json), Google Safe Browsing ghi nhận 37/300 URL lừa đảo. Mô hình URL phát hiện 275/300. Khi kết hợp hai kết quả, Lynveris cảnh báo 282/300 (94%) và báo nhầm 33/1.989 mẫu đối chứng (1,66%). Các tỷ lệ này chỉ mô tả tập đã đo.

[Quy trình kiểm định](artifacts/h1-prospective-20261218/protocol.md) · [Bộ đề thử với người dùng](artifacts/h2-kit-20261218) · [Cách chấm điểm](docs/v2-engine.md) · [Dữ liệu và mô hình](docs/data-and-model.md)

## Kiểm thử

Từ thư mục gốc, sau khi đã cài các thư viện Python và Flutter, chạy bộ kiểm thử bằng PowerShell.

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -q
Set-Location mobile
flutter pub get
flutter analyze
flutter test
```

GitHub Actions kiểm tra backend, PostgreSQL, Docker Compose, Flutter và quá trình build Android, web. Xem [quy trình CI](.github/workflows/ci.yaml).

## Tài liệu kỹ thuật

- [Cấu trúc ứng dụng](docs/architecture.md) và [hướng dẫn phát hành Android](docs/release.md).
- [Cấu hình PostgreSQL, Docker, nguồn dữ liệu và kiểm thử tích hợp](docs/van-hanh-dacn.md).
- [Nguồn dữ liệu và điều khoản sử dụng](THIRD_PARTY_NOTICES.md).

Một số ca kiểm thử được xây dựng với sự hỗ trợ của AI. Phạm vi sử dụng và quá trình kiểm chứng được trình bày trong Phụ lục A của báo cáo đồ án.
