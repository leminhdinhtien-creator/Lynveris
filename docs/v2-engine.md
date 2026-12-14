# Bộ chấm điểm Lynveris v2

Tài liệu này mô tả cách `/v2/analyze-url` và `/v2/analyze-message` đi đến kết luận, và cách mở rộng mô hình mà không tạo lỗi mới.

## Luồng phân tích link

```text
Chữ người dùng dán ─► url_normalize.browser_view (đọc như trình duyệt, ghi lại mẹo che giấu)
URL ─► parse_url / inspect_url (cấu trúc, Unicode, tên miền giống thương hiệu)
    ─► brand_registry (tên miền chính thức? nền tảng người dùng tự đăng? web miễn phí?)
    ─► lookalike.py (tên miền giả chữ, ghép tên + từ mồi nhử, link chuyển tiếp, link rút gọn)
    ─► mô hình URL v2 (n-gram ký tự + HistGradientBoosting); thiếu artifact thì dùng v1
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

## Đọc link như trình duyệt (`url_normalize.py`)

Bộ đọc URL của Python và trình duyệt có thể hiểu cùng một chuỗi thành hai trang khác nhau. Kẻ gian
lợi dụng chỗ lệch này, nên trước khi chấm điểm, chữ người dùng dán được đọc đúng như trình duyệt sẽ
mở. Mỗi mẹo tìm thấy trở thành một lý do hiển thị cho người dùng (lớp `input`):

| Mã | Ví dụ | Trình duyệt mở | Mức |
|---|---|---|---|
| `backslash_host` | `https://evil.top\@vietcombank.com.vn` | `evil.top` | nguy hiểm, sàn 84 (chỉ ghi chú nếu trang mở là trang chính thức hoặc sau `\` không giống tên miền) |
| `encoded_host` | `https://vietcombank%2Ecom%2Evn.evil.top` | `vietcombank.com.vn.evil.top` | nguy hiểm, sàn 82; chữ có dấu viết dạng `%E1..` chỉ là cảnh báo. Nếu mã giải ra `/ @ ? # \` (ví dụ `vietcombank.com.vn%2F.evil.top`, trình duyệt không mở được) thì các mảnh được nối thành một tên (`vietcombank.com.vn-evil.top`) để không bao giờ bị đọc thành trang chính thức |
| `encoded_ip` | `http://2130706433/`, `http://0x7f000001/`, `http://127.1/` | `127.0.0.1` | nguy hiểm, sàn 80 |
| `bidi_override` | ký tự đảo chiều chữ (U+202E) làm tên miền hiển thị ngược | — | nguy hiểm, sàn 86 |
| `invisible_characters` | khoảng trắng 0 độ rộng, gạch nối mềm, dấu chấm toàn khổ `。` | bỏ ký tự đó | cảnh báo +24 nếu nằm trong tên miền lạ, còn lại ghi chú |
| `internal_host` | `localhost`, `router.lan` | máy hoặc mạng nội bộ | cảnh báo +30 |
| `defanged_link` | `hxxps://abc[.]top`, `abc(.)com` (cách viết trong bài cảnh báo) | `https://abc.top` | ghi chú, rồi kiểm tra như link thường |
| `email_address` | `hotro@vietcombank-hotro.com`, `mailto:...` | kiểm tra tên miền sau `@` | ghi chú; tên miền giả vẫn bị luật bên dưới bắt |
| `line_break_in_link` | link bị ngắt dòng hoặc có tab | nối lại | ghi chú |

Những chữ không phải trang web bị từ chối kèm lời giải thích dễ hiểu (mã 422): số điện thoại
(`tel:`, `sms:`), đoạn mã (`javascript:`, `data:`), địa chỉ trên máy (`file:`), link mở ứng dụng
(`intent:`, `zalo://`, `market://`), và một từ không có đuôi tên miền (`shopee`). Câu có đúng một link
(`xem https://tiki.vn nhé`) và link nằm trong ngoặc hay có dấu câu (`(https://vnexpress.net/).`)
được tự tách ra.

Kho phản ánh cộng đồng dùng cùng cách đọc, nên `hxxps://abc[.]top` và `https://abc.top` là một
mục, và không thể né tra cứu bằng ký tự ẩn hay dấu `\`.

Kiểm tra chứng chỉ không bao giờ làm hỏng cả lượt kiểm tra:

- Tên miền trỏ về địa chỉ nội bộ (một số nhà mạng trả `127.0.0.1` cho tên miền bị chặn) được ghi
  `private_address`, không kết nối tới, không tính điểm.
- Máy chủ thiếu chứng chỉ trung gian (`bit.ly`) được ghi `chain_incomplete`: trình duyệt tự bổ
  sung được nên không bị tính là "SSL không đảm bảo". Chứng chỉ hết hạn, tự ký, sai tên vẫn bị tính.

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

## Luật tên miền giả (`lookalike.py`)

Chỉ đọc chuỗi URL, không cần mạng, dùng chung cho kiểm tra link và link trong tin nhắn:

| Mã | Ví dụ | Mức |
|---|---|---|
| `vn_brand_homograph` | `vietcombạnk.com`, `vietcornbank.com.vn` (chữ có dấu, `rn` thay `m`) | nguy hiểm, sàn 88 |
| `vn_brand_typo` | `vletcombank.com.vn` (khác 1 ký tự); với cửa hàng như `shoppe.vn` chỉ là cảnh báo | nguy hiểm / cảnh báo |
| `vn_brand_tld_swap` | `techcombank.mobi`, `vpbank-neo.click` | nguy hiểm với ngân hàng, ví, nhà nước |
| `vn_brand_combo` | `shopee-vn.com`, `garena-nhanqua.com`, `bidv-smartbanking.app` | nguy hiểm khi ghép từ mồi nhử |
| `vn_brand_subdomain` | `paypal.com.security-check.top` | nguy hiểm |
| `shared_registry` | `vneid-gov.vn.com` (đuôi `vn.com` do công ty tư nhân bán lại) | cảnh báo; tuổi của `vn.com` không được tính là an toàn |
| `embedded_destination_risk` | `google.com/url?q=https://vietcombank-xacthuc.top` | nguy hiểm theo trang đích |
| `unexpanded_shortener` | `tinyurl.com/...` khi chưa mở Sandbox | cảnh báo |
| `brand_on_user_page` | `sites.google.com/view/vietcombank-xacminh` | cảnh báo |
| `userinfo_disguise` | `vietcombank.com.vn@evil.top` (trình duyệt mở `evil.top`) | nguy hiểm, sàn 86; nếu trang thật sau `@` là trang chính thức thì chỉ cảnh báo nhẹ |
| `scam_theme_host` | `giaingan-nhanh.com`, `lamthem-tainha-hoahong.com`, `dautu-loinhuan-cao.vip`, `nhan-tien-hoan-thue.site` | cảnh báo +28 (đủ mức thận trọng; cộng thêm đuôi rủi ro hoặc mô hình thì thành nguy cơ cao). Bắt lừa đảo không giả danh ai: vay nhanh, việc nhẹ lương cao / nhiệm vụ, đầu tư lãi cao, hoàn tiền. Chỉ dùng cụm từ trọn vẹn, đã quét 991.720 tên miền Tranco và 2.566 trang Việt không trúng trang thật nào; từ ngắn như `vaynhanh`, `kiemtien`, `dautu` là tên web thật nên không dùng |

Chống báo nhầm:

- Tên ngân hàng ngắn (`tpbank`, `vpbank`) không xét sai chính tả, vì sát tên ngân hàng thật khác (`gpbank`, `vrbank`).
- Đuôi quốc gia khác chỉ là cảnh báo: `shacombank.com.hk`, và trang quốc gia của thương hiệu quốc tế (`shopeepay.com.br`, `paypal.co.uk`). Thương hiệu chỉ có tên miền `.vn` mà xuất hiện ở đuôi nước ngoài (`vietcombank.cn`) vẫn là nguy hiểm.
- Tên miền con của đối tác (`zalo.hasaki.vn`) không bị bắt.
- Đuôi chỉ nhà nước hoặc trường học được đăng ký (`gov.tr`, `go.jp`, `edu.au`, `.gov`) không xét giả mạo, vì kẻ gian không mua được.
- Chữ viết tắt 3 ký tự là **nguyên tên** một trang nước ngoài (`shb.se`, `evn.at`, `msb.se`) không bị coi là ngân hàng Việt. `vcb.tk`, `acb.top`, `vcb-xacminh.de` vẫn bị bắt.
- Chữ thường trong tên miền chính thức (`forms` của `forms.gle`) không được coi là tên thương hiệu.

Từ mồi nhử theo kịch bản lừa đảo ở Việt Nam, ghép với tên thương hiệu là nguy hiểm:

- phí giao hàng, bưu kiện: `giaohang`, `phigiaohang`, `vanchuyen`, `donhang`, `buucuc`, `phiship` (`ghn-phigiaohang.com`);
- việc nhẹ lương cao, làm nhiệm vụ: `tuyendung`, `ctv`, `congtacvien`, `vieclam`, `lamthem`, `hoahong`, `nhiemvu`, `kiemtien` (`shopee-tuyendung.com`, `tiktok-shop-ctv.com`);
- phạt nguội, hoàn thuế: `phatnguoi`, `nopphat`, `hoanthue` (`csgt-phatnguoi.com`);
- bảo mật tài khoản, "trang vi phạm bản quyền", nhận tiền: `baomat`, `khieunai`, `khangnghi`, `vipham`, `banquyen`, `canhbao`, `nhantien`, `rutien` (`facebook-baomat.com`, `meta-khieunai.com`, `momo-nhantien.com`).

Tên viết tắt 3 chữ chỉ được xét khi danh mục ghi rõ là tên của tổ chức (`ghn`, `vtv`), và chỉ khi
đứng thành một phần riêng cạnh từ mồi nhử. Ngân hàng viết tắt trong bảng BIN (`ocb`, `ncb`, `scb`,
`uob`) được coi là nhạy cảm như các ngân hàng khác. Danh mục có thêm Cục CSGT (`csgt.vn`) và tên miền
`giaohangtietkiem.vn` của GHTK.

Tên miền rút gọn chính thức của nền tảng được ghi vào danh mục, vì khi Sandbox mở link chia sẻ hết hạn,
trang cuối vẫn nằm trên tên miền rút gọn: `shope.ee` (Shopee), `lzd.co` (Lazada), `fb.me`, `m.me`,
`fb.watch` (Facebook), `wa.me` (WhatsApp), `maps.app.goo.gl` (Google Maps). Trước đó
`s.shopee.vn/...` chuyển tới `shope.ee/error_page` và bị chấm 74 vì `shope` giống `shopee`. Các tên
miền Facebook, WhatsApp và Google Maps ở đây là nền tảng ai cũng đăng được, nên không bao giờ hiện là
"chính thức".

Số đo:

- Trên 5.449 link sạch của tập validation, luật không báo nguy hiểm link nào.
- Trên 258 trang Việt thật (danh sách tay, gồm 48 ngân hàng), toàn bộ hệ thống trả `no_signs`.
- Các lỗi trên được tìm ra khi chạy luật qua 20.000 tên miền phổ biến nhất của Tranco.
- Sau khi thêm từ mồi nhử và tên viết tắt mới, luật được chạy lại trên 991.720 tên miền của Tranco
  (bỏ phần test đã khoá): không tên miền thật nào bị báo nguy hiểm hay cảnh báo mạnh vì các từ mới.
  Chỉ còn trang Shopee ở nước khác (`shopee.co.id`) bị nhắc nhẹ như trước, và vẫn ra `no_signs`.

Trang chuyển tiếp (`google.com/url`, `l.facebook.com/l.php`) và trang người dùng tự tạo không bao giờ được công nhận "chính thức", kể cả khi Sandbox mở được. Tuổi tên miền và kết quả "sạch" của các nguồn bên ngoài không được dùng để hạ điểm cho link rút gọn, trang chuyển tiếp, nền tảng tự đăng và đuôi bán lại, vì chúng nói về `tinyurl.com` chứ không nói về trang đích.

## Mô hình học máy URL v2

`features_v2.py` + `model_v2.py`, huấn luyện bằng `python -m lynveris.ml.train_v2`:

- Đọc link theo 3 cách: n-gram ký tự của cả địa chỉ, n-gram ký tự của tên miền, từ của đường dẫn. Mỗi cách là một Logistic Regression trên TF-IDF (băm, không lưu từ điển).
- Điểm của 3 cách (tính out-of-fold, nhóm theo tên miền để không rò rỉ) cùng 20 đặc trưng `url-v1` và ~20 đặc trưng hình dạng được đưa vào HistGradientBoosting.
- Chỉ đọc `train.jsonl` và `validation.jsonl`. Hai ngưỡng chọn trên validation: `caution` (báo nhầm ≤ 3%) và `high` (≤ 1%).
- Dữ liệu bổ sung (`--extra`), ví dụ web phổ biến (xem dưới). Ngưỡng phải giữ báo nhầm dưới mức trên **đồng thời** cho PhreshPhish, web phổ biến thế giới và web Việt, nên ngưỡng là mức chặt nhất trong ba.
- Không phụ thuộc danh mục thương hiệu, nên sửa danh mục không làm mô hình mất hiệu lực. Chỉ khi sửa `features_v2.py`, `features.py` hoặc `urls.py` thì artifact cũ tự từ chối nạp.
- Mô hình v1 đã khóa vẫn giữ nguyên cho `/v1`. API dùng v2 khi artifact hợp lệ, nếu không thì dùng v1.

Trong bộ chấm điểm, mô hình **một mình** chỉ nâng link lên tối đa "Cần thận trọng" (mức `high` +30, mức `caution` +16), không bao giờ ghi đè tên miền chính thức hay nền tảng đã biết.

### Dữ liệu web phổ biến và web Việt (`data/tranco-benign-5635N-v1`)

Tập PhreshPhish có hai lỗ hổng:

- Link chỉ có trang chủ là lừa đảo 11.148 lần nhưng chỉ sạch 1.627 lần.
- Chỉ có 1 link `.vn` sạch.

Vì vậy bản v2 đầu tiên chấm `https://kenh14.vn/` 0,98 và báo nhầm hơn nửa số trang Việt. Cách sửa:

1. `scripts/crawl_vn_benign.py` mở trang chủ của 2.566 tên miền `.vn` trong danh sách Tranco `5635N` **một lần**, và giữ những link cùng tên miền mà trang chủ hiển thị (1.822 trang có link).
2. `scripts/build_tranco_benign.py` lấy 10.000 tên miền phổ biến nhất (không phải `.vn`) và tối đa 60 tên miền cho mỗi đuôi, rồi thêm toàn bộ `.vn` (trang chủ cùng tối đa 4 trang con). Các tên miền sau bị loại:
   - có trong validation PhreshPhish (3.535), để validation không bị nhìn trước;
   - từng chứa link lừa đảo trong tập huấn luyện (383);
   - nền tảng cho người dùng tự đăng trang, link rút gọn hoặc đuôi bán lại (42).
3. Chia theo tên miền: 70% huấn luyện, 15% validation, 15% test khóa (9.208 link). `scripts/eval_popular_test_v2.py` chấm test này **một lần** cho mỗi mô hình và từ chối chạy lại.

Manifest vẫn lưu số mẫu theo từng đuôi. Một đuôi bị đánh dấu `low_support` khi có **dưới 100 mẫu và dưới 30 trang sạch**. Khi đó điểm mô hình chỉ là gợi ý nhẹ (+8).

- Những đuôi toàn link lừa đảo (`.top`, `web.app`) vẫn được tin, vì có hơn 100 mẫu.
- Những đuôi rẻ đã có khoảng 40 trang sạch từ dữ liệu web phổ biến (`.online`, `.live`, `.app`) cũng được tin.
- `.vn`, `.com.vn`, `.gov.vn` và `.edu.vn` có đủ mẫu.

Quy tắc này được chọn trên validation, chạy không mạng. So với quy tắc cũ (chỉ xét tổng dưới 100):

- Tỉ lệ bắt lừa đảo tăng từ 53,4% lên 61,6%.
- Báo nhầm trên web phổ biến giữ nguyên (thế giới 0,18%, Việt 0,80%).
- Báo nhầm trên PhreshPhish tăng nhẹ, từ 0,84% lên 0,97%.

Đã thử phương án "chỉ xét dưới 30 trang sạch" nhưng bị loại, vì nó làm giảm tỉ lệ bắt ở các đuôi toàn link lừa đảo.

### Số đo (bản 20261212T024310Z, "v2.1")

| | v1 (đã khóa) | v2 đầu (20261212T012900Z) | v2.1 |
|---|---|---|---|
| Validation PhreshPhish AUC | 0,859 | 0,908 | 0,907 |
| Validation: bắt lừa đảo khi báo nhầm 1% / 3% | 50,8% / 61,4% | 70,0% / 78,1% | 67,5% / 74,5% |
| Validation web phổ biến: báo nhầm ở ngưỡng `caution` (thế giới / Việt) | — | không đạt ≤ 3% nếu không đẩy ngưỡng lên 0,99 (khi đó chỉ bắt 50,1%) | 0,26% / 0,08% |
| **Test khóa web phổ biến** (9.208 link, chạy 1 lần): mô hình báo nhầm (thế giới / Việt) | 14,8% / 19,1% | 22,6% / 54,8% | **0,24% / 0,23%** |
| Test khóa: cả hệ thống không mạng, `no_signs` | — | — | 99,77% (6 link `high`) |
| **OpenPhish 29/10/2026** (300 link lừa đảo, chạy 1 lần): tỉ lệ bắt | 88,7% | 95,3% (ngưỡng 3%), 90,0% (1%) | **91,0%** (ngưỡng 3%), 88,0% (1%) |

Đọc bảng:

- v2.1 đổi khoảng 4 điểm tỉ lệ bắt để giảm báo nhầm trên web phổ biến từ khoảng 27% xuống 0,24%. Bản v2 đầu bắt nhiều hơn vì nó nghi ngờ phần lớn trang chủ.
- Thử trọng số dữ liệu mới 0,5 (chọn trên validation): chỉ lấy lại 0,4 điểm tỉ lệ bắt, nhưng báo nhầm web thế giới tăng gấp đôi, nên giữ trọng số 1.

Giới hạn:

- Validation là nơi chọn ngưỡng.
- Test web phổ biến chỉ có link sạch (đo báo nhầm), còn OpenPhish chỉ có link lừa đảo (đo tỉ lệ bắt).
- Tranco là danh sách độ phổ biến, có thể lẫn vài tên miền xấu.
- Quy tắc `low_support` được đổi sau test khóa. Quy tắc này chỉ đổi cách tính điểm, mô hình giữ nguyên nên số báo nhầm của mô hình trong bảng vẫn đúng.
- Sau khi chạy test khóa, đã sửa hai lỗi luật. Hai lỗi này làm hệ thống báo `high` nhầm: tên miền chính phủ nước ngoài `msb.gov.tr`, và thêm Standard Chartered vào danh mục. Test **không** chạy lại sau khi sửa. Hai link `.exe` tải thẳng vẫn bị báo `high` theo chủ đích: không tải tệp cài đặt từ link.
- Tập test PhreshPhish đã khóa cho v1 không được mở lại.

## Vòng học từ phản hồi

1. Trong app, dưới mỗi kết quả có thẻ "Kết quả này có đúng không?": "Báo nhầm: trang này an toàn" hoặc "Bỏ sót: trang này lừa đảo" (`POST /v2/feedback`).
2. Quản trị viên duyệt ở `/admin`, mục "Phản Hồi Kết Quả Sai". Duyệt **không** đổi kết quả ngay.
3. Xuất nhãn đã duyệt (phản hồi + phản ánh link lừa đảo thật, bỏ dữ liệu mẫu): `python -m lynveris.ml.feedback export --out data/feedback/labels.jsonl`
4. Huấn luyện lại (chạy trong thư mục `backend`):

   ```powershell
   ..\.venv\Scripts\python.exe -X utf8 -m lynveris.ml.train_v2 --splits ..\data\phreshphish-splits-20261029-v1 --extra ..\data\tranco-benign-5635N-v1 --feedback ..\data\feedback\labels.jsonl --out ..\artifacts\model-url-v2 --promote
   ```

   - Nhãn phản hồi vào tập huấn luyện với trọng số 3, không bao giờ vào validation.
   - Mô hình đang dùng được chấm lại theo **cùng** quy trình validation. Mô hình mới chỉ thay khi tỉ lệ bắt ở ngưỡng `caution` không thấp hơn.
   - Bản cũ được giữ ở `artifacts/model-url-v2-prev-<phiên bản>`.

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
- Trước khi tách link, tin nhắn được bỏ ký tự vô hình, đổi dấu chấm toàn khổ và gỡ cách viết `hxxps://abc[.]top`. Link không có `http://` được nhận theo cùng danh sách đuôi với app. Tên miền của email không thuộc dịch vụ thư miễn phí (`hotro@vietcombank-hotro.com`) cũng được kiểm tra; `abc@gmail.com` thì không.
- App (`mobile/lib/url_input.dart`) tách link theo đúng cách đó trên máy, rồi chỉ gửi link người dùng chọn.
- Link đọc được từ mã QR trong ảnh, và link trong phần mô tả kèm ảnh, cũng qua cùng bước kiểm tra ngoại tuyến: QR dẫn tới tên miền giả bị chấm nguy hiểm (88), QR dẫn tới trang chính thức không bị cảnh báo, QR dẫn tới trang lạ vẫn là "cần thận trọng" (38) vì người dùng sắp thanh toán hoặc đăng nhập ở đó.

Thêm kịch bản mới bằng cách thêm một mục vào `SCAM_ARCHETYPES` (gồm `code`, `title`, `weight`, `patterns`, `advice`) và ít nhất một ca lừa đảo cùng một tin thật tương tự vào bảng `MESSAGE_CASES` trong test.

## Kiểm thử

```powershell
.venv\Scripts\python.exe -X utf8 -m pytest backend\tests -q
```

`test_hardening_regressions.py`, `test_lookalike.py`, `test_url_normalize.py` và `test_model_v2_feedback.py` khoá các lỗi đã gặp trên link và tin nhắn thật; test chạy ngoại tuyến.

Bảng ca link viết tay (`scripts/url_case_matrix.py`, 266 ca trong 16 nhóm: ngân hàng và cơ quan thật,
dạng viết khác của web thật, link chia sẻ của nền tảng, trang chuyển tiếp, sai chính tả và giả chữ,
ghép tên, giấu tên miền thật, lừa đảo không giả danh (vay, việc làm, đầu tư), web miễn phí và tệp APK, địa chỉ IP và cổng, link vô hiệu hoá, email,
chữ không phải link) và bộ thử đầu vào ngẫu nhiên (`scripts/url_fuzz.py`, không câu trả lời nào được
là lỗi 5xx). Chạy với server thử dùng kho cộng đồng riêng, vì mỗi lượt kiểm tra được ghi vào lịch sử:

```powershell
$env:LYNVERIS_COMMUNITY_DATABASE_URL="sqlite:///./test_community.db"; .venv\Scripts\python.exe -X utf8 -m uvicorn lynveris.api:app --port 8010
.venv\Scripts\python.exe -X utf8 scripts\url_case_matrix.py --base http://127.0.0.1:8010
.venv\Scripts\python.exe -X utf8 scripts\url_case_matrix.py --intel
.venv\Scripts\python.exe -X utf8 scripts\url_fuzz.py --n 400
```

Đây là ca kỹ thuật viết tay để tìm lỗi, không phải số đo nghiên cứu; số đo của mô hình nằm ở phần
"Số đo" phía trên.

Đánh giá thật trên backend đang chạy (link chính thức của ngân hàng, cơ quan nhà nước, tên miền giả, tin nhắn lừa đảo):

```powershell
.venv\Scripts\python.exe -X utf8 scripts\eval_v2_live.py
.venv\Scripts\python.exe -X utf8 scripts\eval_v2_live.py --sandbox
```

Giới hạn:

- Danh mục tên miền và mẫu tin nhắn là danh sách tay, nên sẽ bỏ sót thương hiệu hoặc kịch bản chưa có.
- Mô hình học máy chỉ nhìn chuỗi URL. Dữ liệu lừa đảo trên tên miền `.vn` vẫn rất ít (5 link), nên với trang lừa đảo `.vn` không mạo danh ai, hệ thống dựa chủ yếu vào tuổi tên miền, Sandbox, nguồn tin và phản ánh cộng đồng.
- Kết luận `no_signs` nghĩa là "chưa phát hiện", không phải "an toàn tuyệt đối".
