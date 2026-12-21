package com.sst.chainalarm

import android.os.Build
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.sst.chainalarm.core.SNOOZE_MAX_SEC
import com.sst.chainalarm.core.SNOOZE_MIN_SEC
import com.sst.chainalarm.core.formatSnooze
import java.time.format.DateTimeFormatter

/** 잠금 화면 위에 뜨는 알람 응답 화면. */
class RingActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O_MR1) {
            setShowWhenLocked(true)
            setTurnScreenOn(true)
        } else {
            @Suppress("DEPRECATION")
            window.addFlags(WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED or WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON)
        }
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        setContent { MaterialTheme { RingScreen() } }
    }

    @Composable
    private fun RingScreen() {
        val ring by RingService.current.collectAsState()
        val pending by RingService.pending.collectAsState()
        val r = ring
        LaunchedEffect(r) { if (r == null) finish() }
        if (r == null) return
        val (name, label, snoozeDefault) = remember(r) { Notifications.labelOf(this, r) }
        var seconds by remember(r) { mutableIntStateOf(snoozeDefault) }
        Column(
            Modifier.fillMaxSize().background(Color(0xFF1F4E79)).padding(28.dp),
            verticalArrangement = Arrangement.Center, horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Text(r.time.format(DateTimeFormatter.ofPattern("HH:mm")), color = Color.White, fontSize = 64.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(12.dp))
            Text(name, color = Color(0xFFFFD166), fontSize = 22.sp, textAlign = TextAlign.Center)
            Text(label, color = Color.White, fontSize = 30.sp, fontWeight = FontWeight.SemiBold, textAlign = TextAlign.Center)
            if (pending > 1) Text("대기 중인 알람 ${pending - 1}개 더", color = Color.White.copy(alpha = 0.7f))
            Spacer(Modifier.height(48.dp))
            Button(
                onClick = { RingService.respond(this@RingActivity, RingService.ACT_DONE, r) },
                modifier = Modifier.fillMaxWidth().height(64.dp),
                colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFFFD166), contentColor = Color.Black),
            ) { Text("완료", fontSize = 22.sp) }
            Spacer(Modifier.height(24.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                OutlinedButton(onClick = { seconds = (seconds - 60).coerceAtLeast(SNOOZE_MIN_SEC) }) { Text("−", color = Color.White, fontSize = 20.sp) }
                Text("  ${formatSnooze(seconds)}  ", color = Color.White, fontSize = 22.sp)
                OutlinedButton(onClick = { seconds = (seconds + 60).coerceAtMost(SNOOZE_MAX_SEC) }) { Text("+", color = Color.White, fontSize = 20.sp) }
            }
            Spacer(Modifier.height(8.dp))
            OutlinedButton(
                onClick = { RingService.respond(this@RingActivity, RingService.ACT_SNOOZE, r, seconds) },
                modifier = Modifier.fillMaxWidth().height(56.dp),
            ) { Text("${formatSnooze(seconds)} 미루기", color = Color.White, fontSize = 20.sp) }
        }
    }
}
