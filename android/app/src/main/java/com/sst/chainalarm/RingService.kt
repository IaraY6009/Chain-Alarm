package com.sst.chainalarm

import android.app.Notification
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.media.MediaPlayer
import android.media.RingtoneManager
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.os.VibrationAttributes
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import com.sst.chainalarm.core.Ring
import com.sst.chainalarm.core.epoch
import com.sst.chainalarm.core.fromEpoch
import com.sst.chainalarm.core.SNOOZE_MAX_SEC
import com.sst.chainalarm.core.SNOOZE_MIN_SEC
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import java.util.Objects

/**
 * 응답을 기다리는 알람(저장된 대기 목록)을 하나씩 울린다: 소리/진동/전체 화면 알림.
 * 대기 목록은 state.json에 있으므로 프로세스가 죽어도 다음 처리 때 다시 울린다.
 */
class RingService : Service() {
    companion object {
        const val ACT_REFRESH = "com.sst.chainalarm.REFRESH"
        const val ACT_DONE = "com.sst.chainalarm.DONE"
        const val ACT_SNOOZE = "com.sst.chainalarm.SNOOZE"
        private const val EX_TIME = "time"
        private const val EX_TID = "tid"
        private const val EX_INDEX = "index"
        private const val EX_SEC = "seconds"

        /** 응답이 없으면 이 시간 뒤 소리/진동만 끈다(알림과 응답 화면은 남음). */
        private const val SILENCE_AFTER_MS = 10 * 60_000L

        /** 서비스가 살아 있는지(시스템이 죽였으면 확인 알람이 다시 시작한다). */
        @Volatile var running = false
            private set

        private val _current = MutableStateFlow<Ring?>(null)
        /** 지금 응답을 기다리는 알람(RingActivity가 관찰). */
        val current: StateFlow<Ring?> = _current
        private val _pending = MutableStateFlow(0)
        val pending: StateFlow<Int> = _pending

        /** 대기 목록을 읽어 울리기 시작한다(알람 수신/앱 시작 시). */
        fun refresh(ctx: Context) {
            ContextCompat.startForegroundService(ctx, Intent(ctx, RingService::class.java).setAction(ACT_REFRESH))
        }

        private fun Intent.putRing(r: Ring) = putExtra(EX_TIME, epoch(r.time)).putExtra(EX_TID, r.templateId).putExtra(EX_INDEX, r.index)

        /** 특정 알람에 대한 완료/미루기 요청(알림 버튼용). */
        fun actionIntent(ctx: Context, action: String, ring: Ring, seconds: Int): PendingIntent = PendingIntent.getService(
            ctx, Objects.hash(action, ring.templateId, ring.index, ring.time),
            Intent(ctx, RingService::class.java).setAction(action).putRing(ring).putExtra(EX_SEC, seconds),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

        fun respond(ctx: Context, action: String, ring: Ring, seconds: Int = 0) {
            ctx.startService(Intent(ctx, RingService::class.java).setAction(action).putRing(ring).putExtra(EX_SEC, seconds))
        }
    }

    private var player: MediaPlayer? = null
    private var playingFor: Ring? = null
    private var wakeLock: PowerManager.WakeLock? = null
    private var lastStartId = 0
    private var focus: AudioFocusRequest? = null
    private val handler = Handler(Looper.getMainLooper())
    private val silence = Runnable { silenceNow() }
    private var silenced = false
    private var lastCount = 0

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        running = true
        wakeLock = getSystemService(PowerManager::class.java)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "ChainAlarm:ring").apply { acquire(30 * 60_000L) }
    }

    private fun ringFrom(i: Intent): Ring? {
        val tid = i.getStringExtra(EX_TID) ?: return null
        return Ring(fromEpoch(i.getDoubleExtra(EX_TIME, 0.0)), tid, i.getIntExtra(EX_INDEX, 0))
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        lastStartId = startId
        val head = Repo.use(this) { _, e -> e.pending() }.firstOrNull()
        // startForegroundService로 시작된 경우 반드시 즉시 포그라운드로 전환해야 한다
        startFg(if (head != null) Notifications.ringing(this, head) else placeholder())
        when (intent?.action) {
            ACT_DONE -> intent.let(::ringFrom)?.let { r -> Repo.use(this) { _, e -> e.complete(r) } }
            ACT_SNOOZE -> intent.let(::ringFrom)?.let { r ->
                val sec = intent.getIntExtra(EX_SEC, 0)
                Repo.use(this) { s, e ->
                    if (e.pending().contains(r)) {
                        e.snooze(r, if (sec in SNOOZE_MIN_SEC..SNOOZE_MAX_SEC) sec else (s.get(r.templateId)?.snoozeSec ?: 300))
                    }
                }
            }
        }
        if (intent?.action == ACT_DONE || intent?.action == ACT_SNOOZE) {
            AlarmScheduler.reschedule(this)
            Repo.changed()
        }
        show()
        return START_NOT_STICKY
    }

    private fun placeholder(): Notification {
        Notifications.ensureChannels(this)
        return NotificationCompat.Builder(this, Notifications.CH_ALARM)
            .setSmallIcon(android.R.drawable.ic_lock_idle_alarm).setContentTitle("Chain Alarm").build()
    }

    private fun startFg(n: Notification) {
        if (Build.VERSION.SDK_INT >= 34) {
            try {
                // 알람 앱(USE_EXACT_ALARM)용 유형: 부팅 직후 시작 제한을 받지 않는다
                ServiceCompat.startForeground(this, Notifications.ID_RING, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SYSTEM_EXEMPTED)
                return
            } catch (_: Exception) {
            }
        }
        val type = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK else 0
        ServiceCompat.startForeground(this, Notifications.ID_RING, n, type)
    }

    private fun show() {
        val all = Repo.use(this) { _, e -> e.pending() }
        val head = all.firstOrNull() ?: return stopAll()
        startFg(Notifications.ringing(this, head))
        // 자동으로 소리를 끈 뒤에 새 알람이 오면 다시 울린다
        if (playingFor != head || (silenced && all.size > lastCount)) play(head)
        lastCount = all.size
        _current.value = head
        _pending.value = all.size
        // 화면이 켜져 있을 때는 전체 화면 알림 대신 알림만 뜨므로 직접 열기도 시도(백그라운드면 시스템이 막음)
        try {
            startActivity(Intent(this, RingActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (_: Exception) {
        }
    }

    private fun soundUri(r: Ring): Uri? {
        val (name, dir) = Repo.use(this) { s, _ -> s.get(r.templateId)?.alarms()?.getOrNull(r.index)?.sound to s.soundsDir }
        Sounds.resolve(dir, name)?.let { return Uri.fromFile(it) }
        return try {
            RingtoneManager.getActualDefaultRingtoneUri(this, RingtoneManager.TYPE_ALARM)
                ?: RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM)
        } catch (_: Exception) {
            null // 잠금 해제 전(Direct Boot)에는 시스템 알람음을 못 읽을 수 있다 -> 기본 비프음
        }
    }

    private fun play(r: Ring) {
        stopSound()
        silenced = false
        playingFor = r
        val attrs = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM)
            .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build()
        // 음악/영상 재생 중이면 잠시 멈추게 한다
        focus = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT).setAudioAttributes(attrs).build().also {
            getSystemService(AudioManager::class.java).requestAudioFocus(it)
        }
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
        val effect = VibrationEffect.createWaveform(longArrayOf(0, 800, 600), 0)
        // 알람 용도로 진동해야 방해 금지/무음 설정에서도 알람 규칙을 따른다
        if (Build.VERSION.SDK_INT >= 33) vibrator().vibrate(effect, VibrationAttributes.createForUsage(VibrationAttributes.USAGE_ALARM))
        else @Suppress("DEPRECATION") vibrator().vibrate(effect, attrs)
        handler.removeCallbacks(silence)
        handler.postDelayed(silence, SILENCE_AFTER_MS)
    }

    /** 소리/진동만 끈다. playingFor는 유지해 같은 알람을 다시 울리지 않는다. */
    private fun silenceNow() {
        val r = playingFor
        stopSound()
        playingFor = r
        silenced = true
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
        handler.removeCallbacks(silence)
        focus?.let { getSystemService(AudioManager::class.java).abandonAudioFocusRequest(it) }
        focus = null
    }

    private fun stopAll() {
        stopSound()
        _current.value = null
        _pending.value = 0
        ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        stopSelf(lastStartId) // 그 사이 새 시작 요청이 왔다면 멈추지 않는다
    }

    override fun onDestroy() {
        running = false
        stopSound()
        _current.value = null
        wakeLock?.let { if (it.isHeld) it.release() }
        super.onDestroy()
    }
}
