package com.sst.chainalarm

import android.os.Build
import android.util.TypedValue
import android.widget.NumberPicker
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Menu
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import com.sst.chainalarm.core.*
import sh.calvin.reorderable.ReorderableColumn

private data class StepDraft(val label: String, val duration: String, val sound: String?, val enabled: Boolean, val key: String = newId())

/** 알람음을 고르는 대상: 시작 알람 또는 체인 알람(key). */
private sealed interface SoundTarget {
    data object Anchor : SoundTarget
    data class Step(val key: String) : SoundTarget
}

private val TYPE_HINT = mapOf(
    "static" to "정한 시각에 한 번 울리는 일반 알람입니다.",
    "static_chain" to "정한 시각에 첫 알람이 울리고, 이어서 체인 알람이 차례로 울립니다.",
    "dynamic_chain" to "켠 순간부터 체인 알람이 차례로 울립니다. 끝나면 자동으로 꺼집니다.",
)

@Composable
fun Editor(initial: Template?, onDone: () -> Unit) {
    val ctx = LocalContext.current
    var type by remember { mutableStateOf(initial?.type ?: "static_chain") }
    var name by remember { mutableStateOf(initial?.name ?: "") }
    val a = initial?.anchor
    var hour by remember { mutableIntStateOf(a?.hour ?: 8) }
    var minute by remember { mutableIntStateOf(a?.minute ?: 0) }
    val days = remember { mutableStateListOf<Int>().apply { addAll(a?.days ?: emptyList()) } }
    var repeat by remember { mutableStateOf(a?.repeat ?: true) }
    var anchorLabel by remember { mutableStateOf(a?.label ?: "") }
    var anchorSound by remember { mutableStateOf(a?.sound) }
    val steps = remember {
        mutableStateListOf<StepDraft>().apply {
            addAll(initial?.steps?.map { StepDraft(it.label, formatDuration(it.offsetSec), it.sound, it.enabled) } ?: emptyList())
        }
    }
    var snooze by remember { mutableIntStateOf(initial?.snoozeSec ?: 300) }
    var error by remember { mutableStateOf<String?>(null) }
    var confirmDelete by remember { mutableStateOf(false) }
    var snoozeOpen by remember { mutableStateOf(false) }
    var stepOpen by remember { mutableStateOf<String?>(null) }
    var soundFor by remember { mutableStateOf<SoundTarget?>(null) }
    // 새 템플릿: 저장 후 바로 켤지(동적 체인은 켜는 순간 시작되므로 기본 꺼짐)
    var enableNow by remember { mutableStateOf<Boolean?>(null) }
    val enableAfterSave = enableNow ?: (type != "dynamic_chain")

    fun save() {
        try {
            val anchor = if (type != "dynamic_chain") Anchor(days.sorted(), hour, minute, repeat, anchorLabel.trim(), anchorSound) else null
            val parsed = if (type == "static") emptyList() else steps.mapIndexed { i, d ->
                val sec = try {
                    parseDuration(d.duration)
                } catch (e: IllegalArgumentException) {
                    throw IllegalArgumentException("${i + 1}번째 체인 알람 간격: ${e.message}")
                }
                Step(d.label.trim(), sec, d.sound, d.enabled)
            }
            val draft = Template(
                id = initial?.id ?: newId(), name = name.trim(), type = type, enabled = false,
                snoozeSec = snooze, anchor = anchor, steps = parsed,
            ).validated()
            Repo.use(ctx) { s, e ->
                if (initial == null) {
                    s.add(draft)
                    s.save()
                    if (enableAfterSave) e.setEnabled(draft.id, true)
                } else {
                    // 편집하는 동안 체인이 끝나 자동으로 꺼졌을 수 있으므로 저장 시점의 켜짐 상태를 쓴다
                    val cur = s.get(draft.id) ?: return@use
                    val t = draft.copy(enabled = cur.enabled)
                    s.replace(t)
                    s.save()
                    if (t.enabled && scheduleChanged(cur, t)) e.setEnabled(t.id, true)
                }
            }
            AlarmScheduler.reschedule(ctx)
            Repo.changed()
            onDone()
        } catch (e: IllegalArgumentException) {
            error = e.message
        }
    }

    // 알람음 고르기는 편집 화면 위에 덮어 그린다(편집 중인 값은 그대로 남음)
    soundFor?.let { target ->
        val current = when (target) {
            SoundTarget.Anchor -> anchorSound
            is SoundTarget.Step -> steps.firstOrNull { it.key == target.key }?.sound
        }
        SoundScreen(
            SoundMode.Pick(current) { picked ->
                when (target) {
                    SoundTarget.Anchor -> anchorSound = picked
                    is SoundTarget.Step -> steps.indexOfFirst { it.key == target.key }.takeIf { it >= 0 }?.let { steps[it] = steps[it].copy(sound = picked) }
                }
            },
            onBack = { soundFor = null },
            onRenamed = { old, new ->
                // 이름을 바꾸거나 지운 소리를 편집 중인 다른 알람이 쓰고 있으면 같이 맞춘다
                if (anchorSound == old) anchorSound = new
                steps.indices.forEach { i -> if (steps[i].sound == old) steps[i] = steps[i].copy(sound = new) }
            },
        )
        return
    }

    GalaxyBackground {
        Column(Modifier.fillMaxSize().imePadding()) {
            Row(Modifier.fillMaxWidth().statusBarsPadding().height(56.dp).padding(horizontal = 20.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(if (initial == null) "알람 추가" else "알람 수정", fontSize = 20.sp, fontWeight = FontWeight.Bold, color = G.Text, modifier = Modifier.weight(1f))
                if (initial != null) IconButton(onClick = { confirmDelete = true }) { Icon(Icons.Default.Delete, "템플릿 삭제", tint = G.Sub) }
            }
            Column(
                Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(horizontal = 16.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp),
            ) {
                Segmented(TYPES.map { TYPE_NAMES[it]!! }, TYPES.indexOf(type)) { type = TYPES[it] }
                Text(TYPE_HINT[type]!!, fontSize = 13.sp, color = G.Sub, modifier = Modifier.padding(horizontal = 8.dp))

                if (type != "dynamic_chain") {
                    GalaxyCard {
                        TimeWheels(hour, minute) { h, m -> hour = h; minute = m }
                        Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp), horizontalArrangement = Arrangement.SpaceEvenly) {
                            for (d in DAY_ORDER) {
                                val on = d in days
                                Box(
                                    Modifier.size(38.dp).clip(CircleShape)
                                        .then(if (on) Modifier.background(G.Accent) else Modifier.border(1.dp, G.Divider, CircleShape))
                                        .clickable { if (on) days.remove(d) else days.add(d) },
                                    contentAlignment = Alignment.Center,
                                ) {
                                    Text(DAY_NAMES[d], fontSize = 14.sp, fontWeight = FontWeight.Bold,
                                        color = if (on) Color.White else if (d == 6) G.Sunday else G.Text)
                                }
                            }
                        }
                        Text(
                            if (days.isEmpty()) "요일을 고르지 않으면 매일 울립니다." else "${formatDays(days.sorted())} 울림",
                            fontSize = 12.sp, color = G.Sub, modifier = Modifier.padding(start = 20.dp, top = 8.dp, bottom = 16.dp),
                        )
                    }
                }

                GalaxyCard {
                    FieldRow("템플릿 이름", name, "이름 없음") { name = it }
                    if (type != "dynamic_chain") {
                        RowDivider()
                        SwitchRow(if (repeat) "매주 반복" else "1번만 울림", repeat) { repeat = it }
                        RowDivider()
                        FieldRow(if (type == "static") "알람 이름" else "시작 알람 이름", anchorLabel, "비우면 템플릿 이름") { anchorLabel = it }
                        RowDivider()
                        NavRow("알람음", soundDisplay(anchorSound)) { soundFor = SoundTarget.Anchor }
                    }
                    RowDivider()
                    NavRow("다시 울림", formatSnooze(snooze)) { snoozeOpen = true }
                }

                if (type != "static") {
                    Row(Modifier.padding(start = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text("체인 알람", fontSize = 16.sp, fontWeight = FontWeight.Bold, color = G.Text)
                            Text("간격은 바로 앞 알람부터 잽니다. ≡를 끌어 순서를 바꿉니다.", fontSize = 12.sp, color = G.Sub)
                        }
                        IconButton(onClick = {
                            val d = StepDraft("", "30m", null, true)
                            steps.add(d)
                            stepOpen = d.key
                        }) { Icon(Icons.Default.Add, "체인 알람 추가", tint = G.Text) }
                    }
                    if (steps.isEmpty()) {
                        GalaxyCard { Text("+ 단추로 체인 알람을 추가하세요.", color = G.Sub, fontSize = 14.sp, modifier = Modifier.padding(20.dp)) }
                    } else {
                        ReorderableColumn(
                            list = steps.toList(),
                            onSettle = { from, to -> steps.add(to, steps.removeAt(from)) },
                        ) { i, d, dragging ->
                            key(d.key) {
                                val pos = if (dragging) Seg.Single else Seg.of(i, steps.size)
                                CardSegment(pos) {
                                    StepRow(i, d, type, Modifier.draggableHandle(), onClick = { stepOpen = d.key }) { on ->
                                        steps.indexOfFirst { it.key == d.key }.takeIf { it >= 0 }?.let { steps[it] = steps[it].copy(enabled = on) }
                                    }
                                }
                            }
                        }
                    }
                }

                if (initial == null) {
                    GalaxyCard {
                        SwitchRow(if (type == "dynamic_chain") "저장하고 바로 체인 시작" else "저장하고 바로 켜기", enableAfterSave) { enableNow = it }
                    }
                }
                error?.let { Text(it, color = G.Error, fontSize = 14.sp, modifier = Modifier.padding(horizontal = 8.dp)) }
                Spacer(Modifier.height(8.dp))
            }
            Row(Modifier.fillMaxWidth().navigationBarsPadding().height(60.dp), verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = onDone, Modifier.weight(1f).fillMaxHeight()) { Text("취소", fontSize = 17.sp, color = G.Text) }
                Box(Modifier.width(1.dp).height(20.dp).background(G.TrackOff))
                TextButton(onClick = { save() }, Modifier.weight(1f).fillMaxHeight()) { Text("저장", fontSize = 17.sp, fontWeight = FontWeight.Bold, color = G.Accent) }
            }
        }
    }

    if (snoozeOpen) SnoozeSheet(snooze, onDismiss = { snoozeOpen = false }) { snooze = it; snoozeOpen = false }

    stepOpen?.let { key ->
        val i = steps.indexOfFirst { it.key == key }
        if (i < 0) {
            stepOpen = null
            return@let
        }
        StepDialog(
            steps[i], number = i + (if (type == "static_chain") 2 else 1),
            onChange = { steps[i] = it },
            onSound = { stepOpen = null; soundFor = SoundTarget.Step(key) },
            onDelete = { stepOpen = null; steps.removeAt(i) },
            onClose = { stepOpen = null },
        )
    }

    if (confirmDelete && initial != null) {
        AlertDialog(
            onDismissRequest = { confirmDelete = false }, containerColor = Color.White,
            title = { Text("템플릿 삭제") },
            text = { Text("[${initial.name}]과 안의 알람을 모두 삭제합니다.") },
            confirmButton = {
                TextButton(onClick = {
                    Repo.use(ctx) { s, _ -> s.remove(initial.id); s.save() }
                    AlarmScheduler.reschedule(ctx)
                    Repo.changed()
                    confirmDelete = false
                    onDone()
                }) { Text("삭제", color = G.Error) }
            },
            dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text("취소") } },
        )
    }
}

/** 갤럭시식 알약 모양 선택. */
@Composable
private fun Segmented(options: List<String>, selected: Int, onSelect: (Int) -> Unit) {
    Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(50)).background(Color.White).padding(4.dp)) {
        options.forEachIndexed { i, o ->
            val on = i == selected
            Box(
                Modifier.weight(1f).clip(RoundedCornerShape(50)).background(if (on) G.Accent else Color.Transparent)
                    .clickable { onSelect(i) }.padding(vertical = 10.dp),
                contentAlignment = Alignment.Center,
            ) { Text(o, fontSize = 14.sp, fontWeight = FontWeight.Bold, color = if (on) Color.White else G.Sub) }
        }
    }
}

/** 오전/오후 · 시 · 분 휠(NumberPicker). 분은 59 다음 00으로 돈다. */
@Composable
private fun TimeWheels(hour: Int, minute: Int, onChange: (Int, Int) -> Unit) {
    val ap = if (hour < 12) 0 else 1
    val h12 = (hour % 12).let { if (it == 0) 12 else it }
    fun to24(ap: Int, h12: Int) = h12 % 12 + ap * 12
    Row(Modifier.fillMaxWidth().padding(top = 12.dp, bottom = 8.dp), horizontalArrangement = Arrangement.Center, verticalAlignment = Alignment.CenterVertically) {
        Wheel(ap, listOf("오전", "오후"), wrap = false, size = 22f, width = 84) { onChange(to24(it, h12), minute) }
        Spacer(Modifier.width(8.dp))
        Wheel(h12 - 1, (1..12).map { it.toString() }, wrap = true, size = 34f, width = 72) { onChange(to24(ap, it + 1), minute) }
        Text(":", fontSize = 30.sp, fontWeight = FontWeight.Bold, color = G.Text)
        Wheel(minute, (0..59).map { "%02d".format(it) }, wrap = true, size = 34f, width = 72) { onChange(hour, it) }
    }
}

@Composable
private fun Wheel(value: Int, labels: List<String>, wrap: Boolean, size: Float, width: Int, onChange: (Int) -> Unit) {
    val latest by rememberUpdatedState(onChange)
    AndroidView(
        factory = { c ->
            NumberPicker(c).apply {
                descendantFocusability = NumberPicker.FOCUS_BLOCK_DESCENDANTS
                minValue = 0
                maxValue = labels.size - 1
                displayedValues = labels.toTypedArray()
                wrapSelectorWheel = wrap
                if (Build.VERSION.SDK_INT >= 29) {
                    textSize = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, size, c.resources.displayMetrics)
                    textColor = G.Text.toArgb()
                    selectionDividerHeight = 0
                }
                setOnValueChangedListener { _, _, v -> latest(v) }
            }
        },
        update = { p -> if (p.value != value) p.value = value },
        modifier = Modifier.width(width.dp).height(150.dp),
    )
}

@Composable
private fun RowDivider() = HorizontalDivider(Modifier.padding(horizontal = 20.dp), thickness = 1.dp, color = G.Divider)

@Composable
private fun NavRow(title: String, value: String, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(start = 20.dp, end = 12.dp, top = 16.dp, bottom = 16.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(title, fontSize = 16.sp, color = G.Text, modifier = Modifier.weight(1f))
        Text(value, fontSize = 14.sp, color = G.Accent, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.widthIn(max = 180.dp))
        Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, tint = G.Sub)
    }
}

@Composable
private fun SwitchRow(title: String, on: Boolean, onChange: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth().clickable { onChange(!on) }.padding(start = 20.dp, end = 16.dp, top = 8.dp, bottom = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(title, fontSize = 16.sp, color = G.Text, modifier = Modifier.weight(1f))
        GalaxySwitch(on, onChange)
    }
}

@Composable
private fun FieldRow(title: String, value: String, placeholder: String, onChange: (String) -> Unit) {
    // TextField 안쪽 여백(16dp)만큼 덜 들여 글자가 제목과 같은 줄에 서게 한다
    Column(Modifier.fillMaxWidth().padding(start = 4.dp, end = 4.dp, top = 12.dp, bottom = 4.dp)) {
        Text(title, fontSize = 13.sp, color = G.Sub, modifier = Modifier.padding(start = 16.dp))
        TextField(
            value, onChange, singleLine = true, modifier = Modifier.fillMaxWidth(),
            placeholder = { Text(placeholder, color = G.Off) },
            colors = TextFieldDefaults.colors(
                focusedContainerColor = Color.Transparent, unfocusedContainerColor = Color.Transparent,
                focusedIndicatorColor = G.Accent, unfocusedIndicatorColor = Color.Transparent, cursorColor = G.Accent,
            ),
            textStyle = LocalTextStyle.current.copy(fontSize = 17.sp, color = G.Text),
        )
    }
}

@Composable
private fun StepRow(i: Int, d: StepDraft, type: String, handle: Modifier, onClick: () -> Unit, onToggle: (Boolean) -> Unit) {
    val main = if (d.enabled) G.Text else G.Off
    val gap = try {
        "+" + formatDuration(parseDuration(d.duration))
    } catch (_: IllegalArgumentException) {
        "간격 확인"
    }
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(start = 4.dp, end = 12.dp, top = 6.dp, bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
        Box(handle.size(44.dp), contentAlignment = Alignment.Center) { Icon(Icons.Default.Menu, "끌어서 순서 바꾸기", tint = G.Sub) }
        Column(Modifier.weight(1f)) {
            Text(gap, fontSize = 18.sp, fontWeight = FontWeight.Bold, color = if (gap == "간격 확인") G.Error else main)
            Text(
                d.label.ifEmpty { "${i + (if (type == "static_chain") 2 else 1)}번째 알람" } + " · " + soundDisplay(d.sound),
                fontSize = 13.sp, color = G.Sub, maxLines = 1, overflow = TextOverflow.Ellipsis,
            )
        }
        GalaxySwitch(d.enabled, onToggle)
    }
}

/** 체인 알람 한 개 고치기(바로 반영, 저장은 편집 화면의 [저장]). */
@Composable
private fun StepDialog(d: StepDraft, number: Int, onChange: (StepDraft) -> Unit, onSound: () -> Unit, onDelete: () -> Unit, onClose: () -> Unit) {
    val err = try {
        parseDuration(d.duration); null
    } catch (e: IllegalArgumentException) {
        e.message
    }
    AlertDialog(
        onDismissRequest = onClose, containerColor = Color.White,
        title = { Text("${number}번째 알람") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(d.duration, { onChange(d.copy(duration = it)) }, label = { Text("앞 알람으로부터 간격") }, singleLine = true,
                    isError = err != null, supportingText = { Text(err ?: "예: 30m, 1h30m, 90s, 1:30:00") }, shape = RoundedCornerShape(14.dp))
                OutlinedTextField(d.label, { onChange(d.copy(label = it)) }, label = { Text("알람 이름") }, singleLine = true, shape = RoundedCornerShape(14.dp))
                Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).clickable(onClick = onSound).padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text("알람음", fontSize = 16.sp, color = G.Text, modifier = Modifier.weight(1f))
                    Text(soundDisplay(d.sound), fontSize = 14.sp, color = G.Accent, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.widthIn(max = 150.dp))
                    Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, tint = G.Sub)
                }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("켜짐", fontSize = 16.sp, color = G.Text, modifier = Modifier.weight(1f))
                    GalaxySwitch(d.enabled, { onChange(d.copy(enabled = it)) })
                }
            }
        },
        confirmButton = { TextButton(onClick = onClose) { Text("확인") } },
        dismissButton = { TextButton(onClick = onDelete) { Text("삭제", color = G.Error) } },
    )
}
