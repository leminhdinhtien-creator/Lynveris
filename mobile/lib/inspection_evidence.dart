import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:url_launcher/link.dart';

import 'api.dart';
import 'visuals.dart';

class InspectionEvidence extends StatelessWidget {
  const InspectionEvidence(this.report, {super.key});
  final Map report;

  Widget photo(BuildContext context, String encoded, String label) {
    final bytes = base64Decode(encoded);
    return Semantics(
      label: label,
      button: true,
      child: InkWell(
        onTap: () => showDialog<void>(
          context: context,
          builder: (ctx) => Dialog(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Flexible(
                  child: InteractiveViewer(
                    maxScale: 5,
                    child: Image.memory(bytes, fit: BoxFit.contain),
                  ),
                ),
                TextButton(
                  onPressed: () => Navigator.pop(ctx),
                  child: const Text('Đóng ảnh'),
                ),
              ],
            ),
          ),
        ),
        child: ClipRRect(
          borderRadius: BorderRadius.circular(10),
          child: Image.memory(
            bytes,
            height: 210,
            fit: BoxFit.contain,
            semanticLabel: label,
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final preview = report['preview'] as Map;
    final info = report['domain_info'] as Map? ?? {};
    final similar = report['similar'];
    final review = report['review'];
    final destination = report['destination_assessment'];
    final destinationVerdict = destination is Map
        ? destination['verdict']
        : null;
    final findings = (preview['findings'] as List? ?? []);
    final guidance = report['guidance'];
    final title = guidance is Map
        ? guidance['level'] == 'high'
              ? 'Nguy cơ cao'
              : 'Cần xác minh thêm'
        : review is Map && review['status'] == 'phishing'
        ? 'Link đã được duyệt là lừa đảo'
        : destinationVerdict == 'high'
        ? 'Trang đích có nguy cơ cao'
        : destinationVerdict == 'caution' || findings.length > 1
        ? 'Cần xác minh thêm'
        : preview['status'] != 'captured'
        ? 'Chưa đủ bằng chứng từ trang đích'
        : 'Đã quan sát trang đích';
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(title, style: Theme.of(context).textTheme.titleMedium),
        if (guidance is Map) Text(guidance['reason'] as String),
        if (report['dns_reputation'] case final String status)
          Text(
            'Cloudflare DNS · ${switch (status) {
              'blocked' => 'Chặn tên miền ở bộ lọc độc hại',
              'not_blocked' => 'Bộ lọc trả về địa chỉ IP',
              'not_applicable' => 'URL dùng IP trực tiếp',
              _ => 'Chưa xác minh được trạng thái DNS',
            }}',
          ),
        if (destination is Map) ...[
          Text('Kết quả kiểm tra đích · ${destination['hostname']}'),
          Text(destination['summary'] as String),
          for (final signal in destination['signals'] as List)
            Text('• $signal'),
          for (final source in destination['sources'] as List)
            Text(
              "${source['name']} · ${switch (source['status']) {
                'detected' => 'Đã ghi nhận',
                'not_found' => 'Chưa ghi nhận',
                'timeout' => 'Quá thời gian chờ',
                'quota' => 'Nguồn giới hạn lượt tra',
                'error' => 'Lỗi nguồn',
                'not_configured' => 'Chưa cấu hình',
                _ => 'Chưa có kết quả',
              }}${source['checked_at'] is String ? ' · ${formatTime(source['checked_at'])}' : ''}",
            ),
        ] else if (report['status'] == 'complete')
          const Text('Chưa nhận được đánh giá rủi ro của URL đích.'),
        const Divider(height: 28),
        const SectionTitle(Icons.photo_outlined, 'Ảnh trang đích'),
        const SizedBox(height: 8),
        if (preview['jpeg'] case final String image) ...[
          photo(context, image, 'Phóng to ảnh trang đích'),
          if ((preview['title'] as String? ?? '').isNotEmpty)
            Text(preview['title']),
          for (final finding in (preview['findings'] as List? ?? []))
            Text(
              '• $finding',
              style: const TextStyle(fontWeight: FontWeight.w600),
            ),
          const Text(
            'Ảnh chụp trong trình duyệt tắt JavaScript. Ô mật khẩu hoặc OTP nhìn thấy được đánh dấu trên ảnh.',
          ),
        ] else
          const Text('Chưa có ảnh trang đích trong lượt quét này.'),
        if (similar is Map && similar['jpeg'] is String) ...[
          const Divider(),
          Text('Mẫu tương tự đã được duyệt · ${similar['hostname']}'),
          photo(context, similar['jpeg'], 'Ảnh mẫu đã xác minh'),
          const Text('Giao diện tương tự là một dấu hiệu để đối chiếu.'),
        ],
        if (review is Map)
          Text(
            'Kết quả đã duyệt · ${review['status'] == 'phishing' ? 'Ghi nhận lừa đảo' : 'Đã xét phản ánh hợp lệ'}',
          ),
        ExpansionTile(
          tilePadding: EdgeInsets.zero,
          title: const Text('Thông tin tên miền'),
          children: [
            for (final label in [
              'Tên miền đăng ký',
              'Địa chỉ IP',
              'Vị trí IP ước tính',
              'Nhà cung cấp IP',
              'Mạng quản lý IP',
              'Quốc gia đăng ký mạng IP',
              'Nhà đăng ký',
              'Chủ sở hữu',
              'Ngày đăng ký',
              'Ngày hết hạn',
              'Ngày cập nhật',
              'Nameserver',
            ])
              ListTile(
                dense: true,
                title: Text(label),
                subtitle: Text(info[label]?.toString() ?? 'Chưa có dữ liệu'),
              ),
          ],
        ),
        ExpansionTile(
          tilePadding: EdgeInsets.zero,
          title: const Text('Kiểm tra thêm'),
          children: [
            for (final site in {
              'VirusTotal': 'https://www.virustotal.com/gui/home/url',
              'urlscan.io': 'https://urlscan.io/',
              'ScamAdviser': 'https://www.scamadviser.com/',
            }.entries)
              Link(
                uri: Uri.parse(site.value),
                target: LinkTarget.blank,
                builder: (ctx, follow) => ListTile(
                  title: Text(site.key),
                  trailing: const Icon(Icons.open_in_new),
                  onTap: follow,
                ),
              ),
          ],
        ),
      ],
    );
  }
}

class ReportActions extends StatefulWidget {
  const ReportActions({
    super.key,
    required this.send,
    required this.lookup,
    required this.library,
    this.evidenceId,
  });
  final Future<Map> Function(
    String kind,
    String note,
    String? evidenceId,
    bool publish,
  )
  send;
  final Future<Map> Function(String ticket) lookup;
  final String? evidenceId;
  final Future<List> Function() library;
  @override
  State<ReportActions> createState() => _ReportActionsState();
}

class _ReportActionsState extends State<ReportActions> {
  String? ticket;
  String message = '';
  bool busy = false;
  Future<void> form(bool tracking) async {
    var value = tracking ? (ticket ?? '') : '';
    var kind = 'phishing';
    var attach = false;
    var publish = false;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, refresh) => AlertDialog(
          title: Text(tracking ? 'Tra cứu phiếu' : 'Gửi phản ánh riêng tư'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (!tracking)
                  DropdownButton<String>(
                    value: kind,
                    isExpanded: true,
                    items: const [
                      DropdownMenuItem(
                        value: 'phishing',
                        child: Text('Báo link nghi vấn'),
                      ),
                      DropdownMenuItem(
                        value: 'mistake',
                        child: Text('Báo kết quả sai'),
                      ),
                    ],
                    onChanged: (v) => refresh(() => kind = v!),
                  ),
                TextFormField(
                  initialValue: value,
                  maxLength: tracking ? 36 : 800,
                  maxLines: tracking ? 1 : 3,
                  decoration: InputDecoration(
                    labelText: tracking ? 'Mã phiếu' : 'Mô tả dấu hiệu',
                    helperText: tracking
                        ? null
                        : 'Bỏ qua OTP và thông tin cá nhân.',
                  ),
                  onChanged: (v) => refresh(() => value = v.trim()),
                ),
                if (!tracking)
                  CheckboxListTile(
                    value: publish,
                    onChanged: (v) => refresh(() => publish = v == true),
                    title: const Text('Cho phép đăng kết quả sau khi duyệt'),
                    subtitle: const Text(
                      'Cộng đồng có thể thấy tên miền và ảnh bạn chọn đính kèm. Mô tả và mã phiếu được giữ riêng.',
                    ),
                  ),
                if (!tracking && widget.evidenceId != null)
                  CheckboxListTile(
                    value: attach,
                    title: const Text('Đính kèm ảnh vừa quét để xét duyệt'),
                    onChanged: (v) => refresh(() => attach = v == true),
                  ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Huỷ'),
            ),
            FilledButton(
              onPressed:
                  (tracking
                      ? RegExp(r'^[a-fA-F0-9-]{36}$').hasMatch(value)
                      : value.trim().length >= 4)
                  ? () => Navigator.pop(ctx, true)
                  : null,
              child: Text(tracking ? 'Tra cứu' : 'Gửi duyệt'),
            ),
          ],
        ),
      ),
    );
    if (ok != true || !mounted) return;
    setState(() => busy = true);
    try {
      final res = tracking
          ? await widget.lookup(value)
          : await widget.send(
              kind,
              value,
              attach ? widget.evidenceId : null,
              publish,
            );
      if (!mounted) return;
      const labels = {
        'pending': 'Đang chờ duyệt',
        'phishing': 'Đã xác minh lừa đảo',
        'legitimate': 'Đã xác minh hợp lệ',
        'dismissed': 'Đã đóng phiếu',
        'withdrawn': 'Đã thu hồi',
        'superseded': 'Đã có kết quả xét duyệt mới',
      };
      setState(() {
        ticket = tracking ? value : res['ticket'];
        message = labels[res['status']] ?? 'Đã nhận';
      });
    } on ApiFailure catch (e) {
      if (mounted) setState(() => message = e.message);
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> showLibrary() async {
    setState(() => busy = true);
    try {
      final entries = await widget.library();
      if (!mounted) return;
      await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('Phản ánh đã duyệt'),
          content: SizedBox(
            width: 430,
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (entries.isEmpty)
                    const Text(
                      'Chưa có phiếu đã duyệt được người gửi đồng ý công khai.',
                    ),
                  if (entries.isNotEmpty)
                    const Text(
                      'Mỗi kết quả áp dụng cho URL trong phiếu. Chỉ tên máy chủ được hiển thị.',
                    ),
                  for (final e in entries.whereType<Map>())
                    ListTile(
                      title: Text(e['hostname'] as String),
                      subtitle: Text(
                        e['status'] == 'phishing'
                            ? 'URL đã ghi nhận lừa đảo'
                            : 'URL đã xác minh hợp lệ',
                      ),
                    ),
                ],
              ),
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Đóng'),
            ),
          ],
        ),
      );
    } on ApiFailure catch (e) {
      if (mounted) setState(() => message = e.message);
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      OutlinedButton.icon(
        onPressed: busy ? null : () => form(false),
        icon: const Icon(Icons.flag_outlined),
        label: const Text('Gửi phản ánh'),
      ),
      TextButton(
        onPressed: busy ? null : () => form(true),
        child: const Text('Tra cứu phiếu phản ánh'),
      ),
      TextButton(
        onPressed: busy ? null : showLibrary,
        child: const Text('Xem phản ánh đã duyệt'),
      ),
      if (message.isNotEmpty) Text(message),
      if (ticket != null)
        TextButton.icon(
          onPressed: () => Clipboard.setData(ClipboardData(text: ticket!)),
          icon: const Icon(Icons.copy),
          label: Text('Sao chép mã phiếu $ticket'),
        ),
    ],
  );
}
