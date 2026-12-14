package vn.lynveris.lynveris

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.media.AudioAttributes
import android.media.MediaPlayer
import android.media.RingtoneManager
import android.os.Build
import android.provider.Settings
import android.provider.Telephony
import android.service.notification.NotificationListenerService
import android.speech.tts.TextToSpeech
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.util.Collections
import java.util.Locale
import java.util.UUID
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit

/**
 * Lynveris message shield: checks the links that arrive in SMS / Zalo / Messenger notifications
 * without the user copying anything, and warns only when a link is risky.
 *
 * Only the link itself is sent to the Lynveris server; the message text never leaves the phone.
 * Results and the short history stay in this app's private storage.
 */
object MessageGuard {
    const val PREFS = "lynveris_message_guard"
    private const val KEY_ENABLED = "enabled"
    private const val KEY_API = "api_base"
    private const val KEY_FAMILY_CODE = "family_code"
    private const val KEY_MEMBER = "member_name"
    private const val KEY_THREAT = "use_threat"
    private const val KEY_VOICE = "voice"
    private const val KEY_SEEN = "seen_links"
    private const val KEY_HISTORY = "history"

    const val CHANNEL_DANGER = "lynveris_guard_danger_v1"
    const val CHANNEL_CAUTION = "lynveris_guard_caution_v1"
    const val CHANNEL_INFO = "lynveris_guard_info_v1"

    /** Intent extra: a result id to open, or [OPEN_PAGE] to open the shield screen. */
    const val EXTRA_TARGET = "lynveris_guard_target"
    const val OPEN_PAGE = "page"

    const val SELF_TEST_TEXT =
        "Vietcombank thông báo: tài khoản của quý khách bị tạm khoá. Xác minh ngay tại " +
            "https://vietcombank-xacminh-taikhoan.top/dang-nhap để tránh bị phong toả."

    private const val HISTORY_MAX = 30
    private const val SEEN_TTL_MS = 12 * 60 * 60 * 1000L
    private const val SEEN_MAX = 300
    private const val LINKS_PER_MESSAGE = 3
    private const val MAX_RESULT_BYTES = 4 * 1024 * 1024

    /** Messaging apps whose notifications are read. The phone's default SMS app is added at runtime. */
    private val WATCHED = mapOf(
        "com.google.android.apps.messaging" to "SMS",
        "com.samsung.android.messaging" to "SMS",
        "com.android.mms" to "SMS",
        "com.android.messaging" to "SMS",
        "com.zing.zalo" to "Zalo",
        "com.facebook.orca" to "Messenger",
        "com.facebook.mlite" to "Messenger",
        "org.telegram.messenger" to "Telegram",
        "org.telegram.messenger.web" to "Telegram",
        "com.viber.voip" to "Viber",
        "com.whatsapp" to "WhatsApp",
        "com.whatsapp.w4b" to "WhatsApp",
    )

    /** One link at a time, at most 12 waiting: a flood of messages cannot flood the server. */
    private val worker = ThreadPoolExecutor(1, 1, 30, TimeUnit.SECONDS, LinkedBlockingQueue(12))
    private val queued: MutableSet<String> = Collections.synchronizedSet(HashSet())
    private val historyLock = Any()

    @Volatile
    private var player: MediaPlayer? = null
    private var tts: TextToSpeech? = null

    private fun prefs(context: Context) = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    // ---------------------------------------------------------------- settings and status

    fun configure(
        context: Context,
        enabled: Boolean,
        apiBase: String,
        familyCode: String,
        memberName: String,
        useThreat: Boolean,
        voice: Boolean,
    ) {
        val api = apiBase.trim().trimEnd('/')
        val validApi = api.startsWith("https://", true) || api.startsWith("http://", true)
        prefs(context).edit()
            .putBoolean(KEY_ENABLED, enabled && validApi)
            .putString(KEY_API, if (validApi) api else "")
            .putString(KEY_FAMILY_CODE, familyCode.trim().uppercase())
            .putString(KEY_MEMBER, memberName.trim())
            .putBoolean(KEY_THREAT, useThreat)
            .putBoolean(KEY_VOICE, voice)
            .apply()
        ensureChannels(context)
        if (enabled && hasListenerAccess(context) && Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) {
            try {
                NotificationListenerService.requestRebind(ComponentName(context, MessageGuardService::class.java))
            } catch (_: Exception) {
            }
        }
    }

    fun isEnabled(context: Context): Boolean {
        val p = prefs(context)
        return p.getBoolean(KEY_ENABLED, false) && !p.getString(KEY_API, "").isNullOrEmpty()
    }

    fun hasListenerAccess(context: Context): Boolean {
        val flat = Settings.Secure.getString(context.contentResolver, "enabled_notification_listeners")
            ?: return false
        val me = ComponentName(context, MessageGuardService::class.java)
        return flat.split(':').any { ComponentName.unflattenFromString(it) == me }
    }

    fun canPostAlerts(context: Context): Boolean =
        context.getSystemService(NotificationManager::class.java)?.areNotificationsEnabled() == true

    fun status(context: Context): Map<String, Any> = mapOf(
        "enabled" to isEnabled(context),
        "access" to hasListenerAccess(context),
        "alerts" to canPostAlerts(context),
    )

    /** Short app name for a watched messaging app, or null when its notifications are not read. */
    fun appLabel(context: Context, pkg: String): String? {
        WATCHED[pkg]?.let { return it }
        val sms = try {
            Telephony.Sms.getDefaultSmsPackage(context)
        } catch (_: Exception) {
            null
        }
        return if (sms != null && sms == pkg) "SMS" else null
    }

    // ---------------------------------------------------------------- history

    fun historyJson(context: Context): String = prefs(context).getString(KEY_HISTORY, "[]") ?: "[]"

    fun resultJson(context: Context, id: String): String? {
        val file = resultFile(context, id) ?: return null
        return if (file.isFile) file.readText(Charsets.UTF_8) else null
    }

    fun clearHistory(context: Context) {
        synchronized(historyLock) {
            prefs(context).edit().putString(KEY_HISTORY, "[]").apply()
            resultDir(context).listFiles()?.forEach { it.delete() }
        }
    }

    private fun resultDir(context: Context) = File(context.filesDir, "message_guard").apply { mkdirs() }

    private fun resultFile(context: Context, id: String): File? {
        if (id.isEmpty() || id.length > 64 || !id.all { it.isLetterOrDigit() || it == '-' }) return null
        return File(resultDir(context), "$id.json")
    }

    private fun record(context: Context, entry: JSONObject, rawResult: String?) {
        synchronized(historyLock) {
            val id = entry.getString("id")
            if (rawResult != null) resultFile(context, id)?.writeText(rawResult, Charsets.UTF_8)
            val old = try {
                JSONArray(historyJson(context))
            } catch (_: Exception) {
                JSONArray()
            }
            val next = JSONArray().put(entry)
            for (i in 0 until old.length()) {
                if (next.length() >= HISTORY_MAX) break
                val item = old.optJSONObject(i) ?: continue
                if (item.optString("id") != id) next.put(item)
            }
            val keep = (0 until next.length()).map { next.getJSONObject(it).optString("id") }.toSet()
            resultDir(context).listFiles()?.forEach { f ->
                if (f.name.removeSuffix(".json") !in keep) f.delete()
            }
            prefs(context).edit().putString(KEY_HISTORY, next.toString()).apply()
        }
    }

    // ---------------------------------------------------------------- incoming messages

    /** Queues every new link in [text] for a check. Called from the notification listener. */
    fun onIncoming(context: Context, app: String, sender: String, text: String) {
        val appContext = context.applicationContext
        for (url in LinkExtractor.extract(text, LINKS_PER_MESSAGE)) {
            val key = url.trim()
            // The same link shows up again each time the chat notification is updated.
            if (!queued.add(key)) continue
            val accepted = submit {
                try {
                    if (isEnabled(appContext) && markSeen(appContext, key)) {
                        checkAndWarn(appContext, app, sender, url, selfTest = false)
                    }
                } catch (_: Exception) {
                } finally {
                    queued.remove(key)
                }
            }
            // Queue full: forget the link so the next notification showing it can try again.
            if (!accepted) queued.remove(key)
        }
    }

    private fun submit(task: Runnable): Boolean = try {
        worker.execute(task)
        true
    } catch (_: RejectedExecutionException) {
        false
    }

    /** Runs the whole path on a sample scam message so the user can see what a warning looks like. */
    fun selfTest(context: Context): Boolean {
        val appContext = context.applicationContext
        if (prefs(appContext).getString(KEY_API, "").isNullOrEmpty()) return false
        val url = LinkExtractor.extract(SELF_TEST_TEXT, 1).firstOrNull() ?: return false
        return submit {
            try {
                checkAndWarn(appContext, "thử", "Lynveris", url, selfTest = true)
            } catch (_: Exception) {
            }
        }
    }

    /** True the first time [key] is seen in 12 hours. */
    private fun markSeen(context: Context, key: String): Boolean {
        val p = prefs(context)
        val now = System.currentTimeMillis()
        val seen = try {
            JSONObject(p.getString(KEY_SEEN, "{}") ?: "{}")
        } catch (_: Exception) {
            JSONObject()
        }
        val fresh = JSONObject()
        val keys = seen.keys().asSequence().toList()
        for (k in keys) {
            val at = seen.optLong(k)
            if (now - at < SEEN_TTL_MS) fresh.put(k, at)
        }
        if (fresh.has(key)) return false
        fresh.put(key, now)
        while (fresh.length() > SEEN_MAX) {
            val oldest = fresh.keys().asSequence().minByOrNull { fresh.optLong(it) } ?: break
            fresh.remove(oldest)
        }
        p.edit().putString(KEY_SEEN, fresh.toString()).apply()
        return true
    }

    private sealed class Outcome {
        class Checked(val body: JSONObject, val raw: String) : Outcome()
        object NotALink : Outcome()
        class Failed(val reason: String) : Outcome()
    }

    private fun checkAndWarn(context: Context, app: String, sender: String, url: String, selfTest: Boolean) {
        val p = prefs(context)
        val api = p.getString(KEY_API, "").orEmpty()
        if (api.isEmpty()) return
        val family = if (selfTest) "" else p.getString(KEY_FAMILY_CODE, "").orEmpty()
        val member = p.getString(KEY_MEMBER, "").orEmpty()
        val outcome = analyze(api, url, p.getBoolean(KEY_THREAT, false), family, member)
        val entry = JSONObject()
            .put("time", System.currentTimeMillis())
            .put("app", app)
            .put("sender", sender.take(60))
            .put("url", url.take(300))
            .put("host", LinkExtractor.hostOf(url))
            .put("test", selfTest)
        when (outcome) {
            is Outcome.NotALink -> return
            is Outcome.Failed -> {
                val id = UUID.randomUUID().toString()
                entry.put("id", id).put("status", "error").put("score", 0).put("title", outcome.reason)
                record(context, entry, null)
                notifyUnchecked(context, id, app, entry.getString("host"))
            }
            is Outcome.Checked -> {
                val body = outcome.body
                val id = body.optString("id").takeIf { resultFile(context, it) != null }
                    ?: UUID.randomUUID().toString()
                val host = body.optJSONObject("final_url")?.optString("hostname")
                    ?.takeIf { it.isNotBlank() } ?: entry.getString("host")
                val verdict = body.optString("verdict")
                entry.put("id", id)
                    .put("host", host)
                    .put("status", verdict)
                    .put("score", body.optInt("risk_score"))
                    .put("title", body.optString("verdict_title"))
                    .put("family", body.optBoolean("family_alert_sent"))
                record(context, entry, outcome.raw)
                when (verdict) {
                    "high" -> {
                        notifyRisk(context, entry, body, danger = true)
                        if (p.getBoolean(KEY_VOICE, true)) speak(context, api, voiceText(app, selfTest))
                    }
                    "caution" -> notifyRisk(context, entry, body, danger = false)
                    else -> if (selfTest) notifyRisk(context, entry, body, danger = false)
                }
            }
        }
    }

    private fun analyze(api: String, url: String, threat: Boolean, family: String, member: String): Outcome {
        val payload = JSONObject()
            .put("url", url)
            .put("enable_sandbox", false)
            .put("use_threat_intelligence", threat)
            .put("auto_detected", true)
        if (family.isNotEmpty()) payload.put("family_code", family)
        if (member.isNotEmpty()) payload.put("member_name", member)
        var conn: HttpURLConnection? = null
        return try {
            val bytes = payload.toString().toByteArray(Charsets.UTF_8)
            conn = (URL("$api/v2/analyze-url").openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                connectTimeout = 8_000
                readTimeout = 40_000
                // Never resend a link to a redirect target.
                instanceFollowRedirects = false
                doOutput = true
                setFixedLengthStreamingMode(bytes.size)
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
                setRequestProperty("Accept", "application/json")
            }
            conn.outputStream.use { it.write(bytes) }
            val code = conn.responseCode
            when {
                code == 422 -> Outcome.NotALink
                code == 429 -> Outcome.Failed("Máy chủ đang bận")
                code !in 200..299 -> Outcome.Failed("Máy chủ chưa xử lý được (mã $code)")
                else -> {
                    val raw = readCapped(conn.inputStream, MAX_RESULT_BYTES).toString(Charsets.UTF_8)
                    val body = JSONObject(raw)
                    if (body.has("verdict") && body.has("risk_score")) {
                        Outcome.Checked(body, raw)
                    } else {
                        Outcome.Failed("Kết quả máy chủ không hợp lệ")
                    }
                }
            }
        } catch (_: java.net.SocketTimeoutException) {
            Outcome.Failed("Máy chủ phản hồi quá lâu")
        } catch (_: java.io.IOException) {
            Outcome.Failed("Không kết nối được máy chủ")
        } catch (_: Exception) {
            Outcome.Failed("Chưa kiểm tra được")
        } finally {
            conn?.disconnect()
        }
    }

    private fun readCapped(input: InputStream, max: Int): ByteArray {
        val out = ByteArrayOutputStream()
        val buf = ByteArray(16 * 1024)
        input.use {
            while (true) {
                val n = it.read(buf)
                if (n < 0) break
                if (out.size() + n > max) throw java.io.IOException("too large")
                out.write(buf, 0, n)
            }
        }
        return out.toByteArray()
    }

    // ---------------------------------------------------------------- notifications

    fun ensureChannels(context: Context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val nm = context.getSystemService(NotificationManager::class.java) ?: return
        val danger = NotificationChannel(
            CHANNEL_DANGER,
            "Link lừa đảo trong tin nhắn",
            NotificationManager.IMPORTANCE_HIGH,
        ).apply {
            description = "Cảnh báo ngay khi tin nhắn vừa đến có link lừa đảo."
            enableVibration(true)
            vibrationPattern = longArrayOf(0, 500, 200, 500)
            enableLights(true)
            lightColor = Color.RED
            lockscreenVisibility = Notification.VISIBILITY_PRIVATE
            setSound(
                RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION),
                AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_NOTIFICATION_EVENT)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                    .build(),
            )
        }
        val caution = NotificationChannel(
            CHANNEL_CAUTION,
            "Link cần cẩn thận trong tin nhắn",
            NotificationManager.IMPORTANCE_DEFAULT,
        ).apply {
            description = "Nhắc kiểm tra kỹ khi link trong tin nhắn có dấu hiệu đáng ngờ."
            lockscreenVisibility = Notification.VISIBILITY_PRIVATE
        }
        val info = NotificationChannel(
            CHANNEL_INFO,
            "Link chưa kiểm tra được",
            NotificationManager.IMPORTANCE_LOW,
        ).apply {
            description = "Báo khi mất mạng hoặc máy chủ không trả lời nên chưa kiểm tra được link."
            setShowBadge(false)
        }
        nm.createNotificationChannel(danger)
        nm.createNotificationChannel(caution)
        nm.createNotificationChannel(info)
    }

    @Suppress("DEPRECATION")
    private fun builder(context: Context, channel: String): Notification.Builder =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(context, channel)
        } else {
            Notification.Builder(context)
        }

    private fun openIntent(context: Context, target: String): PendingIntent {
        val open = Intent(context, MainActivity::class.java).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            putExtra(EXTRA_TARGET, target)
        }
        return PendingIntent.getActivity(
            context,
            target.hashCode(),
            open,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
    }

    private fun shortUrl(url: String): String = if (url.length <= 80) url else url.take(77) + "…"

    private fun notifyRisk(context: Context, entry: JSONObject, body: JSONObject, danger: Boolean) {
        ensureChannels(context)
        val id = entry.getString("id")
        val app = entry.getString("app")
        val host = entry.getString("host")
        val score = entry.getInt("score")
        val test = entry.optBoolean("test")
        val sender = entry.optString("sender")
        val verdict = entry.optString("status")
        val headline = body.optString("ai_headline").trim().take(180)

        val title = when {
            test && verdict == "high" -> "⚠️ Cảnh báo thử: link lừa đảo"
            test -> "Cảnh báo thử: Lynveris đã kiểm tra link"
            danger -> "⚠️ Link lừa đảo trong tin $app"
            else -> "Link cần cẩn thận trong tin $app"
        }
        val shortText = when (verdict) {
            "high" -> "$host · Rủi ro $score/100 · Đừng bấm vào link"
            "caution" -> "$host · Rủi ro $score/100 · Kiểm tra kỹ trước khi bấm"
            else -> "$host · Chưa thấy dấu hiệu lừa đảo"
        }
        val bigText = buildString {
            if (sender.isNotBlank() && !test) append("Từ: ").append(sender).append(" (").append(app).append(")\n")
            append("Link: ").append(shortUrl(entry.optString("url"))).append('\n')
            if (headline.isNotEmpty()) append(headline).append('\n')
            when (verdict) {
                "high" -> append("Đừng bấm link, không nhập mật khẩu hay mã OTP, không chuyển tiền.")
                "caution" -> append("Chỉ mở khi chắc chắn người gửi là ai. Không nhập mật khẩu hay mã OTP.")
                else -> append("Lynveris vẫn đang canh tin nhắn mới.")
            }
            if (entry.optBoolean("family")) append("\nĐã báo cho người thân trong phòng gia đình.")
            if (test) append("\nĐây là tin thử do bạn bấm, không phải tin thật.")
        }

        val publicVersion = builder(context, if (danger) CHANNEL_DANGER else CHANNEL_CAUTION)
            .setSmallIcon(R.drawable.ic_stat_lynveris)
            .setContentTitle(if (danger) "⚠️ Lynveris vừa chặn một link nguy hiểm" else "Lynveris nhắc cẩn thận với một link")
            .setContentText("Mở khoá máy để xem chi tiết")
            .build()
        val open = openIntent(context, id)
        val b = builder(context, if (danger) CHANNEL_DANGER else CHANNEL_CAUTION)
            .setSmallIcon(R.drawable.ic_stat_lynveris)
            .setColor(Color.parseColor(if (danger) "#DC2626" else "#D97706"))
            .setContentTitle(title)
            .setContentText(shortText)
            .setStyle(Notification.BigTextStyle().bigText(bigText))
            .setAutoCancel(true)
            .setVisibility(Notification.VISIBILITY_PRIVATE)
            .setPublicVersion(publicVersion)
            .setContentIntent(open)
            .addAction(Notification.Action.Builder(null, "Xem vì sao", open).build())
        if (danger) b.setCategory(Notification.CATEGORY_ALARM)
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) {
            @Suppress("DEPRECATION")
            b.setPriority(if (danger) Notification.PRIORITY_MAX else Notification.PRIORITY_DEFAULT)
                .setDefaults(Notification.DEFAULT_ALL)
        }
        post(context, id.hashCode(), b.build())
    }

    private fun notifyUnchecked(context: Context, id: String, app: String, host: String) {
        ensureChannels(context)
        val b = builder(context, CHANNEL_INFO)
            .setSmallIcon(R.drawable.ic_stat_lynveris)
            .setContentTitle("Chưa kiểm tra được link trong tin $app")
            .setContentText("$host · Đừng bấm nếu chưa chắc chắn người gửi")
            .setStyle(
                Notification.BigTextStyle().bigText(
                    "$host\nLynveris chưa kết nối được máy chủ nên chưa có kết luận. " +
                        "Đừng bấm nếu chưa chắc chắn người gửi là ai.",
                ),
            )
            .setAutoCancel(true)
            .setContentIntent(openIntent(context, OPEN_PAGE))
        post(context, id.hashCode(), b.build())
    }

    private fun post(context: Context, id: Int, notification: Notification) {
        try {
            context.getSystemService(NotificationManager::class.java)?.notify(id, notification)
        } catch (_: SecurityException) {
            // POST_NOTIFICATIONS was denied: the result is still in the shield's history.
        }
    }

    // ---------------------------------------------------------------- voice

    private fun voiceText(app: String, selfTest: Boolean): String =
        if (selfTest) {
            "Đây là cảnh báo thử của Lynveris. Khi tin nhắn có link lừa đảo, Lynveris sẽ đọc to như thế này. " +
                "Đừng bấm vào link, không nhập mật khẩu và không chuyển tiền."
        } else {
            "Lynveris cảnh báo. Tin $app vừa nhận có đường link lừa đảo. " +
                "Đừng bấm vào link, không nhập mật khẩu và không chuyển tiền."
        }

    /** Plays the server's Vietnamese voice; falls back to the phone's Vietnamese TTS if it has one. */
    private fun speak(context: Context, api: String, text: String) {
        // Let the notification sound finish first.
        Thread.sleep(1_200)
        val mp3 = fetchVoice(api, text)
        if (mp3 != null && playMp3(context, mp3)) return
        speakWithPhone(context, text)
    }

    private fun fetchVoice(api: String, text: String): ByteArray? {
        var conn: HttpURLConnection? = null
        return try {
            val url = "$api/v2/tts?text=" + URLEncoder.encode(text.take(600), "UTF-8")
            conn = (URL(url).openConnection() as HttpURLConnection).apply {
                connectTimeout = 6_000
                readTimeout = 15_000
                instanceFollowRedirects = false
            }
            if (conn.responseCode !in 200..299) return null
            readCapped(conn.inputStream, 2 * 1024 * 1024).takeIf { it.isNotEmpty() }
        } catch (_: Exception) {
            null
        } finally {
            conn?.disconnect()
        }
    }

    private fun playMp3(context: Context, bytes: ByteArray): Boolean {
        return try {
            player?.let {
                try {
                    it.release()
                } catch (_: Exception) {
                }
            }
            val file = File(context.cacheDir, "lynveris_guard_voice.mp3")
            file.writeBytes(bytes)
            val mp = MediaPlayer()
            mp.setAudioAttributes(
                AudioAttributes.Builder()
                    // Notification volume: a phone on silent stays silent.
                    .setUsage(AudioAttributes.USAGE_NOTIFICATION_EVENT)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                    .build(),
            )
            mp.setDataSource(file.absolutePath)
            mp.setOnCompletionListener { done ->
                try {
                    done.release()
                } catch (_: Exception) {
                }
                if (player === done) player = null
            }
            mp.prepare()
            mp.start()
            player = mp
            true
        } catch (_: Exception) {
            false
        }
    }

    private fun speakWithPhone(context: Context, text: String) {
        try {
            tts?.shutdown()
            var engine: TextToSpeech? = null
            engine = TextToSpeech(context.applicationContext) { status ->
                val e = engine ?: return@TextToSpeech
                if (status != TextToSpeech.SUCCESS) return@TextToSpeech
                val res = e.setLanguage(Locale.forLanguageTag("vi-VN"))
                // A phone without a Vietnamese voice would read the warning as gibberish.
                if (res == TextToSpeech.LANG_MISSING_DATA || res == TextToSpeech.LANG_NOT_SUPPORTED) return@TextToSpeech
                e.setSpeechRate(0.95f)
                e.speak(text, TextToSpeech.QUEUE_FLUSH, null, "lynveris_guard")
            }
            tts = engine
        } catch (_: Exception) {
        }
    }
}
