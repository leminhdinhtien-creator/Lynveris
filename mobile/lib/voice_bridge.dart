import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;

class VoiceBridge {
  static const _channel = MethodChannel('vn.lynveris/share');
  static String defaultApiBase = '';

  static String _cleanClientSpeech(String raw) {
    var s = raw.trim();
    s = s.replaceAll(
      RegExp(r'https?://[^\s,;!]+', caseSensitive: false),
      'đường dẫn này',
    );
    s = s.replaceAll(
      RegExp(
        r'\b(?:[a-z0-9-]+\.)+[a-z]{2,10}(?:/[^\s,;!]+)?\b',
        caseSensitive: false,
      ),
      'trang web này',
    );
    s = s.replaceAll(
      RegExp(r'\bOTP\b', caseSensitive: false),
      'mã xác nhận ngân hàng',
    );
    s = s.replaceAll(
      RegExp(r'\bAPK\b', caseSensitive: false),
      'tệp cài đặt lạ',
    );
    return s;
  }

  static Future<void> speak(String text, {String? apiBase}) async {
    final cleaned = _cleanClientSpeech(text);
    if (cleaned.isEmpty) return;

    final base = (apiBase ?? defaultApiBase).trim().replaceAll(
      RegExp(r'/+$'),
      '',
    );
    if (base.startsWith('http://') || base.startsWith('https://')) {
      try {
        final uri = Uri.parse('$base/v2/tts').replace(
          queryParameters: {
            'text': cleaned.length <= 450 ? cleaned : cleaned.substring(0, 450),
          },
        );
        final resp = await http.get(uri).timeout(const Duration(seconds: 6));
        if (resp.statusCode == 200 && resp.bodyBytes.isNotEmpty) {
          final played = await _channel.invokeMethod<bool>(
            'playMp3Bytes',
            Uint8List.fromList(resp.bodyBytes),
          );
          if (played == true) return;
        }
      } on MissingPluginException {
        return;
      } catch (_) {
        // Fall through to offline native Android TTS when server is unreachable.
      }
    }

    try {
      await _channel.invokeMethod<bool>('speakWarning', cleaned);
    } on MissingPluginException {
      // Safe no-op on non-Android platforms and widget tests.
    } catch (_) {}
  }

  static Future<void> stop() async {
    try {
      await _channel.invokeMethod<bool>('stopSpeaking');
    } on MissingPluginException {
      // Safe no-op.
    } catch (_) {}
  }
}
