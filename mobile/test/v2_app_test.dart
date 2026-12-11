import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:lynveris/api.dart';
import 'package:lynveris/main.dart';
import 'package:lynveris/store.dart';

import 'store_test.dart' show MemoryStorage;

Map<String, dynamic> sampleV2HutechRedirectResult() => {
  'id': 'v2-test-id-1',
  'checked_at': '2026-12-04T13:00:00Z',
  'verdict': 'no_signs',
  'verdict_title':
      'Trang chính thức đã xác thực (HUTECH (ĐH Công nghệ TP.HCM))',
  'risk_score': 8,
  'ai_mode': 'local_expert',
  'ai_headline': 'Đích đến hợp lệ thuộc HUTECH (ĐH Công nghệ TP.HCM).',
  'ai_explanation': 'Hệ thống đã mở link trong Sandbox an toàn và xác nhận chuyển hướng đến hutech.edu.vn.',
  'ai_tactics': const <String>[],
  'reasons': [
    {
      'level': 'safe',
      'title': 'Chuyển hướng đến đúng cổng chính thức: HUTECH',
      'detail': 'Link rút gọn chuyển hướng đến hutech.edu.vn.',
      'layer': 'redirect',
    },
  ],
  'initial_url': {
    'original': 'https://bit.ly/tuyensinh-hutech',
    'hostname': 'bit.ly',
    'unicode_hostname': 'bit.ly',
    'registered_domain': 'bit.ly',
    'suffix': 'ly',
    'scheme': 'https',
    'port': null,
    'has_userinfo': false,
  },
  'final_url': {
    'original': 'https://www.hutech.edu.vn/',
    'hostname': 'www.hutech.edu.vn',
    'unicode_hostname': 'www.hutech.edu.vn',
    'registered_domain': 'hutech.edu.vn',
    'suffix': 'edu.vn',
    'scheme': 'https',
    'port': null,
    'has_userinfo': false,
  },
  'sandbox': {
    'status': 'captured',
    'detail': 'Đã mở trang an toàn trong Sandbox cô lập.',
    'initial_url': 'https://bit.ly/tuyensinh-hutech',
    'final_url': 'https://www.hutech.edu.vn/',
    'initial_domain': 'bit.ly',
    'final_domain': 'hutech.edu.vn',
    'domain_changed': true,
    'redirect_count': 1,
    'hops': [
      {
        'step': 1,
        'url': 'https://bit.ly/tuyensinh-hutech',
        'hostname': 'bit.ly',
        'status_code': 302,
        'kind': 'http_302',
      },
      {
        'step': 2,
        'url': 'https://www.hutech.edu.vn/',
        'hostname': 'www.hutech.edu.vn',
        'status_code': 200,
        'kind': 'destination',
      },
    ],
    'screenshot_b64': null,
    'dom': {
      'title': 'HUTECH - Đại học Công nghệ TP.HCM',
      'has_password_field': false,
      'has_otp_field': false,
      'has_apk_download': false,
      'verified_official_brand': {
        'name': 'HUTECH (ĐH Công nghệ TP.HCM)',
        'matched_domain': 'hutech.edu.vn',
      },
    },
  },
  'tls': {'status': 'valid', 'detail': 'Cấp bởi GlobalSign, còn hạn 220 ngày.'},
  'domain_registration': {
    'status': 'vn_verified_namespace',
    'detail': 'Tên miền giáo dục .edu.vn do VNNIC quản lý.',
  },
  'signals': const <Map<String, dynamic>>[],
  'model': {'status': 'ready', 'alert': false, 'score': 0.02},
  'threat': {'source': 'Combined', 'status': 'not_found'},
  'community': {'approved_reports_count': 0},
};

void main() {
  testWidgets(
    'v2 deep scan displays redirect chain to HUTECH and community hub tabs work',
    (tester) async {
      final store = AppStore(MemoryStorage());
      await store.load();
      store.onboardingDone = true;

      final api = ApiClient(
        client: MockClient((request) async {
          if (request.url.path == '/v2/analyze-url') {
            return http.Response.bytes(
              utf8.encode(jsonEncode(sampleV2HutechRedirectResult())),
              200,
            );
          }
          if (request.url.path == '/v2/reports') {
            return http.Response.bytes(
              utf8.encode(
                jsonEncode({
                  'stats': {
                    'approved_reports': 5,
                    'pending_reports': 1,
                    'total_reported_loss_vnd': 65500000,
                  },
                  'items': [
                    {
                      'id': 'rep-1',
                      'report_code': 'LV-DEMO01',
                      'target_type': 'url',
                      'target_value': 'https://hutech-hocbong-sv2026.top',
                      'scam_category': 'Giả mạo thương hiệu',
                      'loss_amount_vnd': 2500000,
                      'title': 'Giả mạo Cổng học bổng HUTECH',
                      'description': 'Mô tả cảnh báo chi tiết.',
                      'confirmations': 18,
                      'status': 'approved',
                    },
                  ],
                }),
              ),
              200,
            );
          }
          return http.Response('{}', 404);
        }),
      );

      await tester.pumpWidget(LynverisApp(store: store, api: api));
      await tester.pumpAndSettle();

      await tester.enterText(
        find.byType(TextField),
        'https://bit.ly/tuyensinh-hutech',
      );
      await tester.tap(find.text('Kiểm tra đường link'));
      await tester.pumpAndSettle();

      expect(find.byType(ResultPage), findsOneWidget);
      expect(find.text('Điểm rủi ro: 8/100'), findsOneWidget);
      expect(find.text('www.hutech.edu.vn'), findsOneWidget);
      expect(
        find.textContaining('Chuyển hướng từ tên miền ban đầu: bit.ly'),
        findsOneWidget,
      );

      await tester.tap(find.byType(BackButton));
      await tester.pumpAndSettle();

      await tester.tap(find.text('Cảnh báo'));
      await tester.pumpAndSettle();
      expect(find.text('5 hồ sơ'), findsOneWidget);
      expect(find.text('Giả mạo Cổng học bổng HUTECH'), findsOneWidget);
    },
  );

  testWidgets(
    'plain scam SMS triggers psychology analysis and Family Guardian SOS tab works',
    (tester) async {
      final store = AppStore(MemoryStorage());
      await store.load();
      store.onboardingDone = true;

      final familyDashboard = {
        'family_code': 'GD-7KQ2M-X9TPA',
        'unread_alerts': 1,
        'members': [
          {
            'member_name': 'Mẹ Lan',
            'member_role': 'protected',
            'joined_at': '2026-12-07T08:00:00Z',
          },
          {
            'member_name': 'Con Minh',
            'member_role': 'guardian',
            'joined_at': '2026-12-07T08:05:00Z',
          },
        ],
        'alerts': [
          {
            'id': 'sos-1',
            'member_name': 'Mẹ Lan',
            'member_role': 'protected',
            'event_type': 'intercepted_click',
            'risk_score': 92,
            'target_display': 'vneid-capnhat-muc2.top',
            'title': 'Mẹ Lan vừa bấm phải link giả mạo VNeID',
            'detail':
                'Đã được Lynveris chặn kịp thời trước khi mở trình duyệt.',
            'acknowledged': false,
            'created_at': '2026-12-07T08:10:00Z',
          },
        ],
      };

      final api = ApiClient(
        client: MockClient((request) async {
          if (request.url.path == '/v2/analyze-message') {
            return http.Response.bytes(
              utf8.encode(
                jsonEncode({
                  'verdict': 'high',
                  'risk_score': 88,
                  'verdict_title':
                      'Phát hiện dấu hiệu lừa đảo giả danh Công an / VNeID',
                  'advice': 'Tuyệt đối không làm theo hướng dẫn qua Zalo và không chuyển khoản.',
                  'voice_warning': 'Cảnh báo khẩn cấp! Tin nhắn có dấu hiệu giả danh công an lừa đảo.',
                  'family_alert_sent': true,
                  'tactics': [
                    {
                      'id': 'authority_impersonation',
                      'title': 'Giả danh Công an / Toà án / VNeID',
                      'severity': 'high',
                      'evidence': 'công an phường, vneid mức 2',
                    },
                  ],
                  'extracted_entities': {
                    'urls': const <String>[],
                    'phones': ['0912345678'],
                    'bank_accounts': ['19038889999'],
                  },
                  'entity_lookups': [
                    {
                      'type': 'phone',
                      'value': '0912345678',
                      'lookup': {
                        'risk_level': 'high',
                        'summary':
                            'Số điện thoại đã bị 2 người báo cáo giả mạo.',
                      },
                    },
                  ],
                }),
              ),
              200,
            );
          }
          if (request.url.path == '/v2/family/join' ||
              request.url.path == '/v2/family/GD-7KQ2M-X9TPA/dashboard') {
            return http.Response.bytes(
              utf8.encode(jsonEncode(familyDashboard)),
              200,
            );
          }
          return http.Response('{}', 404);
        }),
      );

      await tester.pumpWidget(LynverisApp(store: store, api: api));
      await tester.pumpAndSettle();

      await tester.enterText(
        find.byType(TextField),
        'Thông báo khẩn từ Công an phường: Yêu cầu ông bà cập nhật VNeID mức 2 ngay hôm nay hoặc gọi 0912345678',
      );
      await tester.pump();
      expect(
        find.textContaining('Đã nhận diện tin nhắn văn bản'),
        findsOneWidget,
      );

      await tester.tap(find.text('Kiểm tra đường link'));
      await tester.pumpAndSettle();

      expect(
        find.text('Phát hiện dấu hiệu lừa đảo giả danh Công an / VNeID'),
        findsOneWidget,
      );
      expect(find.text('Giả danh Công an / Toà án / VNeID'), findsOneWidget);
      expect(
        find.textContaining(
          'Đã tự động gửi báo động SOS về Phòng Bảo Vệ Gia Đình',
        ),
        findsOneWidget,
      );
      expect(find.textContaining('0912345678'), findsWidgets);

      await tester.tap(find.byType(BackButton));
      await tester.pumpAndSettle();

      await tester.tap(find.text('Gia đình'));
      await tester.pumpAndSettle();

      await tester.ensureVisible(find.text('Con Cái'));
      await tester.tap(find.text('Con Cái'));
      await tester.pump();
      await tester.ensureVisible(
        find.widgetWithText(TextField, 'Tên gọi trong gia đình'),
      );
      await tester.enterText(
        find.widgetWithText(TextField, 'Tên gọi trong gia đình'),
        'Con Minh',
      );
      await tester.enterText(
        find.widgetWithText(TextField, 'Mã Phòng Gia Đình'),
        'GD-7KQ2M-X9TPA',
      );
      final joinBtn = find.text('Kích hoạt Phòng Bảo Vệ Gia Đình');
      await tester.ensureVisible(joinBtn);
      await tester.pumpAndSettle();
      await tester.tap(joinBtn);
      await tester.pumpAndSettle();

      expect(find.text('GD-7KQ2M-X9TPA'), findsWidgets);
      expect(find.textContaining('Mẹ Lan'), findsWidgets);
      expect(find.textContaining('vneid-capnhat-muc2.top'), findsWidgets);
    },
  );
}
