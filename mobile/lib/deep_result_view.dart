import 'dart:async';
import 'dart:convert';
import 'dart:ui';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:url_launcher/url_launcher.dart';

import 'api.dart';
import 'live_ws.dart';
import 'store.dart';
import 'visuals.dart';
import 'voice_bridge.dart';

Uint8List? decodeDataUriBytes(String? dataUri) {
  if (dataUri == null || !dataUri.contains(',')) return null;
  try {
    final b64 = dataUri.split(',').last.trim();
    return base64Decode(b64);
  } catch (_) {
    return null;
  }
}

String formatVnd(num? amount) {
  final val = (amount ?? 0).round();
  if (val <= 0) return '0 đ';
  final str = val.toString();
  final buf = StringBuffer();
  for (var i = 0; i < str.length; i++) {
    if (i > 0 && (str.length - i) % 3 == 0) buf.write('.');
    buf.write(str[i]);
  }
  return '${buf.toString()} đ';
}

class DeepResultBody extends StatefulWidget {
  const DeepResultBody({
    super.key,
    required this.result,
    required this.onShare,
    this.store,
    this.api,
    this.onReportThisUrl,
    this.interceptedClick = false,
  });

  final Map<String, dynamic> result;
  final VoidCallback onShare;
  final AppStore? store;
  final ApiClient? api;
  final ValueChanged<String>? onReportThisUrl;
  final bool interceptedClick;

  @override
  State<DeepResultBody> createState() => _DeepResultBodyState();
}

class _DeepResultBodyState extends State<DeepResultBody> {
  bool _revealHighRiskImage = false;
  int _modeTab =
      0; // 0: Tổng quan & 12 Nguồn + Hạ tầng, 1: Phân tích sâu AI & DOM

  Map<String, dynamic> get r => widget.result;

  String get _voiceText {
    final custom = r['voice_warning'] as String?;
    if (custom != null && custom.trim().isNotEmpty) return custom.trim();
    final title = (r['verdict_title'] as String?) ?? '';
    final head = (r['ai_headline'] as String?) ?? '';
    return '$title. $head'.trim();
  }

  @override
  void initState() {
    super.initState();
    final verdict = (r['verdict'] as String?) ?? '';
    final autoVoice = widget.store?.voiceAlertEnabled ?? true;
    if (autoVoice &&
        (verdict == 'high' ||
            (widget.interceptedClick && verdict == 'caution'))) {
      VoiceBridge.speak(_voiceText);
    }
  }

  @override
  void dispose() {
    VoiceBridge.stop();
    super.dispose();
  }

  void _openIpModal(String ip) {
    final store = widget.store;
    final api = widget.api;
    if (store == null || api == null) return;
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (_) => _IpDetailModalSheet(ip: ip, store: store, api: api),
    );
  }

  @override
  Widget build(BuildContext context) {
    final verdict = (r['verdict'] as String?) ?? 'insufficient';
    final score = ((r['risk_score'] as num?) ?? 0).round();
    final title =
        (r['verdict_title'] as String?) ??
        (r['title'] as String?) ??
        'Kết quả phân tích';
    final aiHeadline = (r['ai_headline'] as String?) ?? '';
    final aiExplanation = (r['ai_explanation'] as String?) ?? '';
    final aiMode = (r['ai_mode'] as String?) ?? 'local_expert';
    final initialUrl = (r['initial_url'] as Map?) ?? (r['url'] as Map?) ?? {};
    final finalUrl = (r['final_url'] as Map?) ?? initialUrl;
    final sandbox = (r['sandbox'] as Map?) ?? {};
    final tls = (r['tls'] as Map?) ?? {};
    final reg = (r['domain_registration'] as Map?) ?? {};
    final ipSum = (r['ip_summary'] as Map?) ?? {};
    final multiIntel = (r['multi_intel'] as Map?) ?? {};
    final urlFeatures = (r['url_features'] as Map?) ?? {};
    final modelInfo = (r['model'] as Map?) ?? {};
    final dom = (sandbox['dom'] as Map?) ?? {};
    final hops = (sandbox['hops'] as List? ?? const [])
        .whereType<Map>()
        .toList();
    final reasons = (r['reasons'] as List? ?? const [])
        .whereType<Map>()
        .toList();
    final aiBullets = (r['ai_bullets'] as List? ?? const [])
        .map((e) => '$e'.trim())
        .where((e) => e.isNotEmpty)
        .toList();
    final domainHistory = (r['domain_history'] as List? ?? const [])
        .whereType<Map>()
        .toList();
    final score10 = ((r['risk_score_10'] as num?) ?? (score / 10).clamp(1, 10))
        .round();
    final comm = (r['community'] as Map?) ?? {};
    final shotBytes = decodeDataUriBytes(sandbox['screenshot_b64'] as String?);
    final desktopShotBytes = decodeDataUriBytes(
      sandbox['desktop_screenshot_b64'] as String?,
    );
    final mobileFrames = (sandbox['mobile_frames'] as List? ?? const [])
        .whereType<Map>()
        .toList();
    final desktopFrames = (sandbox['desktop_frames'] as List? ?? const [])
        .whereType<Map>()
        .toList();
    final renderTimeMs = ((sandbox['render_time_ms'] as num?) ?? 0).round();
    final cloakingDetected =
        ((sandbox['cloaking'] as Map?)?['detected']) == true;
    final color = verdictColor(verdict);
    final finalOriginal = (finalUrl['original'] as String?) ?? '';

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (widget.interceptedClick) ...[
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 11),
            decoration: BoxDecoration(
              color: verdict == 'high' ? const Color(0xFFA83331) : night,
              borderRadius: BorderRadius.circular(16),
            ),
            child: Row(
              children: [
                const Icon(Icons.shield_rounded, color: aqua, size: 22),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    verdict == 'high'
                        ? 'ĐÃ CHẶN KỊP THỜI CÚ BẤM LINK ĐỘC HẠI TRƯỚC KHI MỞ TRÌNH DUYỆT!'
                        : 'Lá chắn Lynveris đã đón đầu kiểm tra link bạn vừa bấm.',
                    style: const TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.w800,
                      fontSize: 12.5,
                    ),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 10),
        ],
        _ScoreHeroCard(
          verdict: verdict,
          score: score,
          title: title,
          aiMode: aiMode,
          aiHeadline: aiHeadline,
          aiExplanation: aiExplanation,
          initialHost: (initialUrl['hostname'] as String?) ?? '',
          finalHost: (finalUrl['hostname'] as String?) ?? '',
          domainChanged: sandbox['domain_changed'] == true,
          familyAlertSent: r['family_alert_sent'] == true,
          checkedAt: formatTime(r['checked_at'] as String?),
          onShare: widget.onShare,
          onSpeak: () => VoiceBridge.speak(_voiceText),
        ),
        if (widget.interceptedClick &&
            verdict == 'no_signs' &&
            finalOriginal.startsWith('http')) ...[
          const SizedBox(height: 10),
          OutlinedButton.icon(
            onPressed: () async {
              final uri = Uri.tryParse(finalOriginal);
              if (uri == null) return;
              try {
                final opened = await const MethodChannel('vn.lynveris/share')
                    .invokeMethod<bool>('openInRealBrowser', finalOriginal);
                if (opened == true) return;
              } catch (_) {}
              await launchUrl(uri, mode: LaunchMode.externalApplication);
            },
            icon: const Icon(Icons.open_in_browser_rounded),
            label: const Text('Trang an toàn · Mở tiếp trong trình duyệt'),
          ),
        ],
        const SizedBox(height: 12),
        ModernPillTabs(
          selectedIndex: _modeTab,
          onChanged: (idx) => setState(() => _modeTab = idx),
          items: const [
            ModernPillItem(
              label: 'Phân tích tiêu chuẩn',
              icon: Icons.verified_user_outlined,
            ),
            ModernPillItem(
              label: 'Phân tích AI',
              icon: Icons.auto_awesome_rounded,
            ),
          ],
        ),
        const SizedBox(height: 14),
        if (_modeTab == 0) ...[
          if ((multiIntel['sources'] as List?)?.isNotEmpty == true) ...[
            _MultiSourceIntelCard(multiIntel: multiIntel),
            const SizedBox(height: 14),
          ],
          _StaticScreenshotCard(
            shotBytes: shotBytes,
            sandboxStatus: (sandbox['status'] as String?) ?? '',
            sandboxDetail: (sandbox['detail'] as String?) ?? '',
            pageTitle: (dom['title'] as String?) ?? '',
            blurByDefault: verdict == 'high' && !_revealHighRiskImage,
            onReveal: () => setState(() => _revealHighRiskImage = true),
          ),
          const SizedBox(height: 14),
          _SupplementaryInfoCard(
            ipSum: ipSum,
            reg: reg,
            tls: tls,
            dom: dom,
            comm: comm,
            canInspectIp: widget.store != null && widget.api != null,
            onInspectIp: _openIpModal,
          ),
          const SizedBox(height: 14),
          _RedirectChainCard(
            initialUrl: (initialUrl['original'] as String?) ?? '',
            finalUrl: (finalUrl['original'] as String?) ?? '',
            redirectCount: ((sandbox['redirect_count'] as num?) ?? 0).round(),
            domainChanged: sandbox['domain_changed'] == true,
            verifiedBrand: dom['verified_official_brand'] as Map?,
            hops: hops,
          ),
        ] else ...[
          _AiForensicDossierCard(
            verdict: verdict,
            score: score,
            score10: score10,
            bullets: aiBullets,
            fallbackExplanation: aiExplanation,
            checkedAt: formatTime(r['checked_at'] as String?),
            onSpeak: () => VoiceBridge.speak(_voiceText),
          ),
          const SizedBox(height: 14),
          _LiveVideoRecordingCard(
            targetUrl: finalOriginal.isNotEmpty
                ? finalOriginal
                : ((initialUrl['original'] as String?) ?? ''),
            store: widget.store,
            mobileFrames: mobileFrames,
            desktopFrames: desktopFrames,
            fallbackMobileShot: shotBytes,
            fallbackDesktopShot: desktopShotBytes,
            renderTimeMs: renderTimeMs,
            cloakingDetected: cloakingDetected,
            sandboxStatus: (sandbox['status'] as String?) ?? '',
            pageTitle: (dom['title'] as String?) ?? '',
            blurByDefault: verdict == 'high' && !_revealHighRiskImage,
            onReveal: () => setState(() => _revealHighRiskImage = true),
          ),
          if (domainHistory.isNotEmpty) ...[
            const SizedBox(height: 14),
            _DomainHistoryCard(items: domainHistory),
          ],
          const SizedBox(height: 14),
          _MlAndUrlFeaturesCard(
            modelInfo: modelInfo,
            urlFeatures: urlFeatures,
            sandbox: sandbox,
            finalHost: (finalUrl['hostname'] as String?) ?? '',
          ),
          const SizedBox(height: 14),
          if (reasons.isNotEmpty) ...[
            _ReasonsCard(reasons: reasons),
            const SizedBox(height: 14),
          ],
          _SupplementaryInfoCard(
            ipSum: ipSum,
            reg: reg,
            tls: tls,
            dom: dom,
            comm: comm,
            canInspectIp: widget.store != null && widget.api != null,
            onInspectIp: _openIpModal,
          ),
        ],
        if (widget.store != null && widget.api != null) ...[
          const SizedBox(height: 14),
          _ResultFeedbackCard(
            api: widget.api!,
            store: widget.store!,
            url:
                (initialUrl['original'] as String?) ??
                (finalUrl['original'] as String?) ??
                '',
            verdict: verdict,
            score: (r['risk_score'] as num?)?.round() ?? 0,
          ),
        ],
        if (widget.onReportThisUrl != null) ...[
          const SizedBox(height: 14),
          SurfaceCard(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const SectionTitle(
                  Icons.campaign_outlined,
                  'Cảnh báo cho cộng đồng',
                ),
                const SizedBox(height: 8),
                const Text(
                  'Nếu bạn bị lừa hoặc phát hiện trang web này giả mạo, hãy gửi phản ánh để Lynveris cảnh báo mọi người.',
                  style: TextStyle(color: muted, height: 1.45),
                ),
                const SizedBox(height: 12),
                OutlinedButton.icon(
                  onPressed: () => widget.onReportThisUrl!(
                    (finalUrl['original'] as String?) ??
                        (initialUrl['original'] as String?) ??
                        '',
                  ),
                  style: OutlinedButton.styleFrom(
                    foregroundColor: color,
                    side: BorderSide(color: color.withValues(alpha: .4)),
                  ),
                  icon: const Icon(Icons.flag_outlined),
                  label: const Text('Gửi phản ánh đường link này'),
                ),
              ],
            ),
          ),
        ],
      ],
    );
  }
}

class _MultiSourceIntelCard extends StatelessWidget {
  const _MultiSourceIntelCard({required this.multiIntel});
  final Map multiIntel;

  @override
  Widget build(BuildContext context) {
    final sources = (multiIntel['sources'] as List? ?? const [])
        .whereType<Map>()
        .toList();
    final total = ((multiIntel['total_sources'] as num?) ?? sources.length)
        .round();
    final malicious = ((multiIntel['malicious_count'] as num?) ?? 0).round();
    // Only external lookups that really answered count as "not listed"; switched-off or
    // failed sources are shown separately and never as clean.
    final externalChecked =
        ((multiIntel['external_checked_count'] as num?) ?? 0).round();
    final externalClean = ((multiIntel['external_clean_count'] as num?) ?? 0)
        .round();
    final unavailable = ((multiIntel['unavailable_count'] as num?) ?? 0)
        .round();

    return SurfaceCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          SectionTitle(
            Icons.public_rounded,
            'Kết quả đối chiếu $total nguồn đe doạ',
          ),
          const SizedBox(height: 6),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            decoration: BoxDecoration(
              color: malicious > 0
                  ? const Color(0xFFFFEEF0)
                  : const Color(0xFFE3F6F0),
              borderRadius: BorderRadius.circular(12),
            ),
            child: Text(
              malicious > 0
                  ? 'CẢNH BÁO: $malicious/$total nguồn ghi nhận độc hại!'
                  : externalChecked > 0
                  ? '$externalClean/$externalChecked nguồn bên ngoài chưa ghi nhận cảnh báo'
                        '${unavailable > 0 ? ' · $unavailable nguồn không kiểm tra được' : ''}'
                  : 'Chưa tra nguồn bên ngoài (bật "Tra nguồn tin đe doạ" trong Cài đặt)',
              style: TextStyle(
                color: malicious > 0 ? const Color(0xFFA83331) : teal,
                fontWeight: FontWeight.w800,
                fontSize: 13,
              ),
            ),
          ),
          const SizedBox(height: 10),
          for (final src in sources)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 6),
              child: Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          '${src['name']}',
                          style: const TextStyle(
                            fontWeight: FontWeight.w800,
                            fontSize: 14,
                          ),
                        ),
                        if (src['category'] != null)
                          Text(
                            '${src['category']}',
                            style: const TextStyle(
                              color: muted,
                              fontSize: 11.5,
                            ),
                          ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 8),
                  _SourceStatusChip('${src['status']}'),
                ],
              ),
            ),
        ],
      ),
    );
  }
}

class _SourceStatusChip extends StatelessWidget {
  const _SourceStatusChip(this.status);
  final String status;

  @override
  Widget build(BuildContext context) {
    final (label, bg, fg, icon) = switch (status) {
      'malicious' => (
        'Độc hại',
        const Color(0xFFFFEEF0),
        const Color(0xFFA83331),
        Icons.gpp_bad_rounded,
      ),
      'suspicious' => (
        'Nghi ngờ',
        const Color(0xFFFFF0D9),
        const Color(0xFF885B12),
        Icons.warning_amber_rounded,
      ),
      'clean' => (
        'Chưa ghi nhận',
        const Color(0xFFE3F6F0),
        teal,
        Icons.check_circle_outline_rounded,
      ),
      'info' => ('Tham khảo', paper, muted, Icons.info_outline_rounded),
      _ => (
        'Không kiểm tra',
        paper,
        muted,
        Icons.remove_circle_outline_rounded,
      ),
    };
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(999),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 14, color: fg),
          const SizedBox(width: 4),
          Text(
            label,
            style: TextStyle(
              color: fg,
              fontSize: 12,
              fontWeight: FontWeight.w800,
            ),
          ),
        ],
      ),
    );
  }
}

class _SupplementaryInfoCard extends StatelessWidget {
  const _SupplementaryInfoCard({
    required this.ipSum,
    required this.reg,
    required this.tls,
    required this.dom,
    required this.comm,
    required this.canInspectIp,
    required this.onInspectIp,
  });

  final Map ipSum, reg, tls, dom, comm;
  final bool canInspectIp;
  final ValueChanged<String> onInspectIp;

  @override
  Widget build(BuildContext context) {
    final ip = ipSum['ip'] as String?;
    final nsList = (reg['nameservers'] as List? ?? const [])
        .whereType<String>()
        .toList();
    final pw = dom['has_password_field'] == true;
    final otp = dom['has_otp_field'] == true;
    final apk = dom['has_apk_download'] == true;
    final contacts = (dom['contacts'] as Map?) ?? {};
    final emails = (contacts['emails'] as List? ?? const [])
        .whereType<String>()
        .toList();
    final phones = (contacts['phones'] as List? ?? const [])
        .whereType<String>()
        .toList();
    final taxId = contacts['tax_id'] as String?;
    final hasBct = contacts['has_bct_badge'] == true;
    final hasPolicy = contacts['has_privacy_or_terms'] == true;

    return SurfaceCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SectionTitle(
            Icons.dns_outlined,
            'Thông tin bổ sung (IP, WHOIS, SSL & Nameservers)',
          ),
          const SizedBox(height: 12),
          if (ip != null && ip.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.center,
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text(
                          'Địa chỉ IP máy chủ',
                          style: TextStyle(
                            color: muted,
                            fontSize: 12,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        const SizedBox(height: 2),
                        SelectableText(
                          ip,
                          style: const TextStyle(
                            fontWeight: FontWeight.w900,
                            fontSize: 15.5,
                          ),
                        ),
                      ],
                    ),
                  ),
                  if (canInspectIp)
                    FilledButton.tonalIcon(
                      onPressed: () => onInspectIp(ip),
                      style: FilledButton.styleFrom(
                        minimumSize: const Size(40, 40),
                        padding: const EdgeInsets.symmetric(
                          horizontal: 12,
                          vertical: 8,
                        ),
                      ),
                      icon: const Icon(Icons.travel_explore_rounded, size: 17),
                      label: const Text('Kiểm tra thêm'),
                    ),
                ],
              ),
            ),
          if (ipSum['location'] != null)
            _KvRow('Vị trí máy chủ (IP)', '${ipSum['location']}'),
          if (ipSum['provider'] != null)
            _KvRow('Nhà cung cấp mạng (ASN)', '${ipSum['provider']}'),
          _KvRow(
            'Nhà đăng ký tên miền',
            (reg['registrar'] as String?) ?? 'Không công bố',
          ),
          _KvRow(
            'Ngày đăng ký',
            (reg['created_display'] as String?) ??
                (reg['is_vn_gov_or_edu'] == true
                    ? 'Định danh .edu.vn/.gov.vn (VNNIC xét duyệt)'
                    : 'Không công bố'),
          ),
          if (reg['expires_display'] != null)
            _KvRow('Ngày hết hạn', '${reg['expires_display']}'),
          if (reg['updated_display'] != null)
            _KvRow('Cập nhật gần nhất', '${reg['updated_display']}'),
          _KvRow(
            'Chứng chỉ bảo mật SSL/TLS',
            (tls['detail'] as String?) ?? 'Chưa có thông tin',
          ),
          _KvRow(
            'Quét mã nguồn HTML/DOM',
            [
              pw ? 'Có ô nhập mật khẩu' : 'Không có ô mật khẩu',
              if (otp) 'Đòi mã OTP',
              if (apk) 'Chứa file cài đặt .APK',
              if (hasPolicy) 'Có Chính sách/Điều khoản',
              if (hasBct) 'Đã thông báo Bộ Công Thương',
            ].join(' · '),
          ),
          if (taxId != null && taxId.isNotEmpty)
            _KvRow('Mã số thuế / ĐKKD trên trang', taxId),
          if (emails.isNotEmpty)
            _KvRow('Email liên hệ trên trang', emails.join(', ')),
          if (phones.isNotEmpty)
            _KvRow('Điện thoại / Hotline trên trang', phones.join(' · ')),
          if (nsList.isNotEmpty) ...[
            const Text(
              'Nameservers (Máy chủ phân giải tên miền)',
              style: TextStyle(
                color: muted,
                fontSize: 12,
                fontWeight: FontWeight.w700,
              ),
            ),
            const SizedBox(height: 6),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                for (final ns in nsList)
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 9,
                      vertical: 5,
                    ),
                    decoration: BoxDecoration(
                      color: paper,
                      borderRadius: BorderRadius.circular(8),
                      border: Border.all(color: edge),
                    ),
                    child: Text(
                      ns,
                      style: const TextStyle(
                        fontSize: 11.5,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                  ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}

class _MlAndUrlFeaturesCard extends StatelessWidget {
  const _MlAndUrlFeaturesCard({
    required this.modelInfo,
    required this.urlFeatures,
    required this.sandbox,
    required this.finalHost,
  });

  final Map modelInfo, urlFeatures, sandbox;
  final String finalHost;

  @override
  Widget build(BuildContext context) {
    final status = (modelInfo['status'] as String?) ?? 'unavailable';
    final score = (modelInfo['score'] as num?)?.toDouble();
    final alert = modelInfo['alert'] == true;
    final canary = (sandbox['canary_probe'] as Map?) ?? {};
    final cloaking = (sandbox['cloaking'] as Map?) ?? {};

    return SurfaceCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SectionTitle(
            Icons.psychology_outlined,
            'Thuật toán Chủ động, Đặc trưng URL & ML',
          ),
          const SizedBox(height: 10),
          _KvRow(
            'Bơm tài khoản chim mồi (Canary Probe)',
            (canary['detail'] as String?) ??
                'Tự động kích hoạt khi trang không chính chủ có ô mật khẩu.',
          ),
          _KvRow(
            'Chống ẩn mình Di động (Anti-Cloaking)',
            (cloaking['detail'] as String?) ??
                'Đối chiếu phản hồi Máy tính và Điện thoại Android Việt Nam.',
          ),
          _KvRow(
            'Mô hình HistGradientBoosting',
            status == 'ready'
                ? '${alert ? 'Cảnh báo bất thường' : 'Cấu trúc URL bình thường'} '
                      '(Điểm phân loại: ${(score ?? 0).toStringAsFixed(4)})'
                : 'Chưa nạp mô hình',
          ),
          if (urlFeatures.isNotEmpty) ...[
            _KvRow(
              'Độ dài URL đích / Tên miền',
              '${(urlFeatures['url_length'] as num?)?.round() ?? 0} ký tự · '
                  'Host ${(urlFeatures['host_length'] as num?)?.round() ?? 0} ký tự ($finalHost)',
            ),
            _KvRow(
              'Entropy & Độ sâu Subdomain',
              'Entropy: ${((urlFeatures['entropy'] as num?) ?? 0).toStringAsFixed(2)} · '
                  'Subdomain cấp ${(urlFeatures['subdomain_depth'] as num?)?.round() ?? 0} · '
                  'Dấu gạch nối: ${(urlFeatures['hyphens'] as num?)?.round() ?? 0}',
            ),
          ],
        ],
      ),
    );
  }
}

class _IpDetailModalSheet extends StatefulWidget {
  const _IpDetailModalSheet({
    required this.ip,
    required this.store,
    required this.api,
  });

  final String ip;
  final AppStore store;
  final ApiClient api;

  @override
  State<_IpDetailModalSheet> createState() => _IpDetailModalSheetState();
}

class _IpDetailModalSheetState extends State<_IpDetailModalSheet> {
  bool _loading = true;
  String? _error;
  Map<String, dynamic>? _data;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final res = await widget.api.fetchIpIntel(widget.store, widget.ip);
      if (mounted) setState(() => _data = res);
    } on ApiFailure catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return SafeArea(
      child: DraggableScrollableSheet(
        expand: false,
        initialChildSize: 0.86,
        maxChildSize: 0.95,
        minChildSize: 0.5,
        builder: (ctx, scrollCtrl) => ListView(
          controller: scrollCtrl,
          padding: const EdgeInsets.fromLTRB(20, 6, 20, 28),
          children: [
            Row(
              children: [
                const Glyph(Icons.language_rounded, size: 38),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                        'Thông tin chi tiết IP',
                        style: TextStyle(
                          fontSize: 19,
                          fontWeight: FontWeight.w900,
                        ),
                      ),
                      Text(
                        'Nguồn: IANA RDAP · 15 DNSBL · Tor/ASN',
                        style: const TextStyle(color: muted, fontSize: 12),
                      ),
                    ],
                  ),
                ),
                IconButton(
                  onPressed: () => Navigator.pop(ctx),
                  icon: const Icon(Icons.close_rounded),
                ),
              ],
            ),
            const Divider(height: 22),
            if (_loading)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 42),
                child: Column(
                  children: [
                    CircularProgressIndicator(),
                    SizedBox(height: 14),
                    Text(
                      'Đang đối chiếu trực tiếp 15 danh sách đen RBL, tọa độ & hệ thống mạng ASN…',
                      textAlign: TextAlign.center,
                      style: TextStyle(color: muted),
                    ),
                  ],
                ),
              )
            else if (_error != null)
              Padding(
                padding: const EdgeInsets.all(20),
                child: Text(
                  _error!,
                  style: const TextStyle(
                    color: Color(0xFFA83331),
                    fontWeight: FontWeight.w700,
                  ),
                ),
              )
            else if (_data case final Map<String, dynamic> d) ...[
              const Eyebrow('TỔNG QUAN'),
              const SizedBox(height: 8),
              Row(
                children: [
                  Expanded(child: _MiniBox('IP', '${d['ip']}')),
                  const SizedBox(width: 10),
                  Expanded(child: _MiniBox('PHIÊN BẢN', '${d['version']}')),
                ],
              ),
              const SizedBox(height: 10),
              _MiniBox(
                'ĐIỂM RỦI RO IP',
                '${d['risk_score']}/100',
                valueColor: ((d['risk_score'] as num?) ?? 0) >= 40
                    ? const Color(0xFFA83331)
                    : const Color(0xFF15803D),
              ),
              if (d['reverse_dns'] != null) ...[
                const SizedBox(height: 10),
                _MiniBox('REVERSE DNS (PTR)', '${d['reverse_dns']}'),
              ],
              const SizedBox(height: 18),
              const Eyebrow('DANH SÁCH ĐEN (DNSBL / RBL)'),
              const SizedBox(height: 8),
              Builder(
                builder: (_) {
                  final bl = (d['blacklists'] as Map?) ?? {};
                  final listed = ((bl['listed_count'] as num?) ?? 0).round();
                  final total = ((bl['total_sources'] as num?) ?? 0).round();
                  return Row(
                    children: [
                      Expanded(
                        child: Container(
                          padding: const EdgeInsets.symmetric(vertical: 14),
                          decoration: BoxDecoration(
                            color: listed > 0
                                ? const Color(0xFFFFEEF0)
                                : const Color(0xFFE3F6F0),
                            borderRadius: BorderRadius.circular(14),
                          ),
                          child: Column(
                            children: [
                              Text(
                                '$listed',
                                style: TextStyle(
                                  fontSize: 24,
                                  fontWeight: FontWeight.w900,
                                  color: listed > 0
                                      ? const Color(0xFFA83331)
                                      : teal,
                                ),
                              ),
                              const Text(
                                'Báo cáo',
                                style: TextStyle(fontSize: 12, color: muted),
                              ),
                            ],
                          ),
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Container(
                          padding: const EdgeInsets.symmetric(vertical: 14),
                          decoration: BoxDecoration(
                            color: Colors.white,
                            border: Border.all(color: edge),
                            borderRadius: BorderRadius.circular(14),
                          ),
                          child: Column(
                            children: [
                              Text(
                                '$total',
                                style: const TextStyle(
                                  fontSize: 24,
                                  fontWeight: FontWeight.w900,
                                ),
                              ),
                              const Text(
                                'Nguồn đối chiếu',
                                style: TextStyle(fontSize: 12, color: muted),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ],
                  );
                },
              ),
              const SizedBox(height: 18),
              const Eyebrow('VỊ TRÍ & MẠNG'),
              const SizedBox(height: 8),
              Builder(
                builder: (_) {
                  final loc = (d['location'] as Map?) ?? {};
                  return Column(
                    children: [
                      Row(
                        children: [
                          Expanded(
                            child: _MiniBox('QUỐC GIA', '${loc['country']}'),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: _MiniBox('KHU VỰC', '${loc['region']}'),
                          ),
                        ],
                      ),
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          Expanded(
                            child: _MiniBox('THÀNH PHỐ', '${loc['city']}'),
                          ),
                          const SizedBox(width: 10),
                          Expanded(child: _MiniBox('ISP', '${loc['isp']}')),
                        ],
                      ),
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          Expanded(
                            child: _MiniBox(
                              'DỊCH VỤ EDGE',
                              '${loc['edge_service']}',
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: _MiniBox('TỌA ĐỘ', '${loc['coordinates']}'),
                          ),
                        ],
                      ),
                    ],
                  );
                },
              ),
              const SizedBox(height: 18),
              const Eyebrow('HỆ THỐNG MẠNG (ASN & RDAP)'),
              const SizedBox(height: 8),
              Builder(
                builder: (_) {
                  final asn = (d['asn'] as Map?) ?? {};
                  return Column(
                    children: [
                      Row(
                        children: [
                          Expanded(
                            child: _MiniBox('MÃ MẠNG (ASN)', '${asn['asn']}'),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: _MiniBox('TÊN MẠNG', '${asn['name']}'),
                          ),
                        ],
                      ),
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          Expanded(
                            child: _MiniBox(
                              'TỔ CHỨC',
                              '${asn['organization']}',
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: _MiniBox('ROUTE (CIDR)', '${asn['route']}'),
                          ),
                        ],
                      ),
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          Expanded(child: _MiniBox('LOẠI', '${asn['type']}')),
                          const SizedBox(width: 10),
                          Expanded(
                            child: _MiniBox('DOMAIN', '${asn['domain']}'),
                          ),
                        ],
                      ),
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          Expanded(child: _MiniBox('RIR', '${asn['rir']}')),
                          const SizedBox(width: 10),
                          Expanded(
                            child: _MiniBox('NGÀY TẠO', '${asn['created_at']}'),
                          ),
                        ],
                      ),
                    ],
                  );
                },
              ),
              const SizedBox(height: 18),
              const Eyebrow('DỊCH VỤ ẨN DANH'),
              const SizedBox(height: 8),
              Builder(
                builder: (_) {
                  final an = (d['anonymity'] as Map?) ?? {};
                  return Column(
                    children: [
                      _AnonRow('Proxy', an['proxy'] == true),
                      _AnonRow('VPN', an['vpn'] == true),
                      _AnonRow('Tor Exit Node', an['tor'] == true),
                      _AnonRow('Web Proxy', an['web_proxy'] == true),
                      _AnonRow('Hosting / Datacenter', an['hosting'] == true),
                      _AnonRow('Relay / CDN', an['relay'] == true),
                      _AnonRow(
                        'Mạng di động (4G/5G)',
                        an['mobile_carrier'] == true,
                      ),
                    ],
                  );
                },
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _MiniBox extends StatelessWidget {
  const _MiniBox(this.label, this.value, {this.valueColor});
  final String label, value;
  final Color? valueColor;

  @override
  Widget build(BuildContext context) => Container(
    width: double.infinity,
    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
    decoration: BoxDecoration(
      color: Colors.white,
      borderRadius: BorderRadius.circular(12),
      border: Border.all(color: edge),
    ),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: const TextStyle(
            fontSize: 10.5,
            fontWeight: FontWeight.w800,
            color: muted,
          ),
        ),
        const SizedBox(height: 3),
        Text(
          value,
          style: TextStyle(
            fontSize: 14,
            fontWeight: FontWeight.w800,
            color: valueColor ?? ink,
          ),
        ),
      ],
    ),
  );
}

class _AnonRow extends StatelessWidget {
  const _AnonRow(this.label, this.active);
  final String label;
  final bool active;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 7),
    child: Container(
      padding: const EdgeInsets.symmetric(horizontal: 13, vertical: 10),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(11),
        border: Border.all(color: edge),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Row(
            children: [
              Icon(
                Icons.circle,
                size: 9,
                color: active
                    ? const Color(0xFFA83331)
                    : const Color(0xFF15803D),
              ),
              const SizedBox(width: 8),
              Text(label, style: const TextStyle(fontWeight: FontWeight.w700)),
            ],
          ),
          Text(
            active ? 'Có' : 'Không',
            style: TextStyle(
              fontWeight: FontWeight.w900,
              color: active ? const Color(0xFFA83331) : const Color(0xFF15803D),
            ),
          ),
        ],
      ),
    ),
  );
}

class _ScoreHeroCard extends StatelessWidget {
  const _ScoreHeroCard({
    required this.verdict,
    required this.score,
    required this.title,
    required this.aiMode,
    required this.aiHeadline,
    required this.aiExplanation,
    required this.initialHost,
    required this.finalHost,
    required this.domainChanged,
    required this.familyAlertSent,
    required this.checkedAt,
    required this.onShare,
    required this.onSpeak,
  });

  final String verdict,
      title,
      aiMode,
      aiHeadline,
      aiExplanation,
      initialHost,
      finalHost,
      checkedAt;
  final int score;
  final bool domainChanged, familyAlertSent;
  final VoidCallback onShare, onSpeak;

  @override
  Widget build(BuildContext context) {
    final glow = verdictGlow(verdict);
    final scoreInk = Color.lerp(verdictColor(verdict), ink, .25)!;
    const soft = Color(0xD9FFFFFF);
    final modeBadge = aiMode.contains('gemini')
        ? 'GEMINI MULTIMODAL AI · 12 NGUỒN'
        : 'PHÂN TÍCH ĐA TẦNG · 12 NGUỒN AN NINH';

    return GlowPanel(
      base: glow.base,
      glow: glow.glow,
      glow2: glow.glow2,
      borderRadius: BorderRadius.circular(28),
      padding: const EdgeInsets.fromLTRB(18, 18, 18, 16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Align(
            alignment: Alignment.centerLeft,
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
              decoration: glassDecoration(radius: 999, alpha: .1),
              child: Text(
                modeBadge,
                style: const TextStyle(
                  color: Color(0xE6FFFFFF),
                  fontSize: 10,
                  fontWeight: FontWeight.w800,
                  letterSpacing: .6,
                ),
              ),
            ),
          ),
          const SizedBox(height: 18),
          Row(
            crossAxisAlignment: CrossAxisAlignment.center,
            children: [
              _ScoreRing(score: score),
              const SizedBox(width: 16),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 10,
                        vertical: 5,
                      ),
                      decoration: BoxDecoration(
                        color: Colors.white,
                        borderRadius: BorderRadius.circular(999),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(verdictIcon(verdict), size: 14, color: scoreInk),
                          const SizedBox(width: 5),
                          Flexible(
                            child: Text(
                              switch (verdict) {
                                'high' => 'NGUY CƠ CAO',
                                'caution' => 'CẦN THẬN TRỌNG',
                                'no_signs' => 'CHƯA THẤY DẤU HIỆU',
                                _ => 'CHƯA ĐỦ THÔNG TIN',
                              },
                              style: TextStyle(
                                color: scoreInk,
                                fontSize: 11,
                                fontWeight: FontWeight.w800,
                                letterSpacing: .5,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 10),
                    Text(
                      'Điểm rủi ro: $score/100',
                      style: const TextStyle(
                        color: soft,
                        fontWeight: FontWeight.w700,
                        fontSize: 14,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          Semantics(
            header: true,
            child: Text(
              title,
              style: const TextStyle(
                color: Colors.white,
                fontSize: 22,
                height: 1.22,
                fontWeight: FontWeight.w800,
                letterSpacing: -.4,
              ),
            ),
          ),
          if (aiHeadline.isNotEmpty) ...[
            const SizedBox(height: 14),
            Text(
              aiHeadline,
              style: const TextStyle(
                color: Colors.white,
                fontWeight: FontWeight.w700,
                fontSize: 15.5,
                height: 1.4,
              ),
            ),
          ],
          if (aiExplanation.isNotEmpty) ...[
            const SizedBox(height: 6),
            Text(
              aiExplanation,
              style: const TextStyle(color: soft, height: 1.55, fontSize: 14),
            ),
          ],
          const SizedBox(height: 14),
          Container(
            padding: const EdgeInsets.all(14),
            decoration: glassDecoration(radius: 18, alpha: .1),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    const Icon(
                      Icons.link_rounded,
                      size: 16,
                      color: Color(0xCCFFFFFF),
                    ),
                    const SizedBox(width: 6),
                    Flexible(
                      child: Text(
                        domainChanged
                            ? 'MÁY CHỦ ĐÍCH SAU CHUYỂN HƯỚNG'
                            : 'MÁY CHỦ THỰC TẾ',
                        style: const TextStyle(
                          color: Color(0xB3FFFFFF),
                          fontSize: 10.5,
                          letterSpacing: 1.2,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                SelectableText(
                  finalHost,
                  textDirection: TextDirection.ltr,
                  style: const TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w800,
                    fontSize: 17,
                  ),
                ),
                if (domainChanged && initialHost.isNotEmpty) ...[
                  const SizedBox(height: 4),
                  Text(
                    'Chuyển hướng từ tên miền ban đầu: $initialHost',
                    style: const TextStyle(
                      color: soft,
                      fontSize: 12.5,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ],
              ],
            ),
          ),
          if (familyAlertSent) ...[
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
              decoration: BoxDecoration(
                color: const Color(0x33F43F5E),
                borderRadius: BorderRadius.circular(14),
                border: Border.all(color: const Color(0x66FB7185)),
              ),
              child: const Row(
                children: [
                  Icon(
                    Icons.notifications_active_rounded,
                    color: Color(0xFFFECDD3),
                    size: 18,
                  ),
                  SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      'Đã tự động gửi báo động ĐỎ về Phòng Bảo Vệ Gia Đình!',
                      style: TextStyle(
                        color: Colors.white,
                        fontWeight: FontWeight.w700,
                        fontSize: 12.5,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],
          const SizedBox(height: 14),
          Row(
            children: [
              Expanded(
                child: _HeroAction(
                  icon: Icons.volume_up_rounded,
                  label: 'Đọc loa',
                  onTap: onSpeak,
                  filled: true,
                  ink: glow.base,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _HeroAction(
                  icon: Icons.ios_share_rounded,
                  label: 'Chia sẻ',
                  onTap: onShare,
                  ink: glow.base,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Text(
            'Quét lúc $checkedAt',
            textAlign: TextAlign.center,
            style: const TextStyle(color: Color(0xA6FFFFFF), fontSize: 12),
          ),
        ],
      ),
    );
  }
}

/// White ring on a translucent track; the score sits in the middle.
class _ScoreRing extends StatelessWidget {
  const _ScoreRing({required this.score});
  final int score;

  @override
  Widget build(BuildContext context) => SizedBox.square(
    dimension: 104,
    child: Stack(
      alignment: Alignment.center,
      children: [
        Container(
          decoration: const BoxDecoration(
            shape: BoxShape.circle,
            color: Color(0x2E000000),
          ),
        ),
        SizedBox.square(
          dimension: 96,
          child: CircularProgressIndicator(
            value: score.clamp(4, 100) / 100.0,
            strokeWidth: 9,
            strokeCap: StrokeCap.round,
            backgroundColor: Colors.white.withValues(alpha: .16),
            valueColor: const AlwaysStoppedAnimation<Color>(Colors.white),
          ),
        ),
        Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              '$score',
              style: const TextStyle(
                color: Colors.white,
                fontSize: 32,
                fontWeight: FontWeight.w800,
                height: 1,
                letterSpacing: -.5,
              ),
            ),
            const SizedBox(height: 3),
            const Text(
              '/100 rủi ro',
              style: TextStyle(
                color: Color(0xCCFFFFFF),
                fontSize: 10.5,
                fontWeight: FontWeight.w600,
              ),
            ),
          ],
        ),
      ],
    ),
  );
}

class _HeroAction extends StatelessWidget {
  const _HeroAction({
    required this.icon,
    required this.label,
    required this.onTap,
    required this.ink,
    this.filled = false,
  });
  final IconData icon;
  final String label;
  final VoidCallback onTap;
  final Color ink;
  final bool filled;

  @override
  Widget build(BuildContext context) {
    final fg = filled ? ink : Colors.white;
    final shape = RoundedRectangleBorder(
      borderRadius: BorderRadius.circular(16),
      side: filled
          ? BorderSide.none
          : BorderSide(color: Colors.white.withValues(alpha: .2)),
    );
    return Material(
      color: filled ? Colors.white : Colors.white.withValues(alpha: .1),
      shape: shape,
      child: InkWell(
        customBorder: shape,
        onTap: onTap,
        child: ConstrainedBox(
          constraints: const BoxConstraints(minHeight: 50),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(icon, size: 19, color: fg),
              const SizedBox(width: 8),
              Flexible(
                child: Text(
                  label,
                  style: TextStyle(
                    color: fg,
                    fontWeight: FontWeight.w700,
                    fontSize: 14.5,
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _AiForensicDossierCard extends StatelessWidget {
  const _AiForensicDossierCard({
    required this.verdict,
    required this.score,
    required this.score10,
    required this.bullets,
    required this.fallbackExplanation,
    required this.checkedAt,
    required this.onSpeak,
  });

  final String verdict, fallbackExplanation, checkedAt;
  final int score, score10;
  final List<String> bullets;
  final VoidCallback onSpeak;

  @override
  Widget build(BuildContext context) {
    final color = verdictColor(verdict);
    final bannerLabel = switch (verdict) {
      'high' => 'Nguy cơ lừa đảo cao',
      'caution' => 'Cần thận trọng xác minh',
      'no_signs' => 'Có thể an toàn',
      _ => 'Cần kiểm tra thêm',
    };
    final items = bullets.isNotEmpty
        ? bullets
        : [if (fallbackExplanation.isNotEmpty) fallbackExplanation];

    return SurfaceCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              const Expanded(
                child: SectionTitle(
                  Icons.auto_awesome_rounded,
                  'Kết quả từ AI Lynveris',
                ),
              ),
              FilledButton.tonalIcon(
                onPressed: onSpeak,
                style: FilledButton.styleFrom(
                  minimumSize: const Size(38, 36),
                  padding: const EdgeInsets.symmetric(
                    horizontal: 11,
                    vertical: 6,
                  ),
                ),
                icon: const Icon(Icons.volume_up_rounded, size: 17),
                label: const Text(
                  'Nghe AI đọc',
                  style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w800),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Container(
            padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 14),
            decoration: BoxDecoration(
              color: color,
              borderRadius: BorderRadius.circular(14),
            ),
            child: Text(
              bannerLabel,
              textAlign: TextAlign.center,
              style: const TextStyle(
                color: Colors.white,
                fontSize: 18,
                fontWeight: FontWeight.w900,
              ),
            ),
          ),
          const SizedBox(height: 10),
          Wrap(
            crossAxisAlignment: WrapCrossAlignment.center,
            runSpacing: 4,
            children: [
              const Text(
                'Điểm rủi ro: ',
                style: TextStyle(
                  color: muted,
                  fontSize: 13.5,
                  fontWeight: FontWeight.w700,
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
                decoration: BoxDecoration(
                  color: color,
                  borderRadius: BorderRadius.circular(999),
                ),
                child: Text(
                  '$score10/10',
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 12.5,
                    fontWeight: FontWeight.w900,
                  ),
                ),
              ),
              const SizedBox(width: 8),
              Text(
                '($score/100 điểm chi tiết)',
                style: const TextStyle(
                  color: muted,
                  fontSize: 12.5,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          for (final b in items)
            Padding(
              padding: const EdgeInsets.only(bottom: 9),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: Container(
                      width: 6,
                      height: 6,
                      decoration: BoxDecoration(
                        color: color,
                        shape: BoxShape.circle,
                      ),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      b,
                      style: const TextStyle(
                        color: ink,
                        fontSize: 13.8,
                        height: 1.48,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          const Divider(height: 18),
          Text(
            'Cập nhật phân tích lúc $checkedAt · Tổng hợp 5 lớp Sandbox + 12 nguồn',
            style: const TextStyle(color: muted, fontSize: 11.8),
          ),
        ],
      ),
    );
  }
}

class _DomainHistoryCard extends StatelessWidget {
  const _DomainHistoryCard({required this.items});
  final List<Map> items;

  @override
  Widget build(BuildContext context) => SurfaceCard(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const SectionTitle(Icons.history_rounded, 'Lịch sử phân tích tên miền'),
        const SizedBox(height: 10),
        for (final h in items)
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: Container(
              padding: const EdgeInsets.all(11),
              decoration: BoxDecoration(
                color: paper,
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: edge),
              ),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 8,
                      vertical: 3,
                    ),
                    decoration: BoxDecoration(
                      color: verdictColor('${h['verdict'] ?? 'no_signs'}'),
                      borderRadius: BorderRadius.circular(999),
                    ),
                    child: Text(
                      '${h['risk_score_10'] ?? 1}/10',
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 11.5,
                        fontWeight: FontWeight.w900,
                      ),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          '${h['summary'] ?? ''}',
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w700,
                            height: 1.35,
                          ),
                        ),
                        const SizedBox(height: 3),
                        Text(
                          'Lúc ${formatTime(h['scanned_at'] as String?)}',
                          style: const TextStyle(color: muted, fontSize: 11.5),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
      ],
    ),
  );
}

/// Clean Static Screenshot Preview shown ONLY inside "Phân tích tiêu chuẩn".
class _StaticScreenshotCard extends StatelessWidget {
  const _StaticScreenshotCard({
    required this.shotBytes,
    required this.sandboxStatus,
    required this.sandboxDetail,
    required this.pageTitle,
    required this.blurByDefault,
    required this.onReveal,
  });

  final Uint8List? shotBytes;
  final String sandboxStatus, sandboxDetail, pageTitle;
  final bool blurByDefault;
  final VoidCallback onReveal;

  void _openZoomDialog(BuildContext context, Uint8List bytes) {
    showDialog<void>(
      context: context,
      builder: (ctx) => Dialog.fullscreen(
        backgroundColor: night,
        child: SafeArea(
          child: Column(
            children: [
              Padding(
                padding: const EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: 8,
                ),
                child: Row(
                  children: [
                    const Expanded(
                      child: Text(
                        'Ảnh chụp màn hình trang đích (Sandbox cô lập)',
                        style: TextStyle(
                          color: Colors.white,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                    ),
                    IconButton(
                      onPressed: () => Navigator.pop(ctx),
                      icon: const Icon(Icons.close, color: Colors.white),
                    ),
                  ],
                ),
              ),
              Expanded(
                child: InteractiveViewer(
                  minScale: 0.8,
                  maxScale: 4.0,
                  child: Center(child: Image.memory(bytes)),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) => SurfaceCard(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const SectionTitle(Icons.image_outlined, 'Ảnh chụp màn hình trang web'),
        const SizedBox(height: 6),
        Text(
          sandboxDetail.isNotEmpty ? sandboxDetail : 'Xem nhanh ảnh chụp trang đích mà không cần bấm mở đường link trên máy.',
          style: const TextStyle(color: muted, fontSize: 13.2, height: 1.45),
        ),
        if (pageTitle.isNotEmpty) ...[
          const SizedBox(height: 8),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            decoration: BoxDecoration(
              color: paper,
              borderRadius: BorderRadius.circular(12),
            ),
            child: Text(
              'Tiêu đề trang: $pageTitle',
              style: const TextStyle(
                fontWeight: FontWeight.w700,
                fontSize: 13.2,
              ),
            ),
          ),
        ],
        const SizedBox(height: 10),
        if (shotBytes != null)
          ClipRRect(
            borderRadius: BorderRadius.circular(16),
            child: DecoratedBox(
              decoration: BoxDecoration(
                border: Border.all(color: edge),
                borderRadius: BorderRadius.circular(16),
              ),
              child: Stack(
                alignment: Alignment.center,
                children: [
                  GestureDetector(
                    onTap: blurByDefault
                        ? onReveal
                        : () => _openZoomDialog(context, shotBytes!),
                    child: ImageFiltered(
                      imageFilter: blurByDefault
                          ? ImageFilter.blur(sigmaX: 14, sigmaY: 14)
                          : ImageFilter.blur(sigmaX: 0, sigmaY: 0),
                      child: Image.memory(
                        shotBytes!,
                        fit: BoxFit.cover,
                        width: double.infinity,
                      ),
                    ),
                  ),
                  if (blurByDefault)
                    Padding(
                      padding: const EdgeInsets.all(16),
                      child: FilledButton.icon(
                        onPressed: onReveal,
                        style: FilledButton.styleFrom(
                          backgroundColor: night.withValues(alpha: .88),
                        ),
                        icon: const Icon(
                          Icons.visibility_outlined,
                          color: Colors.white,
                        ),
                        label: const Text('Chạm để xem ảnh chụp an toàn'),
                      ),
                    )
                  else
                    Positioned(
                      right: 10,
                      bottom: 10,
                      child: DecoratedBox(
                        decoration: BoxDecoration(
                          color: night.withValues(alpha: .78),
                          borderRadius: BorderRadius.circular(999),
                        ),
                        child: const Padding(
                          padding: EdgeInsets.symmetric(
                            horizontal: 10,
                            vertical: 5,
                          ),
                          child: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Icon(
                                Icons.zoom_in_rounded,
                                color: Colors.white,
                                size: 15,
                              ),
                              SizedBox(width: 4),
                              Text(
                                'Chạm để phóng to',
                                style: TextStyle(
                                  color: Colors.white,
                                  fontSize: 11,
                                  fontWeight: FontWeight.w700,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                ],
              ),
            ),
          )
        else
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: paper,
              borderRadius: BorderRadius.circular(14),
            ),
            child: Row(
              children: [
                const Icon(Icons.desktop_access_disabled_rounded, color: muted),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    sandboxStatus == 'disabled'
                        ? 'Bạn đang tắt chế độ chụp màn hình Sandbox.'
                        : 'Trang web không trả về giao diện đồ họa hoặc tên miền không còn hoạt động.',
                    style: const TextStyle(color: muted, height: 1.4),
                  ),
                ),
              ],
            ),
          ),
      ],
    ),
  );
}

/// Real-Time 25-FPS WebSocket Remote Browser Isolation (RBI) Live Stream shown ONLY inside "Phân tích AI".
class _LiveVideoRecordingCard extends StatefulWidget {
  const _LiveVideoRecordingCard({
    required this.targetUrl,
    this.store,
    required this.mobileFrames,
    required this.desktopFrames,
    this.fallbackMobileShot,
    this.fallbackDesktopShot,
    this.renderTimeMs = 0,
    this.cloakingDetected = false,
    required this.sandboxStatus,
    required this.pageTitle,
    required this.blurByDefault,
    required this.onReveal,
  });

  final String targetUrl;
  final AppStore? store;
  final List<Map> mobileFrames;
  final List<Map> desktopFrames;
  final Uint8List? fallbackMobileShot;
  final Uint8List? fallbackDesktopShot;
  final int renderTimeMs;
  final bool cloakingDetected;
  final String sandboxStatus, pageTitle;
  final bool blurByDefault;
  final VoidCallback onReveal;

  @override
  State<_LiveVideoRecordingCard> createState() =>
      _LiveVideoRecordingCardState();
}

class _LiveVideoRecordingCardState extends State<_LiveVideoRecordingCard> {
  int _deviceMode = 0; // 0: Điện thoại, 1: Máy tính
  LiveSandboxSocket? _socket;
  StreamSubscription<String>? _sub;
  Uint8List? _liveFrameBytes;
  String _liveStatus = 'connecting';
  String _liveCaption =
      'Đang kết nối luồng truyền hình trực tiếp tới trình duyệt Sandbox…';
  String _liveUrl = '';
  int _receivedFrames = 0;

  bool get _canStreamLive {
    final s = widget.store;
    if (s == null || s.storage is! DeviceStorage) return false;
    final base = s.apiBase.trim();
    return base.startsWith('http://') || base.startsWith('https://');
  }

  @override
  void initState() {
    super.initState();
    _liveUrl = widget.targetUrl;
    if (_canStreamLive && widget.targetUrl.startsWith('http')) {
      unawaited(_connectLiveRbi());
    } else {
      _liveStatus = 'fallback';
      _liveCaption = 'Phiên xem trước từ trình duyệt Sandbox cô lập';
    }
  }

  @override
  void dispose() {
    unawaited(_closeSocket());
    super.dispose();
  }

  Future<void> _closeSocket() async {
    final sub = _sub;
    final sock = _socket;
    _sub = null;
    _socket = null;
    await sub?.cancel();
    await sock?.close();
  }

  String _buildWsUrl() {
    final base = widget.store!.apiBase.trim().replaceAll(RegExp(r'/+$'), '');
    final wsBase = base.startsWith('https://')
        ? 'wss://${base.substring(8)}'
        : 'ws://${base.substring(7)}';
    final dev = _deviceMode == 1 ? 'desktop' : 'mobile';
    final uri = Uri.parse('$wsBase/v2/ws/live-sandbox')
        .replace(queryParameters: {'url': widget.targetUrl, 'device': dev});
    return uri.toString();
  }

  Future<void> _connectLiveRbi() async {
    await _closeSocket();
    if (!mounted) return;
    setState(() {
      _liveStatus = 'connecting';
      _liveCaption =
          'Đang mở trực tiếp trang web trên trình duyệt Sandbox máy chủ…';
    });
    try {
      final sock = await openLiveSandboxSocket(_buildWsUrl());
      if (sock == null || !mounted) {
        if (mounted) setState(() => _liveStatus = 'fallback');
        return;
      }
      _socket = sock;
      _sub = sock.messages.listen(
        (raw) {
          if (!mounted) return;
          try {
            final msg = jsonDecode(raw) as Map<String, dynamic>;
            final type = msg['type'] as String?;
            if (type == 'frame') {
              final b64 = (msg['b64'] as String?) ?? '';
              if (b64.isNotEmpty) {
                final bytes = base64Decode(b64);
                setState(() {
                  _liveFrameBytes = bytes;
                  _liveStatus = 'live';
                  _receivedFrames++;
                  final u = (msg['url'] as String?) ?? '';
                  if (u.isNotEmpty) _liveUrl = u;
                });
              }
            } else if (type == 'status') {
              setState(() {
                _liveStatus = (msg['status'] as String?) ?? 'live';
                _liveCaption = (msg['caption'] as String?) ?? _liveCaption;
                final u = (msg['url'] as String?) ?? '';
                if (u.isNotEmpty) _liveUrl = u;
              });
            } else if (type == 'closed') {
              setState(() {
                _liveStatus = 'closed';
                _liveCaption = (msg['caption'] as String?) ?? 'Phiên truyền hình trực tiếp đã tạm nghỉ. Bấm Mở lại Live để xem tiếp.';
              });
            } else if (type == 'error') {
              setState(() {
                _liveStatus = 'error';
                _liveCaption =
                    (msg['detail'] as String?) ??
                    'Không mở trực tiếp được trang này.';
              });
            }
          } catch (_) {}
        },
        onDone: () {
          if (mounted && _liveStatus == 'live') {
            setState(() {
              _liveStatus = 'closed';
              _liveCaption = 'Phiên trực tiếp đã đóng tự động. Bấm Mở lại Live để xem tiếp.';
            });
          }
        },
      );
    } catch (_) {
      if (mounted) {
        setState(() {
          _liveStatus = 'fallback';
          _liveCaption = 'Chưa kết nối được luồng WebSocket trực tiếp · Đang hiển thị ảnh Sandbox.';
        });
      }
    }
  }

  void _sendCmd(Map<String, dynamic> cmd) {
    final sock = _socket;
    if (sock == null || _liveStatus != 'live') {
      if (_canStreamLive &&
          (_liveStatus == 'closed' || _liveStatus == 'error')) {
        unawaited(_connectLiveRbi());
      }
      return;
    }
    sock.sendJson(jsonEncode(cmd));
  }

  void _switchDevice(int newMode) {
    if (_deviceMode == newMode) return;
    setState(() => _deviceMode = newMode);
    if (_socket != null && _liveStatus == 'live') {
      _sendCmd({
        'action': 'device',
        'mode': newMode == 1 ? 'desktop' : 'mobile',
      });
    } else if (_canStreamLive) {
      unawaited(_connectLiveRbi());
    }
  }

  @override
  Widget build(BuildContext context) {
    final displayBytes =
        _liveFrameBytes ??
        (_deviceMode == 1
            ? (widget.fallbackDesktopShot ?? widget.fallbackMobileShot)
            : (widget.fallbackMobileShot ?? widget.fallbackDesktopShot));
    final isStreaming = _liveStatus == 'live';
    final isConnecting = _liveStatus == 'connecting';

    return SurfaceCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              const Expanded(
                child: SectionTitle(
                  Icons.videocam_rounded,
                  'Ghi hình trực tiếp',
                ),
              ),
              Container(
                padding: const EdgeInsets.all(3),
                decoration: BoxDecoration(
                  color: const Color(0xFFE8EEF7),
                  borderRadius: BorderRadius.circular(11),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    _MiniDeviceBtn(
                      icon: Icons.desktop_windows_rounded,
                      selected: _deviceMode == 1,
                      tooltip: 'Khung hình Máy tính',
                      onTap: () => _switchDevice(1),
                    ),
                    _MiniDeviceBtn(
                      icon: Icons.smartphone_rounded,
                      selected: _deviceMode == 0,
                      tooltip: 'Khung hình Điện thoại',
                      onTap: () => _switchDevice(0),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
            decoration: BoxDecoration(
              color: const Color(0xFFF1F5F9),
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: edge),
            ),
            child: Row(
              children: [
                Icon(
                  Icons.lock_outline_rounded,
                  size: 14,
                  color: isStreaming ? teal : muted,
                ),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    _liveUrl.isNotEmpty ? _liveUrl : widget.targetUrl,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    textDirection: TextDirection.ltr,
                    style: const TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w700,
                      color: ink,
                    ),
                  ),
                ),
                if (isStreaming)
                  Text(
                    'LIVE #$_receivedFrames',
                    style: const TextStyle(
                      color: Color(0xFFDC2626),
                      fontSize: 10.5,
                      fontWeight: FontWeight.w900,
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 10),
          if (displayBytes != null) ...[
            ClipRRect(
              borderRadius: BorderRadius.circular(16),
              child: DecoratedBox(
                decoration: BoxDecoration(
                  color: night,
                  border: Border.all(
                    color: isStreaming
                        ? const Color(0xFFEF4444).withValues(alpha: .45)
                        : edge,
                    width: isStreaming ? 1.5 : 1,
                  ),
                  borderRadius: BorderRadius.circular(16),
                ),
                child: Stack(
                  alignment: Alignment.center,
                  children: [
                    LayoutBuilder(
                      builder: (ctx, _) => GestureDetector(
                        onTapUp: widget.blurByDefault
                            ? (_) => widget.onReveal()
                            : (details) {
                                final renderBox =
                                    ctx.findRenderObject() as RenderBox?;
                                if (renderBox == null) return;
                                final sz = renderBox.size;
                                if (sz.width <= 0 || sz.height <= 0) return;
                                final nx = (details.localPosition.dx / sz.width)
                                    .clamp(0.0, 1.0);
                                final ny =
                                    (details.localPosition.dy / sz.height)
                                        .clamp(0.0, 1.0);
                                _sendCmd({'action': 'tap', 'nx': nx, 'ny': ny});
                              },
                        child: ImageFiltered(
                          imageFilter: widget.blurByDefault
                              ? ImageFilter.blur(sigmaX: 14, sigmaY: 14)
                              : ImageFilter.blur(sigmaX: 0, sigmaY: 0),
                          child: Image.memory(
                            displayBytes,
                            gaplessPlayback: true,
                            fit: BoxFit.cover,
                            width: double.infinity,
                          ),
                        ),
                      ),
                    ),
                    Positioned(
                      top: 10,
                      left: 10,
                      child: Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 9,
                          vertical: 4.5,
                        ),
                        decoration: BoxDecoration(
                          color: isStreaming
                              ? const Color(0xFFDC2626)
                              : Colors.black.withValues(alpha: .72),
                          borderRadius: BorderRadius.circular(999),
                        ),
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            if (isConnecting)
                              const SizedBox(
                                width: 10,
                                height: 10,
                                child: CircularProgressIndicator(
                                  strokeWidth: 1.8,
                                  color: Colors.white,
                                ),
                              )
                            else
                              Icon(
                                Icons.circle,
                                size: 8,
                                color: isStreaming
                                    ? Colors.white
                                    : const Color(0xFF38BDF8),
                              ),
                            const SizedBox(width: 5),
                            Text(
                              isStreaming
                                  ? 'TRỰC TIẾP · SANDBOX CÔ LẬP'
                                  : isConnecting
                                  ? 'ĐANG MỞ TRỰC TIẾP…'
                                  : 'CHỜ KẾT NỐI LẠI',
                              style: const TextStyle(
                                color: Colors.white,
                                fontSize: 10,
                                fontWeight: FontWeight.w900,
                                letterSpacing: .4,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                    if (widget.blurByDefault)
                      Padding(
                        padding: const EdgeInsets.all(16),
                        child: FilledButton.icon(
                          onPressed: widget.onReveal,
                          style: FilledButton.styleFrom(
                            backgroundColor: night.withValues(alpha: .9),
                          ),
                          icon: const Icon(
                            Icons.visibility_outlined,
                            color: Colors.white,
                          ),
                          label: const Text(
                            'Chạm để xem truyền hình trực tiếp an toàn',
                          ),
                        ),
                      )
                    else
                      Positioned(
                        left: 0,
                        right: 0,
                        bottom: 0,
                        child: Container(
                          padding: const EdgeInsets.fromLTRB(12, 18, 12, 9),
                          decoration: BoxDecoration(
                            gradient: LinearGradient(
                              begin: Alignment.topCenter,
                              end: Alignment.bottomCenter,
                              colors: [
                                Colors.transparent,
                                Colors.black.withValues(alpha: .82),
                              ],
                            ),
                          ),
                          child: Text(
                            _liveCaption,
                            style: const TextStyle(
                              color: Colors.white,
                              fontSize: 11.8,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ),
                      ),
                  ],
                ),
              ),
            ),
            if (_canStreamLive && !widget.blurByDefault) ...[
              const SizedBox(height: 9),
              Wrap(
                spacing: 6,
                runSpacing: 6,
                alignment: WrapAlignment.spaceBetween,
                children: [
                  OutlinedButton.icon(
                    onPressed: () => _sendCmd({'action': 'scroll', 'dy': -360}),
                    style: OutlinedButton.styleFrom(
                      minimumSize: const Size(40, 38),
                      padding: const EdgeInsets.symmetric(horizontal: 10),
                    ),
                    icon: const Icon(Icons.keyboard_arrow_up_rounded, size: 18),
                    label: const Text(
                      'Cuộn lên',
                      style: TextStyle(fontSize: 12.5),
                    ),
                  ),
                  OutlinedButton.icon(
                    onPressed: () => _sendCmd({'action': 'scroll', 'dy': 360}),
                    style: OutlinedButton.styleFrom(
                      minimumSize: const Size(40, 38),
                      padding: const EdgeInsets.symmetric(horizontal: 10),
                    ),
                    icon: const Icon(
                      Icons.keyboard_arrow_down_rounded,
                      size: 18,
                    ),
                    label: const Text(
                      'Cuộn xuống',
                      style: TextStyle(fontSize: 12.5),
                    ),
                  ),
                  FilledButton.tonalIcon(
                    onPressed:
                        (_liveStatus == 'closed' || _liveStatus == 'error')
                        ? _connectLiveRbi
                        : () => _sendCmd({'action': 'auto_patrol'}),
                    style: FilledButton.styleFrom(
                      minimumSize: const Size(40, 38),
                      padding: const EdgeInsets.symmetric(horizontal: 11),
                    ),
                    icon: Icon(
                      (_liveStatus == 'closed' || _liveStatus == 'error')
                          ? Icons.refresh_rounded
                          : Icons.smart_toy_outlined,
                      size: 16,
                    ),
                    label: Text(
                      (_liveStatus == 'closed' || _liveStatus == 'error')
                          ? 'Mở lại Live'
                          : 'Tự cuộn trang',
                      style: const TextStyle(
                        fontSize: 12.5,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                  ),
                ],
              ),
            ],
          ] else
            Container(
              padding: const EdgeInsets.all(18),
              decoration: BoxDecoration(
                color: paper,
                borderRadius: BorderRadius.circular(14),
              ),
              child: Row(
                children: [
                  if (isConnecting)
                    const SizedBox(
                      width: 20,
                      height: 20,
                      child: CircularProgressIndicator(strokeWidth: 2.2),
                    )
                  else
                    const Icon(Icons.videocam_off_outlined, color: muted),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Text(
                      isConnecting
                          ? 'Đang mở luồng truyền hình trực tiếp tới trang đích trong Sandbox…'
                          : _liveCaption,
                      style: const TextStyle(color: muted, height: 1.4),
                    ),
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }
}

class _MiniDeviceBtn extends StatelessWidget {
  const _MiniDeviceBtn({
    required this.icon,
    required this.selected,
    required this.tooltip,
    required this.onTap,
  });

  final IconData icon;
  final bool selected;
  final String tooltip;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => Tooltip(
    message: tooltip,
    child: GestureDetector(
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
        decoration: BoxDecoration(
          color: selected ? Colors.white : Colors.transparent,
          borderRadius: BorderRadius.circular(8),
          boxShadow: selected
              ? const [
                  BoxShadow(
                    color: Color(0x140F172A),
                    blurRadius: 4,
                    offset: Offset(0, 1),
                  ),
                ]
              : null,
        ),
        child: Icon(icon, size: 16, color: selected ? brandBlue : muted),
      ),
    ),
  );
}

class _RedirectChainCard extends StatelessWidget {
  const _RedirectChainCard({
    required this.initialUrl,
    required this.finalUrl,
    required this.redirectCount,
    required this.domainChanged,
    required this.verifiedBrand,
    required this.hops,
  });

  final String initialUrl, finalUrl;
  final int redirectCount;
  final bool domainChanged;
  final Map? verifiedBrand;
  final List<Map> hops;

  @override
  Widget build(BuildContext context) {
    return SurfaceCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          SectionTitle(
            Icons.alt_route_rounded,
            redirectCount > 0
                ? 'Chuỗi chuyển hướng ($redirectCount bước)'
                : 'Đường dẫn trực tiếp (Không chuyển hướng)',
          ),
          const SizedBox(height: 10),
          if (verifiedBrand != null)
            Container(
              margin: const EdgeInsets.only(bottom: 10),
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: const Color(0xFFE3F6F0),
                borderRadius: BorderRadius.circular(14),
              ),
              child: Row(
                children: [
                  const Icon(Icons.verified_rounded, color: teal),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      'Xác thực đích đến chính chủ: ${verifiedBrand!['name']} (${verifiedBrand!['matched_domain']})',
                      style: const TextStyle(
                        color: teal,
                        fontWeight: FontWeight.w800,
                        height: 1.4,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          if (hops.isEmpty)
            SelectableText(
              finalUrl,
              textDirection: TextDirection.ltr,
              style: const TextStyle(fontWeight: FontWeight.w600),
            )
          else
            for (var i = 0; i < hops.length; i++)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: DecoratedBox(
                  decoration: BoxDecoration(
                    color: i == hops.length - 1
                        ? const Color(0xFFEFF6FF)
                        : paper,
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(
                      color: i == hops.length - 1
                          ? teal.withValues(alpha: .35)
                          : edge,
                    ),
                  ),
                  child: Padding(
                    padding: const EdgeInsets.all(10),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          i == hops.length - 1
                              ? 'ĐÍCH CUỐI CÙNG · ${hops[i]['hostname']}'
                              : 'BƯỚC ${hops[i]['step']} (${hops[i]['kind']}) · ${hops[i]['hostname']}',
                          style: TextStyle(
                            fontSize: 11.5,
                            fontWeight: FontWeight.w800,
                            color: i == hops.length - 1 ? teal : muted,
                          ),
                        ),
                        const SizedBox(height: 3),
                        Text(
                          '${hops[i]['url']}',
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          textDirection: TextDirection.ltr,
                          style: const TextStyle(fontSize: 13),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
        ],
      ),
    );
  }
}

class _ReasonsCard extends StatelessWidget {
  const _ReasonsCard({required this.reasons});
  final List<Map> reasons;

  @override
  Widget build(BuildContext context) {
    return SurfaceCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SectionTitle(
            Icons.analytics_outlined,
            'Bằng chứng phân tích 5 lớp',
          ),
          const SizedBox(height: 10),
          for (final item in reasons)
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: _ReasonTile(item: item),
            ),
        ],
      ),
    );
  }
}

class _ReasonTile extends StatelessWidget {
  const _ReasonTile({required this.item});
  final Map item;

  @override
  Widget build(BuildContext context) {
    final level = (item['level'] as String?) ?? 'info';
    final (bg, fg, icon) = switch (level) {
      'danger' => (
        const Color(0xFFFFEEF0),
        const Color(0xFFA83331),
        Icons.gpp_bad_rounded,
      ),
      'warning' => (
        const Color(0xFFFFF6E5),
        const Color(0xFF885B12),
        Icons.warning_amber_rounded,
      ),
      'safe' => (const Color(0xFFE6F7F2), teal, Icons.verified_user_outlined),
      _ => (paper, muted, Icons.info_outline_rounded),
    };
    return DecoratedBox(
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(14),
      ),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(icon, color: fg, size: 22),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    '${item['title'] ?? ''}',
                    style: TextStyle(
                      color: fg,
                      fontWeight: FontWeight.w800,
                      height: 1.35,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    '${item['detail'] ?? ''}',
                    style: const TextStyle(
                      color: ink,
                      fontSize: 13.5,
                      height: 1.45,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _KvRow extends StatelessWidget {
  const _KvRow(this.label, this.value);
  final String label, value;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 10),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: const TextStyle(
            color: muted,
            fontSize: 12,
            fontWeight: FontWeight.w700,
          ),
        ),
        const SizedBox(height: 2),
        Text(
          value,
          style: const TextStyle(fontWeight: FontWeight.w600, height: 1.4),
        ),
      ],
    ),
  );
}

/// Lets the user say the verdict was wrong. Admin-approved answers become
/// labelled data for the next model training (they do not change this result).
class _ResultFeedbackCard extends StatefulWidget {
  const _ResultFeedbackCard({
    required this.api,
    required this.store,
    required this.url,
    required this.verdict,
    required this.score,
  });

  final ApiClient api;
  final AppStore store;
  final String url, verdict;
  final int score;

  @override
  State<_ResultFeedbackCard> createState() => _ResultFeedbackCardState();
}

class _ResultFeedbackCardState extends State<_ResultFeedbackCard> {
  bool _sending = false;
  bool _sent = false;

  bool get _flagged => widget.verdict == 'high' || widget.verdict == 'caution';

  Future<void> _send() async {
    final userSaysSafe = _flagged;
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Báo kết quả sai?'),
        content: Text(
          userSaysSafe
              ? 'Bạn chắc chắn trang này an toàn? Đường link sẽ được gửi cho quản trị viên xem xét. '
                    'Nếu đúng, Lynveris dùng nó để học và bớt báo nhầm.'
              : 'Bạn biết chắc trang này lừa đảo? Đường link sẽ được gửi cho quản trị viên xem xét. '
                    'Nếu đúng, Lynveris dùng nó để học và nhận ra các trang tương tự.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Hủy'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Gửi'),
          ),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    setState(() => _sending = true);
    try {
      await widget.api.submitUrlFeedback(
        store: widget.store,
        url: widget.url,
        userSaysSafe: userSaysSafe,
        shownVerdict: widget.verdict,
        shownScore: widget.score,
      );
      if (!mounted) return;
      setState(() => _sent = true);
    } on ApiFailure catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(e.message)));
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  @override
  Widget build(BuildContext context) => SurfaceCard(
    padding: const EdgeInsets.all(16),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const SectionTitle(Icons.school_outlined, 'Kết quả này có đúng không?'),
        const SizedBox(height: 8),
        Text(
          _sent ? 'Cảm ơn bạn! Phản hồi đã được gửi để quản trị viên xem xét.' : 'Phản hồi của bạn giúp mô hình học máy của Lynveris chính xác hơn sau mỗi lần huấn luyện.',
          style: const TextStyle(color: muted, height: 1.45),
        ),
        if (!_sent && widget.url.startsWith('http')) ...[
          const SizedBox(height: 12),
          OutlinedButton.icon(
            onPressed: _sending ? null : _send,
            icon: Icon(
              _flagged
                  ? Icons.thumb_up_alt_outlined
                  : Icons.report_gmailerrorred_outlined,
            ),
            label: Text(
              _sending
                  ? 'Đang gửi...'
                  : _flagged
                  ? 'Báo nhầm: trang này an toàn'
                  : 'Bỏ sót: trang này lừa đảo',
            ),
          ),
        ],
      ],
    ),
  );
}
