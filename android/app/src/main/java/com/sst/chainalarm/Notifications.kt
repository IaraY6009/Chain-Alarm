package com.sst.chainalarm

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import androidx.core.app.NotificationCompat
import com.sst.chainalarm.core.Ring
import com.sst.chainalarm.core.epoch
import com.sst.chainalarm.core.formatSnooze
import java.time.format.DateTimeFormatter

object Notifications {
    const val CH_ALARM = "alarm"
    const val CH_MISSED = "missed"
    const val ID_RING = 1
    const val ID_MISSED = 2
    const val ID_RECOVERED = 3
    const val ID_MISSED_BASE = 1000
    private val fmt = DateTimeFormatter.ofPattern("M/d HH:mm:ss")

    fun ensureChannels(ctx: Context) {
        val nm = ctx.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CH_ALARM, "알람", NotificationManager.IMPORTANCE_HIGH).apply {
            description = "울리는 알람"
            setSound(null, null) // 소리는 RingService가 직접 재생
            enableVibration(false)
            lockscreenVisibility = Notification.VISIBILITY_PUBLIC
        })
        nm.createNotificationChannel(NotificationChannel(CH_MISSED, "놓친 알람", NotificationManager.IMPORTANCE_DEFAULT))
    }

    fun labelOf(ctx: Context, ring: Ring): Triple<String, String, Int> = Repo.use(ctx) { s, _ ->
        val t = s.get(ring.templateId) ?: return@use Triple("(삭제된 템플릿)", "", 300)
        val a = t.alarms().getOrNull(ring.index)
        Triple(t.name, a?.label ?: "", t.snoozeSec)
    }

    fun ringing(ctx: Context, ring: Ring): Notification {
        ensureChannels(ctx)
        val (name, label, snooze) = labelOf(ctx, ring)
        val full = PendingIntent.getActivity(
            ctx, 10, Intent(ctx, RingActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        return NotificationCompat.Builder(ctx, CH_ALARM)
            .setSmallIcon(android.R.drawable.ic_lock_idle_alarm)
            .setContentTitle("[$name] $label")
            .setContentText("${ring.time.format(fmt)} 알람")
            .setCategory(NotificationCompat.CATEGORY_ALARM)
            .setPriority(NotificationCompat.PRIORITY_MAX)
            .setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
            .setOngoing(true)
            .setAutoCancel(false)
            .setContentIntent(full)
            .setFullScreenIntent(full, true)
            .addAction(0, "완료", RingService.actionIntent(ctx, RingService.ACT_DONE, ring, 0))
            .addAction(0, "${formatSnooze(snooze)} 미루기", RingService.actionIntent(ctx, RingService.ACT_SNOOZE, ring, snooze))
            .build()
    }

    fun recovered(ctx: Context, files: List<java.io.File>) {
        ensureChannels(ctx)
        val n = NotificationCompat.Builder(ctx, CH_MISSED)
            .setSmallIcon(android.R.drawable.stat_notify_error)
            .setContentTitle("저장 파일이 손상되어 새로 시작했습니다")
            .setContentText("백업: " + files.joinToString { it.name })
            .setStyle(NotificationCompat.BigTextStyle().bigText("손상된 파일은 백업해 두었습니다:\n" + files.joinToString("\n") { it.absolutePath }))
            .build()
        try {
            ctx.getSystemService(NotificationManager::class.java).notify(ID_RECOVERED, n)
        } catch (_: SecurityException) {
        }
    }

    fun missed(ctx: Context, rings: List<Ring>) {
        ensureChannels(ctx)
        val lines = rings.takeLast(10).map {
            val (name, label, _) = labelOf(ctx, it)
            "${it.time.format(fmt)}  [$name] $label"
        }
        val open = PendingIntent.getActivity(ctx, 11, Intent(ctx, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val n = NotificationCompat.Builder(ctx, CH_MISSED)
            .setSmallIcon(android.R.drawable.ic_lock_idle_alarm)
            .setContentTitle("놓친 알람 ${rings.size}개")
            .setContentText(lines.firstOrNull() ?: "")
            .setStyle(NotificationCompat.BigTextStyle().bigText(lines.joinToString("\n")))
            .setContentIntent(open)
            .setAutoCancel(true)
            .build()
        try {
            // 다른 "놓친 알람" 알림은 덮어쓰지 않고, 같은 알람을 다시 알릴 때는 같은 알림을 갱신한다
            val key = rings.firstOrNull()?.let { epoch(it.time).toLong() } ?: (System.currentTimeMillis() / 1000)
            ctx.getSystemService(NotificationManager::class.java).notify(ID_MISSED_BASE + (key % 2_000_000_000L).toInt(), n)
        } catch (_: SecurityException) {
        }
    }
}
