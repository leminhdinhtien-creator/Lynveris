import 'package:flutter/foundation.dart';

const appVersion = '1.2.2';
const localRelease = bool.fromEnvironment('LYNVERIS_LOCAL_RELEASE');
const pilotWeb = kIsWeb && bool.fromEnvironment('LYNVERIS_PILOT_WEB');
const liveDemoWeb = pilotWeb && bool.fromEnvironment('LYNVERIS_LIVE_DEMO_WEB');
const _serverFeedsWeb =
    liveDemoWeb ||
    (kIsWeb && bool.fromEnvironment('LYNVERIS_SERVER_FEEDS_WEB'));
const allowDevelopmentHttp = !kReleaseMode || localRelease;
const compiledApiBase = String.fromEnvironment('API_BASE_URL');
const hostedAndroid =
    !kIsWeb && bool.fromEnvironment('LYNVERIS_HOSTED_ANDROID');
const serverFeeds = _serverFeedsWeb || hostedAndroid;
const researchAvailable = !pilotWeb && !hostedAndroid;
const threatPreference = hostedAndroid
    ? 'androidGoogleLookup'
    : _serverFeedsWeb
    ? 'webGoogleLookup'
    : 'threat';
const fixedServer =
    pilotWeb ||
    serverFeeds ||
    (kReleaseMode && !localRelease && compiledApiBase != '');

String get defaultApiBase => pilotWeb || _serverFeedsWeb
    ? Uri.base.origin
    : compiledApiBase.isNotEmpty
    ? compiledApiBase
    : (allowDevelopmentHttp ? 'http://10.0.2.2:8000' : '');
