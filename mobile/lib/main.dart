import 'dart:async';

import 'package:flutter/foundation.dart' show defaultTargetPlatform, kIsWeb;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_localizations/flutter_localizations.dart';

import 'api.dart';
import 'build_config.dart';
import 'community_hub.dart';
import 'family_guardian_page.dart';
import 'lookup_and_qr_panel.dart';
import 'message_guard.dart';
import 'message_result_sheet.dart';
import 'result_page.dart';
import 'store.dart';
import 'url_input.dart';
import 'visuals.dart';

export 'result_page.dart' show ResultPage, verdictLabel;

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final store = AppStore(DeviceStorage());
  await store.load();
  runApp(LynverisApp(store: store));
}

class LynverisApp extends StatefulWidget {
  const LynverisApp({super.key, required this.store, this.api});
  final AppStore store;
  final ApiClient? api;

  @override
  State<LynverisApp> createState() => _LynverisAppState();
}

class _LynverisAppState extends State<LynverisApp> {
  final _defaultApi = ApiClient();
  AppStore get store => widget.store;

  @override
  void dispose() {
    _defaultApi.close();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: store,
    builder: (context, _) => MaterialApp(
      title: 'Lynveris',
      debugShowCheckedModeBanner: false,
      locale: const Locale('vi'),
      supportedLocales: const [Locale('vi')],
      localizationsDelegates: GlobalMaterialLocalizations.delegates,
      theme: lynverisTheme(),
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(context).copyWith(
          textScaler: MediaQuery.textScalerOf(context)
              .clamp(minScaleFactor: store.textScale),
        ),
        child: child!,
      ),
      home: AppShell(store: store, api: widget.api ?? _defaultApi),
    ),
  );
}

class Brand extends StatelessWidget {
  const Brand({super.key});
  @override
  Widget build(BuildContext context) => const Row(
    mainAxisSize: MainAxisSize.min,
    children: [
      LynverisLogoMark(size: 39),
      SizedBox(width: 10),
      Flexible(
        child: Text(
          'Lynveris',
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: TextStyle(
            color: ink,
            fontSize: 22.5,
            fontWeight: FontWeight.w900,
            letterSpacing: -.7,
          ),
        ),
      ),
    ],
  );
}

class AppShell extends StatefulWidget {
  const AppShell({super.key, required this.store, required this.api});
  final AppStore store;
  final ApiClient api;
  @override
  State<AppShell> createState() => _AppShellState();
}

class _AppShellState extends State<AppShell> with WidgetsBindingObserver {
  /// Sandbox is off by default: turning it on sends the link and page data to third parties,
  /// so the user must read what is shared before it is enabled.
  Future<void> _setSandbox(bool enabled) async {
    if (!enabled) return widget.store.setSandboxMode(false);
    final agreed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Bật mở thử trong Sandbox?'),
        content: const Text(
          'Máy chủ Lynveris sẽ mở đường link trong trình duyệt cô lập, đi theo '
          'chuyển hướng, chụp ảnh trang và kiểm tra tên miền, chứng chỉ, DNS. '
          'Trang đích sẽ thấy địa chỉ IP của máy chủ. Nếu đã cấu hình AI, ảnh '
          'chụp và nội dung trang được gửi đến Google Gemini để phân tích.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Không bật'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Đồng ý bật'),
          ),
        ],
      ),
    );
    if (agreed == true) await widget.store.setSandboxMode(true);
  }

  int _page = 0;
  int _homeMode = 0;
  MessageGuardStatus? _guardStatus;
  bool _homeScrolled = false;
  int _communityInitialSubTab = 0;
  String? _prefillReportType;
  String? _prefillReportValue;
  final _input = TextEditingController();
  final _errorKey = GlobalKey();
  final _channel = const MethodChannel('vn.lynveris/share');
  bool _busy = false;
  String _scanHost = '';
  int _requestGeneration = 0;
  String? _error;
  String? _retryUrl;
  AppStore get store => widget.store;
  @override
  void initState() {
    super.initState();
    _channel.setMethodCallHandler((call) async {
      if (call.method == 'sharedText' && call.arguments is String) {
        _receive(call.arguments as String);
      } else if (call.method == 'interceptedUrl' && call.arguments is String) {
        _handleInterceptedClick(call.arguments as String);
      } else if (call.method == 'openFamilyTab') {
        _openFamilyTab();
      } else if (call.method == 'openGuardTarget' && call.arguments is String) {
        unawaited(_openGuardTarget(call.arguments as String));
      }
    });
    WidgetsBinding.instance.addObserver(this);
    unawaited(_refreshGuardStatus());
    _initialShare();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) unawaited(_refreshGuardStatus());
  }

  bool get _guardAvailable =>
      !kIsWeb && defaultTargetPlatform == TargetPlatform.android;

  Future<void> _refreshGuardStatus() async {
    if (!_guardAvailable) return;
    final status = await MessageGuardBridge.status();
    if (mounted && status != null) setState(() => _guardStatus = status);
  }

  Future<void> _openMessageGuard() async {
    if (!mounted) return;
    await Navigator.push<void>(
      context,
      MaterialPageRoute<void>(
        builder: (_) =>
            MessageGuardPage(store: store, onOpenResult: _openGuardResult),
      ),
    );
    await _refreshGuardStatus();
  }

  /// A shield notification was tapped: "page" opens the shield, anything else is a result id.
  Future<void> _openGuardTarget(String target) async {
    if (!mounted) return;
    if (!store.onboardingDone) {
      store.onboardingDone = true;
      unawaited(store.persist());
    }
    if (target == 'page') {
      await _openMessageGuard();
    } else {
      await _openGuardResult(target, '');
    }
  }

  /// Opens the result the shield saved when it caught the link: no second check is sent.
  Future<void> _openGuardResult(String id, String url) async {
    final saved = await MessageGuardBridge.result(id);
    if (!mounted) return;
    final result = saved == null ? null : normalizeDeepResult(saved);
    if (result == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Kết quả này không còn trên máy. Hãy kiểm tra lại link.',
          ),
        ),
      );
      return;
    }
    final finalUrl = result['final_url'];
    final target = url.isNotEmpty
        ? url
        : finalUrl is Map
        ? '${finalUrl['original'] ?? ''}'
        : '';
    try {
      await store.addResult(Map<String, dynamic>.of(result));
    } catch (_) {
      // The result still opens; only the in-app history copy failed.
    }
    if (!mounted) return;
    await Navigator.push<void>(
      context,
      _resultRoute(
        result,
        MediaQuery.disableAnimationsOf(context),
        () {
          Navigator.of(context).pop();
          if (target.isEmpty) return;
          Navigator.of(context).popUntil((route) => route.isFirst);
          setState(() {
            _page = 0;
            _homeMode = 0;
            _input.text = target;
          });
          unawaited(_check(retryUrl: target));
        },
        (targetUrl) {
          Navigator.of(context).popUntil((route) => route.isFirst);
          _openReportWithPrefill('url', targetUrl);
        },
        store,
        widget.api,
        false,
      ),
    );
  }

  void _openFamilyTab() {
    if (!mounted) return;
    if (!store.onboardingDone) {
      store.onboardingDone = true;
      unawaited(store.persist());
    }
    setState(() => _page = 1);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) Navigator.of(context).popUntil((route) => route.isFirst);
    });
  }

  Future<void> _initialShare() async {
    try {
      final guardTarget = await MessageGuardBridge.initialTarget();
      if (guardTarget != null && guardTarget.isNotEmpty && mounted) {
        WidgetsBinding.instance.addPostFrameCallback((_) {
          unawaited(_openGuardTarget(guardTarget));
        });
        return;
      }
      final openFamily = await _channel.invokeMethod<bool>(
        'getInitialOpenFamily',
      );
      if (openFamily == true && mounted) {
        _openFamilyTab();
        return;
      }
      final clicked = await _channel.invokeMethod<String>(
        'getInitialInterceptedUrl',
      );
      if (clicked != null && clicked.isNotEmpty && mounted) {
        _handleInterceptedClick(clicked);
        return;
      }
      final text = await _channel.invokeMethod<String>('getInitialText');
      if (text != null && mounted) {
        _receive(text);
      }
    } on MissingPluginException {
      /* Android-only intent bridge. */
    }
  }

  void _handleInterceptedClick(String url) {
    if (!mounted) return;
    if (!store.onboardingDone) {
      store.onboardingDone = true;
      unawaited(store.persist());
    }
    _receive(url);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted && store.apiBase.isNotEmpty) {
        unawaited(_check(retryUrl: url, interceptedClick: true));
      }
    });
  }

  void _receive(String text) {
    if (mounted) {
      _requestGeneration++;
      setState(() {
        _busy = false;
        _input.text = text.length <= 12000 ? text : text.substring(0, 12000);
        _page = 0;
        _homeMode = 0;
        _error = null;
        _retryUrl = null;
      });
      // A new Android share must reveal its input even while a result/dialog is open.
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) Navigator.of(context).popUntil((route) => route.isFirst);
      });
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _channel.setMethodCallHandler(null);
    _input.dispose();
    super.dispose();
  }

  Future<void> _paste() async {
    final generation = _requestGeneration;
    try {
      final data = await Clipboard.getData(Clipboard.kTextPlain);
      if (!mounted || generation != _requestGeneration) return;
      if (data?.text == null || data!.text!.trim().isEmpty) {
        _showError(
          'Chưa có nội dung để dán. Bạn có thể nhập đường link trực tiếp.',
        );
        return;
      }
      _receive(data.text!);
    } catch (_) {
      if (mounted && generation == _requestGeneration) {
        _showError(
          'Chưa đọc được bộ nhớ tạm. Hãy nhập link hoặc chia sẻ vào Lynveris.',
        );
      }
    }
  }

  void _showError(String message, {String? retryUrl}) {
    setState(() {
      _error = message;
      _retryUrl = retryUrl;
    });
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final target = _errorKey.currentContext;
      if (!mounted || _error != message || target == null) return;
      unawaited(
        Scrollable.ensureVisible(
          target,
          alignmentPolicy: ScrollPositionAlignmentPolicy.keepVisibleAtEnd,
          duration: MediaQuery.disableAnimationsOf(target)
              ? Duration.zero
              : const Duration(milliseconds: 180),
        ),
      );
    });
  }

  Future<void> _analyzePlainMessage(String messageText) async {
    final generation = ++_requestGeneration;
    setState(() {
      _busy = true;
      _scanHost = 'Nội dung tin nhắn';
      _error = null;
      _retryUrl = null;
    });
    try {
      final res = await widget.api.analyzeMessage(messageText, store);
      if (!mounted || generation != _requestGeneration) return;
      setState(() => _busy = false);
      unawaited(
        Navigator.push<void>(
          context,
          MaterialPageRoute<void>(
            builder: (_) => MessageAnalysisPage(
              data: res,
              autoSpeak: store.voiceAlertEnabled,
              onScanUrl: (u) {
                setState(() {
                  _homeMode = 0;
                  _input.text = u;
                });
                unawaited(_check(retryUrl: u));
              },
            ),
          ),
        ),
      );
    } on ApiFailure catch (e) {
      if (mounted && generation == _requestGeneration) {
        _showError(e.message);
      }
    } catch (_) {
      if (mounted && generation == _requestGeneration) {
        _showError('Chưa phân tích được tin nhắn. Vui lòng thử lại.');
      }
    } finally {
      if (mounted && generation == _requestGeneration) {
        setState(() => _busy = false);
      }
    }
  }

  Future<void> _check({String? retryUrl, bool interceptedClick = false}) async {
    if (_busy) return;
    final startGeneration = _requestGeneration;
    FocusScope.of(context).unfocus();
    final rawInput = _input.text.trim();
    final urls = retryUrl == null ? extractUrls(_input.text) : [retryUrl];
    if (urls.isEmpty) {
      if (rawInput.length >= 16 && rawInput.contains(' ')) {
        await _analyzePlainMessage(rawInput);
        return;
      }
      _showError(
        rawInput.isEmpty
            ? 'Hãy nhập hoặc dán đường link / tin nhắn cần kiểm tra.'
            : 'Chưa tìm thấy đường link hợp lệ. Hãy nhập đầy đủ http://, https:// hoặc dán nguyên câu tin nhắn.',
      );
      return;
    }
    String? selected = urls.length == 1 ? urls.first : null;
    if (urls.length > 1) {
      selected = await showModalBottomSheet<String>(
        context: context,
        isScrollControlled: true,
        builder: (context) => SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: BoxConstraints(
                maxHeight: MediaQuery.sizeOf(context).height * .75,
              ),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Chọn đường link cần kiểm tra',
                    style: Theme.of(context).textTheme.titleLarge,
                  ),
                  const SizedBox(height: 8),
                  const Text('Chỉ đường link bạn chọn được gửi đến máy chủ.'),
                  const SizedBox(height: 16),
                  Flexible(
                    child: ListView.separated(
                      shrinkWrap: true,
                      itemCount: urls.length,
                      separatorBuilder: (_, _) => const Divider(),
                      itemBuilder: (context, i) => ListTile(
                        contentPadding: EdgeInsets.zero,
                        leading: const Icon(Icons.link),
                        title: Text(
                          displayHost(urls[i]),
                          textDirection: TextDirection.ltr,
                        ),
                        subtitle: Text(
                          urls[i],
                          maxLines: 3,
                          overflow: TextOverflow.ellipsis,
                          textDirection: TextDirection.ltr,
                        ),
                        trailing: const Icon(Icons.chevron_right),
                        onTap: () => Navigator.pop(context, urls[i]),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      );
    }
    final urlToCheck = selected;
    if (urlToCheck == null ||
        !mounted ||
        startGeneration != _requestGeneration) {
      return;
    }
    if (urlToCheck.runes.length > 4096) {
      _showError('Đường link vượt quá 4.096 ký tự.');
      return;
    }
    final generation = ++_requestGeneration;
    final dwell = MediaQuery.disableAnimationsOf(context)
        ? Duration.zero
        : const Duration(milliseconds: 720);
    final elapsed = Stopwatch()..start();
    setState(() {
      _busy = true;
      _scanHost = displayHost(urlToCheck);
      _error = null;
      _retryUrl = null;
    });
    try {
      final hasMsgCtx =
          retryUrl == null &&
          rawInput.contains(' ') &&
          rawInput.length > urlToCheck.length + 10;
      final result = await widget.api.analyzeUrlDeep(
        urlToCheck,
        store,
        interceptedClick: interceptedClick,
        messageContext: hasMsgCtx ? rawInput : null,
      );
      if (!mounted || generation != _requestGeneration) return;
      final remaining = dwell - elapsed.elapsed;
      if (remaining > Duration.zero) await Future<void>.delayed(remaining);
      if (!mounted || generation != _requestGeneration) return;
      try {
        await store.addResult(result);
      } catch (_) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(
              content: Text(
                'Có kết quả nhưng chưa lưu được lịch sử trên thiết bị.',
              ),
            ),
          );
        }
      }
      if (mounted && generation == _requestGeneration) {
        // A completed request must release input before navigating to its result.
        setState(() => _busy = false);
        unawaited(
          Navigator.push<void>(
            context,
            _resultRoute(
              result,
              dwell == Duration.zero,
              () {
                Navigator.of(context).pop();
                if (generation == _requestGeneration) {
                  unawaited(_check(retryUrl: urlToCheck));
                }
              },
              (targetUrl) {
                Navigator.of(context).pop();
                _openReportWithPrefill('url', targetUrl);
              },
              store,
              widget.api,
              interceptedClick,
            ),
          ),
        );
      }
    } on ApiFailure catch (e) {
      if (mounted && generation == _requestGeneration) {
        _showError(e.message, retryUrl: e.retryable ? urlToCheck : null);
      }
    } catch (_) {
      if (mounted && generation == _requestGeneration) {
        _showError(
          'Chưa hoàn tất kiểm tra. Vui lòng thử lại; hiện chưa có kết luận.',
          retryUrl: urlToCheck,
        );
      }
    } finally {
      if (mounted && generation == _requestGeneration) {
        setState(() => _busy = false);
      }
    }
  }

  void _openReportWithPrefill(String type, String value) {
    FocusScope.of(context).unfocus();
    setState(() {
      _prefillReportType = type;
      _prefillReportValue = value;
      _communityInitialSubTab = 1;
      _page = 2;
    });
  }

  void _returnToInput() {
    _requestGeneration++;
    setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    if (!store.onboardingDone) {
      return Onboarding(
        onStart: () async {
          store.onboardingDone = true;
          await store.persist();
        },
      );
    }
    if (_busy) {
      return PopScope(
        canPop: false,
        onPopInvokedWithResult: (didPop, _) {
          if (!didPop) _returnToInput();
        },
        child: AnnotatedRegion<SystemUiOverlayStyle>(
          value: SystemUiOverlayStyle.light,
          child: Scaffold(
            backgroundColor: night,
            body: SafeArea(
              child: ScanPanel(host: _scanHost, onBack: _returnToInput),
            ),
          ),
        ),
      );
    }

    return LayoutBuilder(
      builder: (context, constraints) {
        final wide = constraints.maxWidth >= 960;
        final typing = MediaQuery.viewInsetsOf(context).bottom > 0;
        final page = switch (_page) {
          1 => FamilyGuardianPage(store: store, api: widget.api),
          2 => CommunityHubPage(
            store: store,
            api: widget.api,
            initialSubTab: _communityInitialSubTab,
            prefillTargetType: _prefillReportType,
            prefillTargetValue: _prefillReportValue,
          ),
          3 => _history(),
          4 => SettingsPage(
            store: store,
            api: widget.api,
            onOpenMessageGuard: _guardAvailable ? _openMessageGuard : null,
          ),
          _ => _home(wide),
        };
        final home = _page == 0;
        final shell = Scaffold(
          appBar: home
              ? null
              : AppBar(
                  title: const Brand(),
                  toolbarHeight: 60,
                  actions: [
                    Padding(
                      padding: const EdgeInsets.only(right: 4),
                      child: InkWell(
                        borderRadius: BorderRadius.circular(999),
                        onTap: () => _selectPage(1),
                        child: Container(
                          padding: const EdgeInsets.symmetric(
                            horizontal: 10,
                            vertical: 6,
                          ),
                          decoration: BoxDecoration(
                            color: store.familyCode.isNotEmpty
                                ? const Color(0xFFECFDF5)
                                : const Color(0xFFF1F5F9),
                            borderRadius: BorderRadius.circular(999),
                            border: Border.all(
                              color: store.familyCode.isNotEmpty
                                  ? const Color(0xFFA7F3D0)
                                  : edge,
                            ),
                          ),
                          child: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Icon(
                                Icons.family_restroom_rounded,
                                size: 15,
                                color: store.familyCode.isNotEmpty
                                    ? teal
                                    : brandBlue,
                              ),
                              const SizedBox(width: 5),
                              Text(
                                store.familyCode.isNotEmpty
                                    ? store.familyCode
                                    : 'SOS',
                                style: TextStyle(
                                  fontSize: 11.5,
                                  fontWeight: FontWeight.w800,
                                  color: store.familyCode.isNotEmpty
                                      ? teal
                                      : brandIndigo,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                    Padding(
                      padding: const EdgeInsets.only(right: 6),
                      child: IconButton(
                        tooltip: 'Cài đặt và quyền riêng tư',
                        onPressed: () => _selectPage(4),
                        icon: const Icon(Icons.settings_outlined, size: 22),
                      ),
                    ),
                  ],
                ),
          body: SafeArea(
            top: !home,
            bottom: false,
            child: Row(
              children: [
                if (wide)
                  NavigationRail(
                    extended: true,
                    minExtendedWidth: 188,
                    backgroundColor: Colors.white,
                    selectedIndex: _page,
                    onDestinationSelected: _selectPage,
                    destinations: [
                      for (final destination in _destinations)
                        NavigationRailDestination(
                          icon: destination.icon,
                          selectedIcon: destination.selectedIcon,
                          label: Text(destination.label),
                        ),
                    ],
                  ),
                Expanded(
                  child: Column(
                    children: [
                      if (store.storageError case final message?)
                        Padding(
                          padding: EdgeInsets.fromLTRB(
                            14,
                            home ? MediaQuery.paddingOf(context).top + 10 : 14,
                            14,
                            14,
                          ),
                          child: _Notice(message),
                        ),
                      Expanded(
                        child: KeyedSubtree(key: ValueKey(_page), child: page),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          bottomNavigationBar: wide || typing
              ? null
              : _FloatingNav(selectedIndex: _page, onSelected: _selectPage),
        );
        return AnnotatedRegion<SystemUiOverlayStyle>(
          value: (home ? SystemUiOverlayStyle.light : SystemUiOverlayStyle.dark)
              .copyWith(statusBarColor: Colors.transparent),
          child: shell,
        );
      },
    );
  }

  static const _destinations = [
    NavigationDestination(
      icon: Icon(Icons.shield_outlined),
      selectedIcon: Icon(Icons.shield_rounded),
      label: 'Kiểm tra',
    ),
    NavigationDestination(
      icon: Icon(Icons.family_restroom_outlined),
      selectedIcon: Icon(Icons.family_restroom_rounded),
      label: 'Gia đình',
    ),
    NavigationDestination(
      icon: Icon(Icons.campaign_outlined),
      selectedIcon: Icon(Icons.campaign_rounded),
      label: 'Cảnh báo',
    ),
    NavigationDestination(
      icon: Icon(Icons.history_rounded),
      selectedIcon: Icon(Icons.manage_history_rounded),
      label: 'Lịch sử',
    ),
    NavigationDestination(
      icon: Icon(Icons.settings_outlined),
      selectedIcon: Icon(Icons.settings_rounded),
      label: 'Cài đặt',
    ),
  ];

  void _selectPage(int index) {
    FocusScope.of(context).unfocus();
    setState(() {
      if (index == 2 && _page != 2) {
        _communityInitialSubTab = 0;
      }
      if (index != _page) _homeScrolled = false;
      _page = index;
    });
  }

  Widget _checkButton() => PrimaryGradientButton(
    onPressed: store.apiBase.isEmpty
        ? () => _selectPage(4)
        : () => _check(retryUrl: _retryUrl),
    icon: Icon(_retryUrl != null ? Icons.refresh_rounded : Icons.radar_rounded),
    label: store.apiBase.isEmpty
        ? 'Thiết lập kết nối'
        : _retryUrl != null
        ? 'Thử lại'
        : 'Kiểm tra đường link',
  );

  Widget _home(bool wide) {
    final media = MediaQuery.of(context);
    final side = media.size.width < 500 ? 15.0 : 36.0;
    // Short screens keep the check button near the top: the hero drops its
    // extras below 760 and its headline below 620.
    final compact = media.size.height < 620;
    final roomy = media.size.height >= 760;
    Widget bounded(Widget child) => Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 680),
        child: child,
      ),
    );
    final scrollView = SingleChildScrollView(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Container(
            decoration: const BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: [Color(0xFF0C1431), night],
              ),
            ),
            padding: EdgeInsets.fromLTRB(
              side + 5,
              media.padding.top + 14,
              side + 5,
              compact ? 84 : 92,
            ),
            child: bounded(_homeHero(compact, roomy)),
          ),
          Transform.translate(
            offset: const Offset(0, -68),
            child: Padding(
              padding: EdgeInsets.symmetric(horizontal: side),
              child: bounded(
                Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    _checkCard(!roomy),
                    if (store.apiBase.isEmpty)
                      const InfoRow(
                        icon: Icons.cloud_off_outlined,
                        title: 'Chưa có địa chỉ máy chủ',
                        text: 'Thêm địa chỉ HTTPS của máy chủ Lynveris trong Cài đặt để bắt đầu kiểm tra.',
                      ),
                    if (_homeMode == 1) ...[
                      const SizedBox(height: 14),
                      EntityLookupSection(
                        store: store,
                        api: widget.api,
                        onReportTarget: _openReportWithPrefill,
                      ),
                    ] else if (_homeMode == 2) ...[
                      const SizedBox(height: 14),
                      ImageAndVietQrSection(
                        store: store,
                        api: widget.api,
                        onScanExtractedUrl: (qrUrl) {
                          setState(() {
                            _homeMode = 0;
                            _input.text = qrUrl;
                            _error = null;
                            _retryUrl = null;
                          });
                          unawaited(_check(retryUrl: qrUrl));
                        },
                      ),
                    ] else ...[
                      const SizedBox(height: 26),
                      const _HomeSectionTitle('Bảo vệ cả nhà'),
                      const SizedBox(height: 12),
                      if (_guardAvailable) ...[
                        MessageGuardHomeCard(
                          enabledInApp: store.messageGuardEnabled,
                          status: _guardStatus,
                          onTap: _openMessageGuard,
                        ),
                        const SizedBox(height: 12),
                      ],
                      IntrinsicHeight(
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Expanded(
                              child: _QuickBentoCard(
                                icon: Icons.family_restroom_rounded,
                                accent: const Color(0xFFBE123C),
                                bgTint: const Color(0xFFFFE4E8),
                                title: 'Phòng SOS gia đình',
                                subtitle: store.familyCode.isNotEmpty
                                    ? 'Đang kết nối phòng #${store.familyCode}'
                                    : 'Người thân được báo khi có link nguy hiểm',
                                onTap: () => _selectPage(1),
                              ),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: _QuickBentoCard(
                                icon: Icons.record_voice_over_rounded,
                                accent: const Color(0xFF15803D),
                                bgTint: const Color(0xFFDCFCE7),
                                title: 'Chặn link & đọc loa',
                                subtitle: store.voiceAlertEnabled
                                    ? 'Đang bật đọc cảnh báo tiếng Việt'
                                    : 'Đọc to cảnh báo cho ông bà, bố mẹ',
                                onTap: () => _selectPage(4),
                              ),
                            ),
                          ],
                        ),
                      ),
                      if (store.history.isNotEmpty) ...[
                        const SizedBox(height: 26),
                        _HomeSectionTitle(
                          'Kiểm tra gần đây',
                          action: 'Xem tất cả',
                          onAction: () => _selectPage(3),
                        ),
                        const SizedBox(height: 12),
                        SurfaceCard(
                          padding: const EdgeInsets.symmetric(vertical: 4),
                          child: Column(
                            children: [
                              for (final (i, item)
                                  in store.history.take(3).indexed) ...[
                                if (i > 0)
                                  const Divider(
                                    height: 1,
                                    indent: 16,
                                    endIndent: 16,
                                    color: hairline,
                                  ),
                                _RecentCheckRow(
                                  item: item,
                                  onTap: () => _openHistoryItem(item),
                                ),
                              ],
                            ],
                          ),
                        ),
                      ],
                    ],
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
    // Once the hero scrolls away, a dark strip keeps the light status bar readable.
    return Stack(
      children: [
        NotificationListener<ScrollUpdateNotification>(
          onNotification: (n) {
            final scrolled = n.metrics.pixels > 24;
            if (scrolled != _homeScrolled) {
              setState(() => _homeScrolled = scrolled);
            }
            return false;
          },
          child: scrollView,
        ),
        Positioned(
          top: 0,
          left: 0,
          right: 0,
          height: media.padding.top,
          child: IgnorePointer(
            child: AnimatedOpacity(
              opacity: _homeScrolled ? 1 : 0,
              duration: const Duration(milliseconds: 180),
              child: const ColoredBox(color: night),
            ),
          ),
        ),
      ],
    );
  }

  Widget _homeHero(bool compact, bool roomy) {
    final hasFamily = store.familyCode.isNotEmpty;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            const LynverisLogoMark(size: 42),
            const SizedBox(width: 10),
            const Expanded(
              child: Text(
                'Lynveris',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  color: Colors.white,
                  fontSize: 22,
                  fontWeight: FontWeight.w800,
                  letterSpacing: -.5,
                ),
              ),
            ),
            Semantics(
              button: true,
              label: hasFamily
                  ? 'Phòng gia đình ${store.familyCode}'
                  : 'Mở phòng SOS gia đình',
              excludeSemantics: true,
              child: InkWell(
                borderRadius: BorderRadius.circular(999),
                onTap: () => _selectPage(1),
                child: Container(
                  constraints: const BoxConstraints(minHeight: 44),
                  padding: const EdgeInsets.symmetric(horizontal: 14),
                  decoration: BoxDecoration(
                    color: const Color(0x29F43F5E),
                    borderRadius: BorderRadius.circular(999),
                    border: Border.all(color: const Color(0x80FB7185)),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      if (hasFamily) ...[
                        Container(
                          width: 8,
                          height: 8,
                          decoration: const BoxDecoration(
                            color: Color(0xFF34D399),
                            shape: BoxShape.circle,
                          ),
                        ),
                        const SizedBox(width: 7),
                      ],
                      const Text(
                        'SOS',
                        style: TextStyle(
                          color: Color(0xFFFECDD3),
                          fontSize: 13,
                          fontWeight: FontWeight.w800,
                          letterSpacing: .6,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
            const SizedBox(width: 8),
            Tooltip(
              message: 'Cài đặt và quyền riêng tư',
              child: InkWell(
                customBorder: const CircleBorder(),
                onTap: () => _selectPage(4),
                child: Container(
                  width: 44,
                  height: 44,
                  decoration: glassDecoration(radius: 22, alpha: .08),
                  child: const Icon(
                    Icons.tune_rounded,
                    color: Color(0xFFE2E8F0),
                    size: 20,
                  ),
                ),
              ),
            ),
          ],
        ),
        if (!compact) ...[
          SizedBox(height: roomy ? 26 : 20),
          const Text(
            'CHO CẢ GIA ĐÌNH',
            style: TextStyle(
              color: Color(0xFF8EA2D8),
              fontSize: 11.5,
              fontWeight: FontWeight.w700,
              letterSpacing: 1.4,
            ),
          ),
          const SizedBox(height: 8),
          Semantics(
            header: true,
            child: const Text.rich(
              TextSpan(
                children: [
                  TextSpan(text: 'Cảnh báo link lừa đảo\n'),
                  TextSpan(
                    text: 'trong tin nhắn',
                    style: TextStyle(color: Color(0xFFA5B8FF)),
                  ),
                ],
              ),
              style: TextStyle(
                color: Colors.white,
                fontSize: 28,
                height: 1.2,
                fontWeight: FontWeight.w800,
                letterSpacing: -.6,
              ),
            ),
          ),
          if (roomy) ...[
            const SizedBox(height: 16),
            const Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                _HeroChip(icon: Icons.link_rounded, label: 'Đặc trưng URL'),
                _HeroChip(
                  icon: Icons.radar_rounded,
                  label: '12 nguồn tin đe doạ',
                ),
                _HeroChip(
                  icon: Icons.family_restroom_rounded,
                  label: 'Báo người thân',
                ),
              ],
            ),
          ],
        ],
      ],
    );
  }

  Widget _checkCard(bool compact) => SurfaceCard(
    radius: 28,
    raised: true,
    padding: const EdgeInsets.all(16),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        ModernPillTabs(
          selectedIndex: _homeMode,
          onChanged: (idx) => setState(() => _homeMode = idx),
          items: const [
            ModernPillItem(label: 'Link / Tin', icon: Icons.link_rounded),
            ModernPillItem(
              label: 'STK / SĐT',
              icon: Icons.account_balance_rounded,
            ),
            ModernPillItem(
              label: 'Ảnh / QR',
              icon: Icons.qr_code_scanner_rounded,
            ),
          ],
        ),
        if (_homeMode == 0) ...[
          const SizedBox(height: 14),
          if (!compact) ...[
            Row(
              children: [
                const Expanded(
                  child: Text(
                    'Link hoặc tin nhắn',
                    style: TextStyle(
                      fontSize: 14.5,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
                if (_input.text.isNotEmpty)
                  TextButton.icon(
                    onPressed: () {
                      _input.clear();
                      setState(() {
                        _error = null;
                        _retryUrl = null;
                      });
                    },
                    style: TextButton.styleFrom(
                      foregroundColor: muted,
                      visualDensity: VisualDensity.compact,
                    ),
                    icon: const Icon(Icons.close_rounded, size: 17),
                    label: const Text('Xoá'),
                  )
                else
                  TextButton.icon(
                    onPressed: _paste,
                    style: TextButton.styleFrom(
                      backgroundColor: const Color(0xFFEEF2FF),
                      visualDensity: VisualDensity.compact,
                      shape: const StadiumBorder(),
                    ),
                    icon: const Icon(Icons.content_paste_rounded, size: 15),
                    label: const Text(
                      'Dán nhanh',
                      style: TextStyle(fontSize: 13),
                    ),
                  ),
              ],
            ),
            const SizedBox(height: 8),
          ],
          TextField(
            controller: _input,
            enabled: !_busy,
            minLines: 2,
            maxLines: 3,
            maxLength: 12000,
            style: const TextStyle(fontSize: 15.5, height: 1.45),
            keyboardType: TextInputType.multiline,
            autocorrect: false,
            enableSuggestions: false,
            decoration: InputDecoration(
              hintText:
                  'Dán link (https://…) hoặc cả đoạn tin nhắn SMS / Zalo…',
              counterText: '',
              contentPadding: const EdgeInsets.symmetric(
                horizontal: 16,
                vertical: 14,
              ),
              suffixIcon: !compact
                  ? null
                  : _input.text.isNotEmpty
                  ? IconButton(
                      tooltip: 'Xoá nội dung',
                      onPressed: () {
                        _input.clear();
                        setState(() {
                          _error = null;
                          _retryUrl = null;
                        });
                      },
                      icon: const Icon(Icons.close_rounded, size: 19),
                    )
                  : IconButton(
                      tooltip: 'Dán nhanh',
                      onPressed: _paste,
                      icon: const Icon(Icons.content_paste_rounded, size: 19),
                    ),
            ),
            onChanged: (_) {
              setState(() {
                if (_error != null) {
                  _error = null;
                  _retryUrl = null;
                }
              });
            },
          ),
          if (_error case final message?)
            Padding(
              key: _errorKey,
              padding: const EdgeInsets.only(top: 8),
              child: _Notice(message),
            ),
          ValueListenableBuilder<TextEditingValue>(
            valueListenable: _input,
            builder: (context, value, _) {
              final urls = extractUrls(value.text);
              final trimmed = value.text.trim();
              if (urls.isEmpty &&
                  trimmed.length >= 16 &&
                  trimmed.contains(' ')) {
                return const _DetectedChip(
                  text: 'Đã nhận diện tin nhắn văn bản · Bấm Kiểm tra để phân tích tâm lý & SĐT/STK.',
                  color: Color(0xFF047857),
                  tint: Color(0xFFECFDF5),
                );
              }
              if (urls.isEmpty) return const SizedBox.shrink();
              return _DetectedChip(
                text: urls.length == 1
                    ? 'Đã tìm thấy link tới ${Uri.parse(urls.single).host}'
                    : 'Có ${urls.length} link. Bạn sẽ chọn một link để kiểm tra.',
                color: const Color(0xFF3730A3),
                tint: const Color(0xFFEEF2FF),
              );
            },
          ),
          const SizedBox(height: 12),
          InkWell(
            borderRadius: BorderRadius.circular(14),
            onTap: _busy ? null : () => _setSandbox(!store.enableSandbox),
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 2),
              child: Row(
                children: [
                  Container(
                    width: 40,
                    height: 40,
                    decoration: BoxDecoration(
                      color: store.enableSandbox
                          ? const Color(0xFFEEF2FF)
                          : const Color(0xFFF1F4F9),
                      borderRadius: BorderRadius.circular(13),
                    ),
                    child: Icon(
                      store.enableSandbox
                          ? Icons.screenshot_monitor_rounded
                          : Icons.desktop_access_disabled_rounded,
                      size: 20,
                      color: store.enableSandbox ? brandBlue : muted,
                    ),
                  ),
                  const SizedBox(width: 12),
                  const Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Mở thử trong Sandbox',
                          style: TextStyle(
                            fontSize: 14.5,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        SizedBox(height: 1),
                        Text(
                          'Chụp ảnh trang web, bạn không cần tự mở',
                          style: TextStyle(fontSize: 12.5, color: muted),
                        ),
                      ],
                    ),
                  ),
                  Switch.adaptive(
                    value: store.enableSandbox,
                    onChanged: _busy ? null : _setSandbox,
                  ),
                ],
              ),
            ),
          ),
          if (serverFeeds)
            SwitchListTile.adaptive(
              contentPadding: EdgeInsets.zero,
              title: const Text('Tra thêm Google Safe Browsing'),
              subtitle: const Text(
                'Đối chiếu thêm cơ sở dữ liệu trang độc hại của Google.',
              ),
              value: store.useThreat,
              onChanged: _busy ? null : store.setThreatLookup,
            ),
          const SizedBox(height: 14),
          _checkButton(),
        ],
      ],
    ),
  );

  void _openHistoryItem(Map<String, dynamic> item) => Navigator.push(
    context,
    MaterialPageRoute<void>(
      builder: (resultContext) => ResultPage(
        result: item,
        onRecheck: () {
          Navigator.pop(resultContext);
          _input.clear();
          setState(() {
            _page = 0;
            _retryUrl = null;
            _error = null;
          });
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(
              content: Text(
                'Hãy dán lại URL gốc. Lịch sử chỉ giữ địa chỉ máy chủ.',
              ),
            ),
          );
        },
      ),
    ),
  );

  Widget _history() => PageBody(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        MissionHeader(
          label: 'TRÊN THIẾT BỊ NÀY',
          title: 'Lịch sử kiểm tra',
          description: store.saveHistory
              ? 'Đã lưu ${store.history.length} kết quả. Tối đa 30 ngày hoặc 100 mục.'
              : 'Bạn có thể bật lưu để xem lại những lần kiểm tra.',
          icon: Icons.history_rounded,
        ),
        const SizedBox(height: 14),
        if (store.history.isEmpty)
          SurfaceCard(
            padding: const EdgeInsets.all(24),
            child: Column(
              children: [
                const Glyph(Icons.history_toggle_off_rounded, size: 68),
                const SizedBox(height: 17),
                const Text(
                  'Bạn quyết định điều gì được lưu',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    fontSize: 21,
                    height: 1.2,
                    fontWeight: FontWeight.w800,
                  ),
                ),
                const SizedBox(height: 10),
                Text(
                  store.saveHistory
                      ? 'Lần kiểm tra tiếp theo sẽ xuất hiện tại đây.'
                      : 'Lịch sử đang tắt. Bản lưu chỉ giữ tên miền của đường link.',
                  textAlign: TextAlign.center,
                  style: const TextStyle(color: muted, height: 1.5),
                ),
                if (!store.saveHistory) ...[
                  const SizedBox(height: 17),
                  FilledButton(
                    onPressed: () => store.setHistory(true),
                    child: const Text('Bật lưu lịch sử'),
                  ),
                ],
              ],
            ),
          )
        else ...[
          Align(
            alignment: Alignment.centerRight,
            child: TextButton.icon(
              icon: const Icon(Icons.delete_outline_rounded),
              label: const Text('Xoá tất cả'),
              onPressed: () async {
                if (await confirm(
                  context,
                  'Xoá toàn bộ lịch sử trên thiết bị?',
                )) {
                  await store.clearHistory();
                }
              },
            ),
          ),
          for (final item in store.history)
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: SurfaceCard(
                padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 3),
                child: ListTile(
                  leading: Glyph(
                    verdictIcon(item['verdict']),
                    color: verdictColor(item['verdict']),
                  ),
                  title: Text(
                    item['url']['hostname'],
                    textDirection: TextDirection.ltr,
                    style: const TextStyle(fontWeight: FontWeight.w800),
                  ),
                  subtitle: Text(
                    '${verdictLabel(item['verdict'])}\n${formatTime(item['checked_at'])} · Bản lưu',
                    style: const TextStyle(color: muted, height: 1.45),
                  ),
                  onTap: () => _openHistoryItem(item),
                  trailing: IconButton(
                    tooltip: 'Xoá kết quả',
                    icon: const Icon(Icons.delete_outline_rounded),
                    onPressed: () => store.deleteItem(item['id']),
                  ),
                ),
              ),
            ),
        ],
      ],
    ),
  );
}

class _HeroChip extends StatelessWidget {
  const _HeroChip({required this.icon, required this.label});

  final IconData icon;
  final String label;

  @override
  Widget build(BuildContext context) => Container(
    constraints: const BoxConstraints(minHeight: 32),
    padding: const EdgeInsets.fromLTRB(10, 6, 12, 6),
    decoration: glassDecoration(radius: 16, alpha: .08),
    child: Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(icon, size: 15, color: const Color(0xFFA5B8FF)),
        const SizedBox(width: 6),
        Flexible(
          child: Text(
            label,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(
              color: Color(0xFFD6DDF0),
              fontSize: 12.5,
              fontWeight: FontWeight.w600,
            ),
          ),
        ),
      ],
    ),
  );
}

class _QuickBentoCard extends StatelessWidget {
  const _QuickBentoCard({
    required this.icon,
    required this.accent,
    required this.bgTint,
    required this.title,
    required this.subtitle,
    required this.onTap,
  });

  final IconData icon;
  final Color accent;
  final Color bgTint;
  final String title;
  final String subtitle;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => DecoratedBox(
    decoration: BoxDecoration(
      borderRadius: BorderRadius.circular(24),
      boxShadow: softShadow,
    ),
    child: Material(
      color: Colors.white,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(24),
        side: const BorderSide(color: Color(0xFFEDF0F6)),
      ),
      child: InkWell(
        customBorder: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(24),
        ),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Container(
                    width: 46,
                    height: 46,
                    decoration: BoxDecoration(
                      gradient: LinearGradient(
                        begin: Alignment.topLeft,
                        end: Alignment.bottomRight,
                        colors: [bgTint, Color.lerp(bgTint, accent, .14)!],
                      ),
                      borderRadius: BorderRadius.circular(15),
                    ),
                    child: Icon(icon, color: accent, size: 23),
                  ),
                  const Spacer(),
                  Container(
                    width: 28,
                    height: 28,
                    decoration: const BoxDecoration(
                      color: Color(0xFFF1F4F9),
                      shape: BoxShape.circle,
                    ),
                    child: const Icon(
                      Icons.arrow_forward_rounded,
                      color: muted,
                      size: 15,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 14),
              Text(
                title,
                style: const TextStyle(
                  fontSize: 15,
                  height: 1.3,
                  fontWeight: FontWeight.w700,
                  color: ink,
                ),
              ),
              const SizedBox(height: 4),
              Text(
                subtitle,
                style: const TextStyle(
                  fontSize: 12.5,
                  height: 1.45,
                  color: muted,
                ),
              ),
            ],
          ),
        ),
      ),
    ),
  );
}

class _HomeSectionTitle extends StatelessWidget {
  const _HomeSectionTitle(this.title, {this.action, this.onAction});
  final String title;
  final String? action;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(horizontal: 4),
    child: Row(
      children: [
        Expanded(
          child: Semantics(
            header: true,
            child: Text(
              title,
              style: const TextStyle(
                fontSize: 18,
                fontWeight: FontWeight.w700,
                letterSpacing: -.2,
              ),
            ),
          ),
        ),
        if (action case final String label)
          TextButton(
            onPressed: onAction,
            style: TextButton.styleFrom(visualDensity: VisualDensity.compact),
            child: Text(label, style: const TextStyle(fontSize: 13.5)),
          ),
      ],
    ),
  );
}

class _RecentCheckRow extends StatelessWidget {
  const _RecentCheckRow({required this.item, required this.onTap});
  final Map<String, dynamic> item;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final verdict = '${item['verdict']}';
    final color = verdictColor(verdict);
    final host = '${(item['url'] as Map?)?['hostname'] ?? ''}';
    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
        child: Row(
          children: [
            Glyph(verdictIcon(verdict), color: color, size: 46),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    host,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    textDirection: TextDirection.ltr,
                    style: const TextStyle(
                      fontSize: 14,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 8,
                      vertical: 2,
                    ),
                    decoration: BoxDecoration(
                      color: color.withValues(alpha: .09),
                      borderRadius: BorderRadius.circular(7),
                    ),
                    child: Text(
                      verdictLabel(verdict),
                      style: TextStyle(
                        color: Color.lerp(color, ink, .2),
                        fontSize: 11.5,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                ],
              ),
            ),
            const Icon(Icons.chevron_right_rounded, color: Color(0xFF94A3B8)),
          ],
        ),
      ),
    );
  }
}

class _DetectedChip extends StatelessWidget {
  const _DetectedChip({
    required this.text,
    required this.color,
    required this.tint,
  });
  final String text;
  final Color color, tint;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(top: 10),
    child: Container(
      padding: const EdgeInsets.fromLTRB(8, 8, 12, 8),
      decoration: BoxDecoration(
        color: tint,
        borderRadius: BorderRadius.circular(14),
      ),
      child: Row(
        children: [
          Container(
            width: 26,
            height: 26,
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(8),
            ),
            child: Icon(Icons.check_rounded, size: 16, color: color),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              text,
              style: TextStyle(
                color: color,
                fontSize: 13,
                height: 1.35,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
        ],
      ),
    ),
  );
}

/// Dark floating tab bar; the selected tab gets a glowing pill behind its icon.
class _FloatingNav extends StatelessWidget {
  const _FloatingNav({required this.selectedIndex, required this.onSelected});
  final int selectedIndex;
  final ValueChanged<int> onSelected;

  static const _items = [
    (Icons.shield_outlined, Icons.shield_rounded, 'Kiểm tra'),
    (Icons.family_restroom_outlined, Icons.family_restroom_rounded, 'Gia đình'),
    (Icons.campaign_outlined, Icons.campaign_rounded, 'Cảnh báo'),
    (Icons.history_rounded, Icons.manage_history_rounded, 'Lịch sử'),
    (Icons.settings_outlined, Icons.settings_rounded, 'Cài đặt'),
  ];

  @override
  Widget build(BuildContext context) => SafeArea(
    top: false,
    minimum: const EdgeInsets.only(bottom: 10),
    child: Padding(
      padding: const EdgeInsets.fromLTRB(14, 6, 14, 0),
      child: DecoratedBox(
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(26),
          boxShadow: const [
            BoxShadow(
              color: Color(0x4D0A1022),
              blurRadius: 32,
              offset: Offset(0, 14),
            ),
          ],
        ),
        child: Material(
          color: night,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(26),
            side: BorderSide(color: Colors.white.withValues(alpha: .08)),
          ),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 8),
            child: Row(
              children: [
                for (var i = 0; i < _items.length; i++)
                  Expanded(
                    child: _FloatingNavItem(
                      icon: i == selectedIndex ? _items[i].$2 : _items[i].$1,
                      label: _items[i].$3,
                      selected: i == selectedIndex,
                      onTap: () => onSelected(i),
                    ),
                  ),
              ],
            ),
          ),
        ),
      ),
    ),
  );
}

class _FloatingNavItem extends StatelessWidget {
  const _FloatingNavItem({
    required this.icon,
    required this.label,
    required this.selected,
    required this.onTap,
  });
  final IconData icon;
  final String label;
  final bool selected;
  final VoidCallback onTap;

  static const _idle = Color(0xFF8C97AD);

  @override
  Widget build(BuildContext context) => Semantics(
    button: true,
    selected: selected,
    child: InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(18),
      child: ConstrainedBox(
        constraints: const BoxConstraints(minHeight: 54),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            AnimatedContainer(
              duration: const Duration(milliseconds: 200),
              curve: Curves.easeOutCubic,
              width: 48,
              height: 30,
              decoration: BoxDecoration(
                gradient: selected
                    ? const LinearGradient(
                        begin: Alignment.topCenter,
                        end: Alignment.bottomCenter,
                        colors: [Color(0xFF5674FF), brandIndigo],
                      )
                    : null,
                borderRadius: BorderRadius.circular(15),
                boxShadow: selected
                    ? const [
                        BoxShadow(
                          color: Color(0x803B5BFD),
                          blurRadius: 12,
                          offset: Offset(0, 4),
                        ),
                      ]
                    : null,
              ),
              child: Icon(
                icon,
                size: 20,
                color: selected ? Colors.white : _idle,
              ),
            ),
            const SizedBox(height: 4),
            FittedBox(
              fit: BoxFit.scaleDown,
              child: Text(
                label,
                maxLines: 1,
                style: TextStyle(
                  fontSize: 11,
                  fontWeight: selected ? FontWeight.w700 : FontWeight.w600,
                  color: selected ? Colors.white : _idle,
                ),
              ),
            ),
          ],
        ),
      ),
    ),
  );
}

class _Notice extends StatelessWidget {
  const _Notice(this.message);
  final String message;

  @override
  Widget build(BuildContext context) => Semantics(
    liveRegion: true,
    child: DecoratedBox(
      decoration: BoxDecoration(
        color: const Color(0xFFFFEEF0),
        borderRadius: BorderRadius.circular(13),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
        child: Row(
          children: [
            const Icon(
              Icons.info_outline_rounded,
              color: Color(0xFF9B3047),
              size: 18,
            ),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                message,
                style: const TextStyle(color: Color(0xFF86223A), height: 1.4),
              ),
            ),
          ],
        ),
      ),
    ),
  );
}

class Onboarding extends StatelessWidget {
  const Onboarding({super.key, required this.onStart});
  final VoidCallback onStart;

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Brand(), toolbarHeight: 65),
    bottomNavigationBar: SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(18, 8, 18, 16),
        child: PrimaryGradientButton(
          onPressed: onStart,
          icon: const Icon(Icons.arrow_forward_rounded),
          label: 'Bắt đầu kiểm tra',
        ),
      ),
    ),
    body: const PageBody(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _WelcomeHero(),
          SizedBox(height: 16),
          SurfaceCard(
            child: Column(
              children: [
                InfoRow(
                  icon: Icons.content_paste_rounded,
                  title: 'Dán hoặc chia sẻ vào Lynveris',
                  text: 'Nếu có nhiều đường link, bạn chọn link cần kiểm tra.',
                ),
                InfoRow(
                  icon: Icons.manage_search_rounded,
                  title: 'Đọc lý do, biết cách xử lý',
                  text: 'Nhìn rõ tên miền thực tế cùng nguồn và giới hạn kiểm tra.',
                ),
                InfoRow(
                  icon: Icons.privacy_tip_outlined,
                  title: 'Quyền riêng tư trong tay bạn',
                  text: serverFeeds
                      ? 'Lynveris đối chiếu URL với các danh sách trên máy chủ. Bạn có thể chọn tra thêm Google Safe Browsing.'
                      : 'Lịch sử và tra nguồn bên thứ ba mặc định tắt.',
                ),
              ],
            ),
          ),
          SizedBox(height: 18),
          Text(
            'Kết quả có thể bỏ sót hoặc cảnh báo nhầm. Hãy xác minh trước khi nhập mật khẩu, OTP hoặc chuyển tiền.',
            style: TextStyle(color: muted, height: 1.5),
          ),
        ],
      ),
    ),
  );
}

class _WelcomeHero extends StatelessWidget {
  const _WelcomeHero();

  @override
  Widget build(BuildContext context) => GlowPanel(
    borderRadius: BorderRadius.circular(30),
    padding: const EdgeInsets.fromLTRB(22, 20, 22, 24),
    watermark: true,
    child: const Column(
      children: [
        SignalLabel('LYNVERIS  ·  LÁ CHẮN BẢO VỆ GIA ĐÌNH'),
        RadarArt(size: 164),
        Text(
          'Bình tĩnh trước mỗi đường link',
          textAlign: TextAlign.center,
          style: TextStyle(
            color: Colors.white,
            fontSize: 26,
            fontWeight: FontWeight.w900,
            height: 1.18,
            letterSpacing: -.5,
          ),
        ),
        SizedBox(height: 10),
        Text(
          'Mở thử trang web trong Sandbox an toàn, nhận diện tin nhắn lừa đảo và bảo vệ người thân.',
          textAlign: TextAlign.center,
          style: TextStyle(
            color: Color(0xFFB4BED3),
            fontSize: 14.5,
            height: 1.5,
          ),
        ),
      ],
    ),
  );
}

class SettingsPage extends StatefulWidget {
  const SettingsPage({
    super.key,
    required this.store,
    required this.api,
    this.onOpenMessageGuard,
  });
  final AppStore store;
  final ApiClient api;
  final VoidCallback? onOpenMessageGuard;
  @override
  State<SettingsPage> createState() => _SettingsPageState();
}

class _SettingsPageState extends State<SettingsPage> {
  bool _deleting = false;
  bool _connecting = false;
  String? _connectionMessage;
  AppStore get store => widget.store;

  Future<void> _verifyConnection(String address, {required bool save}) async {
    setState(() {
      _connecting = true;
      _connectionMessage = null;
    });
    try {
      await widget.api.verifyServer(address);
      if (!mounted) return;
      if (save) await store.setServer(address);
      if (mounted) {
        setState(() => _connectionMessage = 'Đã kết nối với máy chủ Lynveris.');
      }
    } on ApiFailure catch (error) {
      if (mounted) setState(() => _connectionMessage = error.message);
    } finally {
      if (mounted) setState(() => _connecting = false);
    }
  }

  Future<void> _editServer() async {
    var address = store.apiBase;
    final value = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Địa chỉ máy chủ'),
        content: TextFormField(
          initialValue: address,
          keyboardType: TextInputType.url,
          decoration: const InputDecoration(hintText: 'https://…'),
          autocorrect: false,
          onChanged: (value) => address = value,
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('Huỷ'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, address.trim()),
            child: const Text('Kiểm tra và lưu'),
          ),
        ],
      ),
    );
    if (value != null && mounted) await _verifyConnection(value, save: true);
  }

  @override
  Widget build(BuildContext context) => PageBody(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const MissionHeader(
          label: 'THEO CÁCH CỦA BẠN',
          title: 'Cài đặt',
          description: 'Chỉnh cách hiển thị và dữ liệu bạn muốn chia sẻ.',
          icon: Icons.tune_rounded,
        ),
        const SizedBox(height: 14),
        SurfaceCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const SectionTitle(
                Icons.text_fields_rounded,
                'Dễ đọc, dễ sử dụng',
              ),
              const SizedBox(height: 18),
              Text(
                'Cỡ chữ trong ứng dụng · ${(store.textScale * 100).round()}%',
              ),
              Slider(
                value: store.textScale,
                min: 1,
                max: 1.5,
                divisions: 5,
                label: '${(store.textScale * 100).round()}%',
                onChanged: (value) {
                  store.textScale = value;
                  store.persist();
                },
              ),
              const Text(
                'Ứng dụng cũng tôn trọng cỡ chữ bạn đã chọn trong hệ điều hành.',
                style: TextStyle(color: muted, height: 1.6),
              ),
              const Divider(height: 24),
              SwitchListTile.adaptive(
                contentPadding: EdgeInsets.zero,
                title: const Text('Đọc loa giọng nói tiếng Việt khi nguy hiểm'),
                subtitle: const Text(
                  'Tự động phát giọng nói cảnh báo to rõ cho ông bà, cha mẹ khi gặp link hoặc tin nhắn có nguy cơ lừa đảo cao.',
                ),
                value: store.voiceAlertEnabled,
                onChanged: store.setVoiceAlert,
              ),
            ],
          ),
        ),
        const SizedBox(height: 14),
        if (widget.onOpenMessageGuard != null) ...[
          SurfaceCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const SectionTitle(
                  Icons.mark_chat_read_rounded,
                  'Tự bắt link trong tin nhắn',
                ),
                const SizedBox(height: 8),
                Text(
                  store.messageGuardEnabled
                      ? 'Đang bật. Tin SMS, Zalo, Messenger vừa đến có link là Lynveris tự kiểm tra và cảnh báo khi nguy hiểm.'
                      : 'Tin SMS, Zalo, Messenger vừa đến có link là Lynveris tự kiểm tra, không cần sao chép hay dán.',
                  style: const TextStyle(color: muted, height: 1.45),
                ),
                const SizedBox(height: 12),
                FilledButton.tonalIcon(
                  onPressed: widget.onOpenMessageGuard,
                  icon: const Icon(Icons.tune_rounded),
                  label: Text(
                    store.messageGuardEnabled
                        ? 'Xem và chỉnh'
                        : 'Bật tự bắt link',
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),
        ],
        if (store.storage is DeviceStorage) ...[
          SurfaceCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const SectionTitle(
                  Icons.shield_outlined,
                  'Lá chắn Đón đầu Link Android',
                ),
                const SizedBox(height: 8),
                const Text(
                  'Khi đặt Lynveris làm ứng dụng mở link mặc định trên máy Ông Bà / Bố Mẹ, mọi đường link bấm từ Tin nhắn SMS, Zalo hay Messenger đều sẽ được Lynveris chặn lại quét an toàn trước khi mở trình duyệt Chrome.',
                  style: TextStyle(color: muted, height: 1.45),
                ),
                const SizedBox(height: 12),
                FilledButton.tonalIcon(
                  onPressed: () async {
                    try {
                      await const MethodChannel('vn.lynveris/share')
                          .invokeMethod<bool>('requestDefaultLinkShield');
                    } catch (_) {}
                  },
                  icon: const Icon(Icons.bolt_rounded),
                  label: const Text('Bật / Quản lý Lá chắn mở link mặc định'),
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),
        ],
        SurfaceCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const SectionTitle(Icons.privacy_tip_outlined, 'Quyền riêng tư'),
              const SizedBox(height: 12),
              SwitchListTile.adaptive(
                contentPadding: EdgeInsets.zero,
                title: const Text('Lưu lịch sử trên thiết bị'),
                subtitle: const Text(
                  'Tối đa 30 ngày, 100 mục. Tắt lựa chọn này sẽ xoá bản lưu hiện có.',
                ),
                value: store.saveHistory,
                onChanged: (value) async {
                  if (value ||
                      await confirm(
                        context,
                        'Tắt lưu và xoá lịch sử hiện có?',
                      )) {
                    await store.setHistory(value);
                  }
                },
              ),
              const Divider(),
              SwitchListTile.adaptive(
                contentPadding: EdgeInsets.zero,
                title: const Text(
                  serverFeeds
                      ? 'Tra thêm Google Safe Browsing'
                      : 'Tra nguồn tin đe doạ',
                ),
                subtitle: const Text(
                  serverFeeds
                      ? 'Các danh sách đe doạ được đối chiếu trên máy chủ Lynveris. Khi bật Google, URL đã chọn, gồm đường dẫn và tham số, sẽ gửi đến Google.'
                      : pilotWeb
                      ? 'Buổi thử phân tích URL mô phỏng tại máy chủ Lynveris. Tra nguồn ngoài đang tắt.'
                      : 'Cho phép tra nguồn đang cấu hình trên máy chủ. Với Google, URL gồm đường dẫn và tham số được gửi đến Google. Với OpenPhish, URL được đối chiếu trên backend và không gửi đến nguồn. Nguồn có thể bỏ sót hoặc cảnh báo nhầm.',
                ),
                value: store.useThreat,
                onChanged: pilotWeb && !serverFeeds
                    ? null
                    : store.setThreatLookup,
              ),
              const Divider(),
              SwitchListTile.adaptive(
                contentPadding: EdgeInsets.zero,
                title: const Text('Đóng góp thống kê tối thiểu'),
                subtitle: const Text(
                  liveDemoWeb || hostedAndroid
                      ? 'Bản này không thu thập dữ liệu nghiên cứu.'
                      : pilotWeb
                      ? 'Buổi thử chỉ đếm lượt quét theo mã tham gia để tổng hợp kết quả.'
                      : 'Tự nguyện. Chỉ lưu mức cảnh báo, trạng thái nguồn, phiên bản mô hình và giờ kiểm tra trong 7 ngày. Không lưu URL, tin nhắn hay IP trong dữ liệu nghiên cứu.',
                ),
                value: store.researchConsent,
                onChanged: !researchAvailable
                    ? null
                    : (value) async {
                        store.researchConsent = value;
                        await store.persist();
                      },
              ),
              const SizedBox(height: 16),
              if (researchAvailable)
                OutlinedButton.icon(
                  onPressed: _deleting
                      ? null
                      : () async {
                          setState(() => _deleting = true);
                          try {
                            await widget.api.deleteResearch(store);
                            if (context.mounted) {
                              ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(
                                  content: Text(
                                    'Đã xoá thống kê gắn với thiết bị này trên máy chủ.',
                                  ),
                                ),
                              );
                            }
                          } catch (e) {
                            if (context.mounted) {
                              ScaffoldMessenger.of(context).showSnackBar(
                                SnackBar(
                                  content: Text(
                                    e is ApiFailure ? e.message : 'Chưa xoá được thống kê. Hãy thử lại.',
                                  ),
                                ),
                              );
                            }
                          } finally {
                            if (mounted) {
                              setState(() => _deleting = false);
                            }
                          }
                        },
                  icon: const Icon(Icons.delete_outline),
                  label: Text(
                    _deleting ? 'Đang xoá…' : 'Xoá thống kê trên máy chủ',
                  ),
                ),
              const SizedBox(height: 8),
              const InfoRow(
                icon: Icons.lock_outline,
                title: 'Chỉ kiểm tra khi bạn yêu cầu',
                text: 'Không tự đọc tin nhắn, danh bạ hoặc clipboard. Lynveris chỉ chia sẻ khi bạn chủ động thao tác.',
              ),
            ],
          ),
        ),
        const SizedBox(height: 14),
        SurfaceCard(
          padding: const EdgeInsets.symmetric(horizontal: 16),
          child: ExpansionTile(
            initiallyExpanded: store.apiBase.isEmpty,
            tilePadding: EdgeInsets.zero,
            title: const Text('Kết nối máy chủ'),
            leading: const Glyph(Icons.cloud_outlined),
            subtitle: Text(
              store.apiBase.isEmpty ? 'Chưa thiết lập' : store.apiBase,
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
            ),
            children: [
              if (allowDevelopmentHttp)
                const Text(
                  'Máy chủ cục bộ trên Android Emulator dùng http://10.0.2.2:8000.',
                  style: TextStyle(color: muted, height: 1.6),
                ),
              if (_connecting) const LinearProgressIndicator(),
              if (_connectionMessage case final message?)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 12),
                  child: Semantics(liveRegion: true, child: Text(message)),
                ),
              if (store.apiBase.isNotEmpty)
                OutlinedButton(
                  onPressed: _connecting
                      ? null
                      : () => _verifyConnection(store.apiBase, save: false),
                  child: const Text('Kiểm tra kết nối'),
                ),
              if (!fixedServer)
                TextButton(
                  onPressed: _connecting ? null : _editServer,
                  child: Text(
                    store.apiBase.isEmpty
                        ? 'Thêm địa chỉ máy chủ'
                        : 'Đổi địa chỉ máy chủ',
                  ),
                ),
              const SizedBox(height: 16),
            ],
          ),
        ),
        const SizedBox(height: 20),
        const Text(
          'Lynveris $appVersion',
          style: TextStyle(fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 8),
        const Text(
          'Công cụ hỗ trợ nhận diện đường link lừa đảo cho gia đình. Xem nguồn, phiên bản mô hình và giới hạn trong từng kết quả kiểm tra.',
          style: TextStyle(color: muted, height: 1.6),
        ),
      ],
    ),
  );
}

Route<void> _resultRoute(
  Map<String, dynamic> result,
  bool reduceMotion,
  VoidCallback onRecheck,
  ValueChanged<String>? onReportUrl,
  AppStore store,
  ApiClient api,
  bool interceptedClick,
) => PageRouteBuilder<void>(
  transitionDuration: reduceMotion
      ? Duration.zero
      : const Duration(milliseconds: 300),
  reverseTransitionDuration: reduceMotion
      ? Duration.zero
      : const Duration(milliseconds: 220),
  pageBuilder: (context, animation, secondaryAnimation) => ResultPage(
    result: result,
    onRecheck: onRecheck,
    onReportUrl: onReportUrl,
    store: store,
    api: api,
    interceptedClick: interceptedClick,
  ),
  transitionsBuilder: (context, animation, secondaryAnimation, child) =>
      FadeTransition(
        opacity: animation.drive(CurveTween(curve: Curves.easeOutCubic)),
        child: SlideTransition(
          position: animation.drive(
            Tween(begin: const Offset(0, .025), end: Offset.zero),
          ),
          child: child,
        ),
      ),
);

Future<bool> confirm(BuildContext context, String title) async =>
    await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(title),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Giữ lại'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Xoá'),
          ),
        ],
      ),
    ) ??
    false;
