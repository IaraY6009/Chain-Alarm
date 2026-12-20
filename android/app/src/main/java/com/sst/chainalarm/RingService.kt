package com.sst.chainalarm

import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.media.AudioAttributes
import android.media.MediaPlayer
import android.media.RingtoneManager
import android.net.Uri
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import com.sst.chainalarm.core.Ring
import com.sst.chainalarm.core.epoch
import com.sst.chainalarm.core.fromEpoch
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

/** 알람을 큐로 받아 소리/진동/전체 화면 알림을 내고, 완료/미루기를 처리한다. */
class RingService : Service() {
    companion object {
        const val ACT_RING = "com.sst.chainalarm.RING"
        const val ACT_DONE = "com.sst.chainalarm.DONE"
        const val ACT_SNOOZE = "com.sst.chainalarm.SNOOZE"
        private const val EX_TIME = "time"
        private const val EX_TID = "tid"
        private const val EX_INDEX = "index"
        private const val EX_MIN = "minutes"

        private val _current = MutableStateFlow<Ring?>(null)
        /** 지금 응답을 기다리는 알람(RingActivity가 관찰). */
        val current: StateFlow<Ring?> = _current
        private val _pending = MutableStateFlow(0)
        val pending: StateFlow<Int> = _pending

        fun ring(ctx: Context, r: Ring) {
            val i = Intent(ctx, RingService::class.java).setAction(ACT_RING)
                .putExtra(EX_TIME, epoch(r.time)).putExtra(EX_TID, r.templateId).putExtra(EX_INDEX, r.index)
            ContextCompat.startForegroundService(ctx, i)
        }

        fun actionIntent(ctx: Context, action: String, minutes: Int): PendingIntent = PendingIntent.getService(
            ctx, if (action == ACT_DONE) 20 else 21,
            Intent(ctx, RingService::class.java).setAction(action).putExtra(EX_MIN, minutes),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

        fun respond(ctx: Context, action: String, minutes: Int = 0) {
            ctx.startService(Intent(ctx, RingService::class.java).setAction(action).putExtra(EX_MIN, minutes))
        }
    }

    private val queue = ArrayDeque<Ring>()
    private var player: MediaPlayer? = null
    private var playingFor: Ring? = null
    private var wakeLock: PowerManager.WakeLock? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        wakeLock = getSystemService(PowerManager::class.java)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "ChainAlarm:ring").apply { acquire(30 * 60_000L) }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACT_RING -> {
                val r = Ring(fromEpoch(intent.getDoubleExtra(EX_TIME, 0.0)), intent.getStringExtra(EX_TID) ?: "",
                    intent.getIntExtra(EX_INDEX, 0))
                if (queue.none { it == r }) queue.addLast(r)
                show()
            }
            ACT_DONE -> {
                queue.removeFirstOrNull()?.let { r -> Repo.use(this) { _, e -> e.complete(r) } }
                next()
            }
            ACT_SNOOZE -> {
                queue.removeFirstOrNull()?.let { r ->
                    val m = intent.getIntExtra(EX_MIN, 0)
                    Repo.use(this) { s, e ->
                        val minutes = if (m in 1..30) m else (s.get(r.templateId)?.snoozeMin ?: 5)
                        e.snooze(r, minutes)
                    }
                }
                next()
            }
            else -> if (queue.isEmpty()) stopAll() else show()
        }
        return START_NOT_STICKY
    }

    private fun show() {
        val head = queue.firstOrNull() ?: return stopAll()
        val type = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK else 0
        ServiceCompat.startForeground(this, Notifications.ID_RING, Notifications.ringing(this, head), type)
        if (playingFor != head) play(head)
        _current.value = head
        _pending.value = queue.size
        // 화면이 켜져 있는 등 전체 화면 알림이 바로 뜨지 않을 때를 대비해 직접 열기 시도
        try {
            startActivity(Intent(this, RingActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (_: Exception) {
        }
    }

    private fun next() {
        AlarmScheduler.reschedule(this)
        Repo.changed()
        if (queue.isEmpty()) stopAll() else show()
    }

    private fun soundUri(r: Ring): Uri? {
        val name = Repo.use(this) { s, _ -> s.get(r.templateId)?.alarms()?.getOrNull(r.index)?.sound }
        val dir = Repo.use(this) { s, _ -> s.soundsDir }
        Sounds.resolve(dir, name)?.let { return Uri.fromFile(it) }
        return RingtoneManager.getActualDefaultRingtoneUri(this, RingtoneManager.TYPE_ALARM)
            ?: RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM)
    }

    private fun play(r: Ring) {
        stopSound()
        playingFor = r
        val attrs = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM)
            .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build()
        val sources = listOfNotNull(soundUri(r), Uri.fromFile(Sounds.ensureDefault(Repo.use(this) { s, _ -> s.soundsDir })))
        for (src in sources) {
            try {
                player = MediaPlayer().apply {
                    setAudioAttributes(attrs)
                    setDataSource(this@RingService, src)
                    isLooping = true
                    prepare()
                    start()
                }
                break
            } catch (_: Exception) {
                player?.release()
                player = null
            }
        }
        vibrator().vibrate(VibrationEffect.createWaveform(longArrayOf(0, 800, 600), 0))
    }

    private fun vibrator(): Vibrator =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) getSystemService(VibratorManager::class.java).defaultVibrator
        else @Suppress("DEPRECATION") getSystemService(Vibrator::class.java)

    private fun stopSound() {
        player?.let {
            try {
                it.stop()
            } catch (_: Exception) {
            }
            it.release()
        }
        player = null
        playingFor = null
        vibrator().cancel()
    }

    private fun stopAll() {
        stopSound()
        _current.value = null
        _pending.value = 0
        ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    override fun onDestroy() {
        stopSound()
        _current.value = null
        wakeLock?.let { if (it.isHeld) it.release() }
        super.onDestroy()
    }
}
