package com.sst.chainalarm

import android.app.TimePickerDialog
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.sst.chainalarm.core.*

private data class StepDraft(val label: String, val duration: String, val sound: String?, val enabled: Boolean)

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun Editor(initial: Template?, onDone: () -> Unit) {
    val ctx = LocalContext.current
    val sounds = remember { Repo.use(ctx) { s, _ -> SoundLib.ordered(s) } }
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
    var snooze by remember { mutableIntStateOf((initial?.snoozeSec ?: 300) / 60) }
    var error by remember { mutableStateOf<String?>(null) }
    var confirmDelete by remember { mutableStateOf(false) }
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
                snoozeSec = snooze * 60, anchor = anchor, steps = parsed,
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

    Scaffold(topBar = {
        TopAppBar(
            title = { Text(if (initial == null) "새 템플릿" else "템플릿 수정") },
            colors = TopAppBarDefaults.topAppBarColors(containerColor = Primary, titleContentColor = Color.White),
            navigationIcon = { TextButton(onClick = onDone) { Text("취소", color = Color.White) } },
            actions = { TextButton(onClick = { save() }) { Text("저장", color = Color.White) } },
        )
    }) { pad ->
        Column(Modifier.padding(pad).imePadding().padding(16.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                TYPES.forEach { k ->
                    FilterChip(selected = type == k, onClick = { type = k }, label = { Text(TYPE_NAMES[k]!!) })
                }
            }
            Text(
                when (type) {
                    "static" -> "정한 시각에 한 번 울리는 일반 알람입니다."
                    "static_chain" -> "정한 시각에 첫 알람이 울리고, 이어서 체인 알람이 차례로 울립니다."
                    else -> "켠 순간부터 체인 알람이 차례로 울립니다. 끝나면 자동으로 꺼집니다."
                },
                style = MaterialTheme.typography.bodySmall, color = Color.Gray,
            )
            OutlinedTextField(name, { name = it }, label = { Text("템플릿 이름") }, singleLine = true, modifier = Modifier.fillMaxWidth())

            if (type != "dynamic_chain") {
                HorizontalDivider()
                Text("시작 알람", style = MaterialTheme.typography.titleMedium)
                OutlinedButton(onClick = {
                    TimePickerDialog(ctx, { _, h, m -> hour = h; minute = m }, hour, minute, true).show()
                }) { Text("시각  %02d:%02d".format(hour, minute)) }
                FlowRow(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    DAY_NAMES.forEachIndexed { i, dn ->
                        FilterChip(selected = i in days, onClick = { if (i in days) days.remove(i) else days.add(i) }, label = { Text(dn) })
                    }
                }
                Text(if (days.isEmpty()) "요일을 고르지 않으면 매일입니다." else "선택한 요일: ${formatDays(days.sorted())}",
                    style = MaterialTheme.typography.bodySmall, color = Color.Gray)
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Switch(repeat, { repeat = it })
                    Text(if (repeat) "  매주 반복" else "  1번만 울림")
                }
                OutlinedTextField(anchorLabel, { anchorLabel = it }, label = { Text("알람 이름 (비우면 템플릿 이름)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                SoundPicker(anchorSound, sounds) { anchorSound = it }
            }

            if (type != "static") {
                HorizontalDivider()
                Text("체인 알람", style = MaterialTheme.typography.titleMedium)
                Text("각 간격은 '바로 앞 알람이 울린 시각'부터 잽니다. 예: 30m, 1h30m, 90s, 1:30:00",
                    style = MaterialTheme.typography.bodySmall, color = Color.Gray)
                steps.forEachIndexed { i, d ->
                    Card {
                        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text("${i + (if (type == "static_chain") 2 else 1)}번째 알람", Modifier.weight(1f), style = MaterialTheme.typography.titleSmall)
                                Switch(d.enabled, { steps[i] = d.copy(enabled = it) })
                                IconButton(onClick = { steps.removeAt(i) }) { Icon(Icons.Default.Delete, "삭제") }
                            }
                            OutlinedTextField(d.duration, { steps[i] = d.copy(duration = it) }, label = { Text("앞 알람으로부터 간격") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                            OutlinedTextField(d.label, { steps[i] = d.copy(label = it) }, label = { Text("알람 이름") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                            SoundPicker(d.sound, sounds) { steps[i] = d.copy(sound = it) }
                        }
                    }
                }
                OutlinedButton(onClick = { steps.add(StepDraft("", "30m", null, true)) }) { Text("+ 체인 알람 추가") }
            }

            HorizontalDivider()
            Text("미루기 기본 시간: ${snooze}분", style = MaterialTheme.typography.titleMedium)
            Slider(value = snooze.toFloat(), onValueChange = { snooze = it.toInt().coerceIn(1, 30) }, valueRange = 1f..30f, steps = 28)

            if (initial == null) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Switch(enableAfterSave, { enableNow = it })
                    Text(if (type == "dynamic_chain") "  저장하고 바로 체인 시작" else "  저장하고 바로 켜기")
                }
            }
            error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            Button(onClick = { save() }, modifier = Modifier.fillMaxWidth()) { Text("저장") }
            if (initial != null) {
                OutlinedButton(onClick = { confirmDelete = true }, modifier = Modifier.fillMaxWidth()) {
                    Text("템플릿 삭제", color = MaterialTheme.colorScheme.error)
                }
            }
            Spacer(Modifier.height(48.dp))
        }
    }

    if (confirmDelete && initial != null) {
        AlertDialog(
            onDismissRequest = { confirmDelete = false },
            title = { Text("삭제할까요?") },
            text = { Text("[${initial.name}]과 안의 알람을 모두 삭제합니다.") },
            confirmButton = {
                TextButton(onClick = {
                    Repo.use(ctx) { s, _ -> s.remove(initial.id); s.save() }
                    AlarmScheduler.reschedule(ctx)
                    Repo.changed()
                    confirmDelete = false
                    onDone()
                }) { Text("삭제") }
            },
            dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text("취소") } },
        )
    }
}

@Composable
fun SoundPicker(selected: String?, sounds: List<String>, onSelect: (String?) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        TextButton(onClick = { open = true }) { Text("알람음: ${selected ?: "기본 알람음"}") }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            DropdownMenuItem(text = { Text("기본 알람음") }, onClick = { onSelect(null); open = false })
            sounds.forEach { s -> DropdownMenuItem(text = { Text(s) }, onClick = { onSelect(s); open = false }) }
            if (sounds.isEmpty()) DropdownMenuItem(text = { Text("(메뉴 > 알람음 추가로 파일을 넣을 수 있습니다)") }, onClick = { open = false }, enabled = false)
        }
    }
}
