package com.sst.chainalarm

import android.Manifest
import android.app.AlarmManager
import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.OpenableColumns
import android.provider.Settings
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import com.sst.chainalarm.core.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter

val Primary = Color(0xFF1F4E79)
private val timeFmt = DateTimeFormatter.ofPattern("M/d(E) HH:mm:ss", java.util.Locale.KOREAN)

fun formatTime(t: LocalDateTime): String = t.format(timeFmt)

fun describe(t: Template): String {
    val start = t.anchor?.let { a ->
        "${formatDays(a.days)} %02d:%02d".format(a.hour, a.minute) + if (a.repeat) "" else " (1회)"
    } ?: "켠 순간부터"
    return "${TYPE_NAMES[t.type]} · 시작 $start · 알람 ${t.alarms().size}개"
}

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
        Notifications.ensureChannels(this)
        setContent {
            MaterialTheme(colorScheme = lightColorScheme(primary = Primary)) { App() }
        }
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

@Composable
fun App() {
    var editing by remember { mutableStateOf<Template?>(null) }
    var creating by remember { mutableStateOf(false) }
    if (editing != null || creating) {
        BackHandler { editing = null; creating = false }
        Editor(initial = editing, onDone = { editing = null; creating = false })
    } else {
        ListScreen(onEdit = { editing = it }, onCreate = { creating = true })
    }
}

private fun versionName(ctx: Context): String =
    ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName ?: "0.0.0"

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ListScreen(onEdit: (Template) -> Unit, onCreate: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val changes by Repo.changes.collectAsState()
    val data = remember(changes) {
        Repo.use(ctx) { s, e -> Triple(s.templates.toList(), s.templates.associate { it.id to nextFor(s, it) }, e.nextRingTime()) }
    }
    val (templates, nexts, globalNext) = data
    var menu by remember { mutableStateOf(false) }
    var update by remember { mutableStateOf(Updater.latest) }
    var updating by remember { mutableStateOf<String?>(null) }
    val version = remember { versionName(ctx) }

    LaunchedEffect(Unit) { if (!Updater.autoChecked) update = Updater.check(version) }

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
        uri ?: return@rememberLauncherForActivityResult
        try {
            val text = Repo.use(ctx) { s, _ -> s.exportJson() }
            ctx.contentResolver.openOutputStream(uri, "wt")!!.use { it.write(text.toByteArray()) }
            toast(ctx, "내보냈습니다.")
        } catch (e: Exception) {
            toast(ctx, "내보내기 실패: ${errorText(e)}")
        }
    }
    val soundPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        uri ?: return@rememberLauncherForActivityResult
        scope.launch {
            try {
                // 큰 파일 복사로 화면이 멈추지 않게 백그라운드에서 복사
                val saved = withContext(Dispatchers.IO) {
                    val name = displayName(ctx, uri) ?: "sound"
                    ctx.contentResolver.openInputStream(uri)!!.use { input ->
                        Sounds.add(Repo.use(ctx) { s, _ -> s.soundsDir }, name, input)
                    }
                }
                toast(ctx, "알람음을 추가했습니다: $saved")
            } catch (e: Exception) {
                toast(ctx, "알람음 추가 실패: ${errorText(e)}")
            }
        }
    }
    val notifPerm = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { Repo.changed() }
    val needNotif = Build.VERSION.SDK_INT >= 33 &&
        ContextCompat.checkSelfPermission(ctx, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
    LaunchedEffect(needNotif) { if (needNotif) notifPerm.launch(Manifest.permission.POST_NOTIFICATIONS) }
    val needFsi = Build.VERSION.SDK_INT >= 34 &&
        !ctx.getSystemService(NotificationManager::class.java).canUseFullScreenIntent()
    val needExact = Build.VERSION.SDK_INT >= 31 &&
        !ctx.getSystemService(AlarmManager::class.java).canScheduleExactAlarms()

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Chain Alarm") },
                colors = TopAppBarDefaults.topAppBarColors(containerColor = Primary, titleContentColor = Color.White),
                actions = {
                    IconButton(onClick = { menu = true }) { Icon(Icons.Default.MoreVert, "메뉴", tint = Color.White) }
                    DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                        DropdownMenuItem(text = { Text("가져오기 (JSON)") }, onClick = {
                            menu = false; importer.launch(arrayOf("application/json", "text/plain", "application/octet-stream"))
                        })
                        DropdownMenuItem(text = { Text("내보내기 (JSON)") }, onClick = {
                            menu = false; exporter.launch("chainalarm_${LocalDate.now().toString().replace("-", "")}.json")
                        })
                        DropdownMenuItem(text = { Text("알람음 추가") }, onClick = {
                            menu = false; soundPicker.launch(arrayOf("audio/*"))
                        })
                        DropdownMenuItem(text = { Text("업데이트 확인 (현재 v$version)") }, onClick = {
                            menu = false
                            scope.launch {
                                update = Updater.check(version)
                                if (update == null) toast(ctx, "최신 버전입니다. (또는 확인 실패)")
                            }
                        })
                    }
                },
            )
        },
        floatingActionButton = {
            FloatingActionButton(onClick = onCreate, containerColor = Primary, contentColor = Color.White) {
                Icon(Icons.Default.Add, "템플릿 추가")
            }
        },
    ) { pad ->
        LazyColumn(Modifier.padding(pad).fillMaxSize(), contentPadding = PaddingValues(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            update?.let { rel ->
                item {
                    Banner("새 버전 v${rel.version}이 있습니다.", updating ?: "업데이트") { if (updating == null) doUpdate(rel) }
                }
            }
            if (needNotif) item { Banner("알람 알림을 표시하려면 알림 권한이 필요합니다.", "허용") { notifPerm.launch(Manifest.permission.POST_NOTIFICATIONS) } }
            if (needFsi) item {
                Banner("잠금 화면에 알람 화면을 띄우려면 '전체 화면 알림' 권한이 필요합니다.", "설정") {
                    openSettings(ctx, Settings.ACTION_MANAGE_APP_USE_FULL_SCREEN_INTENT)
                }
            }
            if (needExact) item {
                Banner("정확한 시각에 울리려면 '알람 및 리마인더' 권한이 필요합니다.", "설정") {
                    openSettings(ctx, Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM)
                }
            }
            item {
                Text(
                    "다음 알람: " + (globalNext?.let { formatTime(it) } ?: "없음"),
                    style = MaterialTheme.typography.titleMedium, modifier = Modifier.padding(4.dp),
                )
            }
            if (templates.isEmpty()) item {
                Text("+ 버튼으로 템플릿을 추가하세요.", Modifier.padding(16.dp), color = Color.Gray)
            }
            items(templates, key = { it.id }) { t ->
                Card(Modifier.fillMaxWidth().clickable { onEdit(t) }) {
                    Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(t.name, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                            Text(describe(t), style = MaterialTheme.typography.bodySmall)
                            nexts[t.id]?.let { Text("다음: ${formatTime(it)}", style = MaterialTheme.typography.bodySmall, color = Primary) }
                        }
                        Switch(checked = t.enabled, onCheckedChange = { on ->
                            Repo.use(ctx) { _, e -> e.setEnabled(t.id, on) }
                            AlarmScheduler.reschedule(ctx)
                            Repo.changed()
                            if (on && t.type == "dynamic_chain") toast(ctx, "[${t.name}] 지금부터 체인을 시작합니다.")
                        })
                    }
                }
            }
        }
    }
}

@Composable
fun Banner(text: String, action: String, onClick: () -> Unit) {
    Card(colors = CardDefaults.cardColors(containerColor = Color(0xFFFFF3CD))) {
        Row(Modifier.padding(12.dp).fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(text, Modifier.weight(1f))
            TextButton(onClick = onClick) { Text(action) }
        }
    }
}

fun displayName(ctx: Context, uri: Uri): String? =
    ctx.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
        if (c.moveToFirst()) c.getString(0) else null
    }
