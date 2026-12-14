import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

import 'build_config.dart';
import 'store.dart';

class ApiFailure implements Exception {
  const ApiFailure(this.message, {this.retryable = false});
  final String message;
  final bool retryable;
  @override
  String toString() => message;
}

class ApiClient {
  ApiClient({http.Client? client, bool? allowLocalHttp})
    : _client = client ?? http.Client(),
      _allowLocalHttp = allowLocalHttp ?? allowDevelopmentHttp;

  final http.Client _client;
  final bool _allowLocalHttp;

  void close() => _client.close();

  Uri endpoint(
    String base,
    String path, [
    Map<String, String>? queryParameters,
  ]) {
    if (base.trim().isEmpty) {
      throw const ApiFailure('Hãy thiết lập kết nối máy chủ trong Cài đặt.');
    }
    final uri = Uri.tryParse(base.trim());
    if (uri == null ||
        !['http', 'https'].contains(uri.scheme) ||
        uri.host.isEmpty ||
        uri.authority.contains('@') ||
        uri.hasQuery ||
        uri.hasFragment) {
      throw const ApiFailure(
        'Địa chỉ máy chủ không hợp lệ. Kiểm tra trong Cài đặt.',
      );
    }
    final development = [
      'localhost',
      '127.0.0.1',
      '10.0.2.2',
    ].contains(uri.host);
    if (uri.scheme != 'https' && !(_allowLocalHttp && development)) {
      throw const ApiFailure('Địa chỉ máy chủ cần bắt đầu bằng https://.');
    }
    return uri.replace(
      path: uri.path.replaceAll(RegExp(r'/+$'), '') + path,
      queryParameters: queryParameters != null && queryParameters.isNotEmpty
          ? queryParameters
          : null,
    );
  }

  Future<http.Response> _send(
    http.BaseRequest request, {
    int maxBytes = 256 * 1024,
  }) async {
    // Never resend URLs or deletion tokens to a redirect target.
    request.followRedirects = false;
    final response = await _client.send(request);
    final bytes = BytesBuilder(copy: false);
    await for (final chunk in response.stream) {
      if (bytes.length + chunk.length > maxBytes) {
        throw const ApiFailure('Máy chủ trả dữ liệu quá lớn.');
      }
      bytes.add(chunk);
    }
    return http.Response.bytes(bytes.takeBytes(), response.statusCode);
  }

  Future<void> verifyServer(String base) async {
    final uri = endpoint(base, '/health');
    try {
      final response = await _send(http.Request('GET', uri))
          .timeout(const Duration(seconds: 8));
      final body = jsonDecode(utf8.decode(response.bodyBytes));
      if (response.statusCode == 200 &&
          body is Map &&
          body['status'] == 'ok' &&
          body['service'] == 'lynveris') {
        return;
      }
    } on TimeoutException {
      throw const ApiFailure('Máy chủ phản hồi quá lâu. Vui lòng thử lại.');
    } on http.ClientException {
      throw const ApiFailure(
        'Không kết nối được. Hãy kiểm tra mạng và địa chỉ.',
      );
    } on FormatException {
      // A web page or malformed response is not a Lynveris API.
    }
    throw const ApiFailure('Địa chỉ này chưa trả lời như máy chủ Lynveris.');
  }

  Future<Map<String, dynamic>> check(String url, AppStore store) async {
    try {
      final request = http.Request('POST', endpoint(store.apiBase, '/v1/check'))
        ..encoding = utf8
        ..headers['Content-Type'] = 'application/json'
        ..body = jsonEncode({
          'url': url,
          'use_threat_intelligence': store.useThreat,
          'research_consent': store.researchConsent,
          if (store.researchConsent) 'deletion_token': store.deletionToken,
        });
      final response = await _send(request)
          .timeout(const Duration(seconds: 15));
      final body = jsonDecode(utf8.decode(response.bodyBytes));
      if (response.statusCode != 200) {
        throw ApiFailure(
          body is Map && body['detail'] is String
              ? body['detail']
              : 'Máy chủ chưa xử lý được. Vui lòng thử lại.',
          retryable: response.statusCode == 429 || response.statusCode >= 500,
        );
      }
      if (body is! Map<String, dynamic> || !_validResult(body)) {
        throw const ApiFailure(
          'Kết quả máy chủ không hợp lệ. Chưa thể kết luận.',
          retryable: true,
        );
      }
      return body;
    } on TimeoutException {
      throw const ApiFailure(
        'Máy chủ phản hồi quá lâu. Chưa có kết quả kiểm tra; vui lòng thử lại.',
        retryable: true,
      );
    } on http.ClientException {
      throw const ApiFailure(
        'Không kết nối được máy chủ. Kiểm tra mạng và địa chỉ API trong Cài đặt. Chưa thực hiện kiểm tra.',
        retryable: true,
      );
    } on FormatException {
      throw const ApiFailure(
        'Máy chủ trả dữ liệu không hợp lệ. Chưa thể kết luận.',
        retryable: true,
      );
    }
  }

  Future<Map<String, dynamic>> analyzeUrlDeep(
    String url,
    AppStore store, {
    bool interceptedClick = false,
    String? messageContext,
  }) async {
    try {
      final request =
          http.Request('POST', endpoint(store.apiBase, '/v2/analyze-url'))
            ..encoding = utf8
            ..headers['Content-Type'] = 'application/json'
            ..body = jsonEncode({
              'url': url,
              'enable_sandbox': store.enableSandbox,
              'use_threat_intelligence': store.useThreat,
              'intercepted_click': interceptedClick,
              if (messageContext != null && messageContext.trim().isNotEmpty)
                'message_context': messageContext.trim(),
              if (store.familyCode.isNotEmpty) 'family_code': store.familyCode,
              if (store.familyMemberName.isNotEmpty)
                'member_name': store.familyMemberName,
            });
      final response = await _send(
        request,
        maxBytes: 4 * 1024 * 1024,
      ).timeout(const Duration(seconds: 35));
      final body = jsonDecode(utf8.decode(response.bodyBytes));
      if (response.statusCode != 200) {
        throw ApiFailure(
          body is Map && body['detail'] is String
              ? body['detail']
              : 'Máy chủ chưa xử lý được. Vui lòng thử lại.',
          retryable: response.statusCode == 429 || response.statusCode >= 500,
        );
      }
      if (body is! Map<String, dynamic>) {
        throw const ApiFailure(
          'Kết quả máy chủ không hợp lệ. Chưa thể kết luận.',
          retryable: true,
        );
      }
      final normalized = normalizeDeepResult(body);
      if (normalized != null) return normalized;
      throw const ApiFailure(
        'Kết quả máy chủ không hợp lệ. Chưa thể kết luận.',
        retryable: true,
      );
    } on TimeoutException {
      throw const ApiFailure(
        'Quá thời gian chờ mở Sandbox phân tích trang web. Vui lòng thử lại.',
        retryable: true,
      );
    } on http.ClientException {
      throw const ApiFailure(
        'Không kết nối được máy chủ. Kiểm tra mạng và địa chỉ API trong Cài đặt. Chưa thực hiện kiểm tra.',
        retryable: true,
      );
    } on FormatException {
      throw const ApiFailure(
        'Máy chủ trả dữ liệu không hợp lệ. Chưa thể kết luận.',
        retryable: true,
      );
    }
  }

  Future<Map<String, dynamic>> lookupEntity({
    required AppStore store,
    required String targetType,
    required String query,
    String? bankBin,
  }) async {
    try {
      final request =
          http.Request('POST', endpoint(store.apiBase, '/v2/lookup'))
            ..encoding = utf8
            ..headers['Content-Type'] = 'application/json'
            ..body = jsonEncode({
              'target_type': targetType,
              'query': query,
              if (bankBin != null && bankBin.isNotEmpty) 'bank_bin': bankBin,
              if (store.familyCode.isNotEmpty) 'family_code': store.familyCode,
              if (store.familyMemberName.isNotEmpty)
                'member_name': store.familyMemberName,
            });
      final response = await _send(
        request,
        maxBytes: 2 * 1024 * 1024,
      ).timeout(const Duration(seconds: 15));
      final body = jsonDecode(utf8.decode(response.bodyBytes));
      if (response.statusCode != 200 || body is! Map<String, dynamic>) {
        throw ApiFailure(
          body is Map && body['detail'] is String
              ? body['detail']
              : 'Không thể tra cứu thông tin này.',
        );
      }
      return body;
    } on TimeoutException {
      throw const ApiFailure('Tra cứu quá thời gian chờ. Vui lòng thử lại.');
    } on http.ClientException {
      throw const ApiFailure('Không kết nối được máy chủ Lynveris.');
    } on FormatException {
      throw const ApiFailure('Phản hồi máy chủ không hợp lệ.');
    }
  }

  Future<Map<String, dynamic>> analyzeImage({
    required AppStore store,
    required Uint8List bytes,
    required String filename,
    String note = '',
  }) async {
    try {
      final request = http.MultipartRequest(
        'POST',
        endpoint(store.apiBase, '/v2/analyze-image'),
      );
      request.fields['note'] = note;
      if (store.familyCode.isNotEmpty) {
        request.fields['family_code'] = store.familyCode;
        request.fields['member_name'] = store.familyMemberName;
      }
      request.files.add(
        http.MultipartFile.fromBytes('file', bytes, filename: filename),
      );
      final response = await _send(
        request,
        maxBytes: 4 * 1024 * 1024,
      ).timeout(const Duration(seconds: 30));
      final body = jsonDecode(utf8.decode(response.bodyBytes));
      if (response.statusCode != 200 || body is! Map<String, dynamic>) {
        throw ApiFailure(
          body is Map && body['detail'] is String
              ? body['detail']
              : 'Chưa phân tích được hình ảnh này.',
        );
      }
      return body;
    } on TimeoutException {
      throw const ApiFailure('Phân tích ảnh quá thời gian chờ. Hãy thử lại.');
    } on http.ClientException {
      throw const ApiFailure('Không kết nối được máy chủ để gửi ảnh.');
    } on FormatException {
      throw const ApiFailure('Kết quả phân tích ảnh không hợp lệ.');
    }
  }

  Future<List<Map<String, dynamic>>> fetchBanks(AppStore store) async {
    final response = await _send(
      http.Request('GET', endpoint(store.apiBase, '/v2/banks')),
    ).timeout(const Duration(seconds: 10));
    final body = jsonDecode(utf8.decode(response.bodyBytes));
    if (response.statusCode == 200 && body is Map && body['banks'] is List) {
      return (body['banks'] as List)
          .whereType<Map>()
          .map((e) => Map<String, dynamic>.from(e))
          .toList();
    }
    return const [];
  }

  Future<Map<String, dynamic>> fetchIpIntel(AppStore store, String ip) async {
    try {
      final response = await _send(
        http.Request(
          'GET',
          endpoint(store.apiBase, '/v2/ip-intel/${Uri.encodeComponent(ip)}'),
        ),
        maxBytes: 1024 * 1024,
      ).timeout(const Duration(seconds: 18));
      final body = jsonDecode(utf8.decode(response.bodyBytes));
      if (response.statusCode != 200 || body is! Map<String, dynamic>) {
        throw ApiFailure(
          body is Map && body['detail'] is String
              ? body['detail']
              : 'Không tải được chi tiết địa chỉ IP.',
        );
      }
      return body;
    } on TimeoutException {
      throw const ApiFailure('Tra cứu sâu địa chỉ IP quá thời gian chờ.');
    } on http.ClientException {
      throw const ApiFailure('Không kết nối được máy chủ để tra cứu IP.');
    } on FormatException {
      throw const ApiFailure('Dữ liệu IP trả về không hợp lệ.');
    }
  }

  Future<Map<String, dynamic>> analyzeMessage(
    String message,
    AppStore store,
  ) async {
    try {
      final request =
          http.Request('POST', endpoint(store.apiBase, '/v2/analyze-message'))
            ..encoding = utf8
            ..headers['Content-Type'] = 'application/json'
            ..body = jsonEncode({
              'message': message,
              if (store.familyCode.isNotEmpty) 'family_code': store.familyCode,
              if (store.familyMemberName.isNotEmpty)
                'member_name': store.familyMemberName,
            });
      final response = await _send(
        request,
        maxBytes: 1024 * 1024,
      ).timeout(const Duration(seconds: 15));
      final body = jsonDecode(utf8.decode(response.bodyBytes));
      if (response.statusCode != 200 || body is! Map<String, dynamic>) {
        throw ApiFailure(
          body is Map && body['detail'] is String
              ? body['detail']
              : 'Không phân tích được tin nhắn này.',
        );
      }
      return body;
    } on TimeoutException {
      throw const ApiFailure('Phân tích tin nhắn quá thời gian chờ.');
    } on http.ClientException {
      throw const ApiFailure('Không kết nối được máy chủ Lynveris.');
    } on FormatException {
      throw const ApiFailure('Phản hồi máy chủ không hợp lệ.');
    }
  }

  Future<Map<String, dynamic>> joinFamilyRoom({
    required AppStore store,
    required String familyCode,
    required String memberName,
    required String memberRole,
  }) async {
    try {
      final request =
          http.Request('POST', endpoint(store.apiBase, '/v2/family/join'))
            ..encoding = utf8
            ..headers['Content-Type'] = 'application/json'
            ..body = jsonEncode({
              'family_code': familyCode,
              'member_name': memberName,
              'member_role': memberRole,
              'deletion_token': store.deletionToken,
            });
      final response = await _send(request)
          .timeout(const Duration(seconds: 12));
      final body = jsonDecode(utf8.decode(response.bodyBytes));
      if (response.statusCode != 200 || body is! Map<String, dynamic>) {
        throw ApiFailure(
          body is Map && body['detail'] is String
              ? body['detail']
              : 'Chưa kết nối được Phòng Gia Đình.',
        );
      }
      return body;
    } on TimeoutException {
      throw const ApiFailure('Kết nối Phòng Gia Đình quá thời gian chờ.');
    } on http.ClientException {
      throw const ApiFailure('Không kết nối được máy chủ Lynveris.');
    } on FormatException {
      throw const ApiFailure('Phản hồi máy chủ không hợp lệ.');
    }
  }

  Future<Map<String, dynamic>> fetchFamilyDashboard(AppStore store) async {
    if (store.familyCode.isEmpty) return const {};
    try {
      final code = Uri.encodeComponent(store.familyCode);
      final response = await _send(
        http.Request(
          'GET',
          endpoint(store.apiBase, '/v2/family/$code/dashboard'),
        ),
        maxBytes: 1024 * 1024,
      ).timeout(const Duration(seconds: 12));
      final body = jsonDecode(utf8.decode(response.bodyBytes));
      if (response.statusCode == 200 && body is Map<String, dynamic>) {
        return body;
      }
      throw const ApiFailure('Chưa tải được trạng thái Phòng Gia Đình.');
    } on TimeoutException {
      throw const ApiFailure('Tải cảnh báo gia đình quá thời gian chờ.');
    } on http.ClientException {
      throw const ApiFailure('Không kết nối được máy chủ Lynveris.');
    } on FormatException {
      throw const ApiFailure('Dữ liệu Phòng Gia Đình không hợp lệ.');
    }
  }

  Future<void> ackFamilyAlert(AppStore store, String alertId) async {
    if (store.familyCode.isEmpty) return;
    final code = Uri.encodeComponent(store.familyCode);
    await _send(
      http.Request(
        'POST',
        endpoint(store.apiBase, '/v2/family/$code/ack/$alertId'),
      ),
    ).timeout(const Duration(seconds: 10));
  }

  Future<Map<String, dynamic>> fetchCommunityReports(
    AppStore store, {
    String targetType = 'all',
    String search = '',
  }) async {
    try {
      final params = <String, String>{
        'target_type': targetType,
        if (search.trim().isNotEmpty) 'search': search.trim(),
      };
      final response = await _send(
        http.Request('GET', endpoint(store.apiBase, '/v2/reports', params)),
        maxBytes: 2 * 1024 * 1024,
      ).timeout(const Duration(seconds: 15));
      final body = jsonDecode(utf8.decode(response.bodyBytes));
      if (response.statusCode != 200 || body is! Map<String, dynamic>) {
        throw const ApiFailure('Chưa tải được danh sách cảnh báo cộng đồng.');
      }
      return body;
    } on TimeoutException {
      throw const ApiFailure('Tải bảng tin cảnh báo quá thời gian chờ.');
    } on http.ClientException {
      throw const ApiFailure('Không kết nối được máy chủ Lynveris.');
    } on FormatException {
      throw const ApiFailure('Dữ liệu bảng tin không hợp lệ.');
    }
  }

  Future<Map<String, dynamic>> fetchReportDetail(
    AppStore store,
    String reportId,
  ) async {
    final response = await _send(
      http.Request('GET', endpoint(store.apiBase, '/v2/reports/$reportId')),
      maxBytes: 3 * 1024 * 1024,
    ).timeout(const Duration(seconds: 15));
    final body = jsonDecode(utf8.decode(response.bodyBytes));
    if (response.statusCode != 200 || body is! Map<String, dynamic>) {
      throw const ApiFailure('Không tải được chi tiết cảnh báo.');
    }
    return body;
  }

  Future<List<Map<String, dynamic>>> fetchMyReports(AppStore store) async {
    if (store.deletionToken.isEmpty) return const [];
    final request = http.Request(
      'GET',
      endpoint(store.apiBase, '/v2/reports/mine'),
    )..headers['X-Deletion-Token'] = store.deletionToken;
    final response = await _send(
      request,
      maxBytes: 1024 * 1024,
    ).timeout(const Duration(seconds: 15));
    final body = jsonDecode(utf8.decode(response.bodyBytes));
    if (response.statusCode == 200 && body is Map && body['items'] is List) {
      return (body['items'] as List)
          .whereType<Map>()
          .map((e) => Map<String, dynamic>.from(e))
          .toList();
    }
    return const [];
  }

  /// "This result is wrong": stored for admin review, then used as training
  /// data for the next model. It never changes a verdict by itself.
  Future<void> submitUrlFeedback({
    required AppStore store,
    required String url,
    required bool userSaysSafe,
    required String shownVerdict,
    required int shownScore,
  }) async {
    try {
      final request =
          http.Request('POST', endpoint(store.apiBase, '/v2/feedback'))
            ..encoding = utf8
            ..headers['Content-Type'] = 'application/json'
            ..body = jsonEncode({
              'url': url,
              'user_label': userSaysSafe ? 'safe' : 'scam',
              'shown_verdict': shownVerdict,
              'shown_score': shownScore.clamp(0, 100),
            });
      final response = await _send(request)
          .timeout(const Duration(seconds: 12));
      if (response.statusCode != 200) {
        throw const ApiFailure('Chưa gửi được phản hồi. Hãy thử lại sau.');
      }
    } on TimeoutException {
      throw const ApiFailure('Gửi phản hồi quá thời gian chờ.');
    } on http.ClientException {
      throw const ApiFailure('Không kết nối được máy chủ Lynveris.');
    }
  }

  Future<Map<String, dynamic>> confirmCommunityReport(
    AppStore store,
    String reportId,
  ) async {
    final response = await _send(
      http.Request(
        'POST',
        endpoint(store.apiBase, '/v2/reports/$reportId/confirm'),
      ),
    ).timeout(const Duration(seconds: 12));
    final body = jsonDecode(utf8.decode(response.bodyBytes));
    if (response.statusCode != 200 || body is! Map<String, dynamic>) {
      throw const ApiFailure('Chưa ghi nhận được lượt xác nhận.');
    }
    return body;
  }

  Future<Map<String, dynamic>> submitCommunityReport({
    required AppStore store,
    required String targetType,
    required String targetValue,
    required String scamCategory,
    required String title,
    required String description,
    String bankBin = '',
    String bankName = '',
    String accountHolder = '',
    int lossAmountVnd = 0,
    String reporterAlias = '',
    Uint8List? evidenceBytes,
    String? evidenceFilename,
  }) async {
    try {
      final request = http.MultipartRequest(
        'POST',
        endpoint(store.apiBase, '/v2/reports'),
      );
      request.fields.addAll({
        'target_type': targetType,
        'target_value': targetValue,
        'scam_category': scamCategory,
        'title': title,
        'description': description,
        'bank_bin': bankBin,
        'bank_name': bankName,
        'account_holder': accountHolder,
        'loss_amount_vnd': lossAmountVnd.toString(),
        'reporter_alias': reporterAlias.trim().isEmpty
            ? 'Người dùng ẩn danh'
            : reporterAlias.trim(),
        'deletion_token': store.deletionToken,
      });
      if (evidenceBytes != null && evidenceBytes.isNotEmpty) {
        request.files.add(
          http.MultipartFile.fromBytes(
            'evidence',
            evidenceBytes,
            filename: evidenceFilename ?? 'evidence.jpg',
          ),
        );
      }
      final response = await _send(
        request,
        maxBytes: 2 * 1024 * 1024,
      ).timeout(const Duration(seconds: 25));
      final body = jsonDecode(utf8.decode(response.bodyBytes));
      if (response.statusCode != 200 || body is! Map<String, dynamic>) {
        throw ApiFailure(
          body is Map && body['detail'] is String
              ? body['detail']
              : 'Chưa gửi được phản ánh. Kiểm tra lại thông tin đã nhập.',
        );
      }
      return body;
    } on TimeoutException {
      throw const ApiFailure('Gửi phản ánh quá thời gian chờ. Hãy thử lại.');
    } on http.ClientException {
      throw const ApiFailure('Không kết nối được máy chủ để gửi phản ánh.');
    } on FormatException {
      throw const ApiFailure('Phản hồi máy chủ không hợp lệ.');
    }
  }

  Future<int> deleteResearch(AppStore store) async {
    try {
      final request = http.Request(
        'DELETE',
        endpoint(store.apiBase, '/v1/research'),
      )..headers['X-Deletion-Token'] = store.deletionToken;
      final response = await _send(request)
          .timeout(const Duration(seconds: 15));
      final body = jsonDecode(utf8.decode(response.bodyBytes));
      if (response.statusCode != 200 ||
          body is! Map ||
          body['deleted'] is! int) {
        throw const ApiFailure(
          'Chưa xoá được thống kê trên máy chủ. Hãy thử lại khi có mạng.',
        );
      }
      return body['deleted'] as int;
    } on TimeoutException {
      throw const ApiFailure('Xoá thống kê quá thời gian chờ. Hãy thử lại.');
    } on http.ClientException {
      throw const ApiFailure(
        'Chưa kết nối được để xoá thống kê. Hãy thử lại khi có mạng.',
      );
    } on FormatException {
      throw const ApiFailure('Máy chủ chưa xác nhận xoá thống kê.');
    }
  }
}

/// A deep-analysis result ready for the result page, or null when it is not one.
/// Also used for results the Android message shield saved when it caught a link.
Map<String, dynamic>? normalizeDeepResult(Map<String, dynamic> body) {
  if (_validV2Result(body)) {
    body['url'] ??= body['final_url'];
    body['title'] ??= body['verdict_title'];
    body['summary'] ??= body['ai_explanation'];
    body['actions'] ??= const <String>[];
    body['limitations'] ??= const <String>[];
    return body;
  }
  return _validResult(body) ? body : null;
}

bool _validV2Result(Map<String, dynamic> result) {
  return result['id'] is String &&
      result['checked_at'] is String &&
      result['verdict'] is String &&
      result['verdict_title'] is String &&
      result['risk_score'] is num &&
      result['final_url'] is Map &&
      result['sandbox'] is Map &&
      result['model'] is Map &&
      result['threat'] is Map &&
      result['signals'] is List;
}

bool _validResult(Map<String, dynamic> result) {
  final url = result['url'];
  final model = result['model'];
  final threat = result['threat'];
  final signals = result['signals'];
  final checks = threat is Map ? threat['checks'] : null;
  return [
        'id',
        'title',
        'summary',
        'checked_at',
      ].every((key) => result[key] is String) &&
      const {
        'high',
        'caution',
        'no_signs',
        'insufficient',
      }.contains(result['verdict']) &&
      url is Map &&
      [
        'hostname',
        'unicode_hostname',
        'scheme',
        'original',
      ].every((key) => url[key] is String) &&
      (url['registered_domain'] == null ||
          url['registered_domain'] is String) &&
      model is Map &&
      model['status'] is String &&
      (model['alert'] == null || model['alert'] is bool) &&
      (model['score'] == null || model['score'] is num) &&
      threat is Map &&
      threat['source'] is String &&
      threat['status'] is String &&
      (threat['categories'] == null ||
          (threat['categories'] is List &&
              (threat['categories'] as List).every(
                (value) => value is String,
              ))) &&
      (threat['expires_at'] == null || threat['expires_at'] is String) &&
      (threat['attribution'] == null || threat['attribution'] is String) &&
      (checks == null ||
          (checks is List && checks.every((check) => check is Map))) &&
      signals is List &&
      signals.every(
        (s) =>
            s is Map &&
            [
              'source',
              'title',
              'detail',
              'severity',
            ].every((key) => s[key] is String),
      ) &&
      ['actions', 'limitations'].every(
        (key) =>
            result[key] is List &&
            (result[key] as List).every((value) => value is String),
      );
}
