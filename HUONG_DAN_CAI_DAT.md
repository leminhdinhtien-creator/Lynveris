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

Bấm `y` để đồng ý hết các giấy phép. `flutter doctor` báo dấu ✓ ở mục Flutter và Android toolchain là được. Mục Visual Studio hay Chrome báo ✗ cũng không sao.

Nếu nhận **bản zip** và chỉ chạy app trên **máy ảo**, có thể **bỏ qua bước cài Flutter**: dùng file APK có sẵn (mục 4, cách nhanh). Cần Flutter khi muốn sửa code hoặc cài lên điện thoại thật.

## 2. Lấy mã nguồn

**Cách 1: nhận file zip từ bạn bè (dễ nhất).** Giải nén file zip vào ổ `C:\`, sao cho có thư mục `C:\Lynveris` và bên trong có file `README.md`. Bản zip có sẵn:

- mô hình học máy đã train (`artifacts\model-url-v2`);
- file cài app cho máy ảo (`artifacts\lynveris-2.1.0-debug.apk`);
- file cấu hình `.env` mẫu (chưa có khoá API nào).

**Cách 2: tải từ GitHub.** Mở **PowerShell** và chạy:

```powershell
cd C:\
git clone https://github.com/leminhdinhtien-creator/Lynveris.git
cd C:\Lynveris
```

Bản GitHub không có mô hình và APK (xem mục 7).

Từ đây trở đi, mọi lệnh đều chạy trong thư mục `C:\Lynveris`. Nên để ở đường dẫn ngắn, không dấu như trên để Flutter không bị lỗi.

## 3. Chạy máy chủ (backend)

### 3.1. Cài lần đầu (chỉ làm 1 lần)

```powershell
cd C:\Lynveris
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
cd C:\Lynveris
.\.venv\Scripts\python.exe -X utf8 -m uvicorn lynveris.api:app --host 127.0.0.1 --port 8000
```

Thấy dòng `Uvicorn running on http://127.0.0.1:8000` là máy chủ đã chạy. **Giữ nguyên cửa sổ này**, đóng là máy chủ tắt.

Kiểm tra bằng trình duyệt:

- <http://127.0.0.1:8000/health> hiện `"status":"ok"` là máy chủ chạy tốt.
- <http://127.0.0.1:8000/> là trang web phân tích link, dán link vào để thử ngay không cần app.
- <http://127.0.0.1:8000/docs> là danh sách API.

## 4. Chạy app Android

### Cách nhanh: cài APK có sẵn (bản zip, chỉ cho máy ảo)

1. Bật máy ảo Android: mở Android Studio → **Virtual Device Manager** → bấm ▶.
2. Mở thư mục `C:\Lynveris\artifacts`, **kéo thả** file `lynveris-2.1.0-debug.apk` vào cửa sổ máy ảo. Chờ vài giây là app Lynveris xuất hiện trên máy ảo.

File APK này chỉ chạy trên máy ảo trên máy tính (đã cài sẵn địa chỉ máy chủ `10.0.2.2`). Điện thoại thật thì làm theo cách build bằng Flutter bên dưới.

### Cách build bằng Flutter

1. Bật máy ảo Android: mở Android Studio → **Virtual Device Manager** → bấm ▶.
2. Mở **cửa sổ PowerShell thứ hai** (cửa sổ máy chủ vẫn để chạy) và chạy:

```powershell
cd C:\Lynveris\mobile
flutter pub get
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
```

Nếu Flutter hỏi chọn thiết bị ("Please choose one"), gõ số của dòng có chữ **emulator** rồi Enter. Lần đầu build mất 5–15 phút. Xong thì app tự mở trên máy ảo.

- `10.0.2.2` là địa chỉ để máy ảo gọi về máy tính, **không đổi thành địa chỉ khác**.
- Muốn có file APK để cài lại sau này:

```powershell
cd C:\Lynveris\mobile
flutter build apk --debug --dart-define=API_BASE_URL=http://10.0.2.2:8000
```

File APK nằm ở `mobile\build\app\outputs\flutter-apk\app-debug.apk`. Kéo thả file này vào cửa sổ máy ảo là cài được.

### Chạy trên điện thoại Android thật (cắm cáp USB)

1. Trên điện thoại: vào **Cài đặt → Thông tin điện thoại**, bấm 7 lần vào **Số hiệu bản tạo** để mở **Tuỳ chọn nhà phát triển**, rồi bật **Gỡ lỗi USB**.
2. Cắm cáp, trên điện thoại bấm **Cho phép** gỡ lỗi.
3. Chạy:

```powershell
& "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" reverse tcp:8000 tcp:8000
cd C:\Lynveris\mobile
flutter run --dart-define=API_BASE_URL=http://127.0.0.1:8000
```

Lệnh `adb reverse` phải chạy lại mỗi lần cắm cáp.

## 5. Dùng thử các tính năng chính

### Kiểm tra link

Trong app, dán link `https://vietcombank-xacminh-taikhoan.top/dang-nhap` rồi bấm **Kiểm tra đường link**. Kết quả sẽ là **Nguy cơ lừa đảo cao**. Link này là ví dụ giả, không phải trang thật.

### Tự bắt link trong tin nhắn

1. Trang chủ → thẻ **Tự bắt link trong tin nhắn** → bật công tắc.
2. Bấm **Cho phép** khi Android hỏi quyền thông báo, rồi **Mở cài đặt** → bật công tắc của Lynveris → **Allow** → quay lại app. Màn hình báo **Đang bảo vệ** là xong.
3. Bấm nút **Thử cảnh báo** để xem cảnh báo mẫu.
4. Gửi một tin SMS giả vào máy ảo để thử thật. Mở PowerShell và chạy:

```powershell
& "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" emu sms send 0901234567 "VCB: Tai khoan bi tam khoa. Xac minh tai vcb-xacminh-taikhoan.top/dang-nhap"
```

Vài giây sau, cảnh báo đỏ hiện ở đầu màn hình. Có thể gửi SMS bằng giao diện: bấm **⋯** ở thanh bên máy ảo → **Phone** → ô **SMS message** → **Send message**.

Lưu ý:

- Với APK cài từ file trên **Android 13 trở lên**, công tắc của Lynveris có thể bị mờ. Vào **Cài đặt → Ứng dụng → Lynveris → dấu ⋮ góc trên → Cho phép cài đặt hạn chế**, rồi bật lại.
- Từ **Android 15**, tin có dãy giống mã OTP bị Android tự ẩn với mọi app khác, nên Lynveris không đọc được link trong những tin đó.
- Zalo bật chế độ ẩn nội dung tin nhắn thì Lynveris cũng không thấy link.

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

## 7. Về mô hình học máy

**Bản zip đã có sẵn mô hình**, không cần làm gì thêm.

Bản tải từ GitHub **chưa có file mô hình học máy** (thư mục `artifacts/` không được đưa lên GitHub). Máy chủ vẫn chạy và chấm điểm bằng các lớp còn lại: phân tích cấu trúc URL, nhận diện tên miền giả mạo thương hiệu, danh bạ ngân hàng/tổ chức Việt Nam, nguồn tin đe doạ và phản ánh cộng đồng.

Nếu được chủ đồ án gửi thư mục `model-url-v2` (gồm `model.joblib` và `manifest.json`), chép vào `C:\Lynveris\artifacts\model-url-v2\` rồi khởi động lại máy chủ. Chỉ dùng file mô hình từ người bạn tin tưởng.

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
cd C:\Lynveris
.\.venv\Scripts\python.exe -m pytest backend/tests -q
cd mobile
flutter test
```

Xem thêm chi tiết kỹ thuật trong [README.md](README.md) và thư mục [docs/](docs/).
