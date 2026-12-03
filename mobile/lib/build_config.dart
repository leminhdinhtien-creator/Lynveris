import 'package:flutter/foundation.dart';

const appVersion = '1.2.1';
const localRelease = bool.fromEnvironment('LYNVERIS_LOCAL_RELEASE');
const pilotWeb = kIsWeb && bool.fromEnvironment('LYNVERIS_PILOT_WEB');
const liveDemoWeb = pilotWeb && bool.fromEnvironment('LYNVERIS_LIVE_DEMO_WEB');
const serverFeedsWeb =
    liveDemoWeb ||
    (kIsWeb && bool.fromEnvironment('LYNVERIS_SERVER_FEEDS_WEB'));
const allowDevelopmentHttp = !kReleaseMode || localRelease;
const compiledApiBase = String.fromEnvironment('API_BASE_URL');
const fixedServer =
    pilotWeb ||
    serverFeedsWeb ||
    (kReleaseMode && !localRelease && compiledApiBase != '');

String get defaultApiBase => pilotWeb || serverFeedsWeb
    ? Uri.base.origin
    : compiledApiBase.isNotEmpty
    ? compiledApiBase
    : (allowDevelopmentHttp ? 'http://10.0.2.2:8000' : '');
