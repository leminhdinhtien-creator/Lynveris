import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:lynveris/redirect_card.dart';

void main() {
  testWidgets('requires consent and renders the observed destination', (
    tester,
  ) async {
    var calls = 0;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: RedirectCard(
            onTrace: () async {
              calls++;
              return {
                'status': 'complete',
                'steps': [
                  {
                    'hostname': 'aka.ms',
                    'scheme': 'https',
                    'http_status': 301,
                    'warnings': [],
                  },
                  {
                    'hostname': 'github.com',
                    'scheme': 'https',
                    'http_status': 200,
                    'warnings': [],
                  },
                ],
              };
            },
          ),
        ),
      ),
    );
    await tester.tap(find.text('Lần theo link'));
    await tester.pumpAndSettle();
    expect(calls, 0);
    await tester.tap(find.text('Huỷ'));
    await tester.pumpAndSettle();
    expect(calls, 0);
    await tester.tap(find.text('Lần theo link'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Bắt đầu lần theo'));
    await tester.pumpAndSettle();
    expect(calls, 1);
    expect(find.text('aka.ms'), findsOneWidget);
    expect(find.text('github.com'), findsOneWidget);
    expect(find.text('Đích quan sát được'), findsOneWidget);
  });
}
