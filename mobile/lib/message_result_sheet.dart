import 'package:flutter/material.dart';

import 'visuals.dart';
import 'voice_bridge.dart';

class MessageAnalysisPage extends StatefulWidget {
  const MessageAnalysisPage({
    super.key,
    required this.data,
    required this.autoSpeak,
    this.onScanUrl,
  });

  final Map<String, dynamic> data;
  final bool autoSpeak;
  final ValueChanged<String>? onScanUrl;

  @override
  State<MessageAnalysisPage> createState() => _MessageAnalysisPageState();
}

class _MessageAnalysisPageState extends State<MessageAnalysisPage> {
  @override
  void initState() {
    super.initState();
    final verdict = widget.data['verdict'] as String?;
    final voice = widget.data['voice_warning'] as String?;
    if (widget.autoSpeak && verdict == 'high' && voice != null) {
      VoiceBridge.speak(voice);
    }
  }

  @override
  void dispose() {
    VoiceBridge.stop();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final d = widget.data;
    final verdict = (d['verdict'] as String?) ?? 'caution';
    final score = ((d['risk_score'] as num?) ?? 0).round();
    final color = verdictColor(verdict);
    final tactics = (d['tactics'] as List? ?? const [])
        .whereType<Map>()
        .toList();
    final lookups = (d['entity_lookups'] as List? ?? const [])
        .whereType<Map>()
        .toList();
    final voice = (d['voice_warning'] as String?) ?? '';

    return Scaffold(
      appBar: AppBar(
        title: const Text('Phân tích tin nhắn'),
        actions: [
          if (voice.isNotEmpty)
            IconButton(
              tooltip: 'Nghe giọng nói cảnh báo',
              onPressed: () => VoiceBridge.speak(voice),
              icon: const Icon(Icons.volume_up_rounded),
            ),
        ],
      ),
      body: SafeArea(
        child: PageBody(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              SurfaceCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Glyph(verdictIcon(verdict), color: color, size: 46),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                '${d['verdict_title'] ?? ''}',
                                style: TextStyle(
                                  color: color,
                                  fontSize: 20,
                                  fontWeight: FontWeight.w900,
                                  height: 1.2,
                                ),
                              ),
                              const SizedBox(height: 4),
                              Text(
                                'Điểm rủi ro tâm lý & thực thể: $score/100',
                                style: const TextStyle(
                                  color: muted,
                                  fontWeight: FontWeight.w700,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                    if (d['family_alert_sent'] == true) ...[
                      const SizedBox(height: 12),
                      Container(
                        padding: const EdgeInsets.all(10),
                        decoration: BoxDecoration(
                          color: const Color(0xFFFFEEF0),
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: const Row(
                          children: [
                            Icon(
                              Icons.notifications_active_rounded,
                              color: Color(0xFFA83331),
                              size: 18,
                            ),
                            SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                'Đã tự động gửi báo động SOS về Phòng Bảo Vệ Gia Đình!',
                                style: TextStyle(
                                  color: Color(0xFFA83331),
                                  fontWeight: FontWeight.w800,
                                  fontSize: 12.5,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                    const SizedBox(height: 12),
                    Container(
                      padding: const EdgeInsets.all(13),
                      decoration: BoxDecoration(
                        color: paper,
                        borderRadius: BorderRadius.circular(14),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Eyebrow('LỜI KHUYÊN HÀNH ĐỘNG NGAY'),
                          const SizedBox(height: 5),
                          Text(
                            '${d['advice'] ?? ''}',
                            style: const TextStyle(
                              fontWeight: FontWeight.w700,
                              height: 1.45,
                            ),
                          ),
                        ],
                      ),
                    ),
                    if (voice.isNotEmpty) ...[
                      const SizedBox(height: 10),
                      OutlinedButton.icon(
                        onPressed: () => VoiceBridge.speak(voice),
                        icon: const Icon(Icons.volume_up_rounded),
                        label: const Text(
                          'Đọc to lời cảnh báo cho người lớn tuổi',
                        ),
                      ),
                    ],
                  ],
                ),
              ),
              if (tactics.isNotEmpty) ...[
                const SizedBox(height: 14),
                SurfaceCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const SectionTitle(
                        Icons.psychology_alt_outlined,
                        'Kịch bản thao túng tâm lý phát hiện được',
                      ),
                      const SizedBox(height: 10),
                      for (final t in tactics)
                        Padding(
                          padding: const EdgeInsets.only(bottom: 10),
                          child: Container(
                            padding: const EdgeInsets.all(12),
                            decoration: BoxDecoration(
                              color: const Color(0xFFFFF6E5),
                              borderRadius: BorderRadius.circular(13),
                            ),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  '${t['title']}',
                                  style: const TextStyle(
                                    color: Color(0xFF885B12),
                                    fontWeight: FontWeight.w900,
                                  ),
                                ),
                                const SizedBox(height: 4),
                                Text(
                                  'Từ khóa/dấu hiệu: "${t['evidence']}"',
                                  style: const TextStyle(
                                    fontSize: 13,
                                    color: muted,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                    ],
                  ),
                ),
              ],
              if (lookups.isNotEmpty) ...[
                const SizedBox(height: 14),
                SurfaceCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const SectionTitle(
                        Icons.manage_search_rounded,
                        'SĐT / STK / Link tách tự động từ tin nhắn',
                      ),
                      const SizedBox(height: 10),
                      for (final item in lookups)
                        Padding(
                          padding: const EdgeInsets.only(bottom: 10),
                          child: Container(
                            padding: const EdgeInsets.all(12),
                            decoration: BoxDecoration(
                              color: paper,
                              borderRadius: BorderRadius.circular(13),
                              border: Border.all(color: edge),
                            ),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Eyebrow('${item['type']}'.toUpperCase()),
                                const SizedBox(height: 3),
                                Text(
                                  '${item['value']}',
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w900,
                                    fontSize: 15,
                                  ),
                                ),
                                if (item['lookup'] case final Map lk) ...[
                                  const SizedBox(height: 4),
                                  Text(
                                    '${lk['summary']}',
                                    style: TextStyle(
                                      color: lk['risk_level'] == 'high'
                                          ? const Color(0xFFA83331)
                                          : muted,
                                      fontSize: 13,
                                      fontWeight: FontWeight.w600,
                                    ),
                                  ),
                                ],
                                if (item['type'] == 'url' &&
                                    widget.onScanUrl != null) ...[
                                  const SizedBox(height: 8),
                                  FilledButton.tonalIcon(
                                    onPressed: () {
                                      Navigator.pop(context);
                                      widget.onScanUrl!('${item['value']}');
                                    },
                                    icon: const Icon(
                                      Icons.radar_rounded,
                                      size: 17,
                                    ),
                                    label: const Text(
                                      'Mở Sandbox quét sâu link này',
                                    ),
                                  ),
                                ],
                              ],
                            ),
                          ),
                        ),
                    ],
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}
