package com.sst.chainalarm

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.sst.chainalarm.core.parseSnooze

/** 분·초 숫자 칸(갤럭시식 큰 숫자). */
@Composable
fun NumberField(value: String, onChange: (String) -> Unit, modifier: Modifier = Modifier, dark: Boolean = false) {
    OutlinedTextField(
        value, { v -> onChange(v.filter { it.isDigit() }.take(3)) }, modifier.width(84.dp), singleLine = true,
        textStyle = TextStyle(fontSize = 26.sp, fontWeight = FontWeight.Bold, textAlign = TextAlign.Center, color = if (dark) Color.White else G.Text),
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
        shape = RoundedCornerShape(16.dp),
        colors = OutlinedTextFieldDefaults.colors(
            focusedBorderColor = if (dark) Color.White else G.Accent,
            unfocusedBorderColor = if (dark) Color.White.copy(alpha = 0.4f) else G.TrackOff,
            cursorColor = if (dark) Color.White else G.Accent,
        ),
    )
}

/** 다시 울림(미루기) 시간: [5]분 [0]초 + 빠른 단추. 범위 밖이면 빨간 글씨. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SnoozeSheet(sec: Int, onDismiss: () -> Unit, onOk: (Int) -> Unit) {
    var min by remember { mutableStateOf((sec / 60).toString()) }
    var s by remember { mutableStateOf((sec % 60).toString()) }
    var error by remember { mutableStateOf<String?>(null) }
    ModalBottomSheet(onDismissRequest = onDismiss, containerColor = Color.White) {
        Column(Modifier.padding(horizontal = 24.dp).navigationBarsPadding().imePadding(), horizontalAlignment = Alignment.CenterHorizontally) {
            Text("다시 울림", fontSize = 20.sp, fontWeight = FontWeight.Bold, color = G.Text, modifier = Modifier.fillMaxWidth())
            Text("알람을 미루면 이 시간 뒤에 다시 울립니다. (1분~30분)", fontSize = 13.sp, color = G.Sub, modifier = Modifier.fillMaxWidth())
            Spacer(Modifier.height(20.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                NumberField(min, { min = it; error = null })
                Text(" 분   ", fontSize = 18.sp, color = G.Text)
                NumberField(s, { s = it; error = null })
                Text(" 초", fontSize = 18.sp, color = G.Text)
            }
            Spacer(Modifier.height(16.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                for (m in listOf(1, 5, 10, 15, 30)) {
                    val on = min.trim() == m.toString() && (s.trim().ifEmpty { "0" }.toIntOrNull() == 0)
                    Text(
                        "${m}분", fontSize = 14.sp, color = if (on) Color.White else G.Text,
                        modifier = Modifier.clip(RoundedCornerShape(50)).background(if (on) G.Accent else G.Plain)
                            .clickable { min = m.toString(); s = "0"; error = null }.padding(horizontal = 14.dp, vertical = 8.dp),
                    )
                }
            }
            error?.let { Text(it, color = G.Error, fontSize = 14.sp, modifier = Modifier.padding(top = 12.dp)) }
            Spacer(Modifier.height(20.dp))
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                PillButton("취소", onDismiss, Modifier.weight(1f), container = G.Plain, content = G.Text)
                PillButton("확인", {
                    try {
                        onOk(parseSnooze(min, s))
                    } catch (e: IllegalArgumentException) {
                        error = e.message
                    }
                }, Modifier.weight(1f))
            }
            Spacer(Modifier.height(16.dp))
        }
    }
}
