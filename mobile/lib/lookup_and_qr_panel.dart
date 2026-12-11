import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import 'api.dart';
import 'deep_result_view.dart';
import 'store.dart';
import 'visuals.dart';

class EntityLookupSection extends StatefulWidget {
  const EntityLookupSection({
    super.key,
    required this.store,
    required this.api,
    required this.onReportTarget,
  });

  final AppStore store;
  final ApiClient api;
  final void Function(String targetType, String targetValue) onReportTarget;

  @override
  State<EntityLookupSection> createState() => _EntityLookupSectionState();
}

class _EntityLookupSectionState extends State<EntityLookupSection> {
  String _type = 'bank';
  final _queryCtrl = TextEditingController();
  bool _loading = false;
  String? _error;
  Map<String, dynamic>? _result;

  @override
  void dispose() {
    _queryCtrl.dispose();
    super.dispose();
  }

  Future<void> _runLookup() async {
    final q = _queryCtrl.text.trim();
    if (q.isEmpty) {
      setState(() => _error = 'Hãy nhập thông tin cần tra cứu.');
      return;
    }
    FocusScope.of(context).unfocus();
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await widget.api.lookupEntity(
        store: widget.store,
        targetType: _type,
        query: q,
      );
      if (mounted) setState(() => _result = res);
    } on ApiFailure catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final hint = switch (_type) {
      'bank' => 'Nhập số tài khoản ngân hàng (VD: 109876543210)',
      'phone' => 'Nhập số điện thoại nghi ngờ (VD: 0949000113)',
      _ => 'Nhập link Facebook / Zalo / Telegram...',
    };

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SurfaceCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const SectionTitle(
                Icons.account_balance_outlined,
                'Tra cứu Uy tín / Cảnh báo Lừa đảo',
              ),
              const SizedBox(height: 10),
              ModernPillTabs(
                selectedIndex: _type == 'bank'
                    ? 0
                    : _type == 'phone'
                    ? 1
                    : 2,
                onChanged: (idx) => setState(() {
                  _type = switch (idx) {
                    0 => 'bank',
                    1 => 'phone',
                    _ => 'social',
                  };
                  _result = null;
                  _error = null;
                }),
                items: const [
                  ModernPillItem(
                    label: 'STK Ngân hàng',
                    icon: Icons.account_balance_rounded,
                  ),
                  ModernPillItem(
                    label: 'Số điện thoại',
                    icon: Icons.phone_android_rounded,
                  ),
                  ModernPillItem(
                    label: 'Mạng xã hội',
                    icon: Icons.language_rounded,
                  ),
                ],
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _queryCtrl,
                keyboardType: _type == 'social'
                    ? TextInputType.url
                    : TextInputType.text,
                decoration: InputDecoration(
                  hintText: hint,
                  suffixIcon: IconButton(
                    icon: const Icon(Icons.clear_rounded),
                    onPressed: () {
                      _queryCtrl.clear();
                      setState(() {
                        _result = null;
                        _error = null;
                      });
                    },
                  ),
                ),
                onSubmitted: (_) => _runLookup(),
              ),
              if (_error != null) ...[
                const SizedBox(height: 8),
                Text(
                  _error!,
                  style: const TextStyle(
                    color: Color(0xFFA83331),
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ],
              const SizedBox(height: 12),
              PrimaryGradientButton(
                onPressed: _loading ? null : _runLookup,
                icon: _loading
                    ? const SizedBox.square(
                        dimension: 18,
                        child: CircularProgressIndicator(
                          strokeWidth: 2,
                          color: Colors.white,
                        ),
                      )
                    : const Icon(Icons.search_rounded),
                label: _loading ? 'Đang tra cứu…' : 'Kiểm tra hồ sơ cảnh báo',
              ),
            ],
          ),
        ),
        if (_result case final Map<String, dynamic> data) ...[
          const SizedBox(height: 14),
          _LookupResultCard(
            data: data,
            onReport: () =>
                widget.onReportTarget(_type, _queryCtrl.text.trim()),
          ),
        ],
      ],
    );
  }
}

class _LookupResultCard extends StatelessWidget {
  const _LookupResultCard({required this.data, required this.onReport});
  final Map<String, dynamic> data;
  final VoidCallback onReport;

  @override
  Widget build(BuildContext context) {
    final level = (data['risk_level'] as String?) ?? 'no_record';
    final verdictKey = level == 'high'
        ? 'high'
        : level == 'caution'
        ? 'caution'
        : 'no_signs';
    final color = verdictColor(verdictKey);
    final reports = (data['reports'] as List? ?? const [])
        .whereType<Map>()
        .toList();
    final totalLoss = (data['total_loss_vnd'] as num?) ?? 0;

    return SurfaceCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Glyph(verdictIcon(verdictKey), color: color),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      level == 'high'
                          ? 'CẢNH BÁO LỪA ĐẢO!'
                          : level == 'caution'
                          ? 'ĐANG CÓ ĐƠN CHỜ DUYỆT'
                          : 'Chưa có đơn tố cáo',
                      style: TextStyle(
                        color: color,
                        fontWeight: FontWeight.w900,
                        fontSize: 18,
                      ),
                    ),
                    Text(
                      'Điểm rủi ro: ${data['risk_score']}/100',
                      style: const TextStyle(color: muted, fontSize: 13),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Text(
            '${data['summary'] ?? ''}',
            style: const TextStyle(height: 1.45, fontWeight: FontWeight.w600),
          ),
          if (reports.isNotEmpty) ...[
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: const Color(0xFFFFEEF0),
                borderRadius: BorderRadius.circular(12),
              ),
              child: Text(
                'Số vụ tố cáo: ${data['approved_reports_count']} · '
                'Lượt xác nhận: ${data['total_confirmations']} · '
                'Tổng thiệt hại khai báo: ${formatVnd(totalLoss)}',
                style: const TextStyle(
                  color: Color(0xFFA83331),
                  fontWeight: FontWeight.w800,
                  fontSize: 13,
                ),
              ),
            ),
            const SizedBox(height: 12),
            for (final rep in reports)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: DecoratedBox(
                  decoration: BoxDecoration(
                    color: paper,
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(color: edge),
                  ),
                  child: Padding(
                    padding: const EdgeInsets.all(12),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          '${rep['title']}',
                          style: const TextStyle(fontWeight: FontWeight.w800),
                        ),
                        if (rep['bank_name'] != null)
                          Padding(
                            padding: const EdgeInsets.only(top: 3),
                            child: Text(
                              'Ngân hàng: ${rep['bank_name']}'
                              '${rep['account_holder'] != null ? ' · Chủ TK: ${rep['account_holder']}' : ''}',
                              style: const TextStyle(
                                color: teal,
                                fontWeight: FontWeight.w700,
                                fontSize: 13,
                              ),
                            ),
                          ),
                        const SizedBox(height: 5),
                        Text(
                          '${rep['description']}',
                          style: const TextStyle(
                            color: muted,
                            fontSize: 13.5,
                            height: 1.4,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
          ],
          const SizedBox(height: 8),
          OutlinedButton.icon(
            onPressed: onReport,
            icon: const Icon(Icons.report_problem_outlined),
            label: const Text('Gửi tố cáo bổ sung cho thông tin này'),
          ),
        ],
      ),
    );
  }
}

class ImageAndVietQrSection extends StatefulWidget {
  const ImageAndVietQrSection({
    super.key,
    required this.store,
    required this.api,
    required this.onScanExtractedUrl,
  });

  final AppStore store;
  final ApiClient api;
  final ValueChanged<String> onScanExtractedUrl;

  @override
  State<ImageAndVietQrSection> createState() => _ImageAndVietQrSectionState();
}

class _ImageAndVietQrSectionState extends State<ImageAndVietQrSection> {
  final _picker = ImagePicker();
  final _noteCtrl = TextEditingController();
  Uint8List? _selectedBytes;
  String _filename = '';
  bool _analyzing = false;
  String? _error;
  Map<String, dynamic>? _result;

  @override
  void dispose() {
    _noteCtrl.dispose();
    super.dispose();
  }

  Future<void> _pickAndAnalyze() async {
    try {
      final file = await _picker.pickImage(
        source: ImageSource.gallery,
        maxWidth: 1600,
        imageQuality: 85,
      );
      if (file == null) return;
      final bytes = await file.readAsBytes();
      setState(() {
        _selectedBytes = bytes;
        _filename = file.name;
        _error = null;
        _result = null;
      });
      await _runAnalysis();
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'Chưa chọn được ảnh từ thư viện thiết bị.');
      }
    }
  }

  Future<void> _runAnalysis() async {
    final bytes = _selectedBytes;
    if (bytes == null) return;
    setState(() {
      _analyzing = true;
      _error = null;
    });
    try {
      final res = await widget.api.analyzeImage(
        store: widget.store,
        bytes: bytes,
        filename: _filename.isEmpty ? 'screenshot.jpg' : _filename,
        note: _noteCtrl.text.trim(),
      );
      if (mounted) setState(() => _result = res);
    } on ApiFailure catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _analyzing = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SurfaceCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const SectionTitle(
                Icons.qr_code_scanner_rounded,
                'Quét Ảnh Tin Nhắn & Giải Mã VietQR',
              ),
              const SizedBox(height: 8),
              const Text(
                'Tự động bóc tách Ngân hàng + Số tài khoản từ ảnh mã QR chuyển khoản (chuẩn NAPAS VietQR), mã QR đường link hoặc ảnh chụp đoạn chat lừa đảo.',
                style: TextStyle(color: muted, height: 1.45, fontSize: 13.5),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _noteCtrl,
                decoration: const InputDecoration(
                  hintText: 'Ghi chú thêm tình huống (tùy chọn)…',
                ),
              ),
              const SizedBox(height: 12),
              PrimaryGradientButton(
                onPressed: _analyzing ? null : _pickAndAnalyze,
                icon: _analyzing
                    ? const SizedBox.square(
                        dimension: 18,
                        child: CircularProgressIndicator(
                          strokeWidth: 2,
                          color: Colors.white,
                        ),
                      )
                    : const Icon(Icons.add_photo_alternate_outlined),
                label: _analyzing
                    ? 'Đang giải mã QR & phân tích AI…'
                    : 'Chọn ảnh chụp màn hình / Mã QR',
              ),
              if (_selectedBytes != null && !_analyzing) ...[
                const SizedBox(height: 8),
                TextButton.icon(
                  onPressed: _runAnalysis,
                  icon: const Icon(Icons.refresh_rounded, size: 18),
                  label: const Text('Phân tích lại ảnh đã chọn'),
                ),
              ],
              if (_error != null) ...[
                const SizedBox(height: 8),
                Text(
                  _error!,
                  style: const TextStyle(
                    color: Color(0xFFA83331),
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ],
            ],
          ),
        ),
        if (_result case final Map<String, dynamic> res) ...[
          const SizedBox(height: 14),
          _ImageScanResultCard(
            res: res,
            previewBytes: _selectedBytes,
            onScanUrl: widget.onScanExtractedUrl,
          ),
        ],
      ],
    );
  }
}

class _ImageScanResultCard extends StatelessWidget {
  const _ImageScanResultCard({
    required this.res,
    required this.previewBytes,
    required this.onScanUrl,
  });

  final Map<String, dynamic> res;
  final Uint8List? previewBytes;
  final ValueChanged<String> onScanUrl;

  @override
  Widget build(BuildContext context) {
    final verdict = (res['verdict'] as String?) ?? 'no_signs';
    final color = verdictColor(verdict);
    final checks = (res['entity_checks'] as List? ?? const [])
        .whereType<Map>()
        .toList();

    return SurfaceCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Glyph(verdictIcon(verdict), color: color),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '${res['verdict_title'] ?? ''}',
                      style: TextStyle(
                        color: color,
                        fontWeight: FontWeight.w900,
                        fontSize: 18,
                      ),
                    ),
                    Text(
                      'Điểm rủi ro: ${res['risk_score']}/100',
                      style: const TextStyle(color: muted, fontSize: 13),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Text(
            '${res['ai_explanation'] ?? ''}',
            style: const TextStyle(height: 1.5),
          ),
          for (final item in checks) ...[
            const SizedBox(height: 12),
            DecoratedBox(
              decoration: BoxDecoration(
                color: paper,
                borderRadius: BorderRadius.circular(14),
                border: Border.all(color: edge),
              ),
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Eyebrow('${item['source']}'),
                    const SizedBox(height: 6),
                    if (item['vietqr_details'] case final Map vq) ...[
                      Text(
                        'Ngân hàng: ${vq['bank_name']} (BIN ${vq['bank_bin']})\n'
                        'Số tài khoản: ${vq['account_number']}'
                        '${vq['amount_vnd'] != null ? '\nSố tiền cài sẵn: ${formatVnd(vq['amount_vnd'] as num)}' : ''}',
                        style: const TextStyle(
                          fontWeight: FontWeight.w800,
                          height: 1.45,
                        ),
                      ),
                    ],
                    if (item['url'] case final String qrUrl) ...[
                      Text(
                        qrUrl,
                        textDirection: TextDirection.ltr,
                        style: const TextStyle(fontWeight: FontWeight.w700),
                      ),
                      const SizedBox(height: 8),
                      FilledButton.tonalIcon(
                        onPressed: () => onScanUrl(qrUrl),
                        icon: const Icon(Icons.radar_rounded, size: 18),
                        label: const Text('Mở Sandbox quét sâu link này'),
                      ),
                    ],
                    if (item['community_lookup'] case final Map lk) ...[
                      const SizedBox(height: 6),
                      Text(
                        '${lk['summary']}',
                        style: TextStyle(
                          color: lk['risk_level'] == 'high'
                              ? const Color(0xFFA83331)
                              : teal,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }
}
