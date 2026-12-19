# Kiểm định H1 tiến cứu – kế hoạch chốt trước khi chạy

Chốt lúc 2026-12-18T01:30Z, trước khi tải dữ liệu. Không sửa file này sau khi chạy.

## Câu hỏi (Bảng 1.2)
H1: Kết hợp đặc trưng URL và nguồn tin đe dọa làm recall tăng ít nhất 30 điểm phần trăm
trên link lừa đảo mới so với chỉ tra danh sách đen tại lúc thu thập, với FPR <= 5%.

## Thứ được giữ cố định
- Mô hình: artifacts/model-url-v2 (v2.1), sha256 8531b563e19ed85589301ebd7873c02fabb0abd1e6cc36d2846fa67a7ad6c6a4.
  Không train lại, không đổi ngưỡng.
- Ngưỡng mô hình: mức "cần thận trọng" (caution = 0.5167541151577796), chọn trên tập validation từ 12/12.
- Danh sách đen đối chứng: Google Safe Browsing v4 (threatMatches:find), tra qua lynveris.threats.GoogleSafeBrowsing
  ngay sau khi tải feed.
- Hệ thống Lynveris = Google Safe Browsing báo nguy hiểm HOẶC mô hình v2.1 >= ngưỡng caution.
- Đối chứng = chỉ Google Safe Browsing.

## Dữ liệu
- Link lừa đảo (nhãn 1): toàn bộ URL trong feed công khai OpenPhish tải hôm nay
  (raw.githubusercontent.com/openphish/public_feed/refs/heads/main/feed.txt).
  Loại: URL trùng khớp chính xác với feed 29/10/2026; URL trùng với PhreshPhish train/validation;
  URL không phân tích được (parse_url lỗi). Tập test PhreshPhish không được mở.
- Link hợp lệ (nhãn 0): danh sách Tranco mới nhất tải hôm nay. Chỉ lấy tên miền KHÔNG có trong
  danh sách Tranco 5635N (tức mô hình và luật chưa từng thấy), loại tên miền không phải tên miền đăng ký,
  hosting chung/rút gọn link (shared_or_hosting), tên miền phishing trong PhreshPhish train và tên miền
  validation. Lấy ngẫu nhiên 2.000 tên miền, seed "lynveris-h1-20261218".
  URL dạng https://<tên miền>/ hoặc https://www.<tên miền>/ (50/50 theo seed), giống cách tạo tập Tranco cũ.

## Cách tính
- Recall(đối chứng) = số link lừa đảo Google báo / tổng link lừa đảo.
- Recall(Lynveris) = số link lừa đảo Google báo HOẶC mô hình >= caution / tổng.
- Mức tăng = Recall(Lynveris) - Recall(đối chứng) = tỷ lệ link mà chỉ mô hình bắt được.
- FPR(Lynveris) = số link hợp lệ bị Google báo HOẶC mô hình >= caution / tổng link hợp lệ.
- Báo thêm khoảng tin cậy 95% (Wilson) cho mức tăng và FPR, và recall mô hình trên nhóm link Google chưa biết.

## Quy tắc kết luận (theo đúng Bảng 1.2)
- H1 được xác nhận nếu Mức tăng >= 30 điểm phần trăm VÀ FPR(Lynveris) <= 5%.
- Nếu một trong hai không đạt: H1 không được xác nhận trong lượt này, ghi đúng như vậy.

## Điều kiện để lượt chạy hợp lệ
- Ít nhất 200 link lừa đảo sau khi lọc.
- Lỗi/timeout của Google: thử lại 1 lần; vẫn lỗi thì loại URL đó khỏi cả hai nhánh và báo số lượng.
  Nếu hơn 5% URL bị loại vì lỗi hoặc gặp quota: lượt chạy không hợp lệ.
- Chạy đúng một lần. Script từ chối chạy lại nếu đã có report.json.

## Giới hạn biết trước
- Thời điểm nhận feed không phải thời điểm link xuất hiện lần đầu.
- Link hợp lệ là trang chủ tên miền, dễ hơn tập PhreshPhish; FPR này không thay cho FPR 5,03% của v1.
- Chỉ một lần chụp, chỉ so với một danh sách đen (Google Safe Browsing).
