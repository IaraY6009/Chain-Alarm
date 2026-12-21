package com.sst.chainalarm

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.RectangleShape
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.sst.chainalarm.core.DAY_NAMES
import com.sst.chainalarm.core.ampm

/** 갤럭시 알람(One UI 8.5) 느낌의 색과 모양. 값은 PC 버전(gui/theme.py)과 같다. */
object G {
    val Accent = Color(0xFF3E7BFA)
    val Text = Color(0xFF111111)
    val Sub = Color(0xFF6B6B6B)
    val Off = Color(0xFFA6A6A6)
    val Divider = Color(0xFFECECEF)
    val Error = Color(0xFFD93025)
    val Banner = Color(0xFFFFF3C4)
    val Sunday = Color(0xFFE5484D)
    val TrackOff = Color(0xFFC9CBD3)
    val Plain = Color(0xFFEEF0F5)
    val RingTop = Color(0xFF0E1F3D)
    val RingBottom = Color(0xFF1F4E79)
    val RingName = Color(0xFFFFD166)
    val Page = Brush.verticalGradient(listOf(Color(0xFFDCEBFF), Color(0xFFECE6FB), Color(0xFFF8E6EF)))
    val Ring = Brush.verticalGradient(listOf(RingTop, RingTop, RingBottom))
    val Radius = 26.dp
}

/** 화면에 보이는 요일 순서: 일 월 화 수 목 금 토(데이터는 0=월 … 6=일). */
val DAY_ORDER = listOf(6, 0, 1, 2, 3, 4, 5)

@Composable
fun GalaxyTheme(content: @Composable () -> Unit) = MaterialTheme(
    colorScheme = lightColorScheme(
        primary = G.Accent, onPrimary = Color.White, surface = Color.White, background = Color.White,
        surfaceContainerHigh = Color.White, surfaceContainerLow = Color.White, surfaceContainer = Color.White,
        error = G.Error,
    ),
    content = content,
)

@Composable
fun GalaxyBackground(modifier: Modifier = Modifier, brush: Brush = G.Page, content: @Composable BoxScope.() -> Unit) =
    Box(modifier.fillMaxSize().background(brush), content = content)

/** 큰 카드 하나를 여러 줄로 나눠 그릴 때 각 줄의 위치(위·가운데·아래·혼자). */
enum class Seg {
    First, Middle, Last, Single;

    companion object {
        fun of(i: Int, n: Int) = when {
            n == 1 -> Single
            i == 0 -> First
            i == n - 1 -> Last
            else -> Middle
        }
    }
}

fun segShape(p: Seg, r: Dp = G.Radius): Shape = when (p) {
    Seg.First -> RoundedCornerShape(topStart = r, topEnd = r)
    Seg.Last -> RoundedCornerShape(bottomStart = r, bottomEnd = r)
    Seg.Single -> RoundedCornerShape(r)
    Seg.Middle -> RectangleShape
}

/** 이어 붙이면 얇은 구분선이 있는 둥근 카드 한 장처럼 보이는 줄. */
@Composable
fun CardSegment(position: Seg, modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    Column(modifier.fillMaxWidth().clip(segShape(position)).background(Color.White)) {
        content()
        if (position == Seg.First || position == Seg.Middle) {
            HorizontalDivider(Modifier.padding(horizontal = 20.dp), thickness = 1.dp, color = G.Divider)
        }
    }
}

@Composable
fun GalaxyCard(modifier: Modifier = Modifier, color: Color = Color.White, content: @Composable ColumnScope.() -> Unit) =
    Column(modifier.fillMaxWidth().clip(RoundedCornerShape(G.Radius)).background(color), content = content)

/** 늘 7글자를 보여 주고 울리는 요일만 강조색(요일을 안 고르면 매일). */
@Composable
fun DayLetters(days: List<Int>, on: Boolean) {
    Row(horizontalArrangement = Arrangement.spacedBy(7.dp)) {
        for (d in DAY_ORDER) {
            val picked = days.isEmpty() || d in days
            val lit = on && picked
            Text(
                DAY_NAMES[d], fontSize = 13.sp, fontWeight = if (lit) FontWeight.Bold else FontWeight.Normal,
                color = when {
                    lit -> G.Accent
                    !picked -> G.Off
                    on -> G.Text
                    else -> G.Off
                },
            )
        }
    }
}

/** 작은 '오전' + 큰 '7:30'. */
@Composable
fun BigTime(hour: Int, minute: Int, color: Color, size: Int = 36) {
    val (a, hm) = ampm(hour, minute)
    Row(verticalAlignment = Alignment.Bottom) {
        Text(a, color = color, fontSize = (size * 0.45).sp, modifier = Modifier.padding(bottom = (size * 0.16).dp, end = 4.dp))
        Text(hm, color = color, fontSize = size.sp, fontWeight = FontWeight.Bold)
    }
}

/** 동그란 체크 칸. */
@Composable
fun CircleCheck(checked: Boolean, modifier: Modifier = Modifier, size: Dp = 24.dp) {
    Box(
        modifier.size(size).clip(CircleShape)
            .then(if (checked) Modifier.background(G.Accent) else Modifier.border(2.dp, G.TrackOff, CircleShape)),
        contentAlignment = Alignment.Center,
    ) {
        if (checked) Icon(Icons.Default.Check, null, tint = Color.White, modifier = Modifier.size(size * 0.7f))
    }
}

@Composable
fun GalaxySwitch(checked: Boolean, onChange: ((Boolean) -> Unit)?, enabled: Boolean = true) = Switch(
    checked = checked, onCheckedChange = onChange, enabled = enabled,
    colors = SwitchDefaults.colors(
        checkedThumbColor = Color.White, checkedTrackColor = G.Accent, checkedBorderColor = Color.Transparent,
        uncheckedThumbColor = Color.White, uncheckedTrackColor = G.TrackOff, uncheckedBorderColor = Color.Transparent,
    ),
)

/** 갤럭시식 알약 단추. */
@Composable
fun PillButton(
    text: String, onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true,
    container: Color = G.Accent, content: Color = Color.White, height: Dp = 52.dp,
) = Button(
    onClick = onClick, enabled = enabled, modifier = modifier.height(height), shape = RoundedCornerShape(height / 2),
    colors = ButtonDefaults.buttonColors(
        containerColor = container, contentColor = content,
        disabledContainerColor = container.copy(alpha = 0.4f), disabledContentColor = content.copy(alpha = 0.7f),
    ),
) { Text(text, fontSize = 16.sp, fontWeight = FontWeight.Bold) }
