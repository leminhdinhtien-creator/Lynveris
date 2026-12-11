import 'package:flutter/services.dart';

/// Bridges the guardian role to the native Android background SOS watcher.
///
/// On the "Con cái" device the watcher keeps running after the app is closed and
/// raises a heads-up alarm notification when a relative in the same room hits a scam.
class FamilyWatchBridge {
  static const _channel = MethodChannel('vn.lynveris/share');

  static Future<void> sync({
    required String apiBase,
    required String familyCode,
    required String memberName,
    required String role,
  }) async {
    try {
      await _channel.invokeMethod<bool>('syncFamilyWatch', {
        'apiBase': apiBase,
        'familyCode': familyCode,
        'memberName': memberName,
        'role': role,
      });
    } on MissingPluginException {
      // Non-Android platforms and widget tests.
    } catch (_) {}
  }
}
