package vn.lynveris.lynveris

import android.content.ClipboardManager
import android.content.Intent
import android.net.Uri
import android.text.Spanned
import android.text.style.URLSpan
import androidx.core.text.HtmlCompat
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    private var channel: MethodChannel? = null
    private var pendingText: Any? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        pendingText = sharedText(intent)
        channel = MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "vn.lynveris/share")
        channel?.setMethodCallHandler { call, result ->
            if (call.method == "getInitialText") {
                result.success(pendingText)
                pendingText = null
            } else if (call.method == "getClipboardPayload") {
                val manager = getSystemService(CLIPBOARD_SERVICE) as ClipboardManager
                val clip = manager.primaryClip
                val item = if (clip != null && clip.itemCount > 0) clip.getItemAt(0) else null
                result.success(payload(item?.text, item?.htmlText))
            } else if (call.method == "getPackageName") {
                result.success(packageName)
            } else result.notImplemented()
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        val text = sharedText(intent) ?: return
        channel?.invokeMethod("sharedText", text)
    }

    private fun sharedText(intent: Intent?): Any? {
        if (intent == null || intent.type !in setOf("text/plain", "text/html")) return null
        return when (intent.action) {
            Intent.ACTION_SEND -> {
                val plain = intent.getCharSequenceExtra(Intent.EXTRA_TEXT)
                val html = intent.getStringExtra(Intent.EXTRA_HTML_TEXT)
                    ?: if (intent.type == "text/html") plain?.toString() else null
                payload(plain, html)
            }
            Intent.ACTION_PROCESS_TEXT -> payload(intent.getCharSequenceExtra(Intent.EXTRA_PROCESS_TEXT), null)
            else -> null
        }
    }

    private fun payload(plain: CharSequence?, html: String?): Any? {
        val styled = when {
            !html.isNullOrBlank() -> HtmlCompat.fromHtml(html.take(48000), HtmlCompat.FROM_HTML_MODE_COMPACT)
            plain is Spanned -> plain
            else -> return plain?.take(12000)?.toString()
        }
        val original = styled.toString().take(12000)
        val links = styled.getSpans(0, original.length, URLSpan::class.java)
            .sortedBy { styled.getSpanStart(it) }
        if (links.isEmpty()) return original
        val converted = StringBuilder()
        val notices = mutableListOf<Map<String, String>>()
        var end = 0
        for (span in links.take(64)) {
            val left = styled.getSpanStart(span)
            val right = styled.getSpanEnd(span)
            if (left < end || right <= left || right > original.length) continue
            converted.append(original.substring(end, left)).append(' ')
            val address = span.url ?: ""
            val target = Uri.parse(address)
            if (address.length <= 4096 && target.scheme?.lowercase() in setOf("https", "http") && !target.host.isNullOrEmpty()) {
                converted.append(address)
                val caption = original.substring(left, right).trim()
                val shown = Uri.parse(if ("://" in caption) caption else "https://$caption").host
                if (shown != null && '.' in shown && !caption.any { it.isWhitespace() }
                    && !shown.equals(target.host, ignoreCase = true)) {
                    notices.add(mapOf("shown" to shown.take(253), "target" to target.host!!.take(253)))
                }
            }
            converted.append(' ')
            end = right
        }
        // Truncating a long shared message must never expose unprocessed link captions as targets.
        if (links.size <= 64) converted.append(original.substring(end))
        return mapOf("text" to converted.toString().take(12000), "notices" to notices)
    }
}
