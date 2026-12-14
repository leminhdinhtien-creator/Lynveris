package vn.lynveris.lynveris

import android.app.Notification
import android.os.Bundle
import android.os.Parcelable
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification

/**
 * Reads new notifications from messaging apps (SMS, Zalo, Messenger...) and hands the text of
 * incoming messages to [MessageGuard], which checks any link in it. The user grants this once in
 * Android's "Notification access" settings; nothing is read while the shield is switched off.
 */
class MessageGuardService : NotificationListenerService() {

    override fun onListenerConnected() {
        super.onListenerConnected()
        MessageGuard.ensureChannels(applicationContext)
    }

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        try {
            handle(sbn ?: return)
        } catch (_: Exception) {
            // A malformed notification from another app must never crash the listener.
        }
    }

    private fun handle(sbn: StatusBarNotification) {
        val context = applicationContext
        if (sbn.packageName == packageName) return
        if (!MessageGuard.isEnabled(context)) return
        val app = MessageGuard.appLabel(context, sbn.packageName) ?: return
        val notification = sbn.notification ?: return
        // A group summary repeats its child notifications; ongoing ones are calls or uploads.
        if (notification.flags and Notification.FLAG_GROUP_SUMMARY != 0) return
        if (sbn.isOngoing) return
        val extras = notification.extras ?: return
        for ((sender, text) in incomingMessages(extras)) {
            MessageGuard.onIncoming(context, app, sender, text)
        }
    }

    companion object {
        /**
         * (sender, text) of the messages a notification shows that were written by someone else.
         * Chat apps use MessagingStyle, where the phone owner's own messages have no sender.
         */
        fun incomingMessages(extras: Bundle): List<Pair<String, String>> {
            val fallbackSender = (
                extras.getCharSequence(Notification.EXTRA_CONVERSATION_TITLE)
                    ?: extras.getCharSequence(Notification.EXTRA_TITLE)
                )?.toString().orEmpty()

            @Suppress("DEPRECATION")
            val messages: Array<Parcelable>? = extras.getParcelableArray(Notification.EXTRA_MESSAGES)
            if (!messages.isNullOrEmpty()) {
                return messages.filterIsInstance<Bundle>().takeLast(5).mapNotNull { m ->
                    val text = m.getCharSequence("text")?.toString() ?: return@mapNotNull null
                    val sender = m.getCharSequence("sender")?.toString()
                    val hasPerson = m.containsKey("sender_person") || m.containsKey("person")
                    if (sender == null && !hasPerson) return@mapNotNull null
                    (sender ?: fallbackSender) to text
                }
            }

            val parts = LinkedHashSet<String>()
            extras.getCharSequence(Notification.EXTRA_BIG_TEXT)?.let { parts.add(it.toString()) }
            extras.getCharSequence(Notification.EXTRA_TEXT)?.let { parts.add(it.toString()) }
            extras.getCharSequenceArray(Notification.EXTRA_TEXT_LINES)?.forEach { parts.add(it.toString()) }
            val text = parts.filter { it.isNotBlank() }.joinToString("\n")
            return if (text.isEmpty()) emptyList() else listOf(fallbackSender to text)
        }
    }
}
