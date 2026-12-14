import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'store.dart';
import 'visuals.dart';

/// What the Android message shield can do right now.
class MessageGuardStatus {
  const MessageGuardStatus({
    required this.enabled,
    required this.access,
    required this.alerts,
  });

  /// The shield is switched on in Lynveris.
  final bool enabled;

  /// Android "Notification access" is granted, so new messages can be read.
  final bool access;

  /// Lynveris may show its warnings.
  final bool alerts;

  bool get protecting => enabled && access;

  static MessageGuardStatus? fromMap(Object? raw) {
    if (raw is! Map) return null;
    return MessageGuardStatus(
      enabled: raw['enabled'] == true,
      access: raw['access'] == true,
      alerts: raw['alerts'] == true,
    );
  }
}

/// Bridge to the native shield (MessageGuard.kt). Every call is a no-op off Android.
class MessageGuardBridge {
  static const _channel = MethodChannel('vn.lynveris/share');

  static Future<T?> _call<T>(String method, [Object? arguments]) async {
    try {
      return await _channel.invokeMethod<T>(method, arguments);
    } on MissingPluginException {
      return null;
    } on PlatformException {
      return null;
    }
  }

  static Future<MessageGuardStatus?> sync({
    required bool enabled,
    required String apiBase,
    required String familyCode,
    required String memberName,
    required bool useThreat,
    required bool voice,
  }) async => MessageGuardStatus.fromMap(
    await _call<Object?>('syncMessageGuard', {
      'enabled': enabled,
      'apiBase': apiBase,
      'familyCode': familyCode,
      'memberName': memberName,
      'useThreat': useThreat,
      'voice': voice,
    }),
  );

  static Future<MessageGuardStatus?> status() async =>
      MessageGuardStatus.fromMap(await _call<Object?>('messageGuardStatus'));

  static Future<void> openAccessSettings() =>
      _call<bool>('openMessageGuardAccess');

  static Future<void> openAlertSettings() => _call<bool>('openAlertSettings');

  static Future<void> openAppDetails() => _call<bool>('openAppDetails');

  static Future<bool> selfTest() async =>
      await _call<bool>('messageGuardSelfTest') == true;

  static Future<void> clearHistory() => _call<bool>('clearMessageGuardHistory');

  static Future<List<Map<String, dynamic>>> history() async {
    final raw = await _call<String>('messageGuardHistory');
    if (raw == null) return const [];
    try {
      final list = jsonDecode(raw);
      if (list is! List) return const [];
      return list
          .whereType<Map>()
          .map((e) => Map<String, dynamic>.from(e))
          .toList();
    } on FormatException {
      return const [];
    }
  }

  /// The full server result saved when the link was caught, so opening it needs no new check.
  static Future<Map<String, dynamic>?> result(String id) async {
    final raw = await _call<String>('messageGuardResult', id);
    if (raw == null) return null;
    try {
      final body = jsonDecode(raw);
      return body is Map<String, dynamic> ? body : null;
    } on FormatException {
      return null;
    }
  }

  /// Result id (or "page") of the shield notification that opened the app.
  static Future<String?> initialTarget() =>
      _call<String>('getInitialGuardTarget');
}

const watchedApps = [
  'SMS',
  'Zalo',
  'Messenger',
  'Telegram',
  'Viber',
  'WhatsApp',
];

String guardStatusLine(MessageGuardStatus? status, bool enabledInApp) {
  if (!enabledInApp) return 'Chưa bật · Bấm để bật';
  if (status == null) return 'Đang bật';
  if (!status.access) return 'Còn 1 bước: cho phép đọc thông báo';
  return 'Đang canh tin SMS, Zalo, Messenger';
}

/// Wide home-screen card for the shield.
class MessageGuardHomeCard extends StatelessWidget {
  const MessageGuardHomeCard({
    super.key,
    required this.enabledInApp,
    required this.status,
    required this.onTap,
  });

  final bool enabledInApp;
  final MessageGuardStatus? status;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final on = enabledInApp && (status?.access ?? true);
    final needsStep = enabledInApp && status != null && !status!.access;
    final accent = on
        ? teal
        : needsStep
        ? const Color(0xFFD97706)
        : brandBlue;
    return DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(24),
        boxShadow: softShadow,
      ),
      child: Material(
        color: Colors.white,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(24),
          side: const BorderSide(color: Color(0xFFEDF0F6)),
        ),
        child: InkWell(
          customBorder: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(24),
          ),
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Row(
              children: [
                Container(
                  width: 46,
                  height: 46,
                  decoration: BoxDecoration(
                    color: accent.withValues(alpha: .12),
                    borderRadius: BorderRadius.circular(15),
                  ),
                  child: Icon(
                    Icons.mark_chat_read_rounded,
                    color: accent,
                    size: 23,
                  ),
                ),
                const SizedBox(width: 13),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                        'Tự bắt link trong tin nhắn',
                        style: TextStyle(
                          fontSize: 15,
                          height: 1.3,
                          fontWeight: FontWeight.w700,
                          color: ink,
                        ),
                      ),
                      const SizedBox(height: 3),
                      Text(
                        guardStatusLine(status, enabledInApp),
                        style: TextStyle(
                          fontSize: 12.5,
                          height: 1.4,
                          color: needsStep ? accent : muted,
                          fontWeight: needsStep
                              ? FontWeight.w600
                              : FontWeight.w400,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 10),
                _Pill(
                  label: on ? 'BẬT' : 'TẮT',
                  color: on ? teal : const Color(0xFF64748B),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _Pill extends StatelessWidget {
  const _Pill({required this.label, required this.color});
  final String label;
  final Color color;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
    decoration: BoxDecoration(
      color: color.withValues(alpha: .12),
      borderRadius: BorderRadius.circular(99),
    ),
    child: Text(
      label,
      style: TextStyle(
        color: color,
        fontSize: 11,
        fontWeight: FontWeight.w800,
        letterSpacing: .6,
      ),
    ),
  );
}

/// Screen where the user switches the shield on, grants access and sees caught links.
class MessageGuardPage extends StatefulWidget {
  const MessageGuardPage({
    super.key,
    required this.store,
    required this.onOpenResult,
    this.refreshEvery = const Duration(seconds: 3),
  });

  final AppStore store;
  final Future<void> Function(String id, String url) onOpenResult;
  final Duration refreshEvery;

  @override
  State<MessageGuardPage> createState() => _MessageGuardPageState();
}

class _MessageGuardPageState extends State<MessageGuardPage>
    with WidgetsBindingObserver {
  MessageGuardStatus? _status;
  bool _loaded = false;
  List<Map<String, dynamic>> _history = const [];
  Timer? _timer;
  AppStore get store => widget.store;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    store.addListener(_onStore);
    unawaited(_refresh());
    _timer = Timer.periodic(widget.refreshEvery, (_) => _refresh());
  }

  @override
  void dispose() {
    _timer?.cancel();
    store.removeListener(_onStore);
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  void _onStore() {
    if (mounted) setState(() {});
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // Coming back from Android settings: show the permission that was just granted.
    if (state == AppLifecycleState.resumed) unawaited(_refresh());
  }

  Future<void> _refresh() async {
    final status = await MessageGuardBridge.status();
    final history = await MessageGuardBridge.history();
    if (!mounted) return;
    setState(() {
      _status = status;
      _history = history;
      _loaded = true;
    });
  }

  Future<void> _toggle(bool value) async {
    await store.setMessageGuard(value);
    await _refresh();
    if (value && mounted && _status != null && !_status!.access) {
      await _explainAccess();
    }
  }

  Future<void> _explainAccess() async {
    final go = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Cho phép Lynveris đọc thông báo'),
        content: const Text(
          'Android sẽ mở trang "Truy cập thông báo". Hãy bật công tắc của '
          'Lynveris rồi bấm Quay lại.\n\n'
          'Lynveris chỉ đọc tin của SMS, Zalo, Messenger, Telegram, Viber, '
          'WhatsApp để tìm link. Chỉ đường link được gửi lên máy chủ để kiểm '
          'tra, nội dung tin nhắn không rời khỏi máy.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Để sau'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Mở cài đặt'),
          ),
        ],
      ),
    );
    if (go == true) await MessageGuardBridge.openAccessSettings();
  }

  Future<void> _selfTest() async {
    final started = await MessageGuardBridge.selfTest();
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          started
              ? 'Đã gửi một tin thử. Cảnh báo sẽ hiện sau vài giây.'
              : 'Chưa thử được. Hãy kiểm tra địa chỉ máy chủ trong Cài đặt.',
        ),
      ),
    );
  }

  Future<void> _clear() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Xoá danh sách link đã bắt?'),
        content: const Text('Chỉ xoá trên máy này.'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Huỷ'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Xoá'),
          ),
        ],
      ),
    );
    if (ok == true) {
      await MessageGuardBridge.clearHistory();
      await _refresh();
    }
  }

  @override
  Widget build(BuildContext context) {
    final unsupported = _loaded && _status == null;
    return Scaffold(
      backgroundColor: paper,
      appBar: AppBar(title: const Text('Tự bắt link')),
      body: PageBody(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const MissionHeader(
              label: 'TỰ ĐỘNG BẢO VỆ',
              title: 'Tự bắt link trong tin nhắn',
              description: 'Tin nhắn vừa đến có link là Lynveris tự kiểm tra. Không cần sao chép hay dán.',
              icon: Icons.mark_chat_read_rounded,
            ),
            const SizedBox(height: 14),
            if (unsupported)
              const SurfaceCard(
                child: InfoRow(
                  icon: Icons.phone_android_rounded,
                  title: 'Chỉ có trên điện thoại Android',
                  text: 'Hãy cài ứng dụng Lynveris trên điện thoại Android để dùng tính năng này.',
                ),
              )
            else ...[
              _statusCard(),
              const SizedBox(height: 14),
              _howCard(),
              const SizedBox(height: 14),
              _historyCard(),
            ],
            const SizedBox(height: 24),
          ],
        ),
      ),
    );
  }

  Widget _statusCard() {
    final s = _status;
    final on = store.messageGuardEnabled;
    final protecting = on && (s?.protecting ?? false);
    final (title, text, color, icon) = !on
        ? (
            'Chưa bật',
            'Bật lên để Lynveris tự canh link trong tin nhắn mới.',
            const Color(0xFF64748B),
            Icons.shield_outlined,
          )
        : protecting
        ? (
            'Đang bảo vệ',
            'Lynveris đang canh tin nhắn mới. Bạn cứ dùng điện thoại bình thường.',
            teal,
            Icons.verified_user_rounded,
          )
        : (
            'Còn 1 bước',
            'Cho phép Lynveris đọc thông báo để bắt đầu bảo vệ.',
            const Color(0xFFD97706),
            Icons.pending_actions_rounded,
          );
    return SurfaceCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Glyph(icon, color: color, size: 44),
              const SizedBox(width: 13),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      title,
                      style: TextStyle(
                        fontSize: 18,
                        fontWeight: FontWeight.w800,
                        color: color,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      text,
                      style: const TextStyle(color: muted, height: 1.45),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const Divider(height: 26),
          SwitchListTile.adaptive(
            contentPadding: EdgeInsets.zero,
            title: const Text(
              'Bật tự bắt link',
              style: TextStyle(fontWeight: FontWeight.w700),
            ),
            value: on,
            onChanged: _toggle,
          ),
          if (on && s != null) ...[
            _StepRow(
              done: s.access,
              title: 'Cho phép đọc thông báo',
              action: 'Cho phép',
              onAction: _explainAccess,
            ),
            _StepRow(
              done: s.alerts,
              title: 'Cho phép hiện cảnh báo',
              action: 'Cho phép',
              onAction: MessageGuardBridge.openAlertSettings,
            ),
            if (!s.access) ...[
              const SizedBox(height: 8),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: const Color(0xFFFFF7ED),
                  borderRadius: BorderRadius.circular(14),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'Công tắc của Lynveris bị mờ, không bật được?',
                      style: TextStyle(fontWeight: FontWeight.w700),
                    ),
                    const SizedBox(height: 4),
                    const Text(
                      'Với ứng dụng cài từ file APK, Android 13 trở lên khoá quyền này. '
                      'Mở Thông tin ứng dụng, bấm dấu ⋮ ở góc trên, chọn "Cho phép cài đặt '
                      'hạn chế", rồi quay lại bật.',
                      style: TextStyle(color: muted, height: 1.45),
                    ),
                    TextButton(
                      style: TextButton.styleFrom(padding: EdgeInsets.zero),
                      onPressed: MessageGuardBridge.openAppDetails,
                      child: const Text('Mở Thông tin ứng dụng'),
                    ),
                  ],
                ),
              ),
            ],
          ],
        ],
      ),
    );
  }

  Widget _howCard() => SurfaceCard(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const SectionTitle(Icons.route_rounded, 'Khi có tin nhắn mới có link'),
        const SizedBox(height: 10),
        const _RuleRow(
          color: teal,
          title: 'Link an toàn',
          text: 'Lynveris im lặng, không làm phiền bạn.',
        ),
        const _RuleRow(
          color: Color(0xFFD97706),
          title: 'Link đáng ngờ',
          text: 'Hiện thông báo nhắc kiểm tra kỹ trước khi bấm.',
        ),
        _RuleRow(
          color: const Color(0xFFDC2626),
          title: 'Link lừa đảo',
          text:
              '${['Hiện cảnh báo đỏ ngay trên màn hình', if (store.voiceAlertEnabled) 'đọc to lời cảnh báo', if (store.familyCode.isNotEmpty) 'báo người thân trong phòng gia đình'].join(', ')}.',
        ),
        const SizedBox(height: 8),
        Text(
          'Đang canh: ${watchedApps.join(' · ')}',
          style: const TextStyle(fontWeight: FontWeight.w600),
        ),
        const SizedBox(height: 8),
        const Text(
          'Chỉ đường link được gửi lên máy chủ Lynveris để kiểm tra. Nội dung tin '
          'nhắn không rời khỏi máy. Danh sách bên dưới chỉ lưu trên máy này.',
          style: TextStyle(color: muted, height: 1.45),
        ),
        const SizedBox(height: 12),
        OutlinedButton.icon(
          onPressed: store.apiBase.isEmpty ? null : _selfTest,
          icon: const Icon(Icons.notifications_active_outlined),
          label: const Text('Thử cảnh báo'),
        ),
      ],
    ),
  );

  Widget _historyCard() => SurfaceCard(
    padding: const EdgeInsets.fromLTRB(17, 17, 17, 8),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const SectionTitle(Icons.history_rounded, 'Link đã bắt gần đây'),
        const SizedBox(height: 6),
        if (_history.isEmpty)
          const Padding(
            padding: EdgeInsets.symmetric(vertical: 12),
            child: Text(
              'Chưa có link nào. Khi tin nhắn mới có link, kết quả sẽ hiện ở đây.',
              style: TextStyle(color: muted, height: 1.45),
            ),
          )
        else ...[
          for (final item in _history.take(20))
            _CaughtLinkRow(
              item: item,
              onTap: item['status'] == 'error'
                  ? null
                  : () => widget.onOpenResult(
                      '${item['id']}',
                      '${item['url'] ?? ''}',
                    ),
            ),
          Align(
            alignment: Alignment.centerRight,
            child: TextButton(
              onPressed: _clear,
              child: const Text('Xoá danh sách'),
            ),
          ),
        ],
      ],
    ),
  );
}

class _StepRow extends StatelessWidget {
  const _StepRow({
    required this.done,
    required this.title,
    required this.action,
    required this.onAction,
  });

  final bool done;
  final String title, action;
  final VoidCallback onAction;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 5),
    child: Row(
      children: [
        Icon(
          done ? Icons.check_circle_rounded : Icons.radio_button_unchecked,
          color: done ? teal : const Color(0xFFD97706),
          size: 22,
        ),
        const SizedBox(width: 10),
        Expanded(child: Text(title)),
        if (done)
          const Text(
            'Đã cho phép',
            style: TextStyle(color: teal, fontWeight: FontWeight.w600),
          )
        else
          FilledButton.tonal(onPressed: onAction, child: Text(action)),
      ],
    ),
  );
}

class _RuleRow extends StatelessWidget {
  const _RuleRow({
    required this.color,
    required this.title,
    required this.text,
  });

  final Color color;
  final String title, text;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 6),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: const EdgeInsets.only(top: 5),
          child: Container(
            width: 10,
            height: 10,
            decoration: BoxDecoration(color: color, shape: BoxShape.circle),
          ),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: Text.rich(
            TextSpan(
              children: [
                TextSpan(
                  text: '$title: ',
                  style: const TextStyle(fontWeight: FontWeight.w700),
                ),
                TextSpan(text: text),
              ],
            ),
            style: const TextStyle(height: 1.45),
          ),
        ),
      ],
    ),
  );
}

String _verdictLabel(String status, int score) => switch (status) {
  'high' => 'Lừa đảo · $score/100',
  'caution' => 'Cần cẩn thận · $score/100',
  'no_signs' => 'An toàn',
  _ => 'Chưa kiểm tra được',
};

class _CaughtLinkRow extends StatelessWidget {
  const _CaughtLinkRow({required this.item, required this.onTap});

  final Map<String, dynamic> item;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final status = '${item['status'] ?? ''}';
    final score = (item['score'] as num?)?.toInt() ?? 0;
    final color = verdictColor(status);
    final time = DateTime.fromMillisecondsSinceEpoch(
      (item['time'] as num?)?.toInt() ?? 0,
    );
    final test = item['test'] == true;
    final sender = '${item['sender'] ?? ''}'.trim();
    final source = [
      test ? 'Tin thử' : 'Tin ${item['app'] ?? ''}',
      if (!test && sender.isNotEmpty) 'từ $sender',
      formatTime(time.toIso8601String()),
    ].join(' · ');
    return InkWell(
      borderRadius: BorderRadius.circular(14),
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 9),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(verdictIcon(status), color: color, size: 26),
            const SizedBox(width: 11),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    '${item['host'] ?? ''}',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    textDirection: TextDirection.ltr,
                    style: const TextStyle(fontWeight: FontWeight.w700),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    _verdictLabel(status, score),
                    style: TextStyle(
                      color: color,
                      fontWeight: FontWeight.w600,
                      fontSize: 13,
                    ),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    source,
                    style: const TextStyle(color: muted, fontSize: 12.5),
                  ),
                ],
              ),
            ),
            if (onTap != null)
              const Padding(
                padding: EdgeInsets.only(top: 2),
                child: Icon(Icons.chevron_right_rounded, color: muted),
              ),
          ],
        ),
      ),
    );
  }
}
