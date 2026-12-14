package vn.lynveris.lynveris

import android.Manifest
import android.app.role.RoleManager
import android.content.ComponentName
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioAttributes
import android.net.Uri
import android.os.Build
import android.provider.Settings
import android.media.MediaPlayer
import android.speech.tts.TextToSpeech
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.io.File
import java.util.Locale

class MainActivity : FlutterActivity() {
    private var channel: MethodChannel? = null
    private var pendingText: String? = null
    private var pendingInterceptedUrl: String? = null
    private var pendingOpenFamily = false
    private var pendingGuardTarget: String? = null
    private var tts: TextToSpeech? = null
    private var ttsReady = false
    private var queuedSpeech: String? = null
    private var mediaPlayer: MediaPlayer? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        pendingText = sharedText(intent)
        pendingInterceptedUrl = interceptedUrl(intent)
        pendingOpenFamily = intent?.getBooleanExtra(FamilyWatchService.EXTRA_OPEN_FAMILY, false) == true
        pendingGuardTarget = intent?.getStringExtra(MessageGuard.EXTRA_TARGET)
        initTts()

        channel = MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "vn.lynveris/share")
        channel?.setMethodCallHandler { call, result ->
            when (call.method) {
                "getInitialText" -> {
                    result.success(pendingText)
                    pendingText = null
                }
                "getInitialInterceptedUrl" -> {
                    result.success(pendingInterceptedUrl)
                    pendingInterceptedUrl = null
                }
                "playMp3Bytes" -> {
                    val bytes = call.arguments as? ByteArray
                    if (bytes != null && bytes.isNotEmpty()) {
                        val ok = playMp3Audio(bytes)
                        result.success(ok)
                    } else {
                        result.success(false)
                    }
                }
                "speakWarning" -> {
                    val text = (call.arguments as? String)?.trim().orEmpty()
                    if (text.isNotEmpty()) {
                        speakVietnameseFallback(text)
                    }
                    result.success(true)
                }
                "stopSpeaking" -> {
                    stopAllAudio()
                    result.success(true)
                }
                "getPackageName" -> {
                    result.success(packageName)
                }
                "isDefaultLinkShield" -> {
                    result.success(isHoldingBrowserRole())
                }
                "requestDefaultLinkShield" -> {
                    requestBrowserRoleOrSettings()
                    result.success(true)
                }
                "openInRealBrowser" -> {
                    val target = (call.arguments as? String)?.trim().orEmpty()
                    result.success(openExternalRealBrowser(target))
                }
                "getInitialOpenFamily" -> {
                    result.success(pendingOpenFamily)
                    pendingOpenFamily = false
                }
                "syncFamilyWatch" -> {
                    val args = call.arguments as? Map<*, *>
                    val api = args?.get("apiBase") as? String ?: ""
                    val code = args?.get("familyCode") as? String ?: ""
                    val name = args?.get("memberName") as? String ?: ""
                    val role = args?.get("role") as? String ?: ""
                    val watching = role == "guardian" && code.isNotBlank()
                    if (watching) requestNotificationPermissionIfNeeded()
                    try {
                        FamilyWatchService.configure(applicationContext, api, code, name, role)
                        result.success(watching)
                    } catch (_: Exception) {
                        result.success(false)
                    }
                }
                "getInitialGuardTarget" -> {
                    result.success(pendingGuardTarget)
                    pendingGuardTarget = null
                }
                "syncMessageGuard" -> {
                    val args = call.arguments as? Map<*, *>
                    val enabled = args?.get("enabled") == true
                    MessageGuard.configure(
                        applicationContext,
                        enabled = enabled,
                        apiBase = args?.get("apiBase") as? String ?: "",
                        familyCode = args?.get("familyCode") as? String ?: "",
                        memberName = args?.get("memberName") as? String ?: "",
                        useThreat = args?.get("useThreat") == true,
                        voice = args?.get("voice") != false,
                    )
                    if (enabled) requestNotificationPermissionIfNeeded()
                    result.success(MessageGuard.status(applicationContext))
                }
                "messageGuardStatus" -> result.success(MessageGuard.status(applicationContext))
                "openMessageGuardAccess" -> result.success(openNotificationAccessSettings())
                "openAlertSettings" -> result.success(openAlertSettings())
                "openAppDetails" -> result.success(openAppDetails())
                "messageGuardHistory" -> result.success(MessageGuard.historyJson(applicationContext))
                "messageGuardResult" -> {
                    val id = (call.arguments as? String).orEmpty()
                    result.success(
                        try {
                            MessageGuard.resultJson(applicationContext, id)
                        } catch (_: Exception) {
                            null
                        },
                    )
                }
                "clearMessageGuardHistory" -> {
                    MessageGuard.clearHistory(applicationContext)
                    result.success(true)
                }
                "messageGuardSelfTest" -> {
                    requestNotificationPermissionIfNeeded()
                    result.success(MessageGuard.selfTest(applicationContext))
                }
                else -> result.notImplemented()
            }
        }
    }

    private fun isHoldingBrowserRole(): Boolean {
        return try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                val rm = getSystemService(RoleManager::class.java)
                rm?.isRoleHeld(RoleManager.ROLE_BROWSER) == true
            } else {
                false
            }
        } catch (_: Exception) {
            false
        }
    }

    @Suppress("DEPRECATION")
    private fun requestBrowserRoleOrSettings() {
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                val rm = getSystemService(RoleManager::class.java)
                if (rm != null && rm.isRoleAvailable(RoleManager.ROLE_BROWSER) && !rm.isRoleHeld(RoleManager.ROLE_BROWSER)) {
                    startActivityForResult(rm.createRequestRoleIntent(RoleManager.ROLE_BROWSER), 4102)
                    return
                }
            }
        } catch (_: Exception) {
        }
        try {
            startActivity(Intent(Settings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS))
        } catch (_: Exception) {
        }
    }

    private fun openExternalRealBrowser(url: String): Boolean {
        if (!url.startsWith("http://", ignoreCase = true) && !url.startsWith("https://", ignoreCase = true)) {
            return false
        }
        return try {
            val uri = Uri.parse(url)
            val baseIntent = Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE)
            val resolved = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                packageManager.queryIntentActivities(
                    baseIntent,
                    PackageManager.ResolveInfoFlags.of(PackageManager.MATCH_ALL.toLong()),
                )
            } else {
                @Suppress("DEPRECATION")
                packageManager.queryIntentActivities(baseIntent, PackageManager.MATCH_ALL)
            }
            val otherPkgs = resolved.mapNotNull { it.activityInfo?.packageName }.filter { it != packageName }
            val chosenPkg = otherPkgs.firstOrNull { it == "com.android.chrome" } ?: otherPkgs.firstOrNull()
            if (chosenPkg != null) {
                startActivity(Intent(Intent.ACTION_VIEW, uri).setPackage(chosenPkg).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                true
            } else {
                false
            }
        } catch (_: Exception) {
            false
        }
    }

    /** Opens Android's "Notification access" switch for the message shield. */
    private fun openNotificationAccessSettings(): Boolean {
        val component = ComponentName(this, MessageGuardService::class.java).flattenToString()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            try {
                startActivity(
                    Intent(Settings.ACTION_NOTIFICATION_LISTENER_DETAIL_SETTINGS)
                        .putExtra(Settings.EXTRA_NOTIFICATION_LISTENER_COMPONENT_NAME, component),
                )
                return true
            } catch (_: Exception) {
            }
        }
        return try {
            startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
            true
        } catch (_: Exception) {
            false
        }
    }

    private fun openAlertSettings(): Boolean {
        return try {
            val intent = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, packageName)
            } else {
                Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", packageName, null))
            }
            startActivity(intent)
            true
        } catch (_: Exception) {
            openAppDetails()
        }
    }

    /** App info screen: on Android 13+ an app installed from an APK file must "allow restricted settings" here. */
    private fun openAppDetails(): Boolean {
        return try {
            startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", packageName, null)))
            true
        } catch (_: Exception) {
            false
        }
    }

    private fun requestNotificationPermissionIfNeeded() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 4101)
        }
    }

    private fun stopAllAudio() {
        queuedSpeech = null
        try {
            tts?.stop()
        } catch (_: Exception) {
        }
        try {
            mediaPlayer?.let { mp ->
                if (mp.isPlaying) mp.stop()
                mp.reset()
                mp.release()
            }
        } catch (_: Exception) {
        }
        mediaPlayer = null
    }

    private fun playMp3Audio(bytes: ByteArray): Boolean {
        stopAllAudio()
        return try {
            val tempFile = File(cacheDir, "lynveris_voice_alert.mp3")
            tempFile.writeBytes(bytes)
            val mp = MediaPlayer()
            mp.setAudioAttributes(
                AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                    .build()
            )
            mp.setDataSource(tempFile.absolutePath)
            mp.setOnCompletionListener { player ->
                try {
                    player.release()
                } catch (_: Exception) {
                }
                if (mediaPlayer === player) {
                    mediaPlayer = null
                }
            }
            mp.prepare()
            mp.start()
            mediaPlayer = mp
            true
        } catch (_: Exception) {
            false
        }
    }

    private fun initTts() {
        if (tts != null) return
        try {
            tts = TextToSpeech(applicationContext) { status ->
                if (status == TextToSpeech.SUCCESS) {
                    val viLocale = Locale.forLanguageTag("vi-VN")
                    val res = tts?.setLanguage(viLocale)
                    if (res == TextToSpeech.LANG_MISSING_DATA || res == TextToSpeech.LANG_NOT_SUPPORTED) {
                        tts?.language = Locale.getDefault()
                    }
                    tts?.setSpeechRate(0.95f)
                    ttsReady = true
                    queuedSpeech?.let {
                        queuedSpeech = null
                        tts?.speak(it, TextToSpeech.QUEUE_FLUSH, null, "lynveris_warn")
                    }
                }
            }
        } catch (_: Exception) {
            ttsReady = false
        }
    }

    private fun speakVietnameseFallback(text: String) {
        stopAllAudio()
        initTts()
        if (ttsReady) {
            tts?.speak(text.take(600), TextToSpeech.QUEUE_FLUSH, null, "lynveris_warn")
        } else {
            queuedSpeech = text.take(600)
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        intent.getStringExtra(MessageGuard.EXTRA_TARGET)?.let { target ->
            channel?.invokeMethod("openGuardTarget", target)
            return
        }
        if (intent.getBooleanExtra(FamilyWatchService.EXTRA_OPEN_FAMILY, false)) {
            channel?.invokeMethod("openFamilyTab", null)
            return
        }
        interceptedUrl(intent)?.let { url ->
            channel?.invokeMethod("interceptedUrl", url)
            return
        }
        sharedText(intent)?.let { text ->
            channel?.invokeMethod("sharedText", text)
        }
    }

    private fun interceptedUrl(intent: Intent?): String? {
        if (intent?.action != Intent.ACTION_VIEW) return null
        val data = intent.dataString?.trim() ?: return null
        if (data.startsWith("http://", ignoreCase = true) ||
            data.startsWith("https://", ignoreCase = true)
        ) {
            return data.take(4096)
        }
        return null
    }

    private fun sharedText(intent: Intent?): String? {
        if (intent?.type != "text/plain") return null
        val text = when (intent.action) {
            Intent.ACTION_SEND -> intent.getStringExtra(Intent.EXTRA_TEXT)
            Intent.ACTION_PROCESS_TEXT -> intent.getStringExtra(Intent.EXTRA_PROCESS_TEXT)
            else -> null
        }
        return text?.take(12000)
    }

    override fun onDestroy() {
        stopAllAudio()
        try {
            tts?.shutdown()
        } catch (_: Exception) {
        }
        tts = null
        super.onDestroy()
    }
}
