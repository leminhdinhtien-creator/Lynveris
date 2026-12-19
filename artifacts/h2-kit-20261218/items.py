# Bộ đề H2: hai đề tương đương, mỗi câu ở đề A có một câu "song sinh" cùng kiểu mẹo ở đề B.
# L = có dấu hiệu lừa đảo, H = hợp lệ. Mỗi đề 5 L + 5 H.
# kind: kiểu câu, dùng để ghép cặp giữa hai đề.

PAIRS = [
    # kind, A (tin nhắn, link, đáp án), B (tin nhắn, link, đáp án)
    ("doi-chu",
     ("Vietcombank: Tài khoản của quý khách bị tạm khóa do đăng nhập lạ. Vui lòng xác minh trong 24 giờ:",
      "https://vietcornbank.com.vn/xac-minh", "L"),
     ("MoMo: Bạn được hoàn 500.000đ. Nhận ngay trước 23 giờ hôm nay:",
      "https://rnomo.vn/nhan-tien", "L")),
    ("ten-hang-o-dau",
     ("Shopee: Đơn hàng #VN2412 giao không thành công. Cập nhật địa chỉ nhận hàng:",
      "https://shopee.vn.giaohang-capnhat.top/don-hang", "L"),
     ("MB Bank: Giao dịch 9.800.000đ đang chờ xác nhận. Nếu không phải bạn, hủy tại:",
      "https://mbbank.com.vn.huy-giaodich.xyz/", "L")),
    ("a-cong",
     ("Cổng Dịch vụ công: Hồ sơ của bạn cần bổ sung giấy tờ. Xem chi tiết:",
      "https://dichvucong.gov.vn@hoso-bosung.site/", "L"),
     ("Lazada: Chúc mừng bạn nhận voucher 1.000.000đ. Nhận tại:",
      "https://www.lazada.vn@lazada-uudai.online/", "L")),
    ("ten-hang-ghep-chu",
     ("EVN: Tiền điện tháng 12 đã quá hạn, sẽ ngừng cấp điện lúc 17 giờ. Thanh toán ngay:",
      "https://evn-thanhtoan-tiendien.com/", "L"),
     ("VNeID: Tài khoản định danh mức 2 sắp hết hạn. Cập nhật để tránh bị khóa:",
      "https://vneid-capnhat.com/", "L")),
    ("gia-co-quan",
     ("CSGT: Phương tiện của bạn có lỗi phạt nguội. Tra cứu và nộp phạt:",
      "https://tracuu-phatnguoi-csgt.com/", "L"),
     ("BHXH: Bạn được hoàn 1.250.000đ tiền bảo hiểm. Nhận tại:",
      "https://bhxh-hoantien.net/", "L")),
    ("trang-chinh-thuc",
     ("Vietcombank: Thông báo thay đổi biểu phí dịch vụ từ ngày 01/01/2027. Xem chi tiết:",
      "https://www.vietcombank.com.vn/", "H"),
     ("MB Bank: Cảnh báo không cung cấp mã OTP cho bất kỳ ai. Xem hướng dẫn:",
      "https://www.mbbank.com.vn/", "H")),
    ("trang-don-hang-that",
     ("Shopee: Đơn hàng của bạn đang được giao. Theo dõi đơn tại:",
      "https://shopee.vn/user/purchase", "H"),
     ("Lazada: Mã giảm giá 50% của bạn hết hạn hôm nay. Xem tại:",
      "https://www.lazada.vn/", "H")),
    ("co-quan-that",
     ("Tra cứu phạt nguội trên trang của Cục Cảnh sát giao thông:",
      "https://www.csgt.vn/", "H"),
     ("Nộp hồ sơ trực tuyến trên Cổng Dịch vụ công quốc gia:",
      "https://dichvucong.gov.vn/", "H")),
    ("ten-mien-con-that",
     ("BHXH Việt Nam: Kiểm tra quá trình đóng bảo hiểm của bạn tại:",
      "https://dichvucong.baohiemxahoi.gov.vn/", "H"),
     ("Bộ Công an: Tra cứu vi phạm giao thông của phương tiện tại:",
      "https://csgt.bocongan.gov.vn/", "H")),
    ("tin-dang-so-nhung-that",
     ("MoMo: Ví của bạn vừa đăng nhập trên thiết bị mới. Nếu không phải bạn, xem hướng dẫn:",
      "https://momo.vn/", "H"),
     ("VNeID: Đã có phiên bản mới của ứng dụng định danh điện tử. Xem tại:",
      "https://vneid.gov.vn/", "H")),
]

# Thứ tự in trên đề (chỉ số trong PAIRS). Trộn để không lộ quy luật L/H.
ORDER_A = [1, 6, 9, 0, 4, 7, 2, 8, 5, 3]
ORDER_B = [8, 2, 0, 5, 9, 3, 6, 4, 1, 7]


def test(letter):
    order = ORDER_A if letter == "A" else ORDER_B
    side = 1 if letter == "A" else 2
    return [(PAIRS[i][0],) + PAIRS[i][side] for i in order]
