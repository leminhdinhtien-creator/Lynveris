"""Full 3-Column Web Security Analyzer Portal (surpassing ChongLuaDao + CheckScam) at GET /."""

WEB_PORTAL_HTML = """<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Lynveris · Phân Tích Link Đa Tầng, Địa Chỉ IP & Cảnh Báo Lừa Đảo</title>
  <link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 120 120'%3E%3Crect width='120' height='120' rx='28' fill='%231D4ED8'/%3E%3Cpath d='M43 37V73H67' fill='none' stroke='%23fff' stroke-width='10' stroke-linecap='round' stroke-linejoin='round'/%3E%3Cpath d='M54 57L66 73L84 41' fill='none' stroke='%2334D399' stroke-width='10' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E" />
  <style>
    :root {
      --hero: #0a2a33;
      --hero-2: #0d1730;
      --teal: #0f766e;
      --green: #16a34a;
      --green-bg: #dcfce7;
      --danger: #dc2626;
      --danger-bg: #fee2e2;
      --warn: #d97706;
      --warn-bg: #fef3c7;
      --bg: #eef7f6;
      --card: #ffffff;
      --ink: #0f172a;
      --muted: #475569;
      --edge: #d8e4ec;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
    body { background: var(--bg); color: var(--ink); line-height: 1.5; }
    .hero {
      background: linear-gradient(135deg, var(--hero-2), var(--hero));
      color: #fff; padding: 34px 20px 38px; text-align: center;
    }
    .topbar {
      max-width: 1320px; margin: 0 auto 24px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px;
    }
    .brand { display: flex; align-items: center; gap: 10px; font-weight: 900; font-size: 21px; color: #fff; text-decoration: none; }
    .nav-links { display: flex; gap: 10px; }
    .nav-links a {
      color: #ccfbf1; text-decoration: none; font-size: 13.5px; font-weight: 700;
      padding: 7px 14px; border-radius: 999px; background: rgba(255,255,255,0.1);
    }
    .hero h1 { font-size: 29px; font-weight: 900; margin-bottom: 16px; letter-spacing: -0.5px; }
    .search-shell {
      max-width: 780px; margin: 0 auto; background: #fff; border-radius: 14px; display: flex; overflow: hidden;
      box-shadow: 0 14px 36px rgba(0,0,0,0.22);
    }
    .search-shell select {
      border: none; background: #f1f5f9; padding: 0 14px; font-weight: 700; color: var(--ink); font-size: 14px; outline: none;
    }
    .search-shell input {
      flex: 1; border: none; padding: 15px 16px; font-size: 15.5px; outline: none; color: var(--ink);
    }
    .search-shell button {
      border: none; background: var(--green); color: #fff; padding: 0 24px; font-weight: 800; font-size: 15px; cursor: pointer;
    }
    .mode-tabs { display: flex; justify-content: center; gap: 8px; margin: 22px auto 6px; }
    .mode-btn {
      border: 1px solid var(--edge); background: #fff; color: var(--ink); padding: 9px 18px;
      border-radius: 10px; font-weight: 700; font-size: 13.5px; cursor: pointer;
    }
    .mode-btn.active { background: #0f3d4c; color: #fff; border-color: #0f3d4c; }
    .wrap { max-width: 1340px; margin: 18px auto 60px; padding: 0 18px; }
    .cols-3 { display: grid; grid-template-columns: 1.05fr 1.15fr 1.15fr; gap: 18px; align-items: start; }
    @media (max-width: 1040px) { .cols-3 { grid-template-columns: 1fr; } }
    .card {
      background: var(--card); border: 1px solid var(--edge); border-radius: 16px; padding: 20px;
      box-shadow: 0 6px 22px rgba(15, 23, 42, 0.04);
    }
    .card h3 { font-size: 16px; font-weight: 800; margin-bottom: 14px; display: flex; align-items: center; gap: 8px; }
    .verdict-box {
      padding: 16px; border-radius: 12px; text-align: center; font-weight: 900; font-size: 20px; margin-bottom: 16px;
    }
    .v-safe { background: #16a34a; color: #fff; }
    .v-warn { background: #d97706; color: #fff; }
    .v-high { background: #dc2626; color: #fff; }
    .src-row {
      display: flex; justify-content: space-between; align-items: center; padding: 9px 0;
      border-bottom: 1px solid #f1f5f9; font-size: 13.5px; gap: 8px;
    }
    .src-row:last-child { border-bottom: none; }
    .st-clean { color: #15803d; font-weight: 700; }
    .st-bad { color: #dc2626; font-weight: 800; }
    .st-warn { color: #b45309; font-weight: 700; }
    .st-na { color: #64748b; font-weight: 600; }
    .kv-row {
      display: grid; grid-template-columns: 135px 1fr; gap: 10px; padding: 9px 0;
      border-bottom: 1px solid #f1f5f9; font-size: 13.5px; align-items: center;
    }
    .kv-row:last-child { border-bottom: none; }
    .kv-label { color: var(--muted); font-weight: 600; }
    .kv-val { font-weight: 700; word-break: break-word; }
    .ns-pill {
      display: inline-block; background: #f1f5f9; border: 1px solid var(--edge); border-radius: 6px;
      padding: 3px 8px; font-size: 11.5px; font-family: monospace; margin: 2px 4px 2px 0;
    }
    .btn-ip {
      background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 4px 10px;
      font-size: 12px; font-weight: 700; cursor: pointer; margin-left: 6px; color: #0f172a;
    }
    .btn-ip:hover { background: #e2e8f0; }
    .shot-img { width: 100%; border-radius: 12px; border: 1px solid var(--edge); }
    .hop-item {
      background: #f8fafc; border: 1px solid var(--edge); border-radius: 10px; padding: 8px 11px;
      font-size: 12.5px; margin-top: 7px; word-break: break-all;
    }
    /* IP Deep Modal (matching & exceeding ChongLuaDao Image 2!) */
    .modal-backdrop {
      position: fixed; inset: 0; background: rgba(15, 23, 42, 0.62); display: none;
      align-items: center; justify-content: center; padding: 20px; z-index: 100;
    }
    .modal {
      background: #fff; border-radius: 18px; width: 100%; max-width: 780px; max-height: 90vh;
      overflow-y: auto; padding: 24px; box-shadow: 0 25px 60px rgba(0,0,0,0.3);
    }
    .modal-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }
    .sec-title { font-size: 12.5px; font-weight: 800; color: #334155; text-transform: uppercase; letter-spacing: 0.8px; margin: 18px 0 10px; }
    .mini-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; }
    @media (max-width: 600px) { .mini-grid { grid-template-columns: 1fr; } }
    .mini-box { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 10px; padding: 11px 14px; }
    .mini-box .lbl { font-size: 11px; color: #64748b; text-transform: uppercase; font-weight: 700; }
    .mini-box .v { font-size: 14.5px; font-weight: 800; margin-top: 3px; color: #0f172a; }
    .anon-row {
      display: flex; justify-content: space-between; background: #f8fafc; border: 1px solid #e2e8f0;
      padding: 9px 14px; border-radius: 9px; font-size: 13px; font-weight: 700;
    }
  </style>
</head>
<body>
  <div class="hero">
    <div class="topbar">
      <a class="brand" href="/" style="display:inline-flex;align-items:center;gap:10px;">
        <svg viewBox="0 0 120 120" width="36" height="36" style="border-radius:9px;box-shadow:0 4px 12px rgba(0,0,0,.22);">
          <defs>
            <linearGradient id="lvbg" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#172554"/><stop offset="52%" stop-color="#1D4ED8"/><stop offset="100%" stop-color="#0284C7"/></linearGradient>
            <linearGradient id="lvacc" x1="0" y1="1" x2="1" y2="0"><stop offset="0%" stop-color="#38BDF8"/><stop offset="100%" stop-color="#34D399"/></linearGradient>
          </defs>
          <rect width="120" height="120" rx="28" fill="url(#lvbg)"/>
          <path d="M60 17 L93 30 V59 C93 81 79 97 60 104 C41 97 27 81 27 59 V30 Z" fill="#fff" fill-opacity=".09" stroke="#93C5FD" stroke-opacity=".34" stroke-width="2"/>
          <path d="M43 37 V73 H67" fill="none" stroke="#fff" stroke-width="9.5" stroke-linecap="round" stroke-linejoin="round"/>
          <path d="M54 57 L66 73 L84 41" fill="none" stroke="url(#lvacc)" stroke-width="9.5" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>
        <span>Lynveris</span>
      </a>
      <div class="nav-links">
        <a href="/admin">⚙️ Trung Tâm Admin Kiểm Duyệt (/admin)</a>
      </div>
    </div>
    <h1>Kiểm tra lừa đảo, chuyển hướng & hạ tầng đa tầng</h1>
    <div class="search-shell">
      <select id="qType">
        <option value="url">🔗 Liên kết</option>
        <option value="bank">🏦 STK Ngân hàng</option>
        <option value="phone">📞 Số điện thoại</option>
      </select>
      <input id="qInput" value="https://discord.com/" placeholder="Nhập đường link, link rút gọn, STK ngân hàng hoặc SĐT..." onkeydown="if(event.key==='Enter') runAnalyze()" />
      <button onclick="runAnalyze()">🔍 Kiểm tra</button>
    </div>
  </div>

  <div class="mode-tabs">
    <button class="mode-btn active" id="tabStandard" onclick="switchView('standard')">🛡️ Phân tích tiêu chuẩn (3 Cột)</button>
    <button class="mode-btn" id="tabAi" onclick="switchView('ai')">✨ Phân tích Sâu AI, Chuyển hướng & Mô hình ML</button>
  </div>

  <div class="wrap">
    <div id="statusMsg" style="text-align:center;color:var(--muted);padding:18px;">Nhập một đường link và bấm Kiểm tra để bắt đầu phân tích 12 nguồn & chụp màn hình Sandbox.</div>
    <div id="standardView" style="display:none;"></div>
    <div id="aiView" style="display:none;"></div>
  </div>

  <div class="modal-backdrop" id="ipModal" onclick="if(event.target.id==='ipModal') closeIpModal()">
    <div class="modal">
      <div class="modal-head">
        <div>
          <h3 style="font-size:18px;font-weight:900;">🌐 Thông tin chi tiết IP</h3>
          <p style="font-size:12px;color:var(--muted);">Nguồn: IANA RDAP · 15 DNSBL Realtime · Tor/ASN Telemetry</p>
        </div>
        <button class="btn-ip" onclick="closeIpModal()">✕ Đóng</button>
      </div>
      <div id="ipModalBody">Đang truy vấn trực tiếp 15 danh sách đen & hệ thống mạng ASN...</div>
    </div>
  </div>

  <script>
    let currentView = "standard";
    function esc(s) { const d = document.createElement("div"); d.textContent = s == null ? "" : String(s); return d.innerHTML; }
    function switchView(v) {
      currentView = v;
      document.getElementById("tabStandard").classList.toggle("active", v === "standard");
      document.getElementById("tabAi").classList.toggle("active", v === "ai");
      if (window._hasResult) {
        document.getElementById("standardView").style.display = v === "standard" ? "block" : "none";
        document.getElementById("aiView").style.display = v === "ai" ? "block" : "none";
        if (v === "ai" && window._lvTargetUrl) {
          startWebLiveRbi("desktop");
        } else if (v !== "ai" && _liveWs) {
          try { _liveWs.close(); } catch(e){}
          _liveWs = null;
        }
      }
    }
    async function runAnalyze() {
      const qType = document.getElementById("qType").value;
      const val = document.getElementById("qInput").value.trim();
      if (!val) return;
      const msg = document.getElementById("statusMsg");
      msg.style.display = "block";
      msg.textContent = "⏳ Đang mở Sandbox cô lập chụp màn hình, kiểm tra 12 nguồn đe doạ, chứng chỉ SSL, WHOIS & địa chỉ IP...";
      document.getElementById("standardView").style.display = "none";
      document.getElementById("aiView").style.display = "none";

      if (qType !== "url") {
        const r = await fetch("/v2/lookup", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ target_type: qType, query: val })
        });
        const d = await r.json();
        msg.style.display = "none";
        window._hasResult = true;
        document.getElementById("standardView").innerHTML = `<div class="card"><h3>Kết quả tra cứu Cộng đồng (${esc(qType.toUpperCase())})</h3><p style="font-weight:800;font-size:17px;">${esc(d.summary)}</p><p style="margin-top:8px;">Điểm rủi ro: <strong>${d.risk_score}/100</strong> · Hồ sơ đã duyệt: <strong>${d.approved_reports_count}</strong></p></div>`;
        switchView("standard");
        return;
      }

      const r = await fetch("/v2/analyze-url", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: val, enable_sandbox: true, use_threat_intelligence: true })
      });
      const d = await r.json();
      if (!r.ok) {
        msg.textContent = "❌ " + (d.detail || "Không thể phân tích đường dẫn.");
        return;
      }
      msg.style.display = "none";
      window._hasResult = true;
      renderUrlResult(d);
      switchView(currentView);
    }

    function renderUrlResult(d) {
      const vClass = d.verdict === "high" ? "v-high" : d.verdict === "caution" ? "v-warn" : "v-safe";
      const multi = d.multi_intel || { sources: [], clean_count: 0, total_sources: 0 };
      const srcRows = (multi.sources || []).map(s => {
        const cls = s.status === "malicious" ? "st-bad" : s.status === "suspicious" ? "st-warn" : s.status === "clean" ? "st-clean" : "st-na";
        const icon = s.status === "malicious" ? "🔴 Cảnh báo" : s.status === "suspicious" ? "🟠 Nghi ngờ" : s.status === "clean" ? "🟢 Chưa ghi nhận" : s.status === "info" ? "ℹ️ Tham khảo" : "⚪ Không kiểm tra được";
        return `<div class="src-row"><span title="${esc(s.category)}"><strong>${esc(s.name)}</strong></span><span class="${cls}">${icon}</span></div>`;
      }).join("");

      const reg = d.domain_registration || {};
      const ipSum = d.ip_summary || {};
      const tls = d.tls || {};
      const dom = (d.sandbox && d.sandbox.dom) || {};
      const contacts = dom.contacts || {};
      const nsHtml = (reg.nameservers || []).length
        ? reg.nameservers.map(n => `<span class="ns-pill">${esc(n)}</span>`).join("")
        : "Không công bố";
      const ipBtn = ipSum.ip
        ? `${esc(ipSum.ip)} <button class="btn-ip" onclick="openIpModal('${esc(ipSum.ip)}')">🔍 Kiểm tra thêm</button>`
        : "Không xác định";

      window._lvTargetUrl = (d.final_url && d.final_url.original) || (d.initial_url && d.initial_url.original) || "";
      window._lvVoice = d.voice_warning || d.verdict_title || "";

      const staticShotHtml = (d.sandbox && d.sandbox.screenshot_b64)
        ? `<img class="shot-img" src="${esc(d.sandbox.screenshot_b64)}" alt="Screenshot" />`
        : `<div style="padding:30px;text-align:center;color:var(--muted);background:#f8fafc;border-radius:12px;">Không có ảnh chụp màn hình</div>`;

      const liveVideoBox = () => {
        const defaultShot = (d.sandbox && (d.sandbox.desktop_screenshot_b64 || d.sandbox.screenshot_b64)) || "";
        return `
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;gap:8px;flex-wrap:wrap;">
            <h3 style="margin:0;">🎥 Ghi hình trực tiếp</h3>
            <div style="display:inline-flex;gap:4px;background:#eef2f8;padding:3px;border-radius:9px;">
              <button type="button" class="btn-ip" onclick="liveSetDevice('desktop')" title="Khung hình Máy tính">🖥️ Máy tính</button>
              <button type="button" class="btn-ip" onclick="liveSetDevice('mobile')" title="Khung hình Điện thoại">📱 Điện thoại</button>
            </div>
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;background:#f1f5f9;padding:6px 10px;border-radius:9px;margin-bottom:8px;font-size:12px;">
            <span id="liveRbiUrl" style="font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:75%;">🔒 ${esc(window._lvTargetUrl)}</span>
            <span id="liveRbiBadge" style="color:#dc2626;font-weight:900;">● ĐANG KẾT NỐI LIVE…</span>
          </div>
          <div style="position:relative;border-radius:14px;overflow:hidden;border:1.5px solid #cbd5e1;background:#0f172a;">
            <img id="aiLiveImg" class="shot-img" src="${esc(defaultShot)}" onclick="liveClickImg(event)" style="cursor:pointer;display:block;width:100%;" alt="Live Sandbox Stream" />
            <div id="liveRbiCaption" style="position:absolute;left:0;right:0;bottom:0;background:rgba(15,23,42,.82);color:#fff;padding:7px 12px;font-size:12px;font-weight:700;">
              Đang kết nối trình duyệt cô lập thời gian thực…
            </div>
          </div>
          <div style="display:flex;gap:8px;margin-top:9px;flex-wrap:wrap;">
            <button type="button" class="btn-ip" onclick="liveSendCmd({action:'scroll',dy:-360})">▲ Cuộn lên</button>
            <button type="button" class="btn-ip" onclick="liveSendCmd({action:'scroll',dy:360})">▼ Cuộn xuống</button>
            <button type="button" class="btn-ip" onclick="liveSendCmd({action:'auto_patrol'})">🤖 AI Tự Rà Soát</button>
            <button type="button" class="btn-ip" onclick="startWebLiveRbi('desktop')">🔄 Mở lại Live</button>
          </div>`;
      };

      const hopsHtml = ((d.sandbox && d.sandbox.hops) || []).map(h =>
        `<div class="hop-item"><strong>Bước ${h.step} (${esc(h.kind)})</strong> · ${esc(h.hostname)}<br/><span style="color:var(--muted)">${esc(h.url)}</span></div>`
      ).join("");

      const extraContactRows = `
        ${contacts.tax_id ? `<div class="kv-row"><div class="kv-label">🏛️ Mã số thuế</div><div class="kv-val">${esc(contacts.tax_id)}</div></div>` : ""}
        ${(contacts.emails || []).length ? `<div class="kv-row"><div class="kv-label">✉️ Email trang</div><div class="kv-val">${esc(contacts.emails.join(", "))}</div></div>` : ""}
        ${(contacts.phones || []).length ? `<div class="kv-row"><div class="kv-label">📞 Điện thoại</div><div class="kv-val">${esc(contacts.phones.join(" · "))}</div></div>` : ""}
      `;

      const suppRows = `
        <div class="kv-row"><div class="kv-label">🌐 Địa chỉ IP</div><div class="kv-val">${ipBtn}</div></div>
        <div class="kv-row"><div class="kv-label">📍 Vị trí máy chủ</div><div class="kv-val">${esc(ipSum.location || "Không rõ")}</div></div>
        <div class="kv-row"><div class="kv-label">🏢 Nhà cung cấp</div><div class="kv-val">${esc(ipSum.provider || "Không rõ")}</div></div>
        <div class="kv-row"><div class="kv-label">🏠 Nhà đăng ký</div><div class="kv-val">${esc(reg.registrar || "Không công bố")}</div></div>
        <div class="kv-row"><div class="kv-label">📅 Ngày đăng ký</div><div class="kv-val">${esc(reg.created_display || (reg.is_vn_gov_or_edu ? "Quản lý bởi VNNIC" : "Không công bố"))}</div></div>
        <div class="kv-row"><div class="kv-label">📅 Ngày hết hạn</div><div class="kv-val">${esc(reg.expires_display || "Không công bố")}</div></div>
        <div class="kv-row"><div class="kv-label">🔒 Chứng chỉ SSL</div><div class="kv-val">${esc(tls.detail || "Không rõ")}</div></div>
        <div class="kv-row"><div class="kv-label">🖧 Nameservers</div><div class="kv-val">${nsHtml}</div></div>
        ${extraContactRows}
      `;

      document.getElementById("standardView").innerHTML = `
        <div class="cols-3">
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
              <h3 style="margin:0;">Kết quả từ Lynveris</h3>
              <button type="button" class="btn-ip" onclick="playAiVoice()">🔊 Đọc giọng Việt</button>
            </div>
            <div class="verdict-box ${vClass}">
              ${esc(d.verdict_title)}
              <div style="font-size:13px;font-weight:700;opacity:0.92;margin-top:4px;">Điểm rủi ro: ${d.risk_score_10 || Math.max(1, Math.round(d.risk_score/10))}/10 (${d.risk_score}/100)</div>
            </div>
            <div style="font-size:13px;font-weight:800;color:var(--muted);margin-bottom:8px;">
              🌐 ${multi.external_checked_count || 0} NGUỒN BÊN NGOÀI ĐÃ TRẢ LỜI (${multi.external_clean_count || 0} CHƯA GHI NHẬN)
            </div>
            ${srcRows}
          </div>

          <div class="card">
            <h3>🖼️ Ảnh chụp màn hình</h3>
            <p style="font-size:12.5px;color:var(--muted);margin-bottom:10px;">
              Đích thực tế: <strong>${esc(d.final_url.hostname)}</strong> ${d.sandbox.redirect_count > 0 ? `(Qua ${d.sandbox.redirect_count} bước chuyển hướng)` : ""}
            </p>
            ${staticShotHtml}
            ${hopsHtml ? `<div style="margin-top:14px;"><strong style="font-size:13px;">🔀 Chuỗi chuyển hướng:</strong>${hopsHtml}</div>` : ""}
          </div>

          <div class="card">
            <h3>📋 Thông tin bổ sung & Hạ tầng</h3>
            ${suppRows}
          </div>
        </div>
      `;

      const feats = d.url_features || {};
      const bulletsHtml = ((d.ai_bullets && d.ai_bullets.length) ? d.ai_bullets : [d.ai_explanation]).map(b =>
        `<li style="margin-bottom:10px;line-height:1.58;font-size:14px;color:#0f172a;">${esc(b)}</li>`
      ).join("");
      const histHtml = (d.domain_history || []).map(h => {
        const hc = h.verdict === "high" ? "#dc2626" : h.verdict === "caution" ? "#d97706" : "#16a34a";
        return `<div style="display:flex;gap:10px;align-items:flex-start;padding:9px 0;border-bottom:1px solid var(--edge);">
          <span style="background:${hc};color:#fff;font-weight:800;font-size:11.5px;padding:2px 9px;border-radius:999px;white-space:nowrap;">${h.risk_score_10 || 1}/10</span>
          <div style="font-size:13px;line-height:1.4;">
            <div style="font-weight:700;">${esc(h.summary)}</div>
            <div style="color:var(--muted);font-size:11.5px;margin-top:2px;">${esc((h.scanned_at || "").replace("T", " ").slice(0, 19))} UTC</div>
          </div>
        </div>`;
      }).join("");
      const bannerTxt = d.verdict === "high" ? "Nguy cơ lừa đảo cao" : d.verdict === "caution" ? "Cần thận trọng xác minh" : "Có thể an toàn";

      document.getElementById("aiView").innerHTML = `
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:18px;align-items:start;">
          <div style="display:flex;flex-direction:column;gap:16px;">
            <div class="card">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;gap:8px;">
                <h3 style="margin:0;">✨ Kết quả từ AI Lynveris</h3>
                <div style="display:flex;gap:6px;">
                  <button type="button" class="btn-ip" onclick="playAiVoice()">🔊 Nghe AI đọc</button>
                  <button type="button" class="btn-ip" onclick="runAnalyze()">🔄 Phân tích lại</button>
                </div>
              </div>
              <div class="verdict-box ${vClass}" style="margin-bottom:10px;">${bannerTxt}</div>
              <div style="font-size:13.5px;margin-bottom:12px;">
                Điểm rủi ro: <span style="background:${d.verdict === 'high' ? '#dc2626' : d.verdict === 'caution' ? '#d97706' : '#16a34a'};color:#fff;padding:2px 9px;border-radius:999px;font-weight:800;">${d.risk_score_10 || 1}/10</span>
                <span style="color:var(--muted);font-size:12.5px;"> (${d.risk_score}/100 điểm chi tiết)</span>
              </div>
              <ul style="margin:0;padding-left:18px;">${bulletsHtml}</ul>
            </div>

            ${histHtml ? `<div class="card"><h3>🕒 Lịch sử phân tích tên miền</h3>${histHtml}</div>` : ""}

            <div class="card">
              <h3>📋 Thông tin bổ sung & Pháp nhân</h3>
              ${suppRows}
            </div>
          </div>

          <div style="display:flex;flex-direction:column;gap:16px;">
            <div class="card">
              ${liveVideoBox()}
            </div>
            <div class="card">
              <h3>🌐 Kết quả đối chiếu ${multi.total_sources} nguồn đe doạ</h3>
              <div style="display:grid;grid-template-columns:1fr 1fr;gap:4px 16px;">${srcRows}</div>
            </div>
            <div class="card">
              <h3>🧬 Thuật toán Chủ động & Học máy URL</h3>
              <div class="mini-grid">
                <div class="mini-box"><div class="lbl">HistGradientBoosting ML</div><div class="v">${d.model.status === "ready" ? `Score: ${(d.model.score || 0).toFixed(4)} (${d.model.alert ? "Cảnh báo" : "Sạch"})` : "Chưa nạp"}</div></div>
                <div class="mini-box"><div class="lbl">20 Đặc trưng cấu trúc URL</div><div class="v">Dài: ${feats.url_length || 0} · Entropy: ${(feats.entropy || 0).toFixed(2)}</div></div>
              </div>
            </div>
          </div>
        </div>
      `;
    }

    let _liveWs = null;
    let _liveFrames = 0;
    function startWebLiveRbi(deviceMode) {
      if (!window._lvTargetUrl) return;
      if (_liveWs) { try { _liveWs.close(); } catch(e){} _liveWs = null; }
      _liveFrames = 0;
      const proto = location.protocol === "https:" ? "wss:" : "ws:";
      const wsUrl = `${proto}//${location.host}/v2/ws/live-sandbox?url=${encodeURIComponent(window._lvTargetUrl)}&device=${deviceMode || 'desktop'}`;
      _liveWs = new WebSocket(wsUrl);
      _liveWs.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data);
          const img = document.getElementById("aiLiveImg");
          const badge = document.getElementById("liveRbiBadge");
          const cap = document.getElementById("liveRbiCaption");
          const urlEl = document.getElementById("liveRbiUrl");
          if (msg.type === "frame" && msg.b64 && img) {
            _liveFrames++;
            img.src = "data:image/jpeg;base64," + msg.b64;
            if (badge) badge.textContent = "● TRỰC TIẾP #" + _liveFrames;
            if (urlEl && msg.url) urlEl.textContent = "🔒 " + msg.url;
          } else if (msg.type === "status") {
            if (cap && msg.caption) cap.textContent = msg.caption;
          } else if (msg.type === "closed" || msg.type === "error") {
            if (badge) badge.textContent = "○ TẠM NGHỈ";
            if (cap) cap.textContent = msg.caption || msg.detail || "Phiên trực tiếp đã kết thúc.";
          }
        } catch(e) {}
      };
    }
    function liveSendCmd(cmd) {
      if (_liveWs && _liveWs.readyState === 1) _liveWs.send(JSON.stringify(cmd));
      else startWebLiveRbi("desktop");
    }
    function liveSetDevice(mode) {
      if (_liveWs && _liveWs.readyState === 1) _liveWs.send(JSON.stringify({action:"device",mode}));
      else startWebLiveRbi(mode);
    }
    function liveClickImg(ev) {
      const rect = ev.target.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const nx = (ev.clientX - rect.left) / rect.width;
      const ny = (ev.clientY - rect.top) / rect.height;
      liveSendCmd({action:"tap", nx, ny});
    }

    let _activeAudio = null;
    function playAiVoice() {
      if (!window._lvVoice) return;
      if (_activeAudio) { _activeAudio.pause(); _activeAudio = null; }
      _activeAudio = new Audio("/v2/tts?text=" + encodeURIComponent(window._lvVoice));
      _activeAudio.play();
    }

    async function openIpModal(ip) {
      const m = document.getElementById("ipModal");
      const b = document.getElementById("ipModalBody");
      m.style.display = "flex";
      b.innerHTML = `<p style="padding:20px;color:var(--muted);">⏳ Đang truy vấn 15 nguồn DNSBL, IANA RDAP, tọa độ mạng & kiểm tra ẩn danh cho IP <strong>${esc(ip)}</strong>...</p>`;
      const r = await fetch(`/v2/ip-intel/${encodeURIComponent(ip)}`);
      const d = await r.json();
      if (!r.ok) {
        b.innerHTML = `<p style="color:var(--danger);font-weight:700;">${esc(d.detail || "Không tra cứu được IP")}</p>`;
        return;
      }
      const yn = v => v
        ? `<span style="color:#dc2626;">Có</span>`
        : `<span style="color:#16a34a;">Không</span>`;
      b.innerHTML = `
        <div class="sec-title">📈 TỔNG QUAN</div>
        <div class="mini-grid">
          <div class="mini-box"><div class="lbl">IP</div><div class="v">${esc(d.ip)}</div></div>
          <div class="mini-box"><div class="lbl">Phiên bản</div><div class="v">${esc(d.version)} ${d.reverse_dns ? "· PTR: " + esc(d.reverse_dns) : ""}</div></div>
          <div class="mini-box"><div class="lbl">Điểm rủi ro IP</div><div class="v" style="color:${d.risk_score >= 40 ? '#dc2626' : '#16a34a'};font-size:20px;">${d.risk_score}/100</div></div>
        </div>

        <div class="sec-title">🛡️ DANH SÁCH ĐEN (DNSBL / RBL THỜI GIAN THỰC)</div>
        <div class="mini-grid">
          <div class="mini-box" style="background:${d.blacklists.listed_count > 0 ? '#fee2e2' : '#dcfce7'};text-align:center;">
            <div class="v" style="font-size:22px;color:${d.blacklists.listed_count > 0 ? '#dc2626' : '#15803d'};">${d.blacklists.listed_count}</div>
            <div class="lbl">Báo cáo đen</div>
          </div>
          <div class="mini-box" style="text-align:center;">
            <div class="v" style="font-size:22px;">${d.blacklists.total_sources}</div>
            <div class="lbl">Nguồn RBL đối chiếu</div>
          </div>
        </div>

        <div class="sec-title">📍 VỊ TRÍ & MẠNG</div>
        <div class="mini-grid">
          <div class="mini-box"><div class="lbl">Quốc gia</div><div class="v">${esc(d.location.country)}</div></div>
          <div class="mini-box"><div class="lbl">Khu vực</div><div class="v">${esc(d.location.region)}</div></div>
          <div class="mini-box"><div class="lbl">Thành phố</div><div class="v">${esc(d.location.city)}</div></div>
          <div class="mini-box"><div class="lbl">ISP</div><div class="v">${esc(d.location.isp)}</div></div>
          <div class="mini-box"><div class="lbl">Dịch vụ Edge / CDN</div><div class="v">${esc(d.location.edge_service)}</div></div>
          <div class="mini-box"><div class="lbl">Tọa độ</div><div class="v">${esc(d.location.coordinates)}</div></div>
        </div>

        <div class="sec-title">🖧 HỆ THỐNG MẠNG (ASN & RDAP)</div>
        <div class="mini-grid">
          <div class="mini-box"><div class="lbl">Mã mạng (ASN)</div><div class="v">${esc(d.asn.asn)}</div></div>
          <div class="mini-box"><div class="lbl">Tên mạng</div><div class="v">${esc(d.asn.name)}</div></div>
          <div class="mini-box"><div class="lbl">Tổ chức</div><div class="v">${esc(d.asn.organization)}</div></div>
          <div class="mini-box"><div class="lbl">Route (CIDR)</div><div class="v">${esc(d.asn.route)}</div></div>
          <div class="mini-box"><div class="lbl">Loại hạ tầng</div><div class="v">${esc(d.asn.type)}</div></div>
          <div class="mini-box"><div class="lbl">Domain nhà mạng</div><div class="v">${esc(d.asn.domain)}</div></div>
          <div class="mini-box"><div class="lbl">Cơ quan RIR</div><div class="v">${esc(d.asn.rir)}</div></div>
          <div class="mini-box"><div class="lbl">Ngày cấp phát dải IP</div><div class="v">${esc(d.asn.created_at)}</div></div>
        </div>

        <div class="sec-title">👁️ DỊCH VỤ ẨN DANH</div>
        <div class="mini-grid">
          <div class="anon-row"><span>● Proxy</span>${yn(d.anonymity.proxy)}</div>
          <div class="anon-row"><span>● VPN</span>${yn(d.anonymity.vpn)}</div>
          <div class="anon-row"><span>● Tor Exit Node</span>${yn(d.anonymity.tor)}</div>
          <div class="anon-row"><span>● Web Proxy</span>${yn(d.anonymity.web_proxy)}</div>
          <div class="anon-row"><span>● Hosting / Datacenter</span>${yn(d.anonymity.hosting)}</div>
          <div class="anon-row"><span>● Relay / CDN</span>${yn(d.anonymity.relay)}</div>
          <div class="anon-row"><span>● Mạng di động (4G/5G)</span>${yn(d.anonymity.mobile_carrier)}</div>
        </div>
      `;
    }
    function closeIpModal() { document.getElementById("ipModal").style.display = "none"; }
  </script>
</body>
</html>
"""
