import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import 'api.dart';
import 'deep_result_view.dart';
import 'store.dart';
import 'visuals.dart';

const _scamCategories = [
  'Giả mạo thương hiệu / trường học / ngân hàng',
  'Tuyển CTV / Việc nhẹ lương cao',
  'Giả danh Công an / VNeID / Cơ quan nhà nước',
  'Lừa chuyển khoản / Sai nội dung CK',
  'Mua bán hàng / Bùng cọc / Back tài khoản',
  'Đầu tư tài chính / Tiền ảo lừa đảo',
  'Phát tán mã độc / Chiếm quyền OTP',
];

class CommunityHubPage extends StatefulWidget {
  const CommunityHubPage({
    super.key,
    required this.store,
    required this.api,
    this.initialSubTab = 0,
    this.prefillTargetType,
    this.prefillTargetValue,
  });

  final AppStore store;
  final ApiClient api;
  final int initialSubTab;
  final String? prefillTargetType;
  final String? prefillTargetValue;

  @override
  State<CommunityHubPage> createState() => _CommunityHubPageState();
}

class _CommunityHubPageState extends State<CommunityHubPage> {
  late int _subTab = widget.initialSubTab;

  @override
  void didUpdateWidget(covariant CommunityHubPage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.prefillTargetValue != null &&
        widget.prefillTargetValue != oldWidget.prefillTargetValue) {
      _subTab = 1;
    }
  }

  @override
  Widget build(BuildContext context) {
    return PageBody(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const MissionHeader(
            label: 'LÁ CHẮN CỘNG ĐỒNG',
            title: 'Cảnh báo &\nPhản ánh lừa đảo',
            description: 'Tra cứu các vụ lừa đảo đã xác minh hoặc gửi đơn tố cáo để bảo vệ mọi người.',
            icon: Icons.groups_rounded,
          ),
          const SizedBox(height: 14),
          ModernPillTabs(
            selectedIndex: _subTab,
            onChanged: (idx) => setState(() => _subTab = idx),
            items: const [
              ModernPillItem(
                label: 'Cảnh báo mới',
                icon: Icons.shield_outlined,
              ),
              ModernPillItem(
                label: 'Gửi phản ánh',
                icon: Icons.campaign_outlined,
              ),
              ModernPillItem(
                label: 'Đơn đã gửi',
                icon: Icons.assignment_turned_in_outlined,
              ),
            ],
          ),
          const SizedBox(height: 14),
          switch (_subTab) {
            1 => _SubmitReportForm(
              store: widget.store,
              api: widget.api,
              initialType: widget.prefillTargetType ?? 'url',
              initialValue: widget.prefillTargetValue ?? '',
              onSubmitted: () => setState(() => _subTab = 2),
            ),
            2 => _MySubmittedReportsView(store: widget.store, api: widget.api),
            _ => _VerifiedWarningsFeed(
              store: widget.store,
              api: widget.api,
              onSwitchToReport: () => setState(() => _subTab = 1),
            ),
          },
        ],
      ),
    );
  }
}

class _VerifiedWarningsFeed extends StatefulWidget {
  const _VerifiedWarningsFeed({
    required this.store,
    required this.api,
    required this.onSwitchToReport,
  });

  final AppStore store;
  final ApiClient api;
  final VoidCallback onSwitchToReport;

  @override
  State<_VerifiedWarningsFeed> createState() => _VerifiedWarningsFeedState();
}

class _VerifiedWarningsFeedState extends State<_VerifiedWarningsFeed> {
  String _filterType = 'all';
  final _searchCtrl = TextEditingController();
  bool _loading = true;
  String? _error;
  Map<String, dynamic> _stats = const {};
  List<Map<String, dynamic>> _items = const [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final data = await widget.api.fetchCommunityReports(
        widget.store,
        targetType: _filterType,
        search: _searchCtrl.text,
      );
      if (!mounted) return;
      setState(() {
        _stats = (data['stats'] as Map?)?.cast<String, dynamic>() ?? const {};
        _items = ((data['items'] as List?) ?? const [])
            .whereType<Map>()
            .map((e) => Map<String, dynamic>.from(e))
            .toList();
      });
    } on ApiFailure catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openDetail(Map<String, dynamic> item) async {
    Map<String, dynamic> full = item;
    try {
      full = await widget.api.fetchReportDetail(
        widget.store,
        item['id'] as String,
      );
    } catch (_) {}
    if (!mounted) return;
    final evBytes = decodeDataUriBytes(full['evidence_image_b64'] as String?);
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) => SafeArea(
        child: DraggableScrollableSheet(
          expand: false,
          initialChildSize: 0.78,
          maxChildSize: 0.94,
          builder: (_, scrollCtrl) => ListView(
            controller: scrollCtrl,
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
            children: [
              Text(
                '${full['is_demo_seed'] == true ? 'DỮ LIỆU MẪU · ' : ''}#${full['report_code']} · ${full['scam_category']}',
                style: const TextStyle(
                  color: teal,
                  fontWeight: FontWeight.w800,
                  fontSize: 12.5,
                ),
              ),
              const SizedBox(height: 6),
              Text(
                '${full['title']}',
                style: const TextStyle(
                  fontSize: 20,
                  fontWeight: FontWeight.w900,
                  height: 1.25,
                ),
              ),
              const SizedBox(height: 12),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: const Color(0xFFFFEEF0),
                  borderRadius: BorderRadius.circular(14),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Eyebrow('ĐỐI TƯỢNG BỊ CẢNH BÁO'),
                    const SizedBox(height: 4),
                    SelectableText(
                      '${full['target_value']}',
                      textDirection: TextDirection.ltr,
                      style: const TextStyle(
                        fontWeight: FontWeight.w900,
                        fontSize: 16,
                        color: Color(0xFFA83331),
                      ),
                    ),
                    if (full['bank_name'] != null)
                      Text(
                        'Ngân hàng: ${full['bank_name']}'
                        '${full['account_holder'] != null ? ' · Chủ TK: ${full['account_holder']}' : ''}',
                        style: const TextStyle(fontWeight: FontWeight.w700),
                      ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              Text(
                '${full['description']}',
                style: const TextStyle(height: 1.55, fontSize: 15),
              ),
              if (evBytes != null) ...[
                const SizedBox(height: 14),
                const Eyebrow('ẢNH BẰNG CHỨNG ĐÃ KIỂM DUYỆT'),
                const SizedBox(height: 6),
                ClipRRect(
                  borderRadius: BorderRadius.circular(14),
                  child: Image.memory(evBytes),
                ),
              ],
              const SizedBox(height: 16),
              FilledButton.icon(
                onPressed: () async {
                  try {
                    await widget.api.confirmCommunityReport(
                      widget.store,
                      full['id'] as String,
                    );
                    if (ctx.mounted) Navigator.pop(ctx);
                    await _load();
                  } catch (_) {}
                },
                icon: const Icon(Icons.thumb_up_alt_outlined, color: aqua),
                label: Text(
                  'Tôi cũng gặp đối tượng này (${full['confirmations']} xác nhận)',
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final approvedCount = (_stats['approved_reports'] as num?) ?? 0;
    final totalLoss = (_stats['total_reported_loss_vnd'] as num?) ?? 0;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SurfaceCard(
          padding: const EdgeInsets.all(14),
          child: Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Eyebrow('CẢNH BÁO ĐÃ DUYỆT'),
                    const SizedBox(height: 4),
                    Text(
                      '$approvedCount hồ sơ',
                      style: const TextStyle(
                        fontSize: 20,
                        fontWeight: FontWeight.w900,
                      ),
                    ),
                  ],
                ),
              ),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Eyebrow('THIỆT HẠI GHI NHẬN'),
                    const SizedBox(height: 4),
                    Text(
                      formatVnd(totalLoss),
                      style: const TextStyle(
                        fontSize: 17,
                        fontWeight: FontWeight.w900,
                        color: Color(0xFFA83331),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        TextField(
          controller: _searchCtrl,
          decoration: InputDecoration(
            hintText: 'Tìm nhanh STK, SĐT, tên miền lừa đảo…',
            prefixIcon: const Icon(Icons.search_rounded),
            suffixIcon: IconButton(
              icon: const Icon(Icons.refresh_rounded),
              onPressed: _load,
            ),
          ),
          onSubmitted: (_) => _load(),
        ),
        const SizedBox(height: 10),
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(
            children: [
              for (final entry in const [
                ('all', 'Tất cả'),
                ('url', 'Website/Link'),
                ('bank', 'STK Ngân hàng'),
                ('phone', 'Số điện thoại'),
                ('social', 'Mạng xã hội'),
              ])
                Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: ChoiceChip(
                    label: Text(entry.$2),
                    selected: _filterType == entry.$1,
                    onSelected: (_) {
                      setState(() => _filterType = entry.$1);
                      _load();
                    },
                  ),
                ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        if (_loading)
          const Padding(
            padding: EdgeInsets.all(28),
            child: Center(child: CircularProgressIndicator()),
          )
        else if (_error != null)
          SurfaceCard(
            child: Column(
              children: [
                Text(_error!, textAlign: TextAlign.center),
                const SizedBox(height: 10),
                OutlinedButton(onPressed: _load, child: const Text('Thử lại')),
              ],
            ),
          )
        else if (_items.isEmpty)
          SurfaceCard(
            child: Column(
              children: [
                const Text('Chưa có cảnh báo khớp bộ lọc hiện tại.'),
                const SizedBox(height: 10),
                FilledButton(
                  onPressed: widget.onSwitchToReport,
                  child: const Text('Gửi phản ánh đầu tiên'),
                ),
              ],
            ),
          )
        else
          for (final item in _items)
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: SurfaceCard(
                padding: const EdgeInsets.all(15),
                child: InkWell(
                  borderRadius: BorderRadius.circular(16),
                  onTap: () => _openDetail(item),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Wrap(
                        spacing: 8,
                        runSpacing: 6,
                        children: [
                          _TypePill('${item['target_type']}'),
                          Text(
                            '${item['is_demo_seed'] == true ? 'Dữ liệu mẫu · ' : ''}#${item['report_code']} · ${item['confirmations']} xác nhận',
                            style: const TextStyle(
                              color: muted,
                              fontSize: 12,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 7),
                      Text(
                        '${item['title']}',
                        style: const TextStyle(
                          fontWeight: FontWeight.w800,
                          fontSize: 16,
                          height: 1.3,
                        ),
                      ),
                      const SizedBox(height: 6),
                      Container(
                        width: double.infinity,
                        padding: const EdgeInsets.symmetric(
                          horizontal: 10,
                          vertical: 7,
                        ),
                        decoration: BoxDecoration(
                          color: const Color(0xFFFFEEF0),
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: Text(
                          '${item['target_value']}'
                          '${item['bank_name'] != null ? ' (${item['bank_name']})' : ''}',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          textDirection: TextDirection.ltr,
                          style: const TextStyle(
                            color: Color(0xFFA83331),
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        '${item['description']}',
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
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
    );
  }
}

class _SubmitReportForm extends StatefulWidget {
  const _SubmitReportForm({
    required this.store,
    required this.api,
    required this.initialType,
    required this.initialValue,
    required this.onSubmitted,
  });

  final AppStore store;
  final ApiClient api;
  final String initialType;
  final String initialValue;
  final VoidCallback onSubmitted;

  @override
  State<_SubmitReportForm> createState() => _SubmitReportFormState();
}

class _SubmitReportFormState extends State<_SubmitReportForm> {
  final _picker = ImagePicker();
  late String _targetType = widget.initialType;
  late final _targetCtrl = TextEditingController(text: widget.initialValue);
  final _bankNameCtrl = TextEditingController();
  final _holderCtrl = TextEditingController();
  final _lossCtrl = TextEditingController();
  final _titleCtrl = TextEditingController();
  final _descCtrl = TextEditingController();
  final _aliasCtrl = TextEditingController();
  String _category = _scamCategories.first;
  Uint8List? _evidenceBytes;
  String? _evidenceName;
  bool _submitting = false;
  String? _error;

  @override
  void dispose() {
    _targetCtrl.dispose();
    _bankNameCtrl.dispose();
    _holderCtrl.dispose();
    _lossCtrl.dispose();
    _titleCtrl.dispose();
    _descCtrl.dispose();
    _aliasCtrl.dispose();
    super.dispose();
  }

  Future<void> _pickEvidence() async {
    try {
      final f = await _picker.pickImage(
        source: ImageSource.gallery,
        maxWidth: 1400,
        imageQuality: 80,
      );
      if (f == null) return;
      final b = await f.readAsBytes();
      setState(() {
        _evidenceBytes = b;
        _evidenceName = f.name;
      });
    } catch (_) {}
  }

  Future<void> _submit() async {
    if (_targetCtrl.text.trim().length < 4 ||
        _titleCtrl.text.trim().length < 6 ||
        _descCtrl.text.trim().length < 15) {
      setState(() {
        _error = 'Vui lòng điền đầy đủ thông tin đối tượng, tiêu đề (>= 6 ký tự) và mô tả chi tiết vụ việc (>= 15 ký tự).';
      });
      return;
    }
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      final loss =
          int.tryParse(_lossCtrl.text.replaceAll(RegExp(r'\D'), '')) ?? 0;
      final res = await widget.api.submitCommunityReport(
        store: widget.store,
        targetType: _targetType,
        targetValue: _targetCtrl.text.trim(),
        scamCategory: _category,
        title: _titleCtrl.text.trim(),
        description: _descCtrl.text.trim(),
        bankName: _bankNameCtrl.text.trim(),
        accountHolder: _holderCtrl.text.trim(),
        lossAmountVnd: loss,
        reporterAlias: _aliasCtrl.text.trim(),
        evidenceBytes: _evidenceBytes,
        evidenceFilename: _evidenceName,
      );
      if (!mounted) return;
      final rep = (res['report'] as Map?) ?? {};
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            'Đã gửi đơn #${rep['report_code']}! Chờ Quản trị viên duyệt trên Web Admin.',
          ),
        ),
      );
      widget.onSubmitted();
    } on ApiFailure catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return SurfaceCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SectionTitle(
            Icons.report_gmailerrorred_rounded,
            'Gửi đơn phản ánh lừa đảo',
          ),
          const SizedBox(height: 8),
          const Text(
            'Hệ thống AI sẽ sơ duyệt bằng chứng, tự động ẩn thông tin CCCD/email cá nhân của bạn và chuyển tới Quản trị viên xác nhận.',
            style: TextStyle(color: muted, fontSize: 13, height: 1.45),
          ),
          const SizedBox(height: 12),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final item in const [
                ('url', 'Website / Link'),
                ('bank', 'STK Ngân hàng'),
                ('phone', 'Số điện thoại'),
                ('social', 'Tài khoản MXH'),
              ])
                ChoiceChip(
                  label: Text(item.$2),
                  selected: _targetType == item.$1,
                  onSelected: (_) => setState(() => _targetType = item.$1),
                ),
            ],
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _targetCtrl,
            decoration: InputDecoration(
              labelText: switch (_targetType) {
                'bank' => 'Số tài khoản nhận tiền lừa đảo *',
                'phone' => 'Số điện thoại kẻ gian *',
                'social' => 'Đường dẫn / ID MXH kẻ gian *',
                _ => 'Đường link website lừa đảo *',
              },
            ),
          ),
          if (_targetType == 'bank') ...[
            const SizedBox(height: 10),
            TextField(
              controller: _bankNameCtrl,
              decoration: const InputDecoration(
                labelText: 'Tên ngân hàng (VD: Vietcombank, MB Bank…)',
              ),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: _holderCtrl,
              decoration: const InputDecoration(
                labelText: 'Tên chủ tài khoản lừa đảo (VIẾT HOA)',
              ),
            ),
          ],
          const SizedBox(height: 10),
          DropdownButtonFormField<String>(
            initialValue: _category,
            isExpanded: true,
            decoration: const InputDecoration(labelText: 'Hình thức lừa đảo'),
            items: [
              for (final c in _scamCategories)
                DropdownMenuItem(
                  value: c,
                  child: Text(c, overflow: TextOverflow.ellipsis),
                ),
            ],
            onChanged: (v) {
              if (v != null) setState(() => _category = v);
            },
          ),
          const SizedBox(height: 10),
          TextField(
            controller: _titleCtrl,
            decoration: const InputDecoration(
              labelText: 'Tiêu đề cảnh báo ngắn gọn *',
              hintText: 'VD: Giả danh phòng đào tạo HUTECH thu phí học bổng',
            ),
          ),
          const SizedBox(height: 10),
          TextField(
            controller: _descCtrl,
            minLines: 3,
            maxLines: 6,
            decoration: const InputDecoration(
              labelText: 'Mô tả chi tiết thủ đoạn & diễn biến *',
            ),
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: TextField(
                  controller: _lossCtrl,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(
                    labelText: 'Số tiền thiệt hại (VNĐ)',
                    hintText: '0 nếu chưa mất tiền',
                  ),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: TextField(
                  controller: _aliasCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Tên hiển thị',
                    hintText: 'Ẩn danh',
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          OutlinedButton.icon(
            onPressed: _pickEvidence,
            icon: const Icon(Icons.attachment_rounded),
            label: Text(
              _evidenceName == null
                  ? 'Đính kèm ảnh chụp bill / tin nhắn bằng chứng'
                  : 'Đã chọn ảnh: $_evidenceName',
            ),
          ),
          if (_error != null) ...[
            const SizedBox(height: 10),
            Text(
              _error!,
              style: const TextStyle(
                color: Color(0xFFA83331),
                fontWeight: FontWeight.w700,
              ),
            ),
          ],
          const SizedBox(height: 14),
          PrimaryGradientButton(
            onPressed: _submitting ? null : _submit,
            icon: _submitting
                ? const SizedBox.square(
                    dimension: 18,
                    child: CircularProgressIndicator(
                      strokeWidth: 2,
                      color: Colors.white,
                    ),
                  )
                : const Icon(Icons.send_rounded),
            label: _submitting
                ? 'Đang gửi phản ánh…'
                : 'Gửi cảnh báo lên hệ thống',
          ),
        ],
      ),
    );
  }
}

class _MySubmittedReportsView extends StatefulWidget {
  const _MySubmittedReportsView({required this.store, required this.api});
  final AppStore store;
  final ApiClient api;

  @override
  State<_MySubmittedReportsView> createState() =>
      _MySubmittedReportsViewState();
}

class _MySubmittedReportsViewState extends State<_MySubmittedReportsView> {
  bool _loading = true;
  List<Map<String, dynamic>> _items = const [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final list = await widget.api.fetchMyReports(widget.store);
      if (mounted) setState(() => _items = list);
    } catch (_) {
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) {
      return const Padding(
        padding: EdgeInsets.all(28),
        child: Center(child: CircularProgressIndicator()),
      );
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Align(
          alignment: Alignment.centerRight,
          child: TextButton.icon(
            onPressed: _load,
            icon: const Icon(Icons.refresh_rounded, size: 18),
            label: const Text('Cập nhật trạng thái duyệt'),
          ),
        ),
        if (_items.isEmpty)
          const SurfaceCard(
            child: Text(
              'Thiết bị này chưa gửi đơn phản ánh nào. Khi bạn gửi phản ánh, trạng thái kiểm duyệt từ Web Admin sẽ hiển thị tại đây.',
              style: TextStyle(color: muted, height: 1.5),
            ),
          )
        else
          for (final item in _items)
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: SurfaceCard(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(
                          '${item['is_demo_seed'] == true ? 'Dữ liệu mẫu · ' : ''}#${item['report_code']}',
                          style: const TextStyle(fontWeight: FontWeight.w900),
                        ),
                        _StatusBadge('${item['status']}'),
                      ],
                    ),
                    const SizedBox(height: 6),
                    Text(
                      '${item['title']}',
                      style: const TextStyle(fontWeight: FontWeight.w800),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      '${item['target_value']}',
                      textDirection: TextDirection.ltr,
                      style: const TextStyle(color: teal),
                    ),
                    if (item['ai_review_note'] != null) ...[
                      const SizedBox(height: 6),
                      Text(
                        'AI sơ duyệt: ${item['ai_review_note']}',
                        style: const TextStyle(color: muted, fontSize: 12.5),
                      ),
                    ],
                  ],
                ),
              ),
            ),
      ],
    );
  }
}

class _TypePill extends StatelessWidget {
  const _TypePill(this.type);
  final String type;

  @override
  Widget build(BuildContext context) {
    final label = switch (type) {
      'bank' => 'STK NGÂN HÀNG',
      'phone' => 'SỐ ĐIỆN THOẠI',
      'social' => 'MẠNG XÃ HỘI',
      _ => 'WEBSITE / LINK',
    };
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: const Color(0xFFDCEFF7),
        borderRadius: BorderRadius.circular(999),
      ),
      child: Text(
        label,
        style: const TextStyle(
          color: night,
          fontSize: 10.5,
          fontWeight: FontWeight.w800,
        ),
      ),
    );
  }
}

class _StatusBadge extends StatelessWidget {
  const _StatusBadge(this.status);
  final String status;

  @override
  Widget build(BuildContext context) {
    final (label, bg, fg) = switch (status) {
      'approved' => ('Đã duyệt công khai', const Color(0xFFE3F6F0), teal),
      'rejected' => (
        'Từ chối',
        const Color(0xFFFFEEF0),
        const Color(0xFFA83331),
      ),
      _ => (
        'Chờ Admin duyệt',
        const Color(0xFFFFF0D9),
        const Color(0xFF885B12),
      ),
    };
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(999),
      ),
      child: Text(
        label,
        style: TextStyle(
          color: fg,
          fontSize: 11.5,
          fontWeight: FontWeight.w800,
        ),
      ),
    );
  }
}
