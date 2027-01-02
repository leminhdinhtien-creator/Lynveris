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

## Chạy Lynveris 2.1.0 bằng Docker Compose

Trên nhánh `main`, ảnh API có sẵn **mô hình URL v2.1** và **Chromium Headless Shell** cho Playwright. Docker tải trình duyệt khi dựng ảnh. Máy chạy chỉ cần Docker với Compose và kết nối mạng để dựng lần đầu. Nếu chưa có mã nguồn, tải [bản main](https://github.com/leminhdinhtien-creator/Lynveris/archive/refs/heads/main.zip) và giải nén. Mở PowerShell trong thư mục chứa `compose.yaml`.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
# Đặt POSTGRES_PASSWORD trong .env thành mật khẩu riêng, chỉ dùng ký tự URL-safe.
docker compose up --build -d --wait api
Invoke-RestMethod http://127.0.0.1:8000/v2/capabilities |
    Select-Object version, ml_model_v2, ml_model_v2_version, sandbox_enabled
```

1. Kiểm tra API trả về `2.1.0`, `ready`, `20261212T024310Z` và `True`. Trường `ml_model` dành cho v1, có thể hiện `unavailable`.
2. Mở [Lynveris](http://127.0.0.1:8000/), nhập `https://www.hutech.edu.vn/` và bật Sandbox. Kiểm tra ảnh trang đích và chế độ xem trực tiếp. Máy chủ cần truy cập được trang đích.
3. Dừng bằng `docker compose down`. PostgreSQL giữ dữ liệu trong volume. Xem [hướng dẫn kiểm tra Docker](docs/van-hanh-dacn.md#docker-và-postgresql) nếu cần.

**Mốc nộp bài.** Tag [v1.0](https://github.com/leminhdinhtien-creator/Lynveris/tree/v1.0) giữ nguyên mã đã nộp. Ở mốc đó, Compose mặc định còn thiếu trọng số v2.1 và Chromium trong ảnh API. Phần đóng gói được bổ sung sau khi gắn tag, giữ nguyên phiên bản ứng dụng và trọng số.

## Chạy trực tiếp trên Windows (không dùng Docker)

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
| Sandbox | Docker trên `main` đã có Chromium. Khi chạy trực tiếp, cài Chromium bằng `.\.venv\Scripts\python.exe -m playwright install chromium`, sau đó bật Sandbox khi quét. |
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
