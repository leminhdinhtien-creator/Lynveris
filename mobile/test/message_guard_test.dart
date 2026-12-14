import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:lynveris/api.dart';
import 'package:lynveris/main.dart';
import 'package:lynveris/message_guard.dart';
import 'package:lynveris/store.dart';

import 'store_test.dart' show MemoryStorage;
import 'v2_app_test.dart' show sampleV2HutechRedirectResult;

const _channel = MethodChannel('vn.lynveris/share');

final _caught = [
  {
    'id': 'r-scam-1',
    'time': DateTime(2026, 12, 14, 9, 30).millisecondsSinceEpoch,
    'app': 'Zalo',
    'sender': 'Chị Hoa',
    'url': 'https://vcb-xacminh.top/login',
    'host': 'vcb-xacminh.top',
    'status': 'high',
    'score': 96,
    'title': 'Nguy cơ lừa đảo cao',
    'family': true,
    'test': false,
  },
  {
    'id': 'r-offline-2',
    'time': DateTime(2026, 12, 14, 9, 10).millisecondsSinceEpoch,
    'app': 'SMS',
    'sender': '0901234567',
    'url': 'https://abc.top/x',
    'host': 'abc.top',
    'status': 'error',
    'score': 0,
    'title': 'Không kết nối được máy chủ',
    'test': false,
  },
];

/// Fakes the Android side of the shield and records what the app asked for.
List<MethodCall> _fakeAndroid({
  bool access = false,
  Map<String, dynamic>? savedResult,
}) {
  final calls = <MethodCall>[];
  TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
      .setMockMethodCallHandler(_channel, (call) async {
        calls.add(call);
        switch (call.method) {
          case 'messageGuardStatus':
            return {'enabled': true, 'access': access, 'alerts': true};
          case 'messageGuardHistory':
            return jsonEncode(_caught);
          case 'messageGuardResult':
            return call.arguments == 'r-scam-1' && savedResult != null
                ? jsonEncode(savedResult)
                : null;
          default:
            return null;
        }
      });
  addTearDown(
    () => TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(_channel, null),
  );
  return calls;
}

Future<AppStore> _store({bool guardOn = true}) async {
  final store = AppStore(MemoryStorage());
  await store.load();
  store.onboardingDone = true;
  store.messageGuardEnabled = guardOn;
  return store;
}

void main() {
  testWidgets('shield screen shows the missing step and the links it caught', (
    tester,
  ) async {
    final calls = _fakeAndroid();
    final store = await _store();
    await tester.pumpWidget(
      MaterialApp(
        home: MessageGuardPage(store: store, onOpenResult: (_, _) async {}),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Còn 1 bước'), findsOneWidget);
    expect(find.text('Cho phép đọc thông báo'), findsOneWidget);
    expect(find.text('Mở Thông tin ứng dụng'), findsOneWidget);
    expect(find.text('vcb-xacminh.top'), findsOneWidget);
    expect(find.text('Lừa đảo · 96/100'), findsOneWidget);
    expect(find.textContaining('Tin Zalo · từ Chị Hoa'), findsOneWidget);
    expect(find.text('Chưa kiểm tra được'), findsOneWidget);

    await tester.ensureVisible(find.text('Cho phép đọc thông báo'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton, 'Cho phép').first);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Mở cài đặt'));
    await tester.pumpAndSettle();
    expect(calls.map((c) => c.method), contains('openMessageGuardAccess'));
  });

  testWidgets('switching the shield off is saved', (tester) async {
    _fakeAndroid(access: true);
    final store = await _store();
    await tester.pumpWidget(
      MaterialApp(
        home: MessageGuardPage(store: store, onOpenResult: (_, _) async {}),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Đang bảo vệ'), findsOneWidget);

    await tester.tap(find.byType(Switch).first);
    await tester.pumpAndSettle();
    expect(store.messageGuardEnabled, isFalse);
    expect(find.text('Chưa bật'), findsOneWidget);

    final reloaded = AppStore(store.storage);
    await reloaded.load();
    expect(reloaded.messageGuardEnabled, isFalse);
  });

  testWidgets('shield screen fits a small phone with large text', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(360, 640);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    _fakeAndroid();
    final store = await _store();
    await tester.pumpWidget(
      MaterialApp(
        builder: (context, child) => MediaQuery(
          data: MediaQuery.of(context)
              .copyWith(textScaler: const TextScaler.linear(1.5)),
          child: child!,
        ),
        home: MessageGuardPage(store: store, onOpenResult: (_, _) async {}),
      ),
    );
    await tester.pumpAndSettle();
    await tester.drag(find.byType(Scrollable).first, const Offset(0, -1600));
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
  });

  testWidgets('a caught link opens its saved result without a new check', (
    tester,
  ) async {
    _fakeAndroid(access: true, savedResult: sampleV2HutechRedirectResult());
    final store = await _store();
    var requests = 0;
    final api = ApiClient(
      client: MockClient((_) async {
        requests++;
        return http.Response('{}', 500);
      }),
    );
    await tester.pumpWidget(LynverisApp(store: store, api: api));
    await tester.pumpAndSettle();

    expect(find.text('Tự bắt link trong tin nhắn'), findsOneWidget);
    expect(find.text('Đang canh tin SMS, Zalo, Messenger'), findsOneWidget);
    await tester.ensureVisible(find.text('Tự bắt link trong tin nhắn'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Tự bắt link trong tin nhắn'));
    await tester.pumpAndSettle();
    expect(find.byType(MessageGuardPage), findsOneWidget);

    await tester.ensureVisible(find.text('vcb-xacminh.top'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('vcb-xacminh.top'));
    await tester.pumpAndSettle();
    expect(find.byType(ResultPage), findsOneWidget);
    expect(requests, 0);
  });

  testWidgets('home card asks to switch the shield on', (tester) async {
    _fakeAndroid();
    final store = await _store(guardOn: false);
    await tester.pumpWidget(LynverisApp(store: store));
    await tester.pumpAndSettle();
    expect(find.text('Chưa bật · Bấm để bật'), findsOneWidget);
    expect(find.text('TẮT'), findsOneWidget);
  });
}
