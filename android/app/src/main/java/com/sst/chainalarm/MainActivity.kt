package com.sst.chainalarm

import android.Manifest
import android.app.AlarmManager
import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color as AColor
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.OpenableColumns
import android.provider.Settings
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Menu
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import com.sst.chainalarm.core.*
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import sh.calvin.reorderable.ReorderableItem
import sh.calvin.reorderable.rememberReorderableLazyListState
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter

val Primary = G.Accent
private val timeFmt = DateTimeFormatter.ofPattern("M/d(E) HH:mm:ss", java.util.Locale.KOREAN)

fun formatTime(t: LocalDateTime): String = t.format(timeFmt)

/** 목록 줄 아래 작은 글씨: '다음 12/22(화) 오전 7:30'. */
fun shortNext(t: LocalDateTime): String =
    ampm(t.hour, t.minute).let { (a, hm) -> "다음 ${t.monthValue}/${t.dayOfMonth}(${DAY_NAMES[t.dayOfWeek.value - 1]}) $a $hm" }

/** 템플릿의 다음 알람 시각. */
fun nextFor(s: Store, t: Template, now: LocalDateTime = LocalDateTime.now()): LocalDateTime? {
    val base = s.state.bases[t.id]?.let { fromEpoch(it) }
    val chain = ringsBetween(t, base, now, now.plusDays(8).plusSeconds(chainLength(t).toLong())).firstOrNull()?.time
    val snooze = s.state.snoozes.filter { it.templateId == t.id }.minOfOrNull { it.due }?.let { fromEpoch(it) }
    return listOfNotNull(chain, snooze).minOrNull()
}

fun toast(ctx: Context, msg: String) = Toast.makeText(ctx, msg, Toast.LENGTH_LONG).show()

fun errorText(e: Throwable): String = e.message ?: e.javaClass.simpleName

/** 설정 화면 열기(제조사에 따라 해당 화면이 없을 수 있어 앱 정보 화면으로 대체). */
fun openSettings(ctx: Context, action: String) {
    val pkg = Uri.parse("package:${ctx.packageName}")
    try {
        ctx.startActivity(Intent(action, pkg))
    } catch (_: Exception) {
        try {
            ctx.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, pkg))
        } catch (_: Exception) {
            toast(ctx, "설정 화면을 열 수 없습니다. 설정 > 앱 > Chain Alarm에서 직접 허용해 주세요.")
        }
    }
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // 밝은 그라데이션 배경 위에 상태 표시줄 아이콘이 보이도록 어두운 아이콘으로
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.light(AColor.TRANSPARENT, AColor.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.light(AColor.TRANSPARENT, AColor.TRANSPARENT),
        )
        Notifications.ensureChannels(this)
        setContent { GalaxyTheme { App() } }
    }

    override fun onResume() {
        super.onResume()
        AlarmScheduler.process(this)
        // 알림을 지웠거나 권한이 없어도, 앱을 열면 울리는 알람에 응답할 수 있게 한다
        if (Repo.use(this) { _, e -> e.pending() }.isNotEmpty()) {
            startActivity(Intent(this, RingActivity::class.java))
        }
    }
}

/** 화면 상태: 목록 / 편집(null = 새 템플릿) / 알람음 관리. */
sealed interface Screen {
    data object Home : Screen
    data class Edit(val template: Template?) : Screen
    data object Sounds : Screen
    data object Tutorial : Screen
}

@Composable
fun App() {
    val ctx = LocalContext.current
    // 처음 실행(또는 v1.2로 처음 업데이트)하면 사용 설명을 한 번 보여 준다
    var screen by remember { mutableStateOf(if (tutorialShown(ctx)) Screen.Home else Screen.Tutorial) }
    val home = { screen = Screen.Home }
    when (val s = screen) {
        Screen.Home -> ListScreen(
            onEdit = { screen = Screen.Edit(it) }, onCreate = { screen = Screen.Edit(null) },
            onSounds = { screen = Screen.Sounds }, onTutorial = { screen = Screen.Tutorial },
        )
        is Screen.Edit -> {
            BackHandler { home() }
            Editor(initial = s.template, onDone = home)
        }
        Screen.Sounds -> SoundScreen(SoundMode.Manage, onBack = home)
        Screen.Tutorial -> Tutorial(onDone = {
            markTutorialShown(ctx)
            home()
        })
    }
}

private fun versionName(ctx: Context): String =
    ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName ?: "0.0.0"

private data class ListData(val templates: List<Template>, val nexts: Map<String, LocalDateTime?>, val next: LocalDateTime?)

@OptIn(ExperimentalMaterial3Api::class, ExperimentalFoundationApi::class)
@Composable
fun ListScreen(onEdit: (Template) -> Unit, onCreate: () -> Unit, onSounds: () -> Unit, onTutorial: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val haptic = LocalHapticFeedback.current
    val changes by Repo.changes.collectAsState()
    var tick by remember { mutableIntStateOf(0) }
    LaunchedEffect(Unit) {
        while (true) {
            delay(30_000) // 머리말의 "N분 후에 알람"을 맞춘다(화면이 보일 때만 돈다)
            tick++
        }
    }
    val data = remember(changes, tick) {
        Repo.use(ctx) { s, e -> ListData(s.templates.toList(), s.templates.associate { it.id to nextFor(s, it) }, e.nextRingTime()) }
    }
    val templates = data.templates
    var order by remember(templates) { mutableStateOf(templates) }
    var selecting by rememberSaveable { mutableStateOf(false) }
    val selected = remember { mutableStateListOf<String>() }
    LaunchedEffect(templates) {
        val ids = templates.map { it.id }.toSet()
        selected.retainAll { it in ids }
        if (templates.isEmpty()) selecting = false
    }
    var confirmDelete by remember { mutableStateOf(false) }
    var exportSheet by remember { mutableStateOf(false) }
    var exportIds by rememberSaveable { mutableStateOf<ArrayList<String>?>(null) }
    var about by remember { mutableStateOf(false) }
    var menu by remember { mutableStateOf(false) }
    var update by remember { mutableStateOf(Updater.latest) }
    var updating by remember { mutableStateOf<String?>(null) }
    val version = remember { versionName(ctx) }

    LaunchedEffect(Unit) { if (!Updater.autoChecked) update = Updater.check(version) }
    BackHandler(enabled = selecting) {
        selecting = false
        selected.clear()
    }

    fun doUpdate(rel: Updater.Release) = scope.launch {
        updating = "내려받는 중..."
        try {
            val apk = Updater.download(ctx, rel)
            updating = null
            if (!Updater.install(ctx, apk)) toast(ctx, "'이 출처의 앱 설치 허용'을 켠 뒤 다시 업데이트를 눌러 주세요.")
        } catch (e: Exception) {
            updating = null
            toast(ctx, "업데이트 실패: ${errorText(e)}")
        }
    }

    val importer = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        uri ?: return@rememberLauncherForActivityResult
        try {
            val text = ctx.contentResolver.openInputStream(uri)!!.bufferedReader().use { it.readText() }
            val n = Repo.use(ctx) { s, _ -> s.importJson(text).also { s.save() } }
            Repo.changed()
            toast(ctx, "${n}개를 가져왔습니다. 꺼진 상태로 추가되었으니 스위치로 켜 주세요.")
        } catch (e: Exception) {
            toast(ctx, "가져오기 실패: ${errorText(e)}")
        }
    }
    val exporter = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { uri ->
        val ids = exportIds
        exportIds = null
        uri ?: return@rememberLauncherForActivityResult
        try {
            val text = Repo.use(ctx) { s, _ -> s.exportJson(ids) }
            ctx.contentResolver.openOutputStream(uri, "wt")!!.use { it.write(text.toByteArray()) }
            toast(ctx, "${ids?.size ?: templates.size}개를 내보냈습니다.")
        } catch (e: Exception) {
            toast(ctx, "내보내기 실패: ${errorText(e)}")
        }
    }
    fun export(ids: List<String>) {
        exportIds = ArrayList(ids)
        exporter.launch("chainalarm_${LocalDate.now().toString().replace("-", "")}.json")
    }
    fun toggle(t: Template, on: Boolean) {
        Repo.use(ctx) { _, e -> e.setEnabled(t.id, on) }
        AlarmScheduler.reschedule(ctx)
        Repo.changed()
        if (on && t.type == "dynamic_chain") toast(ctx, "[${t.name}] 지금부터 체인을 시작합니다.")
    }
    fun select(id: String) {
        if (id in selected) selected.remove(id) else selected.add(id)
    }

    val notifPerm = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { Repo.changed() }
    val needNotif = Build.VERSION.SDK_INT >= 33 &&
        ContextCompat.checkSelfPermission(ctx, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
    LaunchedEffect(needNotif) { if (needNotif) notifPerm.launch(Manifest.permission.POST_NOTIFICATIONS) }
    val needFsi = Build.VERSION.SDK_INT >= 34 &&
        !ctx.getSystemService(NotificationManager::class.java).canUseFullScreenIntent()
    val needExact = Build.VERSION.SDK_INT >= 31 &&
        !ctx.getSystemService(AlarmManager::class.java).canScheduleExactAlarms()

    val listState = rememberLazyListState()
    val reorder = rememberReorderableLazyListState(listState) { from, to ->
        val i = order.indexOfFirst { it.id == from.key }
        val j = order.indexOfFirst { it.id == to.key }
        if (i >= 0 && j >= 0) order = order.toMutableList().apply { add(j, removeAt(i)) }
        haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
    }
    val collapsed by remember { derivedStateOf { listState.firstVisibleItemIndex > 0 } }

    GalaxyBackground {
        Column(Modifier.fillMaxSize()) {
            // 위 막대: 평소엔 (스크롤하면 "알람") + ⋮, 선택 모드에선 "N개 선택됨" + 전체
            Row(
                Modifier.fillMaxWidth().statusBarsPadding().height(56.dp).padding(horizontal = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                if (selecting) {
                    val all = order.isNotEmpty() && selected.size == order.size
                    Column(
                        Modifier.clickable {
                            selected.clear()
                            if (!all) selected.addAll(order.map { it.id })
                        }.padding(horizontal = 12.dp, vertical = 4.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        CircleCheck(all, size = 22.dp)
                        Text("전체", fontSize = 11.sp, color = G.Sub)
                    }
                    Text(
                        if (selected.isEmpty()) "항목 선택" else "${selected.size}개 선택됨",
                        fontSize = 20.sp, fontWeight = FontWeight.Bold, color = G.Text, modifier = Modifier.weight(1f),
                    )
                } else {
                    Text(
                        if (collapsed) "알람" else "", fontSize = 20.sp, fontWeight = FontWeight.Bold, color = G.Text,
                        modifier = Modifier.weight(1f).padding(start = 12.dp),
                    )
                    IconButton(onClick = onCreate) { Icon(Icons.Default.Add, "템플릿 추가", tint = G.Text) }
                    Box {
                        IconButton(onClick = { menu = true }) { Icon(Icons.Default.MoreVert, "메뉴", tint = G.Text) }
                        DropdownMenu(expanded = menu, onDismissRequest = { menu = false }, containerColor = Color.White) {
                            DropdownMenuItem(text = { Text("가져오기") }, onClick = {
                                menu = false; importer.launch(arrayOf("application/json", "text/plain", "application/octet-stream"))
                            })
                            DropdownMenuItem(text = { Text("내보내기") }, onClick = {
                                menu = false
                                if (templates.isEmpty()) toast(ctx, "내보낼 템플릿이 없습니다.") else exportSheet = true
                            })
                            if (templates.isNotEmpty()) DropdownMenuItem(text = { Text("편집(선택·순서 변경)") }, onClick = {
                                menu = false; selecting = true
                            })
                            DropdownMenuItem(text = { Text("알람음 관리") }, onClick = { menu = false; onSounds() })
                            DropdownMenuItem(text = { Text("사용 설명 보기") }, onClick = { menu = false; onTutorial() })
                            DropdownMenuItem(text = { Text("업데이트 확인 (현재 v$version)") }, onClick = {
                                menu = false
                                scope.launch {
                                    update = Updater.check(version)
                                    if (update == null) toast(ctx, "최신 버전입니다. (또는 확인 실패)")
                                }
                            })
                            DropdownMenuItem(text = { Text("정보") }, onClick = { menu = false; about = true })
                        }
                    }
                }
            }

            LazyColumn(
                Modifier.weight(1f).fillMaxWidth(), state = listState,
                contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = if (selecting) 16.dp else 32.dp),
            ) {
                item(key = "header") {
                    val now = remember(tick, changes) { LocalDateTime.now() }
                    Column(
                        Modifier.fillMaxWidth().padding(top = 40.dp, bottom = 36.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        Text(
                            remainingText(now, data.next), fontSize = 26.sp, fontWeight = FontWeight.Bold,
                            color = G.Text, textAlign = TextAlign.Center,
                        )
                        data.next?.let {
                            Spacer(Modifier.height(6.dp))
                            Text(formatWhen(it), fontSize = 14.sp, color = G.Sub)
                        }
                    }
                }
                update?.let { rel ->
                    item(key = "b-update") {
                        Banner("새 버전 v${rel.version}이 있습니다.", updating ?: "업데이트") { if (updating == null) doUpdate(rel) }
                    }
                }
                if (needNotif) item(key = "b-notif") {
                    Banner("알람 알림을 표시하려면 알림 권한이 필요합니다.", "허용") { notifPerm.launch(Manifest.permission.POST_NOTIFICATIONS) }
                }
                if (needFsi) item(key = "b-fsi") {
                    Banner("잠금 화면에 알람 화면을 띄우려면 '전체 화면 알림' 권한이 필요합니다.", "설정") {
                        openSettings(ctx, Settings.ACTION_MANAGE_APP_USE_FULL_SCREEN_INTENT)
                    }
                }
                if (needExact) item(key = "b-exact") {
                    Banner("정확한 시각에 울리려면 '알람 및 리마인더' 권한이 필요합니다.", "설정") {
                        openSettings(ctx, Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM)
                    }
                }
                if (order.isEmpty()) item(key = "empty") {
                    GalaxyCard {
                        Text(
                            "아직 알람이 없습니다.\n위의 + 단추로 템플릿을 추가하세요.", color = G.Sub, fontSize = 15.sp,
                            textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth().padding(28.dp),
                        )
                    }
                }
                itemsIndexed(order, key = { _, t -> t.id }) { i, t ->
                    ReorderableItem(reorder, key = t.id) { dragging ->
                        val lift by animateDpAsState(if (dragging) 10.dp else 0.dp, label = "lift")
                        val pos = if (dragging) Seg.Single else Seg.of(i, order.size)
                        CardSegment(pos, Modifier.shadow(lift, segShape(pos))) {
                            TemplateRow(
                                t, data.nexts[t.id], selecting, t.id in selected,
                                onClick = { if (selecting) select(t.id) else onEdit(t) },
                                onLongClick = {
                                    haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                                    if (!selecting) {
                                        selecting = true
                                        selected.clear()
                                    }
                                    select(t.id)
                                },
                                onToggle = { toggle(t, it) },
                                handle = Modifier.draggableHandle(
                                    onDragStarted = { haptic.performHapticFeedback(HapticFeedbackType.LongPress) },
                                    onDragStopped = {
                                        val at = order.indexOfFirst { it.id == t.id }
                                        if (at >= 0) {
                                            Repo.use(ctx) { s, _ ->
                                                s.move(t.id, at)
                                                s.save()
                                            }
                                            Repo.changed()
                                        }
                                    },
                                ),
                            )
                        }
                    }
                }
            }

            if (selecting) {
                Row(
                    Modifier.fillMaxWidth().background(Color.White).navigationBarsPadding().height(64.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    BarAction(Icons.Default.Share, "내보내기", selected.isNotEmpty(), Modifier.weight(1f)) {
                        export(order.map { it.id }.filter { it in selected })
                    }
                    BarAction(Icons.Default.Delete, "삭제", selected.isNotEmpty(), Modifier.weight(1f)) { confirmDelete = true }
                }
            }
        }
    }

    if (exportSheet) ExportSheet(templates, onDismiss = { exportSheet = false }) { ids ->
        exportSheet = false
        export(ids)
    }
    if (confirmDelete) AlertDialog(
        onDismissRequest = { confirmDelete = false },
        containerColor = Color.White,
        title = { Text("템플릿 삭제") },
        text = { Text("${selected.size}개 템플릿을 삭제할까요? 안의 알람도 모두 삭제됩니다.") },
        confirmButton = {
            TextButton(onClick = {
                val ids = selected.toList()
                Repo.use(ctx) { s, _ ->
                    ids.forEach { s.remove(it) }
                    s.save()
                }
                AlarmScheduler.reschedule(ctx)
                Repo.changed()
                confirmDelete = false
                selecting = false
                selected.clear()
                toast(ctx, "${ids.size}개를 삭제했습니다.")
            }) { Text("삭제", color = G.Error) }
        },
        dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text("취소") } },
    )
    if (about) AlertDialog(
        onDismissRequest = { about = false },
        containerColor = Color.White,
        title = { Text("정보") },
        text = { Text("Chain Alarm v$version\n\n팀 SST") },
        confirmButton = { TextButton(onClick = { about = false }) { Text("확인") } },
    )
}

@Composable
private fun BarAction(icon: androidx.compose.ui.graphics.vector.ImageVector, text: String, enabled: Boolean, modifier: Modifier, onClick: () -> Unit) {
    val color = if (enabled) G.Text else G.Off
    Column(
        modifier.fillMaxHeight().clickable(enabled = enabled, onClick = onClick),
        horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center,
    ) {
        Icon(icon, null, tint = color)
        Text(text, fontSize = 12.sp, color = color)
    }
}

/** 템플릿 한 줄: 이름·종류, 큰 시각, 요일(또는 날짜/총 길이), 다음 알람, 오른쪽 스위치(선택 모드는 체크 + ≡ 손잡이). */
@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun TemplateRow(
    t: Template, next: LocalDateTime?, selecting: Boolean, checked: Boolean,
    onClick: () -> Unit, onLongClick: () -> Unit, onToggle: (Boolean) -> Unit, handle: Modifier,
) {
    val on = t.enabled
    val main = if (on) G.Text else G.Off
    Row(
        Modifier.fillMaxWidth().combinedClickable(onClick = onClick, onLongClick = onLongClick)
            .padding(start = 20.dp, end = 12.dp, top = 14.dp, bottom = 14.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(t.name, fontSize = 14.sp, fontWeight = FontWeight.Bold, color = main, maxLines = 1, modifier = Modifier.weight(1f, fill = false))
                Spacer(Modifier.width(6.dp))
                val n = t.alarms().size
                Text(
                    (TYPE_NAMES[t.type] ?: t.type) + if (t.type != "static") " · 알람 ${n}개" else "",
                    fontSize = 12.sp, color = G.Sub, maxLines = 1,
                )
            }
            val a = t.anchor
            if (a == null) {
                Text("켠 순간부터", fontSize = 24.sp, fontWeight = FontWeight.Bold, color = main)
                Text("총 ${formatDuration(chainLength(t))}", fontSize = 13.sp, color = G.Sub)
            } else {
                BigTime(a.hour, a.minute, main)
                if (a.repeat) DayLetters(a.days, on)
                else Text("1회 · ${formatDate(next ?: firstOccurrenceAfter(a, LocalDateTime.now()))}", fontSize = 13.sp, color = G.Sub)
            }
            if (on && next != null && t.type != "static") {
                Spacer(Modifier.height(2.dp))
                Text(shortNext(next), fontSize = 12.sp, color = G.Accent)
            }
        }
        if (selecting) {
            CircleCheck(checked)
            Box(handle.padding(start = 8.dp).size(44.dp), contentAlignment = Alignment.Center) {
                Icon(Icons.Default.Menu, "끌어서 순서 바꾸기", tint = G.Sub)
            }
        } else {
            GalaxySwitch(on, onToggle)
        }
    }
}

@Composable
fun Banner(text: String, action: String, onClick: () -> Unit) {
    GalaxyCard(Modifier.padding(bottom = 12.dp), color = G.Banner) {
        Row(Modifier.padding(start = 20.dp, end = 8.dp, top = 6.dp, bottom = 6.dp).fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(text, Modifier.weight(1f), fontSize = 14.sp, color = G.Text)
            TextButton(onClick = onClick) { Text(action, fontWeight = FontWeight.Bold) }
        }
    }
}

fun displayName(ctx: Context, uri: Uri): String? =
    ctx.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
        if (c.moveToFirst()) c.getString(0) else null
    }
