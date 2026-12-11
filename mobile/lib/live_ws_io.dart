import 'dart:async';
import 'dart:io';

import 'live_ws_types.dart';

class _IoLiveSocket implements LiveSandboxSocket {
  _IoLiveSocket(this._ws) {
    _sub = _ws.listen(
      (event) {
        if (event is String && !_ctrl.isClosed) {
          _ctrl.add(event);
        }
      },
      onError: (_) {
        if (!_ctrl.isClosed) _ctrl.close();
      },
      onDone: () {
        if (!_ctrl.isClosed) _ctrl.close();
      },
    );
  }

  final WebSocket _ws;
  final _ctrl = StreamController<String>.broadcast();
  StreamSubscription<dynamic>? _sub;

  @override
  Stream<String> get messages => _ctrl.stream;

  @override
  void sendJson(String rawJson) {
    try {
      if (_ws.readyState == WebSocket.open) {
        _ws.add(rawJson);
      }
    } catch (_) {}
  }

  @override
  Future<void> close() async {
    try {
      await _sub?.cancel();
      await _ws.close();
    } catch (_) {}
    if (!_ctrl.isClosed) {
      await _ctrl.close();
    }
  }
}

Future<LiveSandboxSocket?> openLiveSandboxSocket(String wsUrl) async {
  final ws = await WebSocket.connect(wsUrl)
      .timeout(const Duration(seconds: 10));
  return _IoLiveSocket(ws);
}
