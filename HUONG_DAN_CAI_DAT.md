# Hướng dẫn cài đặt và chạy Lynveris từ đầu (Windows)

Hướng dẫn này dành cho máy **chưa cài gì**. Làm lần lượt từ trên xuống. Lynveris có 2 phần:

1. **Máy chủ (backend)**: chương trình Python phân tích link. Bắt buộc phải chạy.
2. **Ứng dụng Android (app)**: viết bằng Flutter, chạy trên máy ảo Android hoặc điện thoại thật.

Mất khoảng 1–2 giờ cho lần đầu, chủ yếu là thời gian tải phần mềm.

## 0. Máy cần có

- Windows 10 hoặc 11, 64-bit.
- RAM 8 GB trở lên (nên 16 GB nếu chạy máy ảo Android cùng lúc với máy chủ).
- Còn trống khoảng 25 GB ổ cứng.
- Có mạng Internet.

## 1. Cài phần mềm cần thiết

Cài theo thứ tự. Mỗi mục cài xong thì **đóng hết cửa sổ PowerShell đang mở** để Windows nhận đường dẫn mới.

### 1.1. Git (để tải mã nguồn)

- Tải tại <https://git-scm.com/download/win>, chạy file cài, cứ bấm **Next** với lựa chọn mặc định.

### 1.2. Python 3.12 (để chạy máy chủ)

- Tải **Python 3.12** tại <https://www.python.org/downloads/windows/> (bản "Windows installer (64-bit)").
- Ở màn hình cài đầu tiên, **tick ô "Add python.exe to PATH"** rồi bấm **Install Now**.
- Dùng được Python 3.10, 3.11 hoặc 3.12. Đừng dùng bản mới hơn 3.12 vì một số thư viện có thể chưa hỗ trợ.

### 1.3. Android Studio (để có máy ảo Android)

- Tải tại <https://developer.android.com/studio> và cài với lựa chọn mặc định.
- Mở Android Studio lần đầu, chọn **Standard**, để nó tự tải Android SDK (khá lâu).
- Vào **More Actions → SDK Manager → tab SDK Tools**, tick **Android SDK Command-line Tools**, bấm **Apply**.
- Vào **More Actions → Virtual Device Manager → Create Virtual Device**: chọn **Pixel 7** (hoặc máy bất kỳ), chọn bản Android **API 35**, bấm **Finish**. Bấm nút ▶ để bật thử máy ảo.

### 1.4. Flutter (để build app)

- Tải Flutter SDK cho Windows tại <https://docs.flutter.dev/get-started/install/windows> (bản **3.47.x stable** hoặc mới hơn).
- Giải nén vào **`C:\flutter`**. Đường dẫn không được có dấu tiếng Việt hay khoảng trắng.
- Thêm `C:\flutter\bin` vào PATH: bấm Start, gõ **"environment variables"**, mở **Edit the system environment variables → Environment Variables**. Trong ô **Path** của User, bấm **New**, dán `C:\flutter\bin`, rồi OK.
- Mở PowerShell mới và chạy:

```powershell
flutter doctor
flutter doctor --android-licenses
```

Đọc các điều khoản và xác nhận nếu đồng ý. `flutter doctor` báo dấu ✓ ở mục Flutter và Android toolchain là được. Mục Visual Studio hay Chrome báo ✗ cũng không sao.

Cần Flutter khi muốn chạy ứng dụng Android từ mã nguồn. Nếu chỉ thử giao diện web, có thể bỏ qua phần Android và Flutter.

## 2. Lấy mã nguồn

Mở PowerShell và chạy các lệnh sau nếu chưa có thư mục `C:\Lynveris`.

~~~powershell
Set-Location C:\
git clone --branch v1.0 https://github.com/leminhdinhtien-creator/Lynveris.git Lynveris
Set-Location C:\Lynveris
~~~

Hoặc tải [mã nguồn ZIP của bản nộp](https://github.com/leminhdinhtien-creator/Lynveris/archive/refs/tags/v1.0.zip) rồi giải nén. Cả hai cách đều có sẵn mô hình URL. Tệp ZIP mã nguồn chưa có APK đã biên dịch.

Các lệnh bên dưới dùng `C:\Lynveris` làm ví dụ. Nếu lưu ở nơi khác, thay đường dẫn tương ứng. Mở đúng thư mục chứa `README.md`, `backend`, `artifacts` và `mobile`.

## 3. Chạy máy chủ (backend)

### 3.1. Cài lần đầu (chỉ làm 1 lần)

```powershell
Set-Location C:\Lynveris
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.lock
.\.venv\Scripts\python.exe -m pip install --no-deps -e backend
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head
.\.venv\Scripts\python.exe -m playwright install chromium
```

- Lệnh `pip install` tải khá nhiều thư viện, có thể mất 5–15 phút.
- Lệnh cuối tải trình duyệt Chromium cho chế độ **Sandbox** (mở thử trang web trong môi trường cô lập). Nếu không cần Sandbox thì bỏ qua lệnh này.
- File `.env` là cấu hình riêng của máy bạn. **Không gửi file này cho ai** và không đưa lên GitHub.

### 3.2. Bật máy chủ (làm mỗi lần muốn dùng)

```powershell
Set-Location C:\Lynveris
.\.venv\Scripts\python.exe -X utf8 -m uvicorn lynveris.api:app --host 127.0.0.1 --port 8000
```

Thấy dòng `Uvicorn running on http://127.0.0.1:8000` là máy chủ đã chạy. **Giữ nguyên cửa sổ này**, đóng là máy chủ tắt.

Kiểm tra bằng trình duyệt:

- <http://127.0.0.1:8000/health> hiện `"status":"ok"` là máy chủ chạy tốt.
- <http://127.0.0.1:8000/> là trang web phân tích link, dán link vào để thử ngay không cần app.
- <http://127.0.0.1:8000/docs> là danh sách API.

## 4. Chạy app Android

Nếu đã có APK debug 2.1.0 được cấu hình cho máy ảo, kéo thả APK vào cửa sổ Android Emulator. Nếu tải mã nguồn từ GitHub, dùng các bước sau.

### Cách build bằng Flutter

1. Bật máy ảo Android: mở Android Studio → **Virtual Device Manager** → bấm ▶.
2. Mở **cửa sổ PowerShell thứ hai** (cửa sổ máy chủ vẫn để chạy) và chạy:

```powershell
Set-Location C:\Lynveris\mobile
flutter pub get
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
```

Nếu Flutter hỏi chọn thiết bị ("Please choose one"), gõ số của dòng có chữ **emulator** rồi Enter. Lần đầu build mất 5–15 phút. Xong thì app tự mở trên máy ảo.

- `10.0.2.2` là địa chỉ để máy ảo gọi về máy tính, **không đổi thành địa chỉ khác**.
- Muốn có file APK để cài lại sau này:

```powershell
Set-Location C:\Lynveris\mobile
flutter build apk --debug --dart-define=API_BASE_URL=http://10.0.2.2:8000
```

File APK nằm ở `mobile\build\app\outputs\flutter-apk\app-debug.apk`. Kéo thả file này vào cửa sổ máy ảo là cài được.

### Chạy trên điện thoại Android thật (cắm cáp USB)

1. Trên điện thoại: vào **Cài đặt → Thông tin điện thoại**, bấm 7 lần vào **Số hiệu bản tạo** để mở **Tuỳ chọn nhà phát triển**, rồi bật **Gỡ lỗi USB**.
2. Cắm cáp, trên điện thoại bấm **Cho phép** gỡ lỗi.
3. Chạy:

```powershell
& "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" reverse tcp:8000 tcp:8000
Set-Location C:\Lynveris\mobile
flutter run --dart-define=API_BASE_URL=http://127.0.0.1:8000
```

Lệnh `adb reverse` phải chạy lại mỗi lần cắm cáp.

## 5. Dùng thử các tính năng chính

### Kiểm tra link

Dán `https://www.hutech.edu.vn/` và bấm **Kiểm tra đường link**. Xem tên máy chủ thực và bằng chứng phân tích URL. Có thể thử lại với Sandbox để quan sát trang đích khi máy chủ đã cài Chromium.

### Tự bắt link trong tin nhắn

1. Trang chủ → thẻ **Tự bắt link trong tin nhắn** → bật công tắc.
2. Bấm **Cho phép** khi Android hỏi quyền thông báo, rồi **Mở cài đặt** → bật công tắc của Lynveris → **Allow** → quay lại app. Màn hình báo **Đang bảo vệ** là xong.
3. Bấm nút **Thử cảnh báo** để xem cảnh báo mẫu.
4. Để thử nhận link trong tin nhắn, dùng chức năng gửi SMS của Android Emulator. Mở **Extended controls → Phone**, nhập tin nhắn có địa chỉ `https://www.hutech.edu.vn/` và gửi tới máy ảo. Kiểm tra xem ứng dụng đã nhận diện đường link chưa. Dùng nút **Thử cảnh báo** khi muốn xem giao diện báo động đỏ.

### Phòng gia đình

Tab **Gia đình** → bấm **Tạo mã** → nhập cùng mã đó trên máy thứ hai (máy ảo thứ hai hoặc điện thoại). Máy chọn vai **Ông Bà / Bố Mẹ (Được bảo vệ)** gặp link nguy hiểm thì máy chọn vai **Con cái / Người bảo hộ** nhận báo động.

## 6. Cấu hình thêm (không bắt buộc)

Mở file `.env` bằng Notepad để chỉnh. Sửa xong thì tắt máy chủ (Ctrl+C) và bật lại.

| Muốn bật | Dòng cần sửa trong `.env` |
|---|---|
| Tra Google Safe Browsing | Tạo khoá tại <https://developers.google.com/safe-browsing/v4/get-started>, điền `LYNVERIS_GOOGLE_API_KEY=` |
| Phân tích bằng AI Gemini | Tạo khoá tại <https://aistudio.google.com/apikey>, điền `LYNVERIS_GEMINI_API_KEY=` |
| Trang quản trị `/admin` | Đặt `LYNVERIS_ADMIN_PASSCODE=` một chuỗi dài, khó đoán |
| Dữ liệu mẫu để trình diễn | `LYNVERIS_SEED_DEMO_REPORTS=true` |
| Tắt Sandbox | `LYNVERIS_SANDBOX_ENABLED=false` |

Mỗi người tự tạo khoá riêng. **Không chia sẻ khoá hay file `.env`** qua chat hoặc GitHub.

## 7. Kiểm tra mô hình học máy

Từ thư mục gốc, khởi động API như mục 3.2. Trong cửa sổ PowerShell thứ hai, chạy lệnh sau.

~~~powershell
Invoke-RestMethod http://127.0.0.1:8000/v2/capabilities |
    Select-Object version, ml_model_v2, ml_model_v2_version
~~~

Kết quả mong đợi là `2.1.0`, `ready` và `20261212T024310Z`. Nếu trạng thái là `unavailable`, kiểm tra đúng thư mục chạy, phiên bản scikit-learn 1.7.2 và hai tệp `model.joblib`, `manifest.json` trong `artifacts\model-url-v2`.

~~~powershell
(Get-FileHash .\artifacts\model-url-v2\model.joblib -Algorithm SHA256).Hash
~~~

SHA-256 của mô hình đi kèm là `8531b563e19ed85589301ebd7873c02fabb0abd1e6cc36d2846fa67a7ad6c6a4`. Chỉ nạp tệp Joblib từ nguồn đáng tin cậy.

Có thể kiểm tra dự đoán qua API bằng lệnh sau khi dùng cấu hình mẫu.

~~~powershell
$body = @{
    url = 'https://www.hutech.edu.vn/'
    enable_sandbox = $false
    use_threat_intelligence = $false
} | ConvertTo-Json
$result = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/v2/analyze-url' -ContentType 'application/json' -Body $body
$result.model | Select-Object status, feature_version, score, alert
~~~

Khi mô hình hoạt động, `status` là `ready` và `feature_version` là `url-v2`. Điểm mô hình chỉ là một phần của kết luận cuối.

## 8. Gặp lỗi thì làm gì

| Lỗi | Cách xử lý |
|---|---|
| `python` hoặc `git` "is not recognized" | Cài lại và nhớ tick **Add to PATH**, rồi mở PowerShell mới |
| `flutter` "is not recognized" | Kiểm tra đã thêm `C:\flutter\bin` vào Path, mở PowerShell mới |
| Cổng 8000 đang bận | Tắt cửa sổ máy chủ cũ, hoặc khởi động lại máy |
| App báo "Không kết nối được máy chủ" | Kiểm tra cửa sổ máy chủ còn chạy và <http://127.0.0.1:8000/health> mở được. Máy ảo phải dùng `10.0.2.2` |
| Flutter/Gradle lỗi đường dẫn | Đặt dự án ở `C:\Lynveris`, đường dẫn không dấu, không khoảng trắng |
| Máy ảo chậm, báo "isn't responding" | Bấm **Wait**. Tắt bớt ứng dụng khác. Máy 8 GB RAM nên chạy máy ảo và máy chủ, không mở thêm gì nặng |
| Build Gradle tự dừng giữa chừng | Thường do thiếu RAM. Tắt máy ảo, build xong rồi bật lại |

## 9. Chạy bộ kiểm thử (dành cho người muốn kiểm tra code)

```powershell
Set-Location C:\Lynveris
.\.venv\Scripts\python.exe -m pytest backend/tests -q
Set-Location mobile
flutter pub get
flutter test
```

Xem thêm chi tiết kỹ thuật trong [README.md](README.md) và thư mục [docs/](docs/).
