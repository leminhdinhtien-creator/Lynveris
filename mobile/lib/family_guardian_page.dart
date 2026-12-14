import 'dart:async';
import 'dart:math';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'api.dart';
import 'store.dart';
import 'visuals.dart';
import 'voice_bridge.dart';

class FamilyGuardianPage extends StatefulWidget {
  const FamilyGuardianPage({super.key, required this.store, required this.api});
  final AppStore store;
  final ApiClient api;

  @override
  State<FamilyGuardianPage> createState() => _FamilyGuardianPageState();
}

class _FamilyGuardianPageState extends State<FamilyGuardianPage> {
  final _codeCtrl = TextEditingController();
  final _nameCtrl = TextEditingController();
  String _selectedRole = 'protected';
  bool _loading = false;
  String? _error;
  Map<String, dynamic>? _dashboard;
  Timer? _autoPollTimer;

  AppStore get store => widget.store;

  @override
  void initState() {
    super.initState();
    _selectedRole = store.familyRole;
    _codeCtrl.text = store.familyCode;
    _nameCtrl.text = store.familyMemberName;
    if (store.familyCode.isNotEmpty) {
      _refreshDashboard();
    }
    if (store.storage is DeviceStorage) {
      _autoPollTimer = Timer.periodic(
        const Duration(seconds: 3),
        (_) => _pollSilently(),
      );
    }
  }

  Future<void> _pollSilently() async {
    if (!mounted || _loading || store.familyCode.isEmpty) return;
    try {
      final dash = await widget.api.fetchFamilyDashboard(store);
      if (mounted) setState(() => _dashboard = dash);
    } catch (_) {}
  }

  @override
  void dispose() {
    _autoPollTimer?.cancel();
    _codeCtrl.dispose();
    _nameCtrl.dispose();
    super.dispose();
  }

  // 10 random chars from 31 unambiguous symbols (~49 bits) so rooms cannot be guessed.
  static const _codeAlphabet = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789';

  void _generateCode() {
    final rnd = Random.secure();
    String part() => List.generate(
      5,
      (_) => _codeAlphabet[rnd.nextInt(_codeAlphabet.length)],
    ).join();
    setState(() {
      _codeCtrl.text = 'GD-${part()}-${part()}';
      _error = null;
    });
  }

  Future<void> _joinRoom() async {
    final code = _codeCtrl.text.trim().toUpperCase();
    final name = _nameCtrl.text.trim();
    final codeChars = code.replaceAll(RegExp(r'[^A-Z0-9]'), '').length;
    if (codeChars < 12 || name.length < 2) {
      setState(() {
        _error =
            'Hãy nhập Tên hiển thị và Mã Gia Đình ít nhất 12 chữ/số, '
            'hoặc bấm "Tạo mã" (VD: GD-7KQ2M-X9TPA).';
      });
      return;
    }
    FocusScope.of(context).unfocus();
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final dash = await widget.api.joinFamilyRoom(
        store: store,
        familyCode: code,
        memberName: name,
        memberRole: _selectedRole,
      );
      await store.setFamilyRoom(
        code: code,
        memberName: name,
        role: _selectedRole,
      );
      if (mounted) setState(() => _dashboard = dash);
    } on ApiFailure catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _refreshDashboard() async {
    if (store.familyCode.isEmpty) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final dash = await widget.api.fetchFamilyDashboard(store);
      if (mounted) setState(() => _dashboard = dash);
    } on ApiFailure catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final connected = store.familyCode.isNotEmpty;
    return PageBody(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (connected)
            _buildRoomHero()
          else
            const MissionHeader(
              label: 'VÒNG TRÒN BẢO VỆ GIA ĐÌNH',
              title: 'Kết nối bảo vệ người thân',
              description: 'Khi máy Ông Bà/Bố Mẹ chạm phải link hay tin nhắn lừa đảo, báo động ĐỎ sẽ gửi ngay về máy Con cái.',
              icon: Icons.family_restroom_rounded,
            ),
          const SizedBox(height: 14),
          if (!connected) _buildSetupCard() else _buildConnectedDashboard(),
        ],
      ),
    );
  }

  Widget _buildRoomHero() {
    final dash = _dashboard ?? const {};
    final members = (dash['members'] as List? ?? const [])
        .whereType<Map>()
        .toList();
    final alerted = {
      for (final al in (dash['alerts'] as List? ?? const []).whereType<Map>())
        if (al['acknowledged'] != true) '${al['member_name']}',
    };
    final people = members.isEmpty
        ? [
            {
              'member_name': store.familyMemberName,
              'member_role': store.familyRole,
            },
          ]
        : members;
    return GlowPanel(
      borderRadius: BorderRadius.circular(26),
      glow2: const Color(0xFFF43F5E),
      padding: const EdgeInsets.fromLTRB(20, 18, 20, 18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SignalLabel('VÒNG TRÒN BẢO VỆ GIA ĐÌNH'),
          const SizedBox(height: 6),
          const Text(
            'Gia đình mình',
            style: TextStyle(
              color: Colors.white,
              fontSize: 24,
              fontWeight: FontWeight.w800,
              letterSpacing: -.5,
            ),
          ),
          const SizedBox(height: 4),
          Text(
            '${store.familyMemberName} · ${store.familyRole == 'guardian' ? 'Con cái / Người bảo hộ' : 'Ông Bà / Bố Mẹ (Được bảo vệ)'}',
            style: const TextStyle(
              color: Color(0xFFB4BED3),
              fontSize: 13.5,
              height: 1.4,
            ),
          ),
          const SizedBox(height: 18),
          Wrap(
            spacing: 14,
            runSpacing: 12,
            children: [
              for (final m in people)
                _MemberAvatar(
                  name: '${m['member_name']}',
                  guardian: m['member_role'] == 'guardian',
                  alerted: alerted.contains('${m['member_name']}'),
                ),
            ],
          ),
          const SizedBox(height: 18),
          Container(
            padding: const EdgeInsets.fromLTRB(16, 10, 10, 10),
            decoration: glassDecoration(radius: 18, alpha: .08),
            child: Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                        'Mã mời gia đình',
                        style: TextStyle(
                          color: Color(0xFFA7B1C6),
                          fontSize: 12,
                        ),
                      ),
                      const SizedBox(height: 2),
                      SelectableText(
                        store.familyCode,
                        style: const TextStyle(
                          color: Colors.white,
                          fontSize: 16,
                          fontWeight: FontWeight.w700,
                          letterSpacing: .6,
                        ),
                      ),
                    ],
                  ),
                ),
                FilledButton.icon(
                  onPressed: () async {
                    await Clipboard.setData(
                      ClipboardData(text: store.familyCode),
                    );
                    if (mounted) {
                      ScaffoldMessenger.of(context).showSnackBar(
                        SnackBar(
                          content: Text(
                            'Đã sao chép mã ${store.familyCode} để gửi cho người thân!',
                          ),
                        ),
                      );
                    }
                  },
                  style: FilledButton.styleFrom(
                    backgroundColor: Colors.white,
                    foregroundColor: night,
                    minimumSize: const Size(44, 44),
                    padding: const EdgeInsets.symmetric(horizontal: 14),
                    shape: const StadiumBorder(),
                  ),
                  icon: const Icon(Icons.copy_rounded, size: 16),
                  label: const Text('Sao chép'),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildSetupCard() => SurfaceCard(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const SectionTitle(
          Icons.family_restroom_rounded,
          'Thiết lập thiết bị này',
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            Expanded(
              child: _RoleOptionCard(
                icon: Icons.elderly_rounded,
                title: 'Ông Bà / Bố Mẹ',
                subtitle: 'Cần được bảo vệ',
                selected: _selectedRole == 'protected',
                onTap: () => setState(() => _selectedRole = 'protected'),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: _RoleOptionCard(
                icon: Icons.verified_user_outlined,
                title: 'Con Cái',
                subtitle: 'Nhận báo động SOS',
                selected: _selectedRole == 'guardian',
                onTap: () => setState(() => _selectedRole = 'guardian'),
              ),
            ),
          ],
        ),
        const SizedBox(height: 14),
        TextField(
          controller: _nameCtrl,
          decoration: InputDecoration(
            labelText: 'Tên gọi trong gia đình',
            hintText: _selectedRole == 'protected'
                ? 'VD: Điện thoại của Mẹ'
                : 'VD: Minh Tiến (Con)',
            prefixIcon: const Icon(Icons.person_outline_rounded),
          ),
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            Expanded(
              child: TextField(
                controller: _codeCtrl,
                textCapitalization: TextCapitalization.characters,
                decoration: const InputDecoration(
                  labelText: 'Mã Phòng Gia Đình',
                  hintText: 'VD: GD-7KQ2M-X9TPA',
                  prefixIcon: Icon(Icons.key_rounded),
                ),
              ),
            ),
            const SizedBox(width: 8),
            OutlinedButton(
              onPressed: _generateCode,
              child: const Text('Tạo mã'),
            ),
          ],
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
        const SizedBox(height: 16),
        PrimaryGradientButton(
          onPressed: _loading ? null : _joinRoom,
          icon: _loading
              ? const SizedBox.square(
                  dimension: 18,
                  child: CircularProgressIndicator(
                    strokeWidth: 2,
                    color: Colors.white,
                  ),
                )
              : const Icon(Icons.shield_rounded),
          label: _loading ? 'Đang kết nối…' : 'Kích hoạt Phòng Bảo Vệ Gia Đình',
        ),
      ],
    ),
  );

  Widget _buildConnectedDashboard() {
    final dash = _dashboard ?? const {};
    final alerts = (dash['alerts'] as List? ?? const [])
        .whereType<Map>()
        .toList();
    final unread = ((dash['unread_alerts'] as num?) ?? 0).round();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (store.familyRole == 'guardian') ...[
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
            decoration: BoxDecoration(
              color: const Color(0xFFECFDF5),
              borderRadius: BorderRadius.circular(18),
              border: Border.all(color: teal.withValues(alpha: .22)),
            ),
            child: const Row(
              children: [
                Icon(
                  Icons.notifications_active_outlined,
                  color: teal,
                  size: 19,
                ),
                SizedBox(width: 9),
                Expanded(
                  child: Text(
                    'Trực chiến SOS chạy ngầm đang bật · Máy bạn sẽ rung và xổ thông báo khẩn ngay cả khi thoát App hoặc tắt màn hình.',
                    style: TextStyle(
                      color: Color(0xFF065F46),
                      fontSize: 12.5,
                      fontWeight: FontWeight.w700,
                      height: 1.35,
                    ),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 12),
        ],
        Row(
          children: [
            TextButton.icon(
              onPressed: _loading ? null : _refreshDashboard,
              icon: const Icon(Icons.refresh_rounded, size: 18),
              label: const Text('Tải lại báo động'),
            ),
            const Spacer(),
            TextButton(
              onPressed: () async {
                await store.leaveFamilyRoom();
                if (mounted) setState(() => _dashboard = null);
              },
              style: TextButton.styleFrom(foregroundColor: muted),
              child: const Text(
                'Đổi mã / rời phòng',
                style: TextStyle(fontSize: 13),
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 4),
          child: Row(
            children: [
              if (unread > 0) ...[
                const Icon(
                  Icons.notification_important_rounded,
                  color: Color(0xFFBE123C),
                  size: 20,
                ),
                const SizedBox(width: 6),
              ],
              Expanded(
                child: Semantics(
                  header: true,
                  child: Text(
                    unread > 0
                        ? 'Có $unread báo động cần kiểm tra ngay'
                        : 'Nhật ký an toàn của gia đình',
                    style: TextStyle(
                      fontWeight: FontWeight.w700,
                      fontSize: 18,
                      letterSpacing: -.2,
                      color: unread > 0 ? const Color(0xFFBE123C) : ink,
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        if (_loading && alerts.isEmpty)
          const Padding(
            padding: EdgeInsets.all(24),
            child: Center(child: CircularProgressIndicator()),
          )
        else if (alerts.isEmpty)
          SurfaceCard(
            child: Row(
              children: [
                const Glyph(Icons.check_circle_outline_rounded, color: teal),
                const SizedBox(width: 14),
                const Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Gia đình đang an toàn',
                        style: TextStyle(
                          fontWeight: FontWeight.w800,
                          fontSize: 16,
                        ),
                      ),
                      SizedBox(height: 4),
                      Text(
                        'Chưa có thành viên nào chạm phải link hay tin nhắn lừa đảo nguy hiểm.',
                        style: TextStyle(color: muted, height: 1.4),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          )
        else
          for (final al in alerts)
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: _FamilyAlertCard(
                alert: al,
                onAcknowledge: () async {
                  await widget.api.ackFamilyAlert(store, '${al['id']}');
                  await _refreshDashboard();
                },
              ),
            ),
      ],
    );
  }
}

class _RoleOptionCard extends StatelessWidget {
  const _RoleOptionCard({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.selected,
    required this.onTap,
  });

  final IconData icon;
  final String title, subtitle;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => InkWell(
    borderRadius: BorderRadius.circular(16),
    onTap: onTap,
    child: Container(
      padding: const EdgeInsets.all(13),
      decoration: BoxDecoration(
        color: selected ? const Color(0xFFE3F6F0) : paper,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(
          color: selected ? teal : edge,
          width: selected ? 1.8 : 1,
        ),
      ),
      child: Column(
        children: [
          Icon(icon, color: selected ? teal : muted, size: 28),
          const SizedBox(height: 6),
          Text(
            title,
            textAlign: TextAlign.center,
            style: TextStyle(
              fontWeight: FontWeight.w800,
              color: selected ? teal : ink,
              fontSize: 13.5,
            ),
          ),
          const SizedBox(height: 2),
          Text(
            subtitle,
            textAlign: TextAlign.center,
            style: const TextStyle(color: muted, fontSize: 11.5),
          ),
        ],
      ),
    ),
  );
}

class _MemberAvatar extends StatelessWidget {
  const _MemberAvatar({
    required this.name,
    required this.guardian,
    required this.alerted,
  });
  final String name;
  final bool guardian, alerted;

  @override
  Widget build(BuildContext context) {
    final trimmed = name.trim();
    final initial = trimmed.isEmpty
        ? '?'
        : trimmed.characters.first.toUpperCase();
    final ring = alerted
        ? const [Color(0xFFFB7185), Color(0xFFE11D48)]
        : const [Color(0xFF34D399), Color(0xFF10B981)];
    final fill = guardian
        ? const [Color(0xFF5674FF), Color(0xFF1E3A8A)]
        : const [Color(0xFFF59E0B), Color(0xFF92400E)];
    return Semantics(
      label: '$name${alerted ? ', vừa có cảnh báo' : ''}',
      excludeSemantics: true,
      child: SizedBox(
        width: 70,
        child: Column(
          children: [
            Stack(
              clipBehavior: Clip.none,
              children: [
                Container(
                  width: 62,
                  height: 62,
                  padding: const EdgeInsets.all(3),
                  decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    gradient: LinearGradient(colors: ring),
                    boxShadow: alerted
                        ? const [
                            BoxShadow(color: Color(0x8CF43F5E), blurRadius: 20),
                          ]
                        : null,
                  ),
                  child: Container(
                    alignment: Alignment.center,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      border: Border.all(color: night, width: 3),
                      gradient: LinearGradient(
                        begin: Alignment.topLeft,
                        end: Alignment.bottomRight,
                        colors: fill,
                      ),
                    ),
                    child: Text(
                      initial,
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 20,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                  ),
                ),
                if (alerted)
                  Positioned(
                    right: -2,
                    top: -2,
                    child: Container(
                      width: 20,
                      height: 20,
                      alignment: Alignment.center,
                      decoration: BoxDecoration(
                        color: const Color(0xFFF43F5E),
                        shape: BoxShape.circle,
                        border: Border.all(color: night, width: 2),
                      ),
                      child: const Text(
                        '!',
                        style: TextStyle(
                          color: Colors.white,
                          fontSize: 11,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                    ),
                  ),
              ],
            ),
            const SizedBox(height: 7),
            Text(
              name,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              textAlign: TextAlign.center,
              style: const TextStyle(
                color: Colors.white,
                fontSize: 12.5,
                fontWeight: FontWeight.w600,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _FamilyAlertCard extends StatelessWidget {
  const _FamilyAlertCard({required this.alert, required this.onAcknowledge});
  final Map alert;
  final VoidCallback onAcknowledge;

  static const _rose = Color(0xFFBE123C);

  @override
  Widget build(BuildContext context) {
    final ack = alert['acknowledged'] == true;
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(24),
        border: Border.all(
          color: ack ? const Color(0xFFEDF0F6) : const Color(0xFFFFE4E8),
        ),
        boxShadow: ack
            ? softShadow
            : const [
                BoxShadow(
                  color: Color(0x0A0F172A),
                  blurRadius: 2,
                  offset: Offset(0, 1),
                ),
                BoxShadow(
                  color: Color(0x1FE11D48),
                  blurRadius: 30,
                  offset: Offset(0, 12),
                ),
              ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                width: 46,
                height: 46,
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(15),
                  gradient: LinearGradient(
                    begin: Alignment.topCenter,
                    end: Alignment.bottomCenter,
                    colors: ack
                        ? const [Color(0xFF34D399), Color(0xFF059669)]
                        : const [Color(0xFFFB7185), Color(0xFFE11D48)],
                  ),
                ),
                child: Icon(
                  ack ? Icons.verified_user_rounded : Icons.gpp_maybe_rounded,
                  color: Colors.white,
                  size: 23,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '${alert['member_name']} · Điểm rủi ro ${alert['risk_score']}/100',
                      style: TextStyle(
                        fontWeight: FontWeight.w700,
                        fontSize: 13,
                        color: ack ? muted : _rose,
                      ),
                    ),
                    const SizedBox(height: 3),
                    Text(
                      '${alert['title']}',
                      style: const TextStyle(
                        fontWeight: FontWeight.w700,
                        fontSize: 15.5,
                        height: 1.35,
                      ),
                    ),
                  ],
                ),
              ),
              IconButton(
                tooltip: 'Đọc giọng nói cảnh báo',
                onPressed: () => VoiceBridge.speak(
                  'Báo động gia đình! Thiết bị của ${alert['member_name']} vừa gặp cảnh báo: ${alert['title']}. Hãy gọi điện kiểm tra ngay.',
                ),
                icon: const Icon(Icons.volume_up_rounded, size: 20),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
            decoration: BoxDecoration(
              color: ack ? const Color(0xFFF1F4F9) : const Color(0xFFFFF1F3),
              borderRadius: BorderRadius.circular(8),
            ),
            child: Text(
              'Đối tượng: ${alert['target_display']}',
              style: TextStyle(
                color: ack ? muted : _rose,
                fontWeight: FontWeight.w600,
                fontSize: 12.5,
              ),
            ),
          ),
          const SizedBox(height: 8),
          Text(
            '${alert['detail']}',
            style: const TextStyle(color: muted, fontSize: 13.5, height: 1.5),
          ),
          const SizedBox(height: 12),
          Wrap(
            alignment: WrapAlignment.spaceBetween,
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: 8,
            runSpacing: 8,
            children: [
              Text(
                formatTime(alert['created_at'] as String?),
                style: const TextStyle(color: muted, fontSize: 12),
              ),
              if (!ack)
                FilledButton.icon(
                  onPressed: onAcknowledge,
                  style: FilledButton.styleFrom(
                    backgroundColor: night,
                    minimumSize: const Size(44, 46),
                    padding: const EdgeInsets.symmetric(horizontal: 16),
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(15),
                    ),
                  ),
                  icon: const Icon(Icons.phone_callback_rounded, size: 17),
                  label: const Text('Đã gọi nhắc người thân'),
                )
              else
                const Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(Icons.check_circle_rounded, color: teal, size: 17),
                    SizedBox(width: 5),
                    Text(
                      'Đã xác nhận an toàn',
                      style: TextStyle(
                        color: teal,
                        fontWeight: FontWeight.w700,
                        fontSize: 13,
                      ),
                    ),
                  ],
                ),
            ],
          ),
        ],
      ),
    );
  }
}
