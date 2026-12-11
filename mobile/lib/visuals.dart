import 'dart:math' as math;

import 'package:flutter/material.dart';

const ink = Color(0xFF0F172A);
const night = Color(0xFF0F1D3A);
const brandBlue = Color(0xFF2563EB);
const brandIndigo = Color(0xFF1D4ED8);
const brandSky = Color(0xFF0EA5E9);
const paper = Color(0xFFF4F7FC);
const teal = Color(0xFF059669);
const aqua = Color(0xFF38BDF8);
const muted = Color(0xFF64748B);
const edge = Color(0xFFE2E8F0);
const moon = Color(0xFFCBD5E1);

ThemeData lynverisTheme() {
  final scheme = ColorScheme.fromSeed(seedColor: brandBlue).copyWith(
    primary: brandBlue,
    onPrimary: Colors.white,
    secondary: teal,
    surface: Colors.white,
    onSurface: ink,
    onSurfaceVariant: muted,
    outlineVariant: edge,
    secondaryContainer: const Color(0xFFDBEAFE),
    onSecondaryContainer: brandIndigo,
  );
  final inputBorder = OutlineInputBorder(
    borderRadius: BorderRadius.circular(16),
    borderSide: const BorderSide(color: Color(0xFFD6E0EE)),
  );
  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    scaffoldBackgroundColor: paper,
    dividerColor: edge,
    textTheme: ThemeData.light().textTheme.apply(
      bodyColor: ink,
      displayColor: ink,
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: Colors.white,
      foregroundColor: ink,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      scrolledUnderElevation: 0.5,
      titleTextStyle: TextStyle(
        color: ink,
        fontSize: 18.5,
        fontWeight: FontWeight.w800,
      ),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        backgroundColor: brandBlue,
        foregroundColor: Colors.white,
        minimumSize: const Size(48, 52),
        elevation: 0,
        textStyle: const TextStyle(
          fontSize: 15.5,
          fontWeight: FontWeight.w800,
          letterSpacing: -.1,
        ),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        foregroundColor: ink,
        minimumSize: const Size(48, 48),
        side: const BorderSide(color: Color(0xFFCBD5E1)),
        textStyle: const TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(15)),
      ),
    ),
    chipTheme: ChipThemeData(
      backgroundColor: const Color(0xFFF1F5F9),
      selectedColor: const Color(0xFFDBEAFE),
      side: const BorderSide(color: Color(0xFFE2E8F0)),
      labelStyle: const TextStyle(
        color: ink,
        fontSize: 13,
        fontWeight: FontWeight.w700,
      ),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: const Color(0xFFF8FAFC),
      hintStyle: const TextStyle(
        color: Color(0xFF94A3B8),
        fontSize: 14.5,
        fontWeight: FontWeight.w500,
      ),
      contentPadding: const EdgeInsets.symmetric(horizontal: 15, vertical: 14),
      border: inputBorder,
      enabledBorder: inputBorder,
      focusedBorder: inputBorder.copyWith(
        borderSide: const BorderSide(color: brandBlue, width: 1.7),
      ),
    ),
    navigationBarTheme: NavigationBarThemeData(
      height: 66,
      backgroundColor: Colors.white,
      surfaceTintColor: Colors.transparent,
      indicatorColor: const Color(0xFFDBEAFE),
      iconTheme: WidgetStateProperty.resolveWith((states) {
        if (states.contains(WidgetState.selected)) {
          return const IconThemeData(color: brandBlue, size: 23);
        }
        return const IconThemeData(color: Color(0xFF64748B), size: 22);
      }),
      labelTextStyle: WidgetStateProperty.resolveWith((states) {
        if (states.contains(WidgetState.selected)) {
          return const TextStyle(
            color: brandBlue,
            fontWeight: FontWeight.w800,
            fontSize: 11.5,
          );
        }
        return const TextStyle(
          color: Color(0xFF64748B),
          fontWeight: FontWeight.w600,
          fontSize: 11.5,
        );
      }),
    ),
    bottomSheetTheme: const BottomSheetThemeData(
      backgroundColor: paper,
      showDragHandle: true,
    ),
    dialogTheme: const DialogThemeData(backgroundColor: Colors.white),
    snackBarTheme: SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      backgroundColor: ink,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
      contentTextStyle: const TextStyle(
        color: Colors.white,
        fontWeight: FontWeight.w600,
      ),
    ),
  );
}

class ModernPillItem {
  const ModernPillItem({required this.label, required this.icon});
  final String label;
  final IconData icon;
}

/// Sleek iOS / Fintech sliding-style pill tab bar that never wraps or clips on 360dp phones.
class ModernPillTabs extends StatelessWidget {
  const ModernPillTabs({
    super.key,
    required this.items,
    required this.selectedIndex,
    required this.onChanged,
  });

  final List<ModernPillItem> items;
  final int selectedIndex;
  final ValueChanged<int> onChanged;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(4),
    decoration: BoxDecoration(
      color: const Color(0xFFE8EEF7),
      borderRadius: BorderRadius.circular(16),
    ),
    child: Row(
      children: [
        for (var i = 0; i < items.length; i++)
          Expanded(
            child: GestureDetector(
              behavior: HitTestBehavior.opaque,
              onTap: () => onChanged(i),
              child: AnimatedContainer(
                duration: const Duration(milliseconds: 180),
                curve: Curves.easeOutCubic,
                padding: const EdgeInsets.symmetric(
                  horizontal: 8,
                  vertical: 10,
                ),
                decoration: BoxDecoration(
                  color: i == selectedIndex ? Colors.white : Colors.transparent,
                  borderRadius: BorderRadius.circular(12.5),
                  boxShadow: i == selectedIndex
                      ? const [
                          BoxShadow(
                            color: Color(0x140F172A),
                            blurRadius: 8,
                            offset: Offset(0, 2),
                          ),
                        ]
                      : null,
                ),
                child: FittedBox(
                  fit: BoxFit.scaleDown,
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(
                        items[i].icon,
                        size: 16,
                        color: i == selectedIndex ? brandBlue : muted,
                      ),
                      const SizedBox(width: 5),
                      Text(
                        items[i].label,
                        style: TextStyle(
                          color: i == selectedIndex ? brandIndigo : muted,
                          fontWeight: i == selectedIndex
                              ? FontWeight.w800
                              : FontWeight.w600,
                          fontSize: 13,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
      ],
    ),
  );
}

/// Vibrant Sapphire gradient CTA button with soft glow shadow.
class PrimaryGradientButton extends StatelessWidget {
  const PrimaryGradientButton({
    super.key,
    required this.onPressed,
    required this.icon,
    required this.label,
  });

  final VoidCallback? onPressed;
  final Widget icon;
  final String label;

  @override
  Widget build(BuildContext context) {
    final enabled = onPressed != null;
    return DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(16),
        gradient: enabled
            ? const LinearGradient(
                colors: [brandIndigo, brandBlue, Color(0xFF0284C7)],
                begin: Alignment.centerLeft,
                end: Alignment.centerRight,
              )
            : null,
        color: enabled ? null : const Color(0xFFCBD5E1),
        boxShadow: enabled
            ? const [
                BoxShadow(
                  color: Color(0x362563EB),
                  blurRadius: 16,
                  offset: Offset(0, 6),
                ),
              ]
            : null,
      ),
      child: Material(
        type: MaterialType.transparency,
        child: InkWell(
          borderRadius: BorderRadius.circular(16),
          onTap: onPressed,
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: 52),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 13),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  IconTheme(
                    data: const IconThemeData(color: Colors.white, size: 20),
                    child: icon,
                  ),
                  const SizedBox(width: 9),
                  Flexible(
                    child: Text(
                      label,
                      textAlign: TextAlign.center,
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 15.5,
                        fontWeight: FontWeight.w800,
                        letterSpacing: -.1,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class SurfaceCard extends StatelessWidget {
  const SurfaceCard({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(17),
  });
  final Widget child;
  final EdgeInsetsGeometry padding;

  @override
  Widget build(BuildContext context) => Container(
    width: double.infinity,
    padding: padding,
    decoration: BoxDecoration(
      color: Colors.white,
      borderRadius: BorderRadius.circular(22),
      border: Border.all(color: const Color(0xFFE6ECF5)),
      boxShadow: const [
        BoxShadow(
          color: Color(0x0A0F172A),
          blurRadius: 20,
          offset: Offset(0, 6),
        ),
      ],
    ),
    child: Material(type: MaterialType.transparency, child: child),
  );
}

/// Signature Lynveris Brand Mark (Option 1: Interlocking L+V Monogram Shield).
class LynverisLogoMark extends StatelessWidget {
  const LynverisLogoMark({super.key, this.size = 40, this.elevated = true});

  final double size;
  final bool elevated;

  @override
  Widget build(BuildContext context) => Container(
    width: size,
    height: size,
    decoration: BoxDecoration(
      borderRadius: BorderRadius.circular(size * .235),
      boxShadow: elevated
          ? const [
              BoxShadow(
                color: Color(0x361D4ED8),
                blurRadius: 11,
                offset: Offset(0, 4),
              ),
            ]
          : null,
    ),
    child: CustomPaint(
      size: Size.square(size),
      painter: const _LvMonogramShieldPainter(),
    ),
  );
}

class _LvMonogramShieldPainter extends CustomPainter {
  const _LvMonogramShieldPainter();

  @override
  void paint(Canvas canvas, Size size) {
    final s = size.shortestSide / 120.0;
    final rect = Offset.zero & size;
    final rrect = RRect.fromRectAndRadius(rect, Radius.circular(28 * s));

    canvas.save();
    canvas.clipRRect(rrect);

    // 1. Deep Sapphire-to-Sky squircle background
    final bgPaint = Paint()
      ..shader = const LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: [Color(0xFF172554), Color(0xFF1D4ED8), Color(0xFF0284C7)],
        stops: [0.0, 0.52, 1.0],
      ).createShader(rect);
    canvas.drawRect(rect, bgPaint);

    // 2. Top-right ambient light orb
    canvas.drawCircle(
      Offset(96 * s, 22 * s),
      34 * s,
      Paint()..color = const Color(0xFF60A5FA).withValues(alpha: .17),
    );

    // 3. Subtle translucent shield contour
    final shield = Path()
      ..moveTo(60 * s, 17 * s)
      ..lineTo(93 * s, 30 * s)
      ..lineTo(93 * s, 59 * s)
      ..cubicTo(93 * s, 81 * s, 79 * s, 97 * s, 60 * s, 104 * s)
      ..cubicTo(41 * s, 97 * s, 27 * s, 81 * s, 27 * s, 59 * s)
      ..lineTo(27 * s, 30 * s)
      ..close();
    canvas.drawPath(
      shield,
      Paint()..color = Colors.white.withValues(alpha: .09),
    );
    canvas.drawPath(
      shield,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.0 * s
        ..color = const Color(0xFF93C5FD).withValues(alpha: .34),
    );

    // 4. Bold pure-white 'L' left pillar
    final lPath = Path()
      ..moveTo(43 * s, 37 * s)
      ..lineTo(43 * s, 73 * s)
      ..lineTo(67 * s, 73 * s);
    canvas.drawPath(
      lPath,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 9.5 * s
        ..strokeCap = StrokeCap.round
        ..strokeJoin = StrokeJoin.round
        ..color = Colors.white,
    );

    // 5. Interlocking Sky-to-Emerald 'V' verification check
    final vPath = Path()
      ..moveTo(54 * s, 57 * s)
      ..lineTo(66 * s, 73 * s)
      ..lineTo(84 * s, 41 * s);
    final vBounds = Rect.fromLTRB(52 * s, 39 * s, 86 * s, 75 * s);
    canvas.drawPath(
      vPath,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 9.5 * s
        ..strokeCap = StrokeCap.round
        ..strokeJoin = StrokeJoin.round
        ..shader = const LinearGradient(
          begin: Alignment.bottomLeft,
          end: Alignment.topRight,
          colors: [Color(0xFF38BDF8), Color(0xFF34D399)],
        ).createShader(vBounds),
    );

    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant _LvMonogramShieldPainter oldDelegate) => false;
}

class Glyph extends StatelessWidget {
  const Glyph(this.icon, {super.key, this.color = brandBlue, this.size = 40});
  final IconData icon;
  final Color color;
  final double size;

  @override
  Widget build(BuildContext context) => Container(
    width: size,
    height: size,
    decoration: BoxDecoration(
      color: color.withValues(alpha: .11),
      borderRadius: BorderRadius.circular(size * .32),
    ),
    child: Icon(icon, size: size * .52, color: color),
  );
}

class SignalLabel extends StatelessWidget {
  const SignalLabel(
    this.text, {
    super.key,
    this.color = const Color(0xFF93C5FD),
  });
  final String text;
  final Color color;

  @override
  Widget build(BuildContext context) => Text(
    text,
    style: TextStyle(
      color: color,
      fontSize: 10,
      fontWeight: FontWeight.w800,
      letterSpacing: 1.3,
      height: 1.35,
    ),
  );
}

/// The artwork never encodes detections. Its rings and markers are decorative.
class RadarArt extends StatelessWidget {
  const RadarArt({
    super.key,
    required this.size,
    this.color = const Color(0xFF60A5FA),
    this.rotation,
    this.icon = Icons.shield_outlined,
  });
  final double size;
  final Color color;
  final Animation<double>? rotation;
  final IconData icon;

  @override
  Widget build(BuildContext context) => ExcludeSemantics(
    child: RepaintBoundary(
      child: SizedBox.square(
        dimension: size,
        child: CustomPaint(
          painter: _RadarPainter(color, rotation),
          child: Center(
            child: LynverisLogoMark(size: size * .33, elevated: true),
          ),
        ),
      ),
    ),
  );
}

class _RadarPainter extends CustomPainter {
  _RadarPainter(this.color, this.rotation) : super(repaint: rotation);
  final Color color;
  final Animation<double>? rotation;

  @override
  void paint(Canvas canvas, Size size) {
    final center = size.center(Offset.zero);
    final radius = size.shortestSide * .40;
    final bounds = Rect.fromCircle(center: center, radius: radius);
    final angle = (rotation?.value ?? .83) * math.pi * 2;
    final glow = Paint()
      ..shader = RadialGradient(
        colors: [color.withValues(alpha: .18), color.withValues(alpha: 0)],
      ).createShader(bounds);
    canvas.drawCircle(center, radius, glow);
    final line = Paint()
      ..color = color.withValues(alpha: .22)
      ..strokeWidth = 1
      ..style = PaintingStyle.stroke;
    for (final ratio in [.43, .68, .99]) {
      canvas.drawCircle(center, radius * ratio, line);
    }
    canvas.drawLine(
      center - Offset(radius, 0),
      center + Offset(radius, 0),
      line,
    );
    canvas.drawLine(
      center - Offset(0, radius),
      center + Offset(0, radius),
      line,
    );
    canvas.save();
    canvas.translate(center.dx, center.dy);
    canvas.rotate(angle);
    final local = Rect.fromCircle(center: Offset.zero, radius: radius);
    final sweep = Paint()
      ..shader = SweepGradient(
        colors: [
          color.withValues(alpha: 0),
          color.withValues(alpha: 0),
          color.withValues(alpha: .42),
        ],
        stops: const [0, .79, 1],
      ).createShader(local);
    canvas.drawCircle(Offset.zero, radius, sweep);
    canvas.drawLine(
      Offset.zero,
      Offset(radius, 0),
      Paint()
        ..color = color.withValues(alpha: .85)
        ..strokeWidth = 1.4,
    );
    canvas.restore();
  }

  @override
  bool shouldRepaint(_RadarPainter oldDelegate) =>
      color != oldDelegate.color || rotation != oldDelegate.rotation;
}

class MissionHeader extends StatelessWidget {
  const MissionHeader({
    super.key,
    required this.label,
    required this.title,
    required this.description,
    this.icon = Icons.shield_outlined,
    this.accent = const Color(0xFF93C5FD),
  });
  final String label, title, description;
  final IconData icon;
  final Color accent;

  @override
  Widget build(BuildContext context) => Container(
    width: double.infinity,
    clipBehavior: Clip.antiAlias,
    decoration: BoxDecoration(
      borderRadius: BorderRadius.circular(22),
      gradient: const LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: [Color(0xFF172554), Color(0xFF1D4ED8), Color(0xFF0284C7)],
      ),
      boxShadow: const [
        BoxShadow(
          color: Color(0x241D4ED8),
          blurRadius: 18,
          offset: Offset(0, 8),
        ),
      ],
    ),
    child: Padding(
      padding: const EdgeInsets.fromLTRB(18, 16, 18, 17),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.center,
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                SignalLabel(label, color: accent),
                const SizedBox(height: 5),
                Text(
                  title.replaceAll('\n', ' '),
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 20,
                    height: 1.2,
                    fontWeight: FontWeight.w800,
                    letterSpacing: -.3,
                  ),
                ),
                const SizedBox(height: 5),
                Text(
                  description,
                  style: const TextStyle(
                    color: Color(0xFFDBEAFE),
                    fontSize: 12.8,
                    height: 1.4,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(width: 12),
          Container(
            width: 48,
            height: 48,
            decoration: BoxDecoration(
              color: Colors.white.withValues(alpha: .16),
              borderRadius: BorderRadius.circular(15),
              border: Border.all(color: Colors.white.withValues(alpha: .22)),
            ),
            child: Icon(icon, color: Colors.white, size: 25),
          ),
        ],
      ),
    ),
  );
}

class ScanPanel extends StatefulWidget {
  const ScanPanel({super.key, required this.host, required this.onBack});
  final String host;
  final VoidCallback onBack;

  @override
  State<ScanPanel> createState() => _ScanPanelState();
}

class _ScanPanelState extends State<ScanPanel>
    with SingleTickerProviderStateMixin {
  late final _rotation = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1550),
  );

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (MediaQuery.disableAnimationsOf(context)) {
      _rotation.stop();
    } else if (!_rotation.isAnimating) {
      _rotation.repeat();
    }
  }

  @override
  void dispose() {
    _rotation.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, constraints) => DecoratedBox(
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          colors: [Color(0xFF172554), Color(0xFF0F172A)],
        ),
      ),
      child: SingleChildScrollView(
        padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 22),
        child: ConstrainedBox(
          constraints: BoxConstraints(
            minHeight: math.max(0, constraints.maxHeight - 44),
          ),
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const SignalLabel('LYNVERIS  ·  PHÂN TÍCH ĐA TẦNG'),
                  const SizedBox(height: 8),
                  RadarArt(
                    size: constraints.maxHeight < 470 ? 168 : 220,
                    rotation: MediaQuery.disableAnimationsOf(context)
                        ? null
                        : _rotation,
                  ),
                  const SizedBox(height: 8),
                  Semantics(
                    liveRegion: true,
                    child: const Text(
                      'Đang kiểm tra đường link…',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        color: Colors.white,
                        fontSize: 22,
                        height: 1.25,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                  ),
                  if (widget.host.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 12,
                        vertical: 6,
                      ),
                      decoration: BoxDecoration(
                        color: Colors.white.withValues(alpha: .1),
                        borderRadius: BorderRadius.circular(999),
                      ),
                      child: Text(
                        widget.host,
                        textAlign: TextAlign.center,
                        textDirection: TextDirection.ltr,
                        style: const TextStyle(
                          color: Color(0xFF93C5FD),
                          fontWeight: FontWeight.w700,
                          fontSize: 13.5,
                        ),
                      ),
                    ),
                  ],
                  const SizedBox(height: 12),
                  const Text(
                    'Đang mở thử an toàn trong Sandbox & đối chiếu 12 nguồn an ninh…',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: moon, height: 1.5, fontSize: 13.5),
                  ),
                  const SizedBox(height: 18),
                  TextButton.icon(
                    onPressed: widget.onBack,
                    style: TextButton.styleFrom(
                      foregroundColor: Colors.white,
                      minimumSize: const Size(48, 48),
                    ),
                    icon: const Icon(Icons.arrow_back_rounded),
                    label: const Text('Quay lại'),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    ),
  );
}

class PageBody extends StatelessWidget {
  const PageBody({super.key, required this.child});
  final Widget child;
  @override
  Widget build(BuildContext context) => SingleChildScrollView(
    padding: EdgeInsets.symmetric(
      horizontal: MediaQuery.sizeOf(context).width < 500 ? 15 : 36,
      vertical: 12,
    ),
    child: Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 680),
        child: child,
      ),
    ),
  );
}

class SectionTitle extends StatelessWidget {
  const SectionTitle(this.icon, this.title, {super.key});
  final IconData icon;
  final String title;

  @override
  Widget build(BuildContext context) => Row(
    children: [
      Glyph(icon, size: 34),
      const SizedBox(width: 10),
      Expanded(
        child: Text(
          title,
          style: const TextStyle(
            fontSize: 16.5,
            height: 1.25,
            fontWeight: FontWeight.w800,
          ),
        ),
      ),
    ],
  );
}

class Eyebrow extends StatelessWidget {
  const Eyebrow(this.text, {super.key});
  final String text;
  @override
  Widget build(BuildContext context) => Text(
    text,
    style: const TextStyle(
      fontSize: 10.5,
      letterSpacing: 1.3,
      fontWeight: FontWeight.w800,
      color: brandBlue,
    ),
  );
}

class InfoRow extends StatelessWidget {
  const InfoRow({
    super.key,
    required this.icon,
    required this.title,
    required this.text,
  });
  final IconData icon;
  final String title, text;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 11),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Glyph(icon, size: 38),
        const SizedBox(width: 13),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                title,
                style: const TextStyle(
                  fontSize: 15.5,
                  fontWeight: FontWeight.w800,
                  height: 1.35,
                ),
              ),
              const SizedBox(height: 4),
              Text(
                text,
                style: const TextStyle(
                  fontSize: 13.8,
                  color: muted,
                  height: 1.5,
                ),
              ),
            ],
          ),
        ),
      ],
    ),
  );
}

String formatTime(String? value) {
  final d = DateTime.tryParse(value ?? '')?.toLocal();
  if (d == null) {
    return 'Không có thời điểm';
  }
  String p(int n) => n.toString().padLeft(2, '0');
  return '${p(d.hour)}:${p(d.minute)} · ${p(d.day)}/${p(d.month)}/${d.year}';
}

Color verdictColor(String v) => switch (v) {
  'high' => const Color(0xFFDC2626),
  'caution' => const Color(0xFFD97706),
  'no_signs' => teal,
  _ => const Color(0xFF475569),
};
IconData verdictIcon(String v) => switch (v) {
  'high' => Icons.gpp_bad_rounded,
  'caution' => Icons.warning_amber_rounded,
  'no_signs' => Icons.verified_user_rounded,
  _ => Icons.help_outline_rounded,
};
