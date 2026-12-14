/// Suffixes accepted for an address typed without http:// ("shopee.vn",
/// "vcb-hotro.com"). Limiting the list keeps words like "TP.HCM" or "v.v" out.
const _bareSuffixes = {
  'vn',
  'com',
  'net',
  'org',
  'info',
  'biz',
  'top',
  'xyz',
  'cc',
  'icu',
  'vip',
  'click',
  'online',
  'site',
  'live',
  'shop',
  'store',
  'co',
  'me',
  'io',
  'app',
  'link',
  'asia',
  'pro',
  'club',
  'fun',
  'buzz',
  'sbs',
  'cyou',
  'bond',
  'win',
  'mobi',
  'tk',
  'ml',
  'ga',
  'cf',
  'gq',
  'tv',
  'ly',
  'gl',
  'gd',
  'to',
  'us',
  'page',
  'dev',
  'website',
  'space',
  'tech',
  'rest',
  'lol',
  'cfd',
  'work',
  'today',
  'life',
  'world',
  'group',
  'cloud',
  'email',
  'support',
  'help',
  'news',
  'games',
  'best',
  'bet',
  'cam',
  'loan',
  'monster',
  'quest',
  'beauty',
  'homes',
  'mom',
  'pics',
  'uno',
  'bar',
  'lat',
  'pw',
  'su',
  'kim',
  'vin',
  'city',
  'zone',
  'global',
  'network',
  'center',
  'company',
  'agency',
  'digital',
  'plus',
  'run',
  'ink',
  'cn',
  'ru',
  'ws',
  'ai',
  'one',
};

/// Free mail providers: an address there says nothing about who sent it, so
/// "abc@gmail.com" is not offered as a link to check.
const _mailProviders = {
  'gmail.com',
  'googlemail.com',
  'yahoo.com',
  'yahoo.com.vn',
  'outlook.com',
  'hotmail.com',
  'live.com',
  'msn.com',
  'icloud.com',
  'me.com',
  'proton.me',
  'protonmail.com',
  'zoho.com',
  'aol.com',
  'gmx.com',
  'mail.com',
  'yandex.com',
  'qq.com',
  '163.com',
};

/// Characters that hide a link from people and SMS filters but that a
/// browser drops (zero-width space/joiners, soft hyphen, BOM, bidi marks).
final _invisible = RegExp('[\u200B-\u200F\u2060-\u2064\uFEFF\u00AD\u180E]');

/// Full-width and ideographic dots ("vietcombank。com") become ".", as in a
/// browser; warning texts write links "defanged" (hxxps://abc[.]top).
String _readable(String text) => text
    .replaceAll(_invisible, '')
    .replaceAll(RegExp('[\u3002\uFF0E\uFF61]'), '.')
    .replaceAllMapped(
      RegExp(r'\bh(?:xx|\*\*)p(s?)(\[:\]|:)//', caseSensitive: false),
      (m) => 'http${m[1]!.toLowerCase()}://',
    )
    .replaceAll(
      RegExp(
        r'\[\s*\.\s*\]|\(\s*\.\s*\)|\{\s*\.\s*\}|\[dot\]|\(dot\)',
        caseSensitive: false,
      ),
      '.',
    );

final _email = RegExp(
  r'(?<![\p{L}\p{N}._%+\-])[A-Za-z0-9._%+\-]+@((?:[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,24})\b',
  unicode: true,
);

final _schemeUrl = RegExp(r'https?://[^\s<>"“”]+', caseSensitive: false);
final _bareHost = RegExp(
  r'(?<![@\p{L}\p{N}._\-/])((?:www\.)?(?:[\p{L}\p{N}](?:[\p{L}\p{N}\-]{0,61}[\p{L}\p{N}])?\.)+([a-z]{2,24}))(?::\d{2,5})?(/[^\s<>"“”]*)?',
  caseSensitive: false,
  unicode: true,
);
const _trailing = '.,;:!?…)]}\'"”’»';

/// Finds candidate spans locally; Uri parses candidates. Only the selected URL is sent.
List<String> extractUrls(String input) {
  final text = _readable(input);
  final candidates = <String>{};
  for (final match in _schemeUrl.allMatches(text)) {
    // Punctuation can be meaningful in a path/query. Keep the original span;
    // the server only trims sentence punctuation when the span cannot be read
    // as an address ("https://shopee.vn," copied from a chat).
    final value = match.group(0)!;
    final uri = Uri.tryParse(value);
    if (uri != null &&
        uri.hasAuthority &&
        uri.host.isNotEmpty &&
        ['https', 'http'].contains(uri.scheme.toLowerCase())) {
      candidates.add(value);
    }
  }
  // Addresses typed without http:// ("vào shopee-vn.com nhận quà").
  final rest = text.replaceAll(_schemeUrl, ' ');
  for (final match in _bareHost.allMatches(rest)) {
    final suffix = match.group(2)!.toLowerCase();
    if (!_bareSuffixes.contains(suffix)) continue;
    var value = match.group(0)!;
    while (value.isNotEmpty && _trailing.contains(value[value.length - 1])) {
      value = value.substring(0, value.length - 1);
    }
    final url = 'https://$value';
    final uri = Uri.tryParse(url);
    if (uri != null && uri.host.contains('.')) candidates.add(url);
  }
  // "hotro@vietcombank-hotro.com": the server checks the domain after "@".
  for (final match in _email.allMatches(rest)) {
    final domain = match.group(1)!.toLowerCase();
    if (_mailProviders.contains(domain)) continue;
    if (!_bareSuffixes.contains(domain.split('.').last)) continue;
    candidates.add(match.group(0)!);
  }
  return candidates.take(30).toList();
}

/// Host shown while checking: the site of a link, or the domain of an e-mail.
String displayHost(String candidate) {
  final host = Uri.tryParse(candidate)?.host ?? '';
  if (host.isNotEmpty) return host;
  final at = candidate.lastIndexOf('@');
  return at >= 0 ? candidate.substring(at + 1).toLowerCase() : candidate;
}
