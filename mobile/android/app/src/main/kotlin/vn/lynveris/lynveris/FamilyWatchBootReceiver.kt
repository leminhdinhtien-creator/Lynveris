package vn.lynveris.lynveris

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build

/** Resumes the guardian SOS watcher after the phone reboots or the app is updated. */
class FamilyWatchBootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val action = intent.action ?: return
        if (action != Intent.ACTION_BOOT_COMPLETED && action != Intent.ACTION_MY_PACKAGE_REPLACED) return
        if (!FamilyWatchService.isConfigured(context)) return
        val svc = Intent(context, FamilyWatchService::class.java)
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                context.startForegroundService(svc)
            } else {
                context.startService(svc)
            }
        } catch (_: Exception) {
            // Background start restrictions: the watcher resumes the next time the app opens.
        }
    }
}
