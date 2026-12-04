# Phân tích đích liên kết trên Android

Lynveris 1.3.0 có hai bước. Nút **Kiểm tra đường link** phân tích URL, mô hình và nguồn đe dọa. Nút **Phân tích sâu và xem ảnh** yêu cầu đồng ý trước khi máy chủ liên hệ website. Với nội dung HTML mà ứng dụng gửi qua Android Share, Lynveris đọc địa chỉ gắn vào chữ và báo nếu tên miền hiển thị khác tên miền đích. Với tin nhắn chỉ có văn bản, ứng dụng chỉ nhận được các URL có trong văn bản đó.

## Chạy bản local

Bản cài cho Android Emulator dùng API tại `http://10.0.2.2:8182`. Dịch vụ chỉ lắng nghe trên loopback của máy Windows. Trên máy đã cấu hình Lynveris, mở PowerShell ở thư mục repo.

```powershell
.\.venv\Scripts\python.exe -m pip install -e "backend[preview]"
.\scripts\start-dev.ps1 -Port 8182 -Deep
```

Chrome đã cài trên Windows được dùng để chụp trang. Có thể đặt `LYNVERIS_PREVIEW_BROWSER` tới Chromium cục bộ. PostgreSQL cần migration `0002`. Công cụ `scripts/configure_local_postgres.py` nhận mật khẩu quản trị trong cửa sổ local và chạy Alembic. Với cấu hình có sẵn, công cụ giữ tài khoản ứng dụng và kiểm tra quyền đọc bảng phản ánh.

## Diễn giải kết quả

- Chuỗi điều hướng liệt kê máy chủ quan sát được qua HTTP và thẻ HTML chuyển hướng tự động trong 5 giây. Mỗi đích và tài nguyên được kiểm tra IP công cộng trước khi kết nối. Khi cần JavaScript, ảnh có thể trống hoặc khác ảnh người dùng thấy trong trình duyệt.
- Lynveris chụp trang trong Chromium sandbox, giới hạn thời gian, số bước và số tài nguyên cùng nguồn. Máy quét ghi nhận trường mật khẩu hoặc OTP hiện trên trang. Chỉ riêng ô mật khẩu chưa đủ kết luận lừa đảo.
- Mô hình và nguồn phía máy chủ được áp dụng lại cho URL đích đã quan sát. Bộ lọc DNS Cloudflare chỉ nhận hostname. Lynveris đối chiếu với DNS chuẩn khi bộ lọc trả về địa chỉ chặn. RDAP, DNS và tra IP chỉ hiển thị trường thực sự nhận được.
- Một kết quả đã duyệt về đúng URL hoặc một nguồn ghi nhận đích có thể nâng cảnh báo. Ảnh giống mẫu được trình bày để so sánh. So ảnh đơn lẻ không nâng mức rủi ro. Phiếu lịch sử giữ kết quả kiểm tra nhanh ban đầu. [Tài liệu Cloudflare](https://developers.cloudflare.com/1.1.1.1/setup/)

## Nguồn của bản Android local

Khi chạy `start-dev.ps1 -Deep`, lượt kiểm tra nhanh đối chiếu OpenPhish Community và PhishTank theo URL, CERT Polska và Phishing Army theo tên miền. Google Safe Browsing chỉ nhận URL nếu người dùng bật tra thêm Google. Cloudflare DNS nằm trong phần phân tích sâu và chỉ kiểm tra tên máy chủ. VirusTotal, urlscan.io và ScamAdviser là đường dẫn đối chiếu mà người dùng tự mở.

- **CERT Polska** cập nhật danh sách nhằm bảo vệ người dùng Ba Lan. Lynveris làm mới trước 5 phút và xét các tên miền con của mục bị liệt kê. [Thông số của CERT Polska](https://cert.pl/en/warning-list/)
- **Phishing Army** đối chiếu tên máy chủ với danh sách tổng hợp. Danh sách có dùng lại dữ liệu của OpenPhish, PhishTank và CERT Polska. Số nguồn ghi nhận không dùng để tính xác suất lừa đảo. [Nguồn đầu vào](https://phishing.army/sources/) · [Điều kiện sử dụng](https://phishing.army/license/)
- Mỗi nguồn cho biết thời điểm tra và tình trạng riêng. Khi phiên dữ liệu hết hiệu lực và tải lại thất bại, ứng dụng báo chưa tra được. Danh sách mới thay thế danh sách cũ, kể cả khi nhà cung cấp gỡ một tên miền.
- Để lặp lại phép kiểm tra thật trên máy đã mở API, chạy `.venv/Scripts/python scripts/verify_live_sources.py --output artifacts/deep-android/five-live-sources.json`. Script chọn mẫu từ từng nhà cung cấp và gửi URL tới API local ở chế độ nhanh, không kết nối tới website bị liệt kê. Đây là kiểm thử tích hợp; hiệu quả phát hiện URL mới cần tập đánh giá độc lập.

## Phản ánh và quyền riêng tư

Phiếu mới mặc định riêng tư. Người gửi có thể chủ động cho phép công khai kết quả sau duyệt và chọn riêng việc đính kèm ảnh. Danh sách công khai giới hạn 50 mục, chỉ hiện tên máy chủ, trạng thái của URL và thời điểm gửi. Mã phiếu dành riêng cho người gửi và quản trị viên. Bảng lưu dấu băm URL để đối chiếu chính xác, tránh lưu đường dẫn và truy vấn nguyên văn. Người xét duyệt cần bỏ ảnh có dữ liệu cá nhân khỏi kho công khai.

Quản trị viên dùng một phiên có quyền xét duyệt. Lệnh `python -m lynveris.community list` liệt kê hàng chờ. Lệnh `show --ticket ID` cho xem nội dung, tùy chọn `--save-image FILE` lưu ảnh vào một tệp mới để kiểm tra. Các quyết định gồm `phishing`, `legitimate`, `dismissed` và `withdraw`, kèm `--ticket ID --reason "lý do"`. Với `withdraw`, ảnh và dấu vân tay của phiếu được gỡ.

## Kiểm tra ảnh trên dữ liệu có nhãn

`scripts/evaluate_visual.py --output artifacts/visual-audit/summary.json` lấy từng vùng của tệp ZIP đã xuất bản, kiểm CRC và chỉ giải mã ảnh PNG. Bộ tham chiếu gồm 36 ảnh từ nhánh train/phishing. Tập đánh giá lấy 36 ảnh mỗi nhãn từ nhánh test theo vị trí cố định trong kho. Loại ảnh trùng SHA-256 giữa các phần và loại ứng viên cùng hostname khi đối chiếu. Ngưỡng khoảng cách dHash là 5 bit như trong bản đầu.

| Nhãn trong dữ liệu | Ảnh test còn lại | Khớp ít nhất một ảnh tham chiếu |
| --- | ---: | ---: |
| Phishing | 8 | 2 |
| Hợp lệ | 36 | 4 |

Kích thước mẫu nhỏ và cách chụp của bộ dữ liệu khác trình duyệt di động. Các số này đo khả năng tìm các bố cục gần giống trong một kho nhỏ. H1, H2 và mô hình URL đã khóa có phép đo riêng. [Bộ dữ liệu ảnh đã dùng](https://doi.org/10.5281/zenodo.21379702)

## Triển khai Internet

Gateway W08 phục vụ Flutter Web riêng. Để đưa bản này lên host, cần nối gateway với các route mới và PostgreSQL lưu bền, chạy migration bằng tài khoản quản trị, cấp quyền tối thiểu cho runtime và kiểm tra Chromium thực sự khởi chạy có sandbox trong môi trường đích. Không chuyển PostgreSQL local sang lắng nghe Internet. Việc cấp phát tài nguyên phía nhà cung cấp và chi phí phụ thuộc cấu hình tài khoản.

