package com.sst.chainalarm

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import com.sst.chainalarm.core.epoch

/** 가장 가까운 알람 하나만 setAlarmClock으로 예약한다(앱이 꺼져 있어도, Doze 중에도 정확히 울림). */
object AlarmScheduler {
    const val ACTION_ALARM = "com.sst.chainalarm.ALARM"
    const val ACTION_RETRY = "com.sst.chainalarm.RETRY"
    /** 응답 대기 중인 알람이 있으면 이 간격으로 울림 서비스가 살아 있는지 확인한다(시스템이 서비스를 죽인 경우 대비). */
    private const val RETRY_MS = 2 * 60_000L

    private fun retryIntent(ctx: Context): PendingIntent = PendingIntent.getBroadcast(
        ctx, 2, Intent(ctx, AlarmReceiver::class.java).setAction(ACTION_RETRY),
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
    )

    /** 대기 알람이 있으면 확인 알람을 걸고, 없으면 취소한다. */
    fun armRetry(ctx: Context) {
        val am = ctx.getSystemService(AlarmManager::class.java)
        val pending = Repo.use(ctx) { _, e -> e.pending().isNotEmpty() }
        if (!pending) {
            am.cancel(retryIntent(ctx))
            return
        }
        val at = System.currentTimeMillis() + RETRY_MS
        // 정확한 알람이어야 백그라운드에서 울림 서비스(포그라운드 서비스)를 다시 시작할 수 있다
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S || am.canScheduleExactAlarms()) {
            am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, retryIntent(ctx))
        } else {
            am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, retryIntent(ctx))
        }
    }

    private fun alarmIntent(ctx: Context): PendingIntent = PendingIntent.getBroadcast(
        ctx, 0, Intent(ctx, AlarmReceiver::class.java).setAction(ACTION_ALARM),
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
    )

    fun reschedule(ctx: Context) {
        armRetry(ctx)
        val next = Repo.use(ctx) { _, e -> e.nextRingTime() }
        val am = ctx.getSystemService(AlarmManager::class.java)
        val pi = alarmIntent(ctx)
        if (next == null) {
            am.cancel(pi)
            return
        }
        val ms = Math.round(epoch(next) * 1000)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S && !am.canScheduleExactAlarms()) {
            am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, ms, pi)
        } else {
            val show = PendingIntent.getActivity(
                ctx, 1, Intent(ctx, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE,
            )
            am.setAlarmClock(AlarmManager.AlarmClockInfo(ms, show), pi)
        }
    }

    /** 지난 알람을 처리(울림/놓친 알람 알림)하고 다음 알람을 예약한다. */
    fun process(ctx: Context) {
        val c = Repo.use(ctx) { _, e -> e.collect() }
        // 울림 처리에 실패해도 체인이 끊기지 않도록 다음 알람을 먼저 예약한다
        reschedule(ctx)
        var missed = c.missed
        if (c.ring.isNotEmpty()) {
            try {
                RingService.refresh(ctx)
            } catch (e: Exception) {
                missed = missed + c.ring
            }
        }
        if (missed.isNotEmpty()) Notifications.missed(ctx, missed)
        Repo.changed()
    }
}
