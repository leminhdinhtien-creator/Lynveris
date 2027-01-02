# Vận hành và kiểm thử Lynveris 2.1.0

[Quay lại hướng dẫn chạy](../README.md)

## PostgreSQL đã cài trên Windows

Với database `lynveris` đã tạo trên `127.0.0.1:5432`, chạy `python scripts/configure_local_postgres.py` bằng Python của `.venv`. Cửa sổ local nhận mật khẩu quản trị bằng ô che ký tự. Mật khẩu đó chỉ ở bộ nhớ. Công cụ chạy Alembic bằng kết nối quản trị, tạo một role ứng dụng riêng với CONNECT/USAGE/SELECT/INSERT/DELETE và ghi `.env` bị gitignore, giới hạn ACL cho tài khoản Windows hiện tại và SYSTEM. Không reset schema, sửa pg_hba hoặc thay mật khẩu role có sẵn. Nếu đã có `.env`, công cụ dừng để đối chiếu, không ghi đè.

`python scripts/smoke_database.py` tạo mã sở hữu ngẫu nhiên, kiểm tra ghi/đọc SQL/xoá đúng bản ghi thử và xác nhận các ID có sẵn còn nguyên. Chế độ `LYNVERIS_RETENTION_CLEANUP_ENABLED=false` dành riêng cho phiên kiểm tra bảo toàn dữ liệu. Khi dùng bình thường, bật lại cơ chế xoá thống kê sau 7 ngày. Không mở PostgreSQL ra Internet.

## Nguồn tin đe doạ

OpenPhish Community không cần khoá. Chỉ dùng cho nghiên cứu học thuật/cá nhân theo [điều khoản hiện hành](https://openphish.com/terms.html), không phân phối lại feed hoặc dùng thương mại nếu chưa có chấp thuận phù hợp. Chọn `LYNVERIS_THREAT_PROVIDER=openphish` và `LYNVERIS_OPENPHISH_ACADEMIC_USE=true` ở backend. URL người dùng được đối chiếu tại backend, không gửi đến OpenPhish. Backend chỉ tải endpoint HTTPS cố định được liên kết từ [trang feed chính thức](https://openphish.com/phishing_feeds.html). Không truy cập các URL trong feed, lưu tập hash trong RAM tối đa một giờ, giới hạn 2 MiB/10.000 dòng, hai lần thử/8 giây và cooldown khi lỗi/quota. Feed Community có phạm vi hạn chế và chu kỳ công bố 12 giờ. Không có trong feed không chứng minh hợp lệ. Thời điểm nhận feed không phải thời điểm URL được phát hiện hoặc gán nhãn. Không dùng nó tạo timestamp lịch sử cho ML. Không đóng gói feed trong source/APK.

### Google Safe Browsing

Tạo khoá backend theo [tài liệu chính thức](https://developers.google.com/safe-browsing/v4/lookup-api), bật dịch vụ và cấu hình `LYNVERIS_GOOGLE_API_KEY` cùng `LYNVERIS_THREAT_PROVIDER=google` trong `.env`. Không gửi khoá vào chat, commit hoặc APK. Khởi động lại API. Người dùng bật **Tra nguồn tin đe doạ** trong Cài đặt sau khi đọc nội dung gửi dữ liệu. API key không được yêu cầu để phân tích cấu trúc URL hoặc dùng OpenPhish cho nghiên cứu.

`LYNVERIS_THREAT_PROVIDER=combined` dùng Google và OpenPhish song song (cần academic opt-in). Chi tiết hiện trạng thái từng nguồn, không che một nguồn lỗi thành kết quả hai nguồn không phát hiện. Chỉ Google hit mới có attribution Google.

Safe Browsing dùng cho mục đích phi thương mại theo [điều khoản](https://developers.google.com/safe-browsing/v4/terms). Nếu chuyển sang sản phẩm thương mại cần chọn dịch vụ có điều khoản phù hợp. Cache tuân thủ thời hạn. Cảnh báo Google có attribution và URL advisory. Chưa ghi nhận trong nguồn không đồng nghĩa an toàn. Thiếu khoá, timeout, quota và lỗi đều được trả riêng, không thay bằng kết quả giả.

### PhishTank từ bản xuất cục bộ

Đặt `LYNVERIS_PHISHTANK_SNAPSHOT_PATH` tới tệp CSV `online-valid.csv` tải từ [nguồn PhishTank chính thức](https://www.phishtank.org/developer_info.php), rồi khởi động lại backend. URL được đối chiếu trong bộ nhớ của Lynveris. Backend dùng những dòng đã xác minh và đang trực tuyến theo bản xuất. Bản xuất hết hiệu lực 24 giờ sau thời điểm xác minh mới nhất. Hãy giữ tệp bên ngoài Git và thay bằng bản mới khi cần. Phần tích hợp này dùng tệp do người vận hành cung cấp. PhishTank yêu cầu đăng ký khoá nếu tải tự động thường xuyên.

Khi phục vụ Flutter Web cùng origin với FastAPI, có thể bật `LYNVERIS_SERVER_FEEDS_DEFAULT=true` trên backend và build với `--dart-define=LYNVERIS_SERVER_FEEDS_WEB=true`. Các nguồn danh sách đã cấu hình chạy tự động. Công tắc Google gửi URL đã chọn đến Google khi người dùng bật.

## Docker và PostgreSQL

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
# Sửa POSTGRES_PASSWORD thành chuỗi ngẫu nhiên dài dạng URL-safe trong .env.
docker compose up --build -d --wait api
docker compose logs --tail 50 api
```

Compose chạy PostgreSQL 18, áp dụng migration rồi khởi động API tại cổng 8000. Dừng dịch vụ bằng `docker compose down`. Dữ liệu PostgreSQL vẫn còn trong volume.

### Kiểm tra mô hình và Chromium trên nhánh `main`

Dựng ảnh từ thư mục gốc chứa `compose.yaml`. Tệp `.dockerignore` giới hạn nội dung gửi vào quá trình dựng ảnh. Dịch vụ `migrate` chỉ cập nhật cơ sở dữ liệu. Dịch vụ `api` có thêm hai thành phần sau.

- **Mô hình URL v2.1** dùng `manifest.json` và `model.joblib` trong `artifacts/model-url-v2`. Khi dựng ảnh, bộ nạp kiểm tra trọng số, mã đặc trưng và phiên bản scikit-learn. Nếu kiểm tra thất bại, quá trình dựng dừng lại. Giữ `LYNVERIS_MODEL_V2_DIRECTORY=artifacts/model-url-v2` như trong `.env.example`.
- **Chromium Headless Shell** được cài theo phiên bản Playwright trong `backend/requirements.lock`. Trình duyệt chạy dưới tài khoản `lynveris`, dùng vùng tạm `/tmp` của container. Bật `LYNVERIS_SANDBOX_ENABLED=true` và chọn Sandbox khi quét để chụp trang đích.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/v2/capabilities |
    Select-Object version, ml_model_v2, ml_model_v2_version, sandbox_enabled
```

Kết quả mong đợi lần lượt là `2.1.0`, `ready`, `20261212T024310Z` và `True`. Nếu trạng thái khác, kiểm tra tệp `.env`, cấu hình Compose ghi đè và nhật ký `docker compose logs --tail 50 api`. Riêng `/ready` chỉ kiểm tra truy cập cơ sở dữ liệu và trả trạng thái của một số thành phần cũ.

Ở tag `v1.0`, ảnh mặc định thiếu trọng số v2.1 và Chromium. [Hướng dẫn tại tag](https://github.com/leminhdinhtien-creator/Lynveris/blob/v1.0/docs/van-hanh-dacn.md#docker-và-postgresql) mô tả cách gắn mô hình thủ công cho bản đó. Trên `main` không cần dùng tệp `compose.model.yaml`.

API chỉ mở cổng trên máy cục bộ. Chromium và API vẫn chạy chung container. Khi thử nghiệm, dùng trang công khai đã biết và tránh đường dẫn chứa thông tin riêng tư. Cần tách trình duyệt và giới hạn truy cập mạng trước khi mở dịch vụ cho người dùng Internet.

## Kiểm thử tích hợp

Sau lệnh `docker compose up --build -d --wait api` ở trên, chạy
`python scripts/check_compose.py` trong môi trường đã cài requirements để kiểm tra
PostgreSQL sẵn sàng, API chạy UID 10001, root filesystem chỉ đọc, cổng DB không
được công khai và phản hồi chặn đầu vào hoạt động. Lệnh này còn chạy phép dự đoán URL và chụp trang HTML nội bộ ở hai kích thước màn hình ngay trong container API. Phép thử không cần khóa dịch vụ bên ngoài. Kết quả JSON ghi tại
`artifacts/w07/compose-checks.json`.

Không sao chép `.env.example` đè lên `.env` đang dùng. Khi thử Compose trên cùng
máy với API native, dừng API native dùng cổng 8000 trước hoặc chọn một cấu hình
cổng riêng. Volume Compose tách khỏi PostgreSQL native. Giữ nguyên volume khi dừng.
API được cấu hình `read_only`, bỏ capabilities và bật `no-new-privileges`.
Biến môi trường chứa bí mật được truyền lúc chạy bằng `.env`, không COPY vào image.
Compose hiện là cấu hình kiểm chứng phát triển. Trước khi triển khai trên Internet cần
role DB runtime riêng, model mount chỉ đọc và HTTPS theo `docs/release.md`.

CI chạy lint, test backend, migration PostgreSQL, build/run Compose, kiểm tra
container, test Flutter, build APK và web trên push/PR. Kết quả JUnit và Compose
được lưu thành artifact `backend-and-compose-evidence`. Nếu có lỗi, mở bước thất bại,
chạy lại lệnh đó local, sửa lỗi và đợi lượt CI ở đúng commit mới.

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -q
.\.venv\Scripts\python.exe -m ruff check backend scripts
.\.venv\Scripts\python.exe -m ruff format --check backend scripts
Set-Location mobile
dart format --output=none --set-exit-if-changed lib test integration_test
flutter pub get
flutter analyze
flutter test
..\scripts\test-android-product.ps1 -Device emulator-5554 -MobileDirectory (Get-Location).Path
flutter build apk --debug
flutter build web --no-web-resources-cdn --dart-define=LYNVERIS_LOCAL_RELEASE=true --dart-define=API_BASE_URL=http://127.0.0.1:8000
```

`api_flow_test.dart` dành cho backend không-model/không-tra-nguồn. `product_flow_test.dart` dành cho model thật, hai nguồn và PostgreSQL. **Chạy qua `scripts/test-android-product.ps1`**: prebuild và kiểm tra package QA trước khi khởi động Flutter test, tránh runner ghi nhớ APK chính cũ rồi gỡ nhầm khi kết thúc. Gradle nhận cả target test và define tích hợp do Flutter3.47 tự thêm, không chỉ biến môi trường. Native guard kiểm tra package trước khi đọc/ghi preferences. Collector nhận `--product --package vn.lynveris.lynveris.qa`. Không chạy lệnh integration trực tiếp khi APK hiện tại là package chính. Ví dụ ca không-model chỉ sau khi đã prebuild/kiểm tra QA:

```powershell
# Terminal 1, tại root: chờ và thu đúng 3 ảnh do test tạo trong app debug.
.\.venv\Scripts\python.exe scripts/collect_test_screenshots.py emulator-5554
# Terminal 2, tại mobile:
$env:ORG_GRADLE_PROJECT_lynverisQa='true'
flutter test integration_test/api_flow_test.dart -d emulator-5554 --dart-define=API_BASE_URL=http://10.0.2.2:8000 --dart-define=CAPTURE_QA=true
```

Ảnh được lưu trong `artifacts/screenshots/`. APK thường ở `mobile/build/app/outputs/flutter-apk/app-debug.apk`. Đây là APK debug để thử nghiệm, không phải bản phát hành có chữ ký sản xuất. Sau khi chạy integration test, cần build lại ứng dụng thường trước khi lấy APK bàn giao để tránh đóng gói test runner. Muốn phát hành phải cấu hình signing riêng, backend HTTPS và hoàn tất đánh giá dữ liệu.

Build release cần file signing riêng qua `LYNVERIS_ANDROID_SIGNING_PROPERTIES` hoặc `mobile/android/key.properties`. File có `storeFile`, `storePassword`, `keyAlias` và `keyPassword`. Xem [cách build APK local và HTTPS](../docs/release.md#build-và-xác-minh-chữ-ký).

Giao diện Flutter Web là một lựa chọn bổ sung bên cạnh cổng web của FastAPI. Chạy `python -m http.server 8080 --bind 127.0.0.1 --directory mobile/build/web` từ root, mở `http://127.0.0.1:8080`. Dùng đúng origin đã khai báo CORS. Không có mock backend trong bản chạy.
