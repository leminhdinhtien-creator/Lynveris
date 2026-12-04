import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:lynveris/api.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:lynveris/main.dart';
import 'package:lynveris/store.dart';
import 'package:lynveris/visuals.dart';

import 'store_test.dart' show MemoryStorage;
import 'store_test.dart' as fixtures;

void main() {
  testWidgets('new share suppresses a stale in-flight result', (tester) async {
    final store = AppStore(MemoryStorage());
    await store.load();
    store.onboardingDone = true;
    final response = Completer<http.Response>();
    final api = ApiClient(client: MockClient((request) => response.future));
    await tester.pumpWidget(LynverisApp(store: store, api: api));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), 'https://example.org/');
    await tester.tap(find.text('Kiểm tra đường link'));
    await tester.pump();
    expect(find.byType(ScanPanel), findsOneWidget);
    expect(find.text('example.org'), findsOneWidget);
    await tester.binding.defaultBinaryMessenger.handlePlatformMessage(
      'vn.lynveris/share',
      const StandardMethodCodec().encodeMethodCall(
        const MethodCall('sharedText', 'https://example.com/new'),
      ),
      (_) {},
    );
    await tester.pumpAndSettle();
    expect(find.byType(ScanPanel), findsNothing);
    expect(tester.widget<TextField>(find.byType(TextField)).enabled, isTrue);
    response.complete(
      http.Response.bytes(utf8.encode(jsonEncode(fixtures.result())), 200),
    );
    await tester.pumpAndSettle();
    expect(find.byType(ResultPage), findsNothing);
    expect(
      tester.widget<TextField>(find.byType(TextField)).controller!.text,
      'https://example.com/new',
    );
  });
  testWidgets('incoming Android share reveals input above an existing result', (
    tester,
  ) async {
    final store = AppStore(MemoryStorage());
    await store.load();
    store.onboardingDone = true;
    var requests = 0;
    final api = ApiClient(
      client: MockClient((request) async {
        requests++;
        return http.Response.bytes(
          utf8.encode(jsonEncode(fixtures.result())),
          200,
        );
      }),
    );
    await tester.pumpWidget(LynverisApp(store: store, api: api));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), 'https://example.org/');
    await tester.tap(find.text('Kiểm tra đường link'));
    await tester.pumpAndSettle();
    expect(find.byType(ResultPage), findsOneWidget);
    await tester.binding.defaultBinaryMessenger.handlePlatformMessage(
      'vn.lynveris/share',
      const StandardMethodCodec().encodeMethodCall(
        const MethodCall('sharedText', 'Received: https://example.com/new'),
      ),
      (_) {},
    );
    await tester.pumpAndSettle();
    expect(find.byType(ResultPage), findsNothing);
    expect(
      tester.widget<TextField>(find.byType(TextField)).controller!.text,
      'Received: https://example.com/new',
    );
    expect(
      requests,
      1,
      reason: 'Receiving share must not automatically send a URL.',
    );
  });
  testWidgets('can check another URL after returning from a result', (
    tester,
  ) async {
    final store = AppStore(MemoryStorage());
    await store.load();
    store.onboardingDone = true;
    var calls = 0;
    final api = ApiClient(
      client: MockClient((request) async {
        calls++;
        final body = fixtures.result();
        body['title'] = calls == 1 ? 'Chưa đủ thông tin' : 'Cần thận trọng';
        body['verdict'] = calls == 1 ? 'insufficient' : 'caution';
        body['url']['hostname'] = calls == 1 ? 'example.org' : 'evil.example';
        body['url']['unicode_hostname'] = body['url']['hostname'];
        return http.Response.bytes(utf8.encode(jsonEncode(body)), 200);
      }),
    );
    await tester.pumpWidget(LynverisApp(store: store, api: api));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), 'https://example.org');
    await tester.tap(find.text('Kiểm tra đường link'));
    await tester.pumpAndSettle();
    expect(find.text('Chưa đủ thông tin'), findsOneWidget);
    await tester.tap(find.byType(BackButton));
    await tester.pumpAndSettle();
    await tester.enterText(
      find.byType(TextField),
      'https://google.com@evil.example/login',
    );
    await tester.tap(find.text('Kiểm tra đường link'));
    await tester.pumpAndSettle();
    expect(calls, 2);
    expect(find.text('Cần xác minh'), findsOneWidget);
  });
  testWidgets('retry resends only the URL chosen from a pasted message', (
    tester,
  ) async {
    final store = AppStore(MemoryStorage());
    await store.load();
    store.onboardingDone = true;
    final urls = <String>[];
    final api = ApiClient(
      client: MockClient((request) async {
        urls.add(jsonDecode(request.body)['url']);
        if (urls.length == 1) throw http.ClientException('offline');
        return http.Response.bytes(
          utf8.encode(jsonEncode(fixtures.result())),
          200,
        );
      }),
    );
    await tester.pumpWidget(LynverisApp(store: store, api: api));
    await tester.pumpAndSettle();
    const chosen = 'https://example.org/?selection=two';
    const message = 'Đầu tiên https://example.com/ hoặc $chosen';
    final input = find.byType(TextField);
    await tester.enterText(input, message);
    await tester.tap(find.text('Kiểm tra đường link'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('example.org'));
    await tester.pumpAndSettle();
    expect(tester.widget<TextField>(input).controller!.text, message);
    await tester.tap(find.text('Thử lại'));
    await tester.pumpAndSettle();
    expect(urls, [chosen, chosen]);
    expect(find.byType(ResultPage), findsOneWidget);
  });
  testWidgets('small screen and large text remain usable', (tester) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final store = AppStore(MemoryStorage());
    await store.load();
    store.textScale = 1.5;
    await tester.pumpWidget(LynverisApp(store: store));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Bắt đầu kiểm tra'));
    await tester.pumpAndSettle();
    expect(find.byType(TextField), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
  testWidgets('small report shows the real host and hides URL credentials', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(320, 640);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final response = fixtures.result()
      ..['verdict'] = 'caution'
      ..['model'] = {'status': 'ready', 'alert': false}
      ..['signals'] = [
        {
          'code': 'misleading_userinfo',
          'source': 'url',
          'severity': 'strong',
          'title': 'Có nội dung trước dấu @',
          'detail': 'Máy chủ thực tế là example.com.',
        },
      ];
    response['url'] = {
      ...response['url'] as Map,
      'has_userinfo': true,
      'registered_domain': 'example.com',
    };
    await tester.pumpWidget(
      MaterialApp(
        theme: lynverisTheme(),
        builder: (context, child) => MediaQuery(
          data: MediaQuery.of(context)
              .copyWith(textScaler: const TextScaler.linear(1.5)),
          child: child!,
        ),
        home: ResultPage(result: response),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Cần xác minh'), findsOneWidget);
    expect(find.text('example.com', findRichText: true), findsWidgets);
    expect(
      find.textContaining('token=secret', findRichText: true),
      findsNothing,
    );
    expect(
      find.textContaining('user:secret', findRichText: true),
      findsNothing,
    );
    final details = find.text('Xem dấu hiệu');
    await tester.ensureVisible(details);
    await tester.tap(details);
    await tester.pumpAndSettle();
    expect(
      find.textContaining('Máy chủ thực tế nằm sau dấu @'),
      findsOneWidget,
    );
    expect(find.text('Tra cứu đang tắt'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
  testWidgets('onboarding, navigation, empty history and settings work', (
    tester,
  ) async {
    final store = AppStore(MemoryStorage());
    await store.load();
    await tester.pumpWidget(LynverisApp(store: store));
    await tester.pumpAndSettle();
    expect(find.text('Bình tĩnh trước mỗi đường link'), findsOneWidget);
    await tester.tap(find.text('Bắt đầu kiểm tra'));
    await tester.pumpAndSettle();
    expect(find.byType(TextField), findsOneWidget);
    await tester.tap(find.text('Lịch sử'));
    await tester.pumpAndSettle();
    expect(find.text('Bạn quyết định điều gì được lưu'), findsOneWidget);
    await tester.tap(find.text('Cài đặt'));
    await tester.pumpAndSettle();
    expect(find.text('Quyền riêng tư'), findsWidgets);
  });

  testWidgets(
    'result header separates a lookup miss from an unavailable source',
    (tester) async {
      final response = fixtures.result()
        ..['threat'] = {
          'source': 'Google Safe Browsing + OpenPhish Community',
          'status': 'timeout',
          'partial': true,
          'checks': [
            {'source': 'Google Safe Browsing', 'status': 'timeout'},
            {'source': 'OpenPhish Community', 'status': 'not_found'},
          ],
        };
      await tester.pumpWidget(MaterialApp(home: ResultPage(result: response)));
      await tester.pumpAndSettle();

      final firstScreen = tester.getRect(find.byType(Scaffold));
      for (final status in [
        'Google · Quá thời gian chờ',
        'OpenPhish · Chưa ghi nhận',
      ]) {
        final row = find.text(status, findRichText: true);
        expect(row, findsOneWidget);
        expect(firstScreen.contains(tester.getCenter(row)), isTrue);
      }
      expect(find.text('Chưa đủ thông tin'), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets('a result without signals still gives a verification step', (
    tester,
  ) async {
    final response = fixtures.result()..['verdict'] = 'no_signs';
    await tester.pumpWidget(MaterialApp(home: ResultPage(result: response)));
    final advice = find.textContaining('mở ứng dụng chính thức để xác minh');
    expect(advice, findsOneWidget);
    expect(
      tester.getRect(find.byType(Scaffold)).contains(tester.getCenter(advice)),
      isTrue,
    );
  });

  testWidgets(
    'short link result explains the unknown destination in its header',
    (tester) async {
      final response = fixtures.result()
        ..['signals'] = [
          {
            'source': 'url',
            'code': 'shortener',
            'severity': 'weak',
            'title': 'Link rút gọn',
            'detail': 'Chưa xác minh đích.',
          },
        ];
      var retries = 0;
      await tester.pumpWidget(
        MaterialApp(
          home: ResultPage(result: response, onRecheck: () => retries++),
        ),
      );
      await tester.pumpAndSettle();

      expect(
        find.text('Link rút gọn chưa được xác minh địa chỉ đích.'),
        findsOneWidget,
      );
      expect(find.textContaining('hỏi địa chỉ đầy đủ'), findsOneWidget);
      expect(find.text('Đang tắt tra nguồn'), findsOneWidget);
      expect(find.text('Thử lại'), findsNothing);
      await tester.tap(find.text('Xem phần chưa xác minh'));
      await tester.pumpAndSettle();
      expect(retries, 0);
      expect(tester.takeException(), isNull);
    },
  );
}
