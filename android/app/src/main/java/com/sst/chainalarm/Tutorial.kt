package com.sst.chainalarm

import android.content.Context
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.sst.chainalarm.core.TL_BELLS
import com.sst.chainalarm.core.TL_PERIOD
import com.sst.chainalarm.core.timelineState
import kotlinx.coroutines.launch
import kotlin.math.cos
import kotlin.math.sin

private data class TutorialPage(val kind: String, val title: String, val body: String)

private val PAGES = listOf(
    TutorialPage("intro", "Chain Alarm에 오신 것을 환영합니다",
        "알람 하나가 아니라 '차례로 울리는 알람 묶음'을 만들 수 있습니다.\n일반 알람 · 정적 체인 · 동적 체인 세 가지를 알아볼까요?"),
    TutorialPage("dynamic", "동적 체인: 켠 순간부터",
        "켠 순간부터 정해 둔 간격마다 차례로 울립니다.\n라면 3분, 공부 50분 → 휴식 10분처럼 쓰세요."),
    TutorialPage("static", "정적 체인: 정해 둔 시각부터",
        "정해 둔 시각부터 시작해 간격마다 울립니다.\n매일 아침 기상 → 세수 → 출발 준비처럼 쓰세요."),
    TutorialPage("ring", "알람이 울리면",
        "[완료]를 누르거나 분·초를 정해 [미루기]를 누르세요.\n완료하거나 미루기 전에는 다음 알람으로 넘어가지 않습니다."),
    TutorialPage("manage", "관리하기",
        "알람을 길게 누르면 여러 개를 골라 삭제하거나 ≡를 끌어 순서를 바꿀 수 있습니다.\n⋮ > '사용 설명 보기'에서 이 설명을 다시 볼 수 있습니다."),
)

private const val PREFS = "chainalarm"
private const val KEY_SHOWN = "tutorial_shown"

fun tutorialShown(ctx: Context): Boolean = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(KEY_SHOWN, false)

fun markTutorialShown(ctx: Context) = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean(KEY_SHOWN, true).apply()

/** 게임 튜토리얼처럼 한 장씩 넘기는 사용 설명 5장. 그림은 보이는 동안만 움직인다. */
@Composable
fun Tutorial(onDone: () -> Unit) {
    val pager = rememberPagerState { PAGES.size }
    val scope = rememberCoroutineScope()
    val last = pager.currentPage == PAGES.size - 1
    BackHandler { if (pager.currentPage > 0) scope.launch { pager.animateScrollToPage(pager.currentPage - 1) } else onDone() }
    // 화면이 보일 때만 프레임 시계가 돈다(앱이 뒤로 가면 멈춤)
    val t by produceState(0.0) {
        var start = -1L
        while (true) withFrameNanos { n ->
            if (start < 0) start = n
            value = (n - start) / 1e9
        }
    }
    GalaxyBackground {
        Column(Modifier.fillMaxSize().systemBarsPadding()) {
            Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp), horizontalArrangement = Arrangement.End) {
                TextButton(onClick = onDone) { Text("건너뛰기", color = G.Sub, fontSize = 15.sp) }
            }
            HorizontalPager(pager, Modifier.weight(1f)) { i ->
                val p = PAGES[i]
                Column(Modifier.fillMaxSize().padding(horizontal = 24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                    Spacer(Modifier.height(12.dp))
                    GalaxyCard(Modifier.height(300.dp)) { TutorialArt(p.kind, if (i == pager.currentPage) t else 0.0) }
                    Spacer(Modifier.height(28.dp))
                    Text(p.title, fontSize = 22.sp, fontWeight = FontWeight.Bold, color = G.Text, textAlign = TextAlign.Center)
                    Spacer(Modifier.height(12.dp))
                    Text(p.body, fontSize = 15.sp, color = G.Sub, textAlign = TextAlign.Center, lineHeight = 22.sp)
                }
            }
            Row(Modifier.fillMaxWidth().padding(vertical = 12.dp), horizontalArrangement = Arrangement.Center) {
                repeat(PAGES.size) { k ->
                    Box(Modifier.padding(4.dp).size(if (k == pager.currentPage) 9.dp else 7.dp).clip(CircleShape)
                        .background(if (k == pager.currentPage) G.Accent else G.TrackOff))
                }
            }
            Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 16.dp, bottom = 16.dp), verticalAlignment = Alignment.CenterVertically) {
                if (pager.currentPage > 0) TextButton(onClick = { scope.launch { pager.animateScrollToPage(pager.currentPage - 1) } }) {
                    Text("이전", fontSize = 16.sp, color = G.Text)
                }
                Spacer(Modifier.weight(1f))
                PillButton(if (last) "시작하기" else "다음", {
                    if (last) onDone() else scope.launch { pager.animateScrollToPage(pager.currentPage + 1) }
                }, Modifier.widthIn(min = 132.dp))
            }
        }
    }
}

@Composable
private fun TutorialArt(kind: String, t: Double) {
    val tm = rememberTextMeasurer()
    Canvas(Modifier.fillMaxSize()) {
        when (kind) {
            "intro" -> drawIntro(tm, t)
            "dynamic" -> drawTimeline(tm, t, listOf("켠 순간", "+10분", "+5분")) { x, y -> drawSwitchStart(tm, x, y, t) }
            "static" -> drawTimeline(tm, t, listOf("오전 7:00", "+10분", "+5분")) { x, y -> drawClockStart(tm, x, y, t) }
            "ring" -> drawRing(tm, t)
            else -> drawManage(tm, t)
        }
    }
}

private fun DrawScope.label(tm: TextMeasurer, text: String, center: Offset, size: Float, color: Color, bold: Boolean = false, left: Boolean = false) {
    val r = tm.measure(text, TextStyle(fontSize = size.sp, color = color, fontWeight = if (bold) FontWeight.Bold else FontWeight.Normal))
    val x = if (left) center.x else center.x - r.size.width / 2f
    drawText(r, topLeft = Offset(x, center.y - r.size.height / 2f))
}

/** 종 아이콘. shake는 좌우 흔들림(라디안). */
private fun DrawScope.bell(x: Float, y: Float, r: Float, color: Color, shake: Float = 0f) {
    rotate(shake * 25f, Offset(x, y - r)) {
        val p = Path().apply {
            moveTo(x - r * 0.8f, y + r * 0.5f)
            quadraticTo(x - r * 0.65f, y - r * 0.9f, x, y - r * 0.9f)
            quadraticTo(x + r * 0.65f, y - r * 0.9f, x + r * 0.8f, y + r * 0.5f)
            close()
        }
        drawPath(p, color)
        drawRoundRect(color, Offset(x - r * 0.9f, y + r * 0.4f), Size(r * 1.8f, r * 0.22f), CornerRadius(r * 0.1f))
        drawCircle(color, r * 0.18f, Offset(x, y + r * 0.8f))
    }
}

private fun DrawScope.drawTimeline(tm: TextMeasurer, t: Double, labels: List<String>, start: DrawScope.(Float, Float) -> Unit) {
    val (prog, ring) = timelineState(t)
    val d = density
    val x0 = 40 * d
    val x1 = size.width - 36 * d
    val y = size.height * 0.62f
    drawLine(G.Divider, Offset(x0, y), Offset(x1, y), 6 * d, StrokeCap.Round)
    drawLine(G.Accent, Offset(x0, y), Offset(x0 + (x1 - x0) * prog.toFloat(), y), 6 * d, StrokeCap.Round)
    TL_BELLS.forEachIndexed { i, pos ->
        val bx = x0 + (x1 - x0) * pos.toFloat()
        val reached = prog >= pos
        val on = ring == i
        bell(bx, y - 34 * d, 15 * d * (if (on) 1.15f else 1f), if (reached) G.Accent else G.Off, if (on) sin(t * 30).toFloat() * 0.6f else 0f)
        label(tm, labels[i], Offset(bx, y + 24 * d), 12f, if (reached) G.Text else G.Sub, bold = true)
        if (on) label(tm, "띠링!", Offset(bx, y - 66 * d), 11f, G.Sunday, bold = true)
    }
    val dx = x0 + (x1 - x0) * prog.toFloat()
    drawCircle(Color.White, 8 * d, Offset(dx, y))
    drawCircle(G.Accent, 8 * d, Offset(dx, y), style = Stroke(3 * d))
    start(x0, size.height * 0.2f)
}

private fun DrawScope.drawSwitchStart(tm: TextMeasurer, x: Float, y: Float, t: Double) {
    val d = density
    val on = (t % TL_PERIOD) > 0.05 || t > TL_PERIOD
    val w = 46 * d
    val h = 26 * d
    drawRoundRect(if (on) G.Accent else G.TrackOff, Offset(x, y - h / 2), Size(w, h), CornerRadius(h / 2))
    drawCircle(Color.White, h / 2 - 3 * d, Offset(if (on) x + w - h / 2 else x + h / 2, y))
    label(tm, "켠 순간 시작!", Offset(x + w + 12 * d, y), 14f, G.Text, bold = true, left = true)
}

private fun DrawScope.drawClockStart(tm: TextMeasurer, x: Float, y: Float, t: Double) {
    val d = density
    val r = 14 * d
    val c = Offset(x + r, y)
    drawCircle(G.Accent, r, c, style = Stroke(3 * d))
    drawLine(G.Accent, c, Offset(c.x, c.y - r * 0.6f), 2 * d)
    val a = t * 2
    drawLine(G.Accent, c, Offset(c.x + sin(a).toFloat() * r * 0.75f, c.y - cos(a).toFloat() * r * 0.75f), 2 * d)
    label(tm, "평일 오전 7:00에 시작", Offset(x + 2 * r + 12 * d, y), 14f, G.Text, bold = true, left = true)
}

private fun DrawScope.drawIntro(tm: TextMeasurer, t: Double) {
    val d = density
    val items = listOf("일반 알람" to "정한 시각에 1번", "정적 체인" to "정한 시각부터 차례로", "동적 체인" to "켠 순간부터 차례로")
    items.forEachIndexed { i, (name, sub) ->
        val x = size.width * (i + 0.5f) / 3
        val y = size.height * 0.38f + sin(t * 3 + i).toFloat() * 4 * d
        val n = if (i == 0) 1 else 3
        for (k in n - 1 downTo 0) {
            val off = (k - (n - 1) / 2f) * 20 * d
            bell(x + off, y - k * 4 * d, 13 * d, G.Accent.copy(alpha = 1f - 0.3f * k))
        }
        label(tm, name, Offset(x, size.height * 0.66f), 15f, G.Text, bold = true)
        label(tm, sub, Offset(x, size.height * 0.66f + 24 * d), 11f, G.Sub)
    }
}

private fun DrawScope.drawRing(tm: TextMeasurer, t: Double) {
    val d = density
    val w = 190 * d
    val x0 = (size.width - w) / 2
    val y0 = 16 * d
    val h = size.height - 32 * d
    drawRoundRect(Brush.verticalGradient(listOf(G.RingTop, G.RingTop, G.RingBottom), y0, y0 + h), Offset(x0, y0), Size(w, h), CornerRadius(22 * d))
    val pulse = 1f + 0.06f * sin(t * 6).toFloat()
    val cx = size.width / 2
    label(tm, "오전 8:00", Offset(cx, y0 + 46 * d), 26f * pulse, Color.White, bold = true)
    label(tm, "기상", Offset(cx, y0 + 80 * d), 14f, G.RingName, bold = true)
    label(tm, "다시 울림  5 분  0 초", Offset(cx, y0 + 112 * d), 11f, Color.White)
    val tap = (t / 1.5).toInt() % 2
    listOf(Triple("미루기", 150f, Color.White.copy(alpha = 0.18f)), Triple("완료", 196f, G.RingName)).forEachIndexed { k, (txt, yy, fill) ->
        val top = y0 + yy * d - 16 * d
        drawRoundRect(fill, Offset(x0 + 16 * d, top), Size(w - 32 * d, 32 * d), CornerRadius(16 * d))
        label(tm, txt, Offset(cx, top + 16 * d), 12f, if (k == 1) Color.Black else Color.White, bold = true)
        if (k == tap) drawCircle(G.Sunday.copy(alpha = 0.85f), 7 * d, Offset(x0 + w - 40 * d, top + 16 * d))
    }
}

private fun DrawScope.drawManage(tm: TextMeasurer, t: Double) {
    val d = density
    val rowH = 52 * d
    val x0 = 28 * d
    val x1 = size.width - 28 * d
    val top = 40 * d
    // 3줄 목록: 1·3번째는 체크됨, 가운데 줄이 손잡이로 위아래로 끌려 다닌다
    val phase = (t % 4.0) / 4.0
    val drag = (sin(phase * 2 * Math.PI).toFloat()) * rowH * 0.9f
    for (k in 0 until 3) {
        val y = top + k * (rowH + 8 * d) + if (k == 1) drag else 0f
        val lifted = k == 1
        drawRoundRect(if (lifted) Color.White else G.Plain, Offset(x0, y), Size(x1 - x0, rowH), CornerRadius(16 * d))
        if (lifted) drawRoundRect(G.Accent.copy(alpha = 0.5f), Offset(x0, y), Size(x1 - x0, rowH), CornerRadius(16 * d), style = Stroke(2 * d))
        label(tm, listOf("출근 준비", "라면 타이머", "약 먹기")[k], Offset(x0 + 18 * d, y + rowH / 2), 14f, G.Text, bold = true, left = true)
        val cx = x1 - 64 * d
        if (k != 1) {
            drawCircle(G.Accent, 11 * d, Offset(cx, y + rowH / 2))
            drawLine(Color.White, Offset(cx - 5 * d, y + rowH / 2), Offset(cx - 1 * d, y + rowH / 2 + 4 * d), 2.5f * d, StrokeCap.Round)
            drawLine(Color.White, Offset(cx - 1 * d, y + rowH / 2 + 4 * d), Offset(cx + 6 * d, y + rowH / 2 - 4 * d), 2.5f * d, StrokeCap.Round)
        } else drawCircle(G.TrackOff, 11 * d, Offset(cx, y + rowH / 2), style = Stroke(2 * d))
        for (j in -1..1) {
            val ly = y + rowH / 2 + j * 6 * d
            drawLine(G.Sub, Offset(x1 - 34 * d, ly), Offset(x1 - 16 * d, ly), 2 * d, StrokeCap.Round)
        }
    }
    label(tm, "길게 누르기 → 선택 · ≡ 끌기 → 순서", Offset(size.width / 2, size.height - 28 * d), 12f, G.Accent, bold = true)
}
