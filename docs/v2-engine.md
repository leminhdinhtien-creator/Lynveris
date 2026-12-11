# Bộ chấm điểm Lynveris v2

Tài liệu này mô tả cách `/v2/analyze-url` và `/v2/analyze-message` đi đến kết luận, và cách mở rộng mô hình mà không tạo lỗi mới.

## Luồng phân tích link

```text
URL ─► parse_url / inspect_url (cấu trúc, Unicode, tên miền giống thương hiệu)
    ─► brand_registry (tên miền chính thức? nền tảng người dùng tự đăng? web miễn phí?)
    ─► mô hình HistGradientBoosting (chỉ dựa trên chuỗi URL)
    ─► nguồn tin đe doạ + nguồn bên ngoài (khi người dùng bật "Tra nguồn tin đe doạ")
    ─► Sandbox Chromium (khi người dùng bật Sandbox): chuyển hướng, DOM, biểu mẫu, ảnh, cloaking
    ─► RDAP, TLS, phản ánh cộng đồng
    ─► synthesize_deep_url_verdict ─► điểm 0–100 ─► scoring.verdict_for_score
    ─► Gemini (chỉ vùng xám 23–87 và khi có ảnh trang) điều chỉnh tối đa −15/+25
```

Ngưỡng duy nhất nằm trong `backend/lynveris/scoring.py`:

| Điểm | Kết luận |
|---|---|
| ≥ 70 | `high`: Nguy cơ lừa đảo cao |
| 38–69 | `caution`: Cần thận trọng xác minh |
| < 38 | `no_signs`: Chưa phát hiện dấu hiệu lừa đảo |

Phân tích link, phân tích tin nhắn và phần "tin nhắn đi kèm link" đều dùng chung hàm này, nên điểm và kết luận không thể lệch nhau.

## Danh mục tên miền (`brand_registry.py`)

Dữ liệu nằm ở `backend/lynveris/data/vn_brands_v2.json`, mọi module đọc qua `brand_registry.py`.

- `brands`: tổ chức và tên miền chính thức. Tên miền con cũng được nhận (`online.mbbank.com.vn` thuộc `mbbank.com.vn`). Tên miền khớp dài nhất thắng.
- `user_content_hosts`: tên miền thật nhưng ai cũng đăng được nội dung (Google Forms/Docs/Sites, GitHub Pages, Telegram, trang cá nhân Facebook…). Các trang này **không bao giờ** được hiển thị là "chính thức". Tiền tố `=` nghĩa là chỉ khớp đúng tên miền đó, không khớp tên miền con.
- `free_hosting_suffixes`: dịch vụ tạo web miễn phí (`web.app`, `vercel.app`, `pages.dev`…), là nơi các bộ kit lừa đảo thường được đặt.
- `LURE_TOKENS` (trong code): từ khoá mồi nhử như tên ngân hàng, `otp`, `vneid`, `xac-minh`. Từ khoá nằm **trong tên miền** của chủ thể lạ là dấu hiệu nguy hiểm. Từ khoá chỉ nằm ở phần đường dẫn thì chỉ là cảnh báo nhẹ, vì bài báo hay trang hướng dẫn cũng nhắc tên ngân hàng.

### Thêm một tổ chức mới

1. Thêm mục vào `brands` trong `vn_brands_v2.json`, gồm `name`, `official_domains` (chỉ tên miền gốc) và `keywords` (cách người dùng nhận ra thương hiệu trên trang).
2. Nếu tên viết tắt hay bị kẻ gian ghép vào tên miền giả, thêm nó vào `LURE_TOKENS`. Không thêm từ quá ngắn hoặc phổ biến, vì sẽ khớp nhầm.
3. Tăng `version` trong file JSON.
4. Thêm một ca vào `backend/tests/test_hardening_regressions.py` (tên miền thật → `no_signs`, tên miền giả → `high`), rồi chạy `pytest`.

Không cần sửa Sandbox, bộ chấm điểm hay app: tất cả đọc chung danh mục.

## Nhận diện tổ chức không phụ thuộc Sandbox

Trước bản này, tổ chức chính thức chỉ được nhận diện khi Sandbox mở được trang. Khi Sandbox tắt, chính `vietcombank.com.vn` bị chấm 94 điểm vì chuỗi URL chứa "vietcombank". Nay tên miền được tra trong danh mục ngay từ đầu. Có một ngoại lệ: link chỉ chuyển tiếp sang địa chỉ khác (ví dụ `google.com/url?q=...`) sẽ chưa được công nhận cho đến khi Sandbox thấy trang đích thật.

## Trạng thái nguồn tin

| Trạng thái | Ý nghĩa | App hiển thị |
|---|---|---|
| `malicious` | Nguồn có liệt kê | Cảnh báo |
| `suspicious` | Nguồn nghi ngờ | Nghi ngờ |
| `clean` | Nguồn đã trả lời và **chưa ghi nhận**, không phải bằng chứng an toàn | Chưa ghi nhận |
| `unavailable` | Tắt, lỗi, quá thời gian hoặc bị từ chối (ví dụ Spamhaus trả 127.255.255.x khi dùng DNS công cộng) | Không kiểm tra |
| `info` | Dữ liệu tham khảo, không phải kết luận lừa đảo (Hudson Rock) | Tham khảo |

Mỗi nguồn có thêm trường `kind` (`external`, `internal`, `info`). Dòng "x/y nguồn" và điều kiện hạ điểm chỉ đếm nguồn **bên ngoài** đã thực sự trả lời (`external_checked_count`, `external_clean_count`). Lớp nội bộ (ML, cộng đồng) và nguồn lỗi không được tính là "sạch".

Tra nguồn bên ngoài đi theo tuỳ chọn "Tra nguồn tin đe doạ" của người dùng, không theo công tắc Sandbox. Sandbox để lộ nội dung trang cho máy chủ; tra nguồn chỉ để lộ tên miền cho bên thứ ba.

## Phân tích tin nhắn

`message_analyzer.py` có các kịch bản sau: người thân gặp nạn, giả danh công an hoặc cơ quan nhà nước, khoá tài khoản và đòi OTP, việc nhẹ lương cao, tệp APK, trúng thưởng hoặc học bổng phải đóng phí, cắt điện, phí giao hàng, đầu tư hoặc tiền ảo, vay online phải đóng phí trước, khoá SIM, xin mã xác nhận để chiếm Zalo/Facebook, hoàn thuế hoặc BHXH.

- Mỗi kịch bản nhận cả tiếng Việt có dấu và không dấu.
- Câu có phủ định ngay trước ("Tuyệt đối **không** cung cấp mã OTP…") được bỏ qua, nên tin OTP thật của ngân hàng không bị gắn cờ.
- Link trong tin nhắn được kiểm tra ngoại tuyến (`assess_message_urls`): tên miền giả thương hiệu, từ khoá mồi nhử, web miễn phí, mô hình học máy. Bước này không truy cập mạng.

Thêm kịch bản mới bằng cách thêm một mục vào `SCAM_ARCHETYPES` (gồm `code`, `title`, `weight`, `patterns`, `advice`) và ít nhất một ca lừa đảo cùng một tin thật tương tự vào bảng `MESSAGE_CASES` trong test.

## Kiểm thử

```powershell
.venv\Scripts\python.exe -X utf8 -m pytest backend\tests -q
```

`test_hardening_regressions.py` khoá các lỗi đã gặp trên link và tin nhắn thật; test chạy ngoại tuyến.

Đánh giá thật trên backend đang chạy (link chính thức của ngân hàng, cơ quan nhà nước, tên miền giả, tin nhắn lừa đảo):

```powershell
.venv\Scripts\python.exe -X utf8 scripts\eval_v2_live.py
.venv\Scripts\python.exe -X utf8 scripts\eval_v2_live.py --sandbox
```

Giới hạn: danh mục tên miền và mẫu tin nhắn là danh sách tay, nên sẽ bỏ sót thương hiệu hoặc kịch bản chưa có. Mô hình học máy chỉ nhìn chuỗi URL. Kết luận `no_signs` nghĩa là "chưa phát hiện", không phải "an toàn tuyệt đối".
