"""Single-page Vietnamese Web Admin Dashboard for moderating scam reports & testing Sandbox."""

ADMIN_HTML = """<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Lynveris · Trung Tâm Kiểm Duyệt & Quản Trị Chống Lừa Đảo</title>
  <link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 120 120'%3E%3Crect width='120' height='120' rx='28' fill='%231D4ED8'/%3E%3Cpath d='M43 37V73H67' fill='none' stroke='%23fff' stroke-width='10' stroke-linecap='round' stroke-linejoin='round'/%3E%3Cpath d='M54 57L66 73L84 41' fill='none' stroke='%2334D399' stroke-width='10' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E" />
  <style>
    :root {
      --night: #0d1730;
      --navy: #162a55;
      --teal: #135e69;
      --aqua: #68f0da;
      --paper: #f2f5fc;
      --card: #ffffff;
      --ink: #111e35;
      --muted: #526078;
      --edge: #dee6f3;
      --danger: #b42318;
      --danger-bg: #fee4e2;
      --warn: #b54708;
      --warn-bg: #fef0c7;
      --ok: #067647;
      --ok-bg: #dcfae6;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
    body { background: var(--paper); color: var(--ink); line-height: 1.5; }
    header {
      background: linear-gradient(135deg, var(--night), var(--navy), var(--teal));
      color: #fff; padding: 20px 32px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 16px;
    }
    .brand { display: flex; align-items: center; gap: 14px; }
    .shield {
      width: 46px; height: 46px; border-radius: 14px; background: rgba(104, 240, 218, 0.14);
      border: 1px solid rgba(104, 240, 218, 0.45); display: grid; place-items: center; font-size: 22px;
    }
    .brand h1 { font-size: 22px; font-weight: 800; letter-spacing: -0.4px; }
    .brand p { font-size: 13px; color: #bccde9; }
    .auth-bar { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
    input, select, textarea {
      padding: 10px 13px; border: 1px solid var(--edge); border-radius: 12px; font-size: 14px; background: #fff; color: var(--ink);
    }
    button {
      padding: 10px 16px; border: none; border-radius: 12px; font-weight: 700; font-size: 14px; cursor: pointer; transition: 0.15s;
    }
    button:hover { opacity: 0.92; transform: translateY(-1px); }
    .btn-primary { background: var(--night); color: #fff; }
    .btn-aqua { background: var(--aqua); color: var(--night); }
    .btn-approve { background: var(--ok); color: #fff; }
    .btn-reject { background: var(--danger); color: #fff; }
    .btn-outline { background: #fff; color: var(--ink); border: 1px solid var(--edge); }
    .container { max-width: 1260px; margin: 24px auto; padding: 0 20px 48px; }
    .kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin-bottom: 22px; }
    .kpi { background: var(--card); border: 1px solid var(--edge); border-radius: 18px; padding: 18px 20px; box-shadow: 0 6px 20px rgba(15,36,77,0.04); }
    .kpi .label { font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 1px; color: var(--muted); }
    .kpi .val { font-size: 28px; font-weight: 900; margin-top: 6px; color: var(--ink); }
    .kpi .sub { font-size: 13px; color: var(--muted); margin-top: 4px; }
    .grid-2 { display: grid; grid-template-columns: 1.5fr 1fr; gap: 18px; margin-bottom: 22px; }
    @media (max-width: 920px) { .grid-2 { grid-template-columns: 1fr; } }
    .panel { background: var(--card); border: 1px solid var(--edge); border-radius: 20px; padding: 20px; box-shadow: 0 6px 20px rgba(15,36,77,0.04); }
    .panel h2 { font-size: 17px; font-weight: 800; margin-bottom: 12px; display: flex; align-items: center; gap: 8px; }
    .toolbar { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 16px; align-items: center; }
    .badge { display: inline-block; padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 700; }
    .b-pending { background: var(--warn-bg); color: var(--warn); }
    .b-approved { background: var(--ok-bg); color: var(--ok); }
    .b-rejected { background: var(--danger-bg); color: var(--danger); }
    .b-type { background: #e0f2fe; color: #0369a1; }
    .report-card {
      border: 1px solid var(--edge); border-radius: 16px; padding: 16px; margin-bottom: 14px; background: #fafcff;
    }
    .report-top { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 8px; }
    .target-box {
      font-family: ui-monospace, SFMono-Regular, Consolas, monospace; background: #eef3fb;
      padding: 8px 12px; border-radius: 10px; font-weight: 700; word-break: break-all; margin: 8px 0;
    }
    .ai-box {
      background: #f0fdf9; border-left: 4px solid var(--teal); padding: 9px 12px; border-radius: 8px;
      font-size: 13px; color: #134e4a; margin: 10px 0;
    }
    .actions { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 12px; align-items: center; }
    .screenshot-preview { max-width: 100%; border-radius: 12px; border: 1px solid var(--edge); margin-top: 10px; }
    .hop { font-size: 13px; padding: 6px 10px; background: #f1f5f9; border-radius: 8px; margin-top: 5px; word-break: break-all; }
    .toast {
      position: fixed; bottom: 20px; right: 20px; background: var(--night); color: #fff;
      padding: 12px 18px; border-radius: 12px; font-weight: 600; display: none; z-index: 99;
    }
  </style>
</head>
<body>
  <header>
    <div class="brand">
      <svg viewBox="0 0 120 120" width="42" height="42" style="border-radius:11px;flex-shrink:0;box-shadow:0 4px 12px rgba(0,0,0,.25);">
        <defs>
          <linearGradient id="lvbg" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#172554"/><stop offset="52%" stop-color="#1D4ED8"/><stop offset="100%" stop-color="#0284C7"/></linearGradient>
          <linearGradient id="lvacc" x1="0" y1="1" x2="1" y2="0"><stop offset="0%" stop-color="#38BDF8"/><stop offset="100%" stop-color="#34D399"/></linearGradient>
        </defs>
        <rect width="120" height="120" rx="28" fill="url(#lvbg)"/>
        <path d="M60 17 L93 30 V59 C93 81 79 97 60 104 C41 97 27 81 27 59 V30 Z" fill="#fff" fill-opacity=".09" stroke="#93C5FD" stroke-opacity=".34" stroke-width="2"/>
        <path d="M43 37 V73 H67" fill="none" stroke="#fff" stroke-width="9.5" stroke-linecap="round" stroke-linejoin="round"/>
        <path d="M54 57 L66 73 L84 41" fill="none" stroke="url(#lvacc)" stroke-width="9.5" stroke-linecap="round" stroke-linejoin="round"/>
      </svg>
      <div>
        <h1>Lynveris · Web Admin & Kiểm Duyệt Cộng Đồng</h1>
        <p>Quản trị phản ánh lừa đảo, AI Pre-screening & Kiểm thử Sandbox trực tiếp</p>
      </div>
    </div>
    <div class="auth-bar">
      <input id="passcode" type="password" value="" autocomplete="current-password" placeholder="Mã quản trị (LYNVERIS_ADMIN_PASSCODE)" />
      <button class="btn-aqua" onclick="loadAll()">Kết nối & Làm mới</button>
    </div>
  </header>

  <div class="container">
    <div class="kpis">
      <div class="kpi">
        <div class="label">Đơn chờ kiểm duyệt</div>
        <div class="val" id="kpiPending">-</div>
        <div class="sub">Từ người dùng App Android & Web</div>
      </div>
      <div class="kpi">
        <div class="label">Cảnh báo chính thức</div>
        <div class="val" id="kpiApproved">-</div>
        <div class="sub">Đang bảo vệ tra cứu thời gian thực</div>
      </div>
      <div class="kpi">
        <div class="label">Tổng thiệt hại ghi nhận</div>
        <div class="val" id="kpiLoss">-</div>
        <div class="sub">Thống kê từ các vụ đã duyệt</div>
      </div>
      <div class="kpi">
        <div class="label">Trạng thái Engine 5 Lớp</div>
        <div class="val" id="kpiEngine" style="font-size:16px; margin-top:10px;">Đang kiểm tra...</div>
        <div class="sub" id="kpiGemini">-</div>
      </div>
    </div>

    <div class="grid-2">
      <div class="panel">
        <h2>🔬 Quét Thử Sandbox Mở Link & Chụp Màn Hình Trực Tiếp</h2>
        <p style="font-size:13px; color:var(--muted); margin-bottom:10px;">
          Kiểm tra trực tiếp tính năng bóc tách chuỗi chuyển hướng (VD: link rút gọn trỏ về <code>https://www.hutech.edu.vn/</code>), tuổi miền, SSL và bắt giả mạo thương hiệu.
        </p>
        <div style="display:flex; gap:8px; flex-wrap:wrap;">
          <input id="testUrl" style="flex:1; min-width:240px;" placeholder="Nhập URL bất kỳ (VD: https://www.hutech.edu.vn/)" value="https://www.hutech.edu.vn/" />
          <button class="btn-primary" id="btnScan" onclick="runSandboxTest()">Phân tích Sandbox</button>
        </div>
        <div id="scanResult" style="margin-top:14px;"></div>
      </div>

      <div class="panel">
        <h2>🤖 Cấu Hình Khóa Gemini Multimodal AI (Tùy chọn)</h2>
        <p style="font-size:13px; color:var(--muted); margin-bottom:10px;">
          Lưu khóa trực tiếp vào tệp <code>.env</code> cục bộ (giữ nguyên phân quyền bảo mật ACL, không bao giờ hiển thị lại khóa ra giao diện). Khi chưa nhập khóa, hệ thống vẫn hoạt động đầy đủ với Local ML + Sandbox + VietQR.
        </p>
        <div style="display:flex; gap:8px; flex-wrap:wrap;">
          <input id="geminiKey" type="password" style="flex:1;" placeholder="Dán AIza... từ Google AI Studio" />
          <button class="btn-primary" onclick="saveGeminiKey()">Lưu khóa AI</button>
        </div>
        <p id="geminiMsg" style="font-size:13px; color:var(--teal); margin-top:10px; font-weight:600;"></p>
      </div>
    </div>

    <div class="panel">
      <h2>📋 Danh Sách Phản Ánh Lừa Đảo Từ Cộng Đồng</h2>
      <div class="toolbar">
        <select id="filterStatus" onchange="loadReports()">
          <option value="all">Tất cả trạng thái</option>
          <option value="pending" selected>⏳ Đang chờ duyệt (Pending)</option>
          <option value="approved">✅ Đã duyệt cảnh báo (Approved)</option>
          <option value="rejected">❌ Đã từ chối (Rejected)</option>
        </select>
        <select id="filterType" onchange="loadReports()">
          <option value="all">Mọi loại đối tượng</option>
          <option value="url">🌐 Đường link / Website</option>
          <option value="bank">🏦 STK Ngân hàng</option>
          <option value="phone">📞 Số điện thoại</option>
          <option value="social">💬 Tài khoản MXH</option>
        </select>
        <input id="searchBox" placeholder="Tìm link, STK, SĐT, tiêu đề..." oninput="loadReports()" style="flex:1; min-width:200px;" />
        <button class="btn-outline" onclick="loadReports()">Tải lại</button>
      </div>
      <div id="reportList">Đang tải dữ liệu...</div>
    </div>

    <div class="panel">
      <h2>🧠 Phản Hồi "Kết Quả Sai" (Dữ liệu cho lần học máy tiếp theo)</h2>
      <p style="font-size:13px;color:var(--muted);">Người dùng báo link bị cảnh báo nhầm hoặc bị bỏ sót. Chỉ phản hồi đã duyệt mới được
        dùng làm dữ liệu học (lệnh <code>python -m lynveris.ml.feedback export</code> rồi <code>python -m lynveris.ml.train_v2 --feedback ... --promote</code>).
        Duyệt không làm thay đổi kết quả ngay; mô hình mới chỉ thay mô hình cũ khi tốt hơn trên tập kiểm định.</p>
      <div class="toolbar">
        <select id="fbStatus" onchange="loadFeedback()">
          <option value="pending" selected>⏳ Chờ duyệt</option>
          <option value="approved">✅ Đã duyệt (dùng để học)</option>
          <option value="rejected">❌ Đã từ chối</option>
          <option value="all">Tất cả</option>
        </select>
        <button class="btn-outline" onclick="loadFeedback()">Tải lại</button>
      </div>
      <div id="feedbackList">Đang tải dữ liệu...</div>
    </div>
  </div>

  <div class="toast" id="toast"></div>

  <script>
    function headers() {
      return {
        "Content-Type": "application/json",
        "X-Admin-Passcode": document.getElementById("passcode").value.trim()
      };
    }
    function notify(msg) {
      const t = document.getElementById("toast");
      t.textContent = msg;
      t.style.display = "block";
      setTimeout(() => { t.style.display = "none"; }, 3200);
    }
    function fmtMoney(v) {
      return new Intl.NumberFormat("vi-VN").format(v || 0) + " đ";
    }
    function esc(s) {
      const d = document.createElement("div");
      d.textContent = s == null ? "" : String(s);
      return d.innerHTML;
    }
    async function loadCapabilities() {
      const r = await fetch("/v2/capabilities");
      if (!r.ok) return;
      const d = await r.json();
      document.getElementById("kpiEngine").textContent =
        `Sandbox: ${d.sandbox_enabled ? "Bật" : "Tắt"} · ML: ${d.ml_model === "ready" ? "Sẵn sàng" : "Dự phòng"}`;
      document.getElementById("kpiGemini").textContent =
        d.gemini_configured ? `Gemini AI (${d.gemini_model}): Đã kích hoạt` : "Gemini AI: Chế độ Local Expert (Chưa nhập key)";
    }
    async function loadReports() {
      const st = document.getElementById("filterStatus").value;
      const tp = document.getElementById("filterType").value;
      const q = encodeURIComponent(document.getElementById("searchBox").value.trim());
      const r = await fetch(`/admin/api/reports?status=${st}&target_type=${tp}&search=${q}`, { headers: headers() });
      const box = document.getElementById("reportList");
      if (r.status === 401 || r.status === 403) {
        box.innerHTML = `<p style="color:var(--danger);font-weight:700;">Sai mã quản trị (X-Admin-Passcode). Vui lòng nhập đúng mã trên thanh tiêu đề.</p>`;
        return;
      }
      const data = await r.json();
      document.getElementById("kpiPending").textContent = data.stats.pending_reports;
      document.getElementById("kpiApproved").textContent = data.stats.approved_reports;
      document.getElementById("kpiLoss").textContent = fmtMoney(data.stats.total_reported_loss_vnd);

      if (!data.items.length) {
        box.innerHTML = `<p style="color:var(--muted);padding:16px 0;">Không có hồ sơ nào trong bộ lọc hiện tại.</p>`;
        return;
      }
      box.innerHTML = data.items.map(item => {
        const stBadge = item.status === "approved"
          ? `<span class="badge b-approved">Đã duyệt cảnh báo</span>`
          : item.status === "rejected"
          ? `<span class="badge b-rejected">Đã từ chối</span>`
          : `<span class="badge b-pending">Chờ kiểm duyệt</span>`;
        const typeLabel = { url: "WEBSITE / LINK", bank: "STK NGÂN HÀNG", phone: "SỐ ĐIỆN THOẠI", social: "MẠNG XÃ HỘI" }[item.target_type] || item.target_type;
        const bankExtra = item.bank_name ? ` · 🏦 ${esc(item.bank_name)} ${item.account_holder ? "(" + esc(item.account_holder) + ")" : ""}` : "";
        const imgHtml = item.evidence_image_b64
          ? `<details style="margin-top:8px;"><summary style="cursor:pointer;font-weight:700;color:var(--teal);">📎 Xem ảnh bằng chứng đính kèm</summary><img class="screenshot-preview" style="max-height:340px;" src="${esc(item.evidence_image_b64)}" /></details>`
          : "";
        return `
          <div class="report-card">
            <div class="report-top">
              <div>
                <span class="badge b-type">${esc(typeLabel)}</span>
                ${stBadge}
                <strong style="margin-left:6px;">#${esc(item.report_code)}</strong>${item.is_demo_seed ? '<span class="badge" style="margin-left:6px;">Dữ liệu mẫu</span>' : ''}
                <span style="font-size:12px;color:var(--muted);margin-left:8px;">Người gửi: ${esc(item.reporter_alias)} · Xác nhận: ${item.confirmations}</span>
              </div>
              <div style="font-size:13px;font-weight:700;color:var(--danger);">
                Thiệt hại: ${fmtMoney(item.loss_amount_vnd)}
              </div>
            </div>
            <div style="font-size:16px;font-weight:800;margin-top:4px;">${esc(item.title)}</div>
            <div style="font-size:13px;color:var(--muted);">Phân loại: ${esc(item.scam_category)}${bankExtra}</div>
            <div class="target-box">${esc(item.target_value)}</div>
            <p style="font-size:14px;">${esc(item.description)}</p>
            ${item.ai_review_note ? `<div class="ai-box">🤖 <strong>AI Pre-screening (${item.ai_review_score}/100):</strong> ${esc(item.ai_review_note)}</div>` : ""}
            ${imgHtml}
            <div class="actions">
              <button class="btn-approve" onclick="moderate('${esc(item.id)}', 'approved')">✅ Duyệt lên Cảnh báo Cộng đồng</button>
              <button class="btn-reject" onclick="moderate('${esc(item.id)}', 'rejected')">❌ Từ chối</button>
              ${item.status !== "pending" ? `<button class="btn-outline" onclick="moderate('${esc(item.id)}', 'pending')">Đưa về Chờ duyệt</button>` : ""}
            </div>
          </div>
        `;
      }).join("");
    }
    async function moderate(id, action) {
      const r = await fetch(`/admin/api/reports/${id}/moderate`, {
        method: "POST",
        headers: headers(),
        body: JSON.stringify({ action, reviewer_note: "Kiểm duyệt qua Web Admin Lynveris" })
      });
      if (r.ok) {
        notify(action === "approved" ? "Đã duyệt! Cảnh báo đã kích hoạt tức thì trên App Android." : "Đã cập nhật trạng thái hồ sơ.");
        loadReports();
      } else {
        notify("Lỗi kiểm duyệt. Kiểm tra lại mã quản trị.");
      }
    }
    async function saveGeminiKey() {
      const key = document.getElementById("geminiKey").value.trim();
      if (!key) { notify("Hãy dán khóa Gemini trước khi lưu."); return; }
      const r = await fetch("/admin/api/config/gemini", {
        method: "POST",
        headers: headers(),
        body: JSON.stringify({ gemini_api_key: key })
      });
      const d = await r.json();
      if (r.ok) {
        document.getElementById("geminiKey").value = "";
        document.getElementById("geminiMsg").textContent = "✅ Đã lưu khóa bảo mật vào .env và kích hoạt Gemini AI ngay lập tức!";
        loadCapabilities();
      } else {
        document.getElementById("geminiMsg").textContent = "❌ " + (d.detail || "Không lưu được khóa.");
      }
    }
    async function runSandboxTest() {
      const url = document.getElementById("testUrl").value.trim();
      const box = document.getElementById("scanResult");
      const btn = document.getElementById("btnScan");
      if (!url) return;
      btn.disabled = true;
      btn.textContent = "Đang mở Sandbox...";
      box.innerHTML = `<p style="color:var(--muted);">Đang điều hướng trình duyệt cô lập, kiểm tra SSL/WHOIS và chụp màn hình...</p>`;
      try {
        const r = await fetch("/v2/analyze-url", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ url, enable_sandbox: true, use_threat_intelligence: true })
        });
        const d = await r.json();
        if (!r.ok) {
          box.innerHTML = `<p style="color:var(--danger);font-weight:700;">${esc(d.detail || "Lỗi phân tích URL")}</p>`;
          return;
        }
        const hops = (d.sandbox.hops || []).map(h =>
          `<div class="hop">Bước ${h.step} (${esc(h.kind)}): <strong>${esc(h.hostname)}</strong> → ${esc(h.url)}</div>`
        ).join("");
        const shot = d.sandbox.screenshot_b64
          ? `<img class="screenshot-preview" src="${esc(d.sandbox.screenshot_b64)}" alt="Ảnh chụp Sandbox" />`
          : `<p style="font-size:13px;color:var(--muted);margin-top:8px;">(Không có ảnh chụp màn hình)</p>`;
        box.innerHTML = `
          <div style="padding:14px; border-radius:14px; border:1px solid var(--edge); background:#f8fafc;">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <strong style="font-size:16px;">${esc(d.verdict_title)}</strong>
              <span class="badge ${d.risk_score >= 70 ? 'b-rejected' : d.risk_score >= 38 ? 'b-pending' : 'b-approved'}">Điểm rủi ro: ${d.risk_score}/100</span>
            </div>
            <p style="font-size:13px;margin-top:6px;">${esc(d.ai_explanation)}</p>
            <div style="font-size:12px;color:var(--muted);margin-top:8px;">
              Đích cuối: <strong>${esc(d.final_url.original)}</strong> · SSL: ${esc(d.tls.issuer || d.tls.status)}
            </div>
            ${hops}
            ${shot}
          </div>
        `;
      } finally {
        btn.disabled = false;
        btn.textContent = "Phân tích Sandbox";
      }
    }
    async function loadFeedback() {
      const st = document.getElementById("fbStatus").value;
      const box = document.getElementById("feedbackList");
      const r = await fetch(`/admin/api/feedback?status=${st}`, { headers: headers() });
      if (!r.ok) {
        box.innerHTML = `<p style="color:var(--danger);font-weight:700;">Không tải được phản hồi (kiểm tra mã quản trị).</p>`;
        return;
      }
      const data = await r.json();
      if (!data.items.length) {
        box.innerHTML = `<p style="color:var(--muted);padding:16px 0;">Không có phản hồi nào trong bộ lọc hiện tại.</p>`;
        return;
      }
      const shown = { high: "Nguy cơ cao", caution: "Cần thận trọng", no_signs: "Chưa thấy dấu hiệu", insufficient: "Chưa đủ dữ liệu" };
      box.innerHTML = data.items.map(item => `
        <div class="report-card">
          <div class="report-top">
            <div>
              <span class="badge b-type">${item.user_label === "safe" ? "NGƯỜI DÙNG: LINK AN TOÀN" : "NGƯỜI DÙNG: LINK LỪA ĐẢO"}</span>
              <span class="badge">${esc(item.status)}</span>
              <span style="font-size:12px;color:var(--muted);margin-left:8px;">App đã báo: ${esc(shown[item.shown_verdict] || item.shown_verdict)} (${item.shown_score}/100)</span>
            </div>
          </div>
          <div class="target-box">${esc(item.url)}</div>
          ${item.note ? `<p style="font-size:14px;">${esc(item.note)}</p>` : ""}
          <div class="actions">
            <button class="btn-approve" onclick="moderateFeedback('${esc(item.id)}', 'approved')">✅ Đúng, dùng để học</button>
            <button class="btn-reject" onclick="moderateFeedback('${esc(item.id)}', 'rejected')">❌ Không đúng</button>
          </div>
        </div>`).join("");
    }
    async function moderateFeedback(id, action) {
      const r = await fetch(`/admin/api/feedback/${id}/moderate`, {
        method: "POST",
        headers: headers(),
        body: JSON.stringify({ action })
      });
      notify(r.ok ? "Đã cập nhật phản hồi." : "Lỗi cập nhật. Kiểm tra lại mã quản trị.");
      if (r.ok) loadFeedback();
    }
    function loadAll() {
      loadCapabilities();
      loadReports();
      loadFeedback();
    }
    loadAll();
  </script>
</body>
</html>
"""
