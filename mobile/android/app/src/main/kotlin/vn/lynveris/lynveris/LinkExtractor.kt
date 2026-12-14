package vn.lynveris.lynveris

/**
 * Finds the web links in a message, read the way the app's input box reads them
 * (lib/url_input.dart): links written with http(s)://, defanged links (hxxps://abc[.]top), and
 * addresses typed without http:// ("vào shopee-vn.com nhận quà") when their suffix is one people
 * actually use for sites, so words like "TP.HCM" or "v.v" are not taken for links.
 *
 * Pure Kotlin, no Android classes, so it runs in plain JVM unit tests.
 */
object LinkExtractor {
    /** Same list as `_bareSuffixes` in lib/url_input.dart. */
    private val BARE_SUFFIXES = setOf(
        "vn", "com", "net", "org", "info", "biz", "top", "xyz", "cc", "icu", "vip", "click",
        "online", "site", "live", "shop", "store", "co", "me", "io", "app", "link", "asia", "pro",
        "club", "fun", "buzz", "sbs", "cyou", "bond", "win", "mobi", "tk", "ml", "ga", "cf", "gq",
        "tv", "ly", "gl", "gd", "to", "us", "page", "dev", "website", "space", "tech", "rest",
        "lol", "cfd", "work", "today", "life", "world", "group", "cloud", "email", "support",
        "help", "news", "games", "best", "bet", "cam", "loan", "monster", "quest", "beauty",
        "homes", "mom", "pics", "uno", "bar", "lat", "pw", "su", "kim", "vin", "city", "zone",
        "global", "network", "center", "company", "agency", "digital", "plus", "run", "ink", "cn",
        "ru", "ws", "ai", "one",
    )

    /** Characters that hide a link from people and SMS filters but that a browser drops. */
    private val INVISIBLE = Regex("[\\u200B-\\u200F\\u2060-\\u2064\\uFEFF\\u00AD\\u180E]")
    private val WIDE_DOTS = Regex("[\\u3002\\uFF0E\\uFF61]")
    private val DEFANGED_SCHEME = Regex("""\bh(?:xx|\*\*)p(s?)(\[:\]|:)//""", RegexOption.IGNORE_CASE)
    private val DEFANGED_DOT = Regex(
        """\[\s*\.\s*\]|\(\s*\.\s*\)|\{\s*\.\s*\}|\[dot\]|\(dot\)""",
        RegexOption.IGNORE_CASE,
    )
    private val SCHEME_URL = Regex("""https?://[^\s<>"“”]+""", RegexOption.IGNORE_CASE)
    private val BARE_HOST = Regex(
        """(?<![@\p{L}\p{N}._\-/])((?:www\.)?(?:[\p{L}\p{N}](?:[\p{L}\p{N}\-]{0,61}[\p{L}\p{N}])?\.)+([a-z]{2,24}))(?::\d{2,5})?(/[^\s<>"“”]*)?""",
        RegexOption.IGNORE_CASE,
    )

    /** Sentence punctuation that ends a message, not a link ("vào https://abc.top/x."). */
    private const val TRAILING = ".,;:!?…'\"”’»"
    private val CLOSERS = mapOf(')' to '(', ']' to '[', '}' to '{')

    fun readable(text: String): String {
        var t = INVISIBLE.replace(text, "")
        t = WIDE_DOTS.replace(t, ".")
        t = DEFANGED_SCHEME.replace(t) { m -> "http${m.groupValues[1].lowercase()}://" }
        return DEFANGED_DOT.replace(t, ".")
    }

    /** Links found in [text], in order of appearance, without duplicates; at most [limit]. */
    fun extract(text: String, limit: Int = 5): List<String> {
        if (text.isBlank()) return emptyList()
        val clean = readable(text.take(12_000))
        val found = LinkedHashSet<String>()
        for (match in SCHEME_URL.findAll(clean)) {
            val value = trimTail(match.value)
            if (hostOf(value).isNotEmpty()) found.add(value)
        }
        val rest = SCHEME_URL.replace(clean, " ")
        for (match in BARE_HOST.findAll(rest)) {
            if (match.groupValues[2].lowercase() !in BARE_SUFFIXES) continue
            val value = trimTail(match.value)
            if ('.' in hostOf("https://$value")) found.add("https://$value")
        }
        return found.take(limit)
    }

    /** Lower-case host of a link ("https://User@ABC.top:8080/x" -> "abc.top"), or "". */
    fun hostOf(url: String): String {
        val start = url.indexOf("://")
        if (start < 0) return ""
        var authority = url.substring(start + 3)
        val end = authority.indexOfFirst { it == '/' || it == '?' || it == '#' || it == '\\' }
        if (end >= 0) authority = authority.substring(0, end)
        authority = authority.substringAfterLast('@')
        if (authority.startsWith("[")) return authority.substringBefore(']').plus("]").lowercase()
        return authority.substringBefore(':').trimEnd('.').lowercase()
    }

    private fun trimTail(raw: String): String {
        var value = raw
        while (value.isNotEmpty()) {
            val last = value.last()
            val opener = CLOSERS[last]
            val drop = when {
                last in TRAILING -> true
                // "(xem https://abc.top/x)": the bracket closes the sentence, not the link.
                opener != null -> value.count { it == last } > value.count { it == opener }
                else -> false
            }
            if (!drop) break
            value = value.dropLast(1)
        }
        return value
    }
}
