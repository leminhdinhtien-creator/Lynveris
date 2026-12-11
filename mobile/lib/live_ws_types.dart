abstract class LiveSandboxSocket {
  Stream<String> get messages;
  void sendJson(String rawJson);
  Future<void> close();
}
