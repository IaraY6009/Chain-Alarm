package com.sst.chainalarm

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.PowerManager

private fun withWakeLock(ctx: Context, block: () -> Unit) {
    val wl = ctx.getSystemService(PowerManager::class.java)
        .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "ChainAlarm:receiver")
    wl.acquire(60_000)
    try {
        block()
    } finally {
        // 서비스가 자체 wake lock을 잡을 때까지 약간 여유를 두고 시간 제한으로 해제된다
    }
}

/** 예약된 알람 시각에 호출된다. */
class AlarmReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        withWakeLock(ctx) { AlarmScheduler.process(ctx) }
    }
}

/** 부팅/시간 변경/앱 업데이트 후 예약을 다시 건다. */
class SystemReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        withWakeLock(ctx) { AlarmScheduler.process(ctx) }
    }
}
