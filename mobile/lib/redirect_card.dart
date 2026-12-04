import 'package:flutter/material.dart';

import 'api.dart';
import 'inspection_evidence.dart';
import 'visuals.dart';

class RedirectCard extends StatefulWidget {
  const RedirectCard({
    super.key,
    required this.onTrace,
    this.reports,
    this.onObserved,
  });
  final Widget Function(String?)? reports;
  final ValueChanged<Map<String, dynamic>>? onObserved;

  final Future<Map<String, dynamic>> Function() onTrace;

  @override
  State<RedirectCard> createState() => _RedirectCardState();
}

class _RedirectCardState extends State<RedirectCard> {
  bool _busy = false;
  Map<String, dynamic>? _report;
  String? _error;

  Future<void> _trace() async {
    final agreed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Kiểm tra trang mà link dẫn tới?'),
        content: const Text(
          'Máy chủ Lynveris sẽ liên hệ các trang trên đường đi, bao gồm '
          'đường dẫn và tham số của link. Chế độ sâu chụp ảnh trang và tra cứu thông tin đăng ký, IP và bộ lọc DNS Cloudflare bằng tên máy chủ. Hãy bỏ qua bước này với link '
          'đặt lại mật khẩu, đăng nhập một lần hoặc link riêng tư.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('Huỷ'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Bắt đầu lần theo'),
          ),
        ],
      ),
    );
    if (agreed != true || !mounted) return;
    setState(() {
      _busy = true;
      _report = null;
      _error = null;
    });
    try {
      final report = await widget.onTrace();
      if (mounted) {
        setState(() => _report = report);
        widget.onObserved?.call(report);
      }
    } on ApiFailure catch (error) {
      if (mounted) setState(() => _error = error.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final report = _report;
    final steps = (report?['steps'] as List?)?.cast<Map>() ?? const <Map>[];
    final complete = report?['status'] == 'complete' && steps.isNotEmpty;
    final label = switch (report?['status']) {
      'complete' =>
        steps.isEmpty
            ? 'Chưa xác minh được trang đích.'
            : steps.length == 1
            ? 'Chưa quan sát thấy chuyển hướng trong lượt này.'
            : 'Đã quan sát ${steps.length - 1} lượt chuyển hướng.',
      'blocked' => 'Đã dừng trước một địa chỉ không được phép truy cập.',
      'timeout' => 'Quá thời gian chờ. Chưa xác minh được trang đích.',
      'loop' => 'Các bước chuyển hướng lặp lại. Chưa xác minh được trang đích.',
      'limit' => 'Đã đến giới hạn số bước. Chưa xác minh được trang đích.',
      _ => 'Máy chủ chưa trả phản hồi phù hợp. Chưa xác minh được trang đích.',
    };
    return SurfaceCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SectionTitle(Icons.route_outlined, 'Đường đi của link'),
          const SizedBox(height: 10),
          if (_busy) ...[
            const LinearProgressIndicator(),
            const SizedBox(height: 10),
            Semantics(
              liveRegion: true,
              child: const Text('Đang lần theo link…'),
            ),
          ] else if (report != null) ...[
            Semantics(liveRegion: true, child: Text(label)),
            const SizedBox(height: 8),
            for (final (index, step) in steps.indexed)
              _ObservedHost(
                step: step,
                label: complete && index == steps.length - 1
                    ? 'Đích quan sát được'
                    : index == 0
                    ? 'Link ban đầu'
                    : 'Bước ${index + 1}',
              ),
            const SizedBox(height: 8),
            const Text(
              'Hiển thị các bước chuyển hướng quan sát được tại thời điểm quét. '
              'Trang có thể hiển thị khác khi bật JavaScript.',
              style: TextStyle(color: muted, height: 1.4),
            ),
          ] else
            Text(
              _error ?? 'Xem link này dẫn qua những tên miền nào.',
              style: TextStyle(
                color: _error == null
                    ? muted
                    : Theme.of(context).colorScheme.error,
              ),
            ),
          if (report?['preview'] is Map) InspectionEvidence(report!),
          if (!_busy) ...[
            const SizedBox(height: 12),
            OutlinedButton.icon(
              onPressed: _trace,
              icon: const Icon(Icons.travel_explore_outlined),
              label: Text(
                report == null && _error == null
                    ? (widget.reports == null
                          ? 'Lần theo link'
                          : 'Phân tích sâu và xem ảnh')
                    : 'Kiểm tra lại đường đi',
              ),
            ),
          ],
          if (widget.reports case final builder?)
            builder(report?['evidence_id']),
        ],
      ),
    );
  }
}

class _ObservedHost extends StatelessWidget {
  const _ObservedHost({required this.step, required this.label});

  final Map step;
  final String label;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(top: 8),
    child: DecoratedBox(
      decoration: BoxDecoration(
        color: paper,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              label,
              style: const TextStyle(color: teal, fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 4),
            Text(
              step['hostname'],
              style: const TextStyle(fontWeight: FontWeight.w800),
            ),
            Text(
              "${step['scheme'].toUpperCase()} · ${step['http_status']}",
              style: const TextStyle(color: muted),
            ),
            if (step['via'] == 'meta_refresh')
              const Text('Trang tự chuyển bằng thẻ HTML.'),
            for (final warning in step['warnings'] as List)
              Text(
                warning,
                style: TextStyle(color: Theme.of(context).colorScheme.error),
              ),
          ],
        ),
      ),
    ),
  );
}
