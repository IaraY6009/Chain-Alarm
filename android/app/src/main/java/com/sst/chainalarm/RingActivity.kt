package com.sst.chainalarm

import android.graphics.Color as AColor
import android.os.Build
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.sst.chainalarm.core.SNOOZE_MAX_SEC
import com.sst.chainalarm.core.SNOOZE_MIN_SEC
import com.sst.chainalarm.core.ampm
import com.sst.chainalarm.core.parseSnooze

/** 잠금 화면 위에 뜨는 알람 응답 화면(완료/미루기 전에는 닫히지 않음). */
class RingActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(AColor.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(AColor.TRANSPARENT),
        )
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O_MR1) {
            setShowWhenLocked(true)
            setTurnScreenOn(true)
        } else {
            @Suppress("DEPRECATION")
            window.addFlags(WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED or WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON)
        }
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        setContent { GalaxyTheme { RingScreen() } }
    }

    @Composable
    private fun RingScreen() {
        val ring by RingService.current.collectAsState()
        val pending by RingService.pending.collectAsState()
        val r = ring
        LaunchedEffect(r) { if (r == null) finish() }
        if (r == null) return
        val (name, label, snoozeDefault) = remember(r) { Notifications.labelOf(this, r) }
        var min by remember(r) { mutableStateOf((snoozeDefault / 60).toString()) }
        var sec by remember(r) { mutableStateOf((snoozeDefault % 60).toString()) }
        var error by remember(r) { mutableStateOf<String?>(null) }
        fun adjust(delta: Int) {
            val cur = try {
                parseSnooze(min, sec)
            } catch (_: IllegalArgumentException) {
                snoozeDefault
            }
            val v = (cur + delta).coerceIn(SNOOZE_MIN_SEC, SNOOZE_MAX_SEC)
            min = (v / 60).toString()
            sec = (v % 60).toString()
            error = null
        }
        val (ap, hm) = ampm(r.time.hour, r.time.minute)

        GalaxyBackground(brush = G.Ring) {
            Column(
                Modifier.fillMaxSize().systemBarsPadding().imePadding().padding(horizontal = 28.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                Spacer(Modifier.weight(1f))
                Row(verticalAlignment = Alignment.Bottom) {
                    Text(ap, color = Color.White, fontSize = 26.sp, modifier = Modifier.padding(bottom = 12.dp, end = 6.dp))
                    Text(hm, color = Color.White, fontSize = 72.sp, fontWeight = FontWeight.Bold)
                }
                Spacer(Modifier.height(8.dp))
                Text(name, color = G.RingName, fontSize = 20.sp, fontWeight = FontWeight.Bold, textAlign = TextAlign.Center)
                if (label.isNotEmpty()) Text(label, color = Color.White, fontSize = 30.sp, fontWeight = FontWeight.Bold, textAlign = TextAlign.Center)
                if (pending > 1) {
                    Spacer(Modifier.height(6.dp))
                    Text("대기 중인 알람 ${pending - 1}개 더", color = Color(0xFFC9D6EA), fontSize = 14.sp)
                }
                Spacer(Modifier.weight(1f))

                Text("다시 울림", color = Color.White.copy(alpha = 0.8f), fontSize = 14.sp)
                Spacer(Modifier.height(8.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    RoundIcon("−") { adjust(-60) }
                    Spacer(Modifier.width(10.dp))
                    NumberField(min, { min = it; error = null }, dark = true)
                    Text(" 분 ", color = Color.White, fontSize = 16.sp)
                    NumberField(sec, { sec = it; error = null }, dark = true)
                    Text(" 초", color = Color.White, fontSize = 16.sp)
                    Spacer(Modifier.width(10.dp))
                    RoundIcon("+") { adjust(60) }
                }
                error?.let { Text(it, color = Color(0xFFFF9E9E), fontSize = 14.sp, fontWeight = FontWeight.Bold, modifier = Modifier.padding(top = 8.dp)) }
                Spacer(Modifier.height(20.dp))
                PillButton(
                    "미루기", {
                        try {
                            RingService.respond(this@RingActivity, RingService.ACT_SNOOZE, r, parseSnooze(min, sec))
                        } catch (e: IllegalArgumentException) {
                            error = e.message // 알람은 계속 울린다
                        }
                    },
                    Modifier.fillMaxWidth(), container = Color.White.copy(alpha = 0.18f), content = Color.White, height = 60.dp,
                )
                Spacer(Modifier.height(14.dp))
                PillButton(
                    "완료", { RingService.respond(this@RingActivity, RingService.ACT_DONE, r) },
                    Modifier.fillMaxWidth(), container = G.RingName, content = Color.Black, height = 68.dp,
                )
                Spacer(Modifier.height(28.dp))
            }
        }
    }

    @Composable
    private fun RoundIcon(glyph: String, onClick: () -> Unit) {
        Box(
            Modifier.size(44.dp).clip(CircleShape).border(1.dp, Color.White.copy(alpha = 0.4f), CircleShape)
                .background(Color.White.copy(alpha = 0.08f)).clickable(onClick = onClick),
            contentAlignment = Alignment.Center,
        ) { Text(glyph, color = Color.White, fontSize = 22.sp) }
    }
}
