package vn.lynveris.lynveris

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.Color
import android.media.AudioAttributes
import android.media.RingtoneManager
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import android.os.IBinder
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

/**
 * Lynveris Family Guardian background watcher.
 *
 * Runs only on the "Con cái / Người bảo hộ" device. Keeps polling the family room on the
 * Lynveris server even when the app is closed or the screen is locked, and raises a
 * high-priority heads-up SOS notification as soon as a protected relative hits a scam.
 */
class FamilyWatchService : Service() {

    companion object {
        const val PREFS = "lynveris_family_watch"
        const val KEY_API = "api_base"
        const val KEY_CODE = "family_code"
        const val KEY_NAME = "member_name"
        const val KEY_SEEN = "seen_alert_ids"
        const val KEY_PRIMED = "primed_code"

        const val CHANNEL_SOS = "lynveris_family_sos_v1"
        const val CHANNEL_WATCH = "lynveris_family_watch_v1"
        const val WATCH_NOTIFICATION_ID = 7301

        const val ACTION_ACK = "vn.lynveris.lynveris.FAMILY_ACK"
        const val EXTRA_ALERT_ID = "alert_id"
        const val EXTRA_OPEN_FAMILY = "lynveris_open_family"

        private const val POLL_MS = 5_000L

        fun configure(context: Context, apiBase: String, code: String, name: String, role: String) {
            val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            val cleanCode = code.trim().uppercase()
            val shouldWatch = role == "guardian" && cleanCode.isNotEmpty() && apiBase.trim().isNotEmpty()
            val editor = prefs.edit()
            if (prefs.getString(KEY_CODE, "") != cleanCode) {
                editor.remove(KEY_SEEN).remove(KEY_PRIMED)
            }
            if (shouldWatch) {
                editor.putString(KEY_API, apiBase.trim().trimEnd('/'))
                    .putString(KEY_CODE, cleanCode)
                    .putString(KEY_NAME, name.trim())
            } else {
                editor.remove(KEY_CODE)
            }
            editor.apply()

            val intent = Intent(context, FamilyWatchService::class.java)
            if (shouldWatch) {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                    context.startForegroundService(intent)
                } else {
                    context.startService(intent)
                }
            } else {
                context.stopService(intent)
            }
        }

        fun isConfigured(context: Context): Boolean {
            val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            return !prefs.getString(KEY_CODE, "").isNullOrEmpty() &&
                !prefs.getString(KEY_API, "").isNullOrEmpty()
        }
    }

    private var worker: HandlerThread? = null
    private var handler: Handler? = null
    private val pollTask = object : Runnable {
        override fun run() {
            try {
                pollOnce()
            } catch (_: Exception) {
            }
            handler?.postDelayed(this, POLL_MS)
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        ensureChannels()
        worker = HandlerThread("lynveris-family-watch").also { it.start() }
        handler = Handler(worker!!.looper)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (!isConfigured(this)) {
            stopSelf()
            return START_NOT_STICKY
        }
        startInForeground()

        if (intent?.action == ACTION_ACK) {
            val alertId = intent.getStringExtra(EXTRA_ALERT_ID).orEmpty()
            if (alertId.isNotEmpty()) {
                handler?.post { acknowledgeOnServer(alertId) }
            }
            return START_STICKY
        }

        handler?.removeCallbacks(pollTask)
        handler?.post(pollTask)
        return START_STICKY
    }

    override fun onDestroy() {
        handler?.removeCallbacksAndMessages(null)
        worker?.quitSafely()
        worker = null
        handler = null
        super.onDestroy()
    }

    // ---------------------------------------------------------------- notifications

    private fun ensureChannels() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val nm = getSystemService(NotificationManager::class.java)

        val watch = NotificationChannel(
            CHANNEL_WATCH,
            "Trực bảo vệ gia đình",
            NotificationManager.IMPORTANCE_MIN,
        ).apply {
            description = "Thông báo nền nhỏ cho biết Lynveris đang canh báo động của người thân."
            setShowBadge(false)
        }

        val sos = NotificationChannel(
            CHANNEL_SOS,
            "Báo động SOS gia đình",
            NotificationManager.IMPORTANCE_HIGH,
        ).apply {
            description = "Báo động khẩn khi người thân vừa gặp link, tin nhắn hoặc mã QR lừa đảo."
            enableVibration(true)
            vibrationPattern = longArrayOf(0, 700, 250, 700, 250, 1100)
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
        nm.createNotificationChannel(watch)
        nm.createNotificationChannel(sos)
    }

    @Suppress("DEPRECATION")
    private fun builder(channel: String): Notification.Builder =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, channel)
        } else {
            Notification.Builder(this)
        }

    private fun openFamilyIntent(requestCode: Int): PendingIntent {
        val open = Intent(this, MainActivity::class.java).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            putExtra(EXTRA_OPEN_FAMILY, true)
        }
        return PendingIntent.getActivity(
            this,
            requestCode,
            open,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
    }

    private fun startInForeground() {
        val code = getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY_CODE, "").orEmpty()
        val notification = builder(CHANNEL_WATCH)
            .setSmallIcon(R.drawable.ic_stat_lynveris)
            .setContentTitle("Lynveris đang trực bảo vệ gia đình")
            .setContentText("Phòng $code · Sẽ báo ngay khi người thân gặp lừa đảo")
            .setOngoing(true)
            .setShowWhen(false)
            .setContentIntent(openFamilyIntent(0))
            .build()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            startForeground(
                WATCH_NOTIFICATION_ID,
                notification,
                ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE,
            )
        } else {
            startForeground(WATCH_NOTIFICATION_ID, notification)
        }
    }

    private fun actionPhrase(kind: String): String = when (kind) {
        "scam_message" -> "vừa nhận tin nhắn lừa đảo"
        "entity_lookup" -> "vừa tra cứu trúng STK/SĐT bị tố cáo"
        "vietqr_scam" -> "vừa quét mã QR chuyển khoản đáng ngờ"
        "link_intercept" -> "vừa bấm vào link lừa đảo"
        "message_link" -> "vừa nhận tin nhắn có link lừa đảo"
        else -> "vừa kiểm tra một link lừa đảo"
    }

    private fun showSosNotification(alert: JSONObject) {
        val id = alert.optString("id")
        val member = alert.optString("member_name").ifBlank { "Người thân" }
        val score = alert.optInt("risk_score", 0)
        val target = alert.optString("target_display").trim()
        val title = alert.optString("title").trim()
        val detail = alert.optString("detail").trim()

        val headline = "🚨 $member ${actionPhrase(alert.optString("alert_kind"))}"
        val shortText = buildString {
            append("Rủi ro $score/100")
            if (target.isNotEmpty()) append(" · ").append(target)
        }
        val bigText = buildString {
            if (title.isNotEmpty()) append(title).append("\n")
            if (target.isNotEmpty()) append("Đối tượng: ").append(target).append("\n")
            if (detail.isNotEmpty()) append(detail.take(220)).append("\n")
            append("👉 Hãy gọi ngay cho $member: không bấm link, không nhập OTP, không chuyển tiền.")
        }

        val ackIntent = Intent(this, FamilyWatchService::class.java).apply {
            action = ACTION_ACK
            putExtra(EXTRA_ALERT_ID, id)
        }
        val ackPending = PendingIntent.getService(
            this,
            id.hashCode(),
            ackIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

        val publicVersion = builder(CHANNEL_SOS)
            .setSmallIcon(R.drawable.ic_stat_lynveris)
            .setContentTitle("🚨 Báo động gia đình Lynveris")
            .setContentText("Mở khóa máy để xem chi tiết")
            .build()

        val b = builder(CHANNEL_SOS)
            .setSmallIcon(R.drawable.ic_stat_lynveris)
            .setColor(Color.parseColor("#DC2626"))
            .setContentTitle(headline)
            .setContentText(shortText)
            .setStyle(Notification.BigTextStyle().bigText(bigText))
            .setCategory(Notification.CATEGORY_ALARM)
            .setAutoCancel(true)
            .setPublicVersion(publicVersion)
            .setVisibility(Notification.VISIBILITY_PRIVATE)
            .setContentIntent(openFamilyIntent(id.hashCode() xor 0x5A5A))
            .addAction(
                Notification.Action.Builder(null, "Mở Lynveris", openFamilyIntent(id.hashCode() xor 0x1111)).build(),
            )
            .addAction(Notification.Action.Builder(null, "Đã gọi nhắc", ackPending).build())

        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) {
            @Suppress("DEPRECATION")
            b.setPriority(Notification.PRIORITY_MAX)
                .setVibrate(longArrayOf(0, 700, 250, 700, 250, 1100))
                .setDefaults(Notification.DEFAULT_SOUND)
        }

        try {
            getSystemService(NotificationManager::class.java).notify(id.hashCode(), b.build())
        } catch (_: SecurityException) {
            // POST_NOTIFICATIONS was denied by the user.
        }
    }

    private fun showSummary(count: Int) {
        val b = builder(CHANNEL_SOS)
            .setSmallIcon(R.drawable.ic_stat_lynveris)
            .setColor(Color.parseColor("#DC2626"))
            .setContentTitle("🚨 Có $count báo động gia đình chưa xử lý")
            .setContentText("Người thân vừa gặp nguy cơ lừa đảo. Mở Lynveris để xem và gọi nhắc.")
            .setCategory(Notification.CATEGORY_ALARM)
            .setAutoCancel(true)
            .setContentIntent(openFamilyIntent(0x7777))
        try {
            getSystemService(NotificationManager::class.java).notify(0x7777, b.build())
        } catch (_: SecurityException) {
        }
    }

    // ---------------------------------------------------------------- networking

    private fun httpCall(method: String, url: String): String? {
        var conn: HttpURLConnection? = null
        return try {
            conn = (URL(url).openConnection() as HttpURLConnection).apply {
                requestMethod = method
                connectTimeout = 6_000
                readTimeout = 8_000
                instanceFollowRedirects = false
                setRequestProperty("Accept", "application/json")
                if (method == "POST") {
                    doOutput = true
                    setFixedLengthStreamingMode(0)
                }
            }
            if (conn.responseCode !in 200..299) return null
            conn.inputStream.bufferedReader(Charsets.UTF_8).use { it.readText() }
        } catch (_: Exception) {
            null
        } finally {
            conn?.disconnect()
        }
    }

    private fun roomUrl(suffix: String): String? {
        val prefs = getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val api = prefs.getString(KEY_API, "").orEmpty()
        val code = prefs.getString(KEY_CODE, "").orEmpty()
        if (api.isEmpty() || code.isEmpty()) return null
        return "$api/v2/family/${URLEncoder.encode(code, "UTF-8")}$suffix"
    }

    private fun pollOnce() {
        val url = roomUrl("/dashboard") ?: return
        val body = httpCall("GET", url) ?: return
        val alerts = JSONObject(body).optJSONArray("alerts") ?: return

        val prefs = getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val code = prefs.getString(KEY_CODE, "").orEmpty()
        val myName = prefs.getString(KEY_NAME, "").orEmpty().trim().lowercase()
        val seen = prefs.getStringSet(KEY_SEEN, emptySet())!!.toMutableSet()
        val primed = prefs.getString(KEY_PRIMED, "") == code
        val nm = getSystemService(NotificationManager::class.java)

        val fresh = mutableListOf<JSONObject>()
        for (i in 0 until alerts.length()) {
            val a = alerts.optJSONObject(i) ?: continue
            val id = a.optString("id")
            if (id.isEmpty()) continue
            if (a.optBoolean("acknowledged", false)) {
                // Already handled (in-app or from the notification): clear any stale banner.
                nm.cancel(id.hashCode())
                seen.add(id)
                continue
            }
            if (id in seen) continue
            seen.add(id)
            // Never alarm the guardian about their own scans.
            if (myName.isNotEmpty() && a.optString("member_name").trim().lowercase() == myName) continue
            fresh.add(a)
        }

        if (!primed) {
            // First run in this room: summarise the backlog once instead of spamming.
            if (fresh.isNotEmpty()) showSummary(fresh.size)
        } else {
            fresh.take(3).forEach { showSosNotification(it) }
            if (fresh.size > 3) showSummary(fresh.size)
        }

        val trimmed = if (seen.size > 200) seen.toList().takeLast(200).toMutableSet() else seen
        prefs.edit().putStringSet(KEY_SEEN, trimmed).putString(KEY_PRIMED, code).apply()
    }

    private fun acknowledgeOnServer(alertId: String) {
        getSystemService(NotificationManager::class.java).cancel(alertId.hashCode())
        val url = roomUrl("/ack/${URLEncoder.encode(alertId, "UTF-8")}") ?: return
        httpCall("POST", url)
    }
}
