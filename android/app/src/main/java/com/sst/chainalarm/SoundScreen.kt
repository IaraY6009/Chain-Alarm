package com.sst.chainalarm

import android.content.Context
import android.media.AudioAttributes
import android.media.MediaPlayer
import android.media.RingtoneManager
import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Menu
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.sst.chainalarm.core.SoundLib
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import sh.calvin.reorderable.ReorderableItem
import sh.calvin.reorderable.rememberReorderableLazyListState

/** 알람음 화면의 두 가지 쓰임: 편집 화면에서 고르기 / ⋮ 메뉴의 관리. */
sealed interface SoundMode {
    data class Pick(val selected: String?, val onPick: (String?) -> Unit) : SoundMode
    data object Manage : SoundMode
}

fun soundDisplay(name: String?): String = name ?: "기본 알람음"

/** 미리 듣기: 한 번만 재생, 다시 누르거나 화면을 나가면 멈춘다. */
private class Preview(private val ctx: Context) {
    private var player: MediaPlayer? = null
    var playing by mutableStateOf<String?>(null) // 재생 중인 소리 이름(기본음은 "")
        private set

    fun toggle(name: String?) {
        val key = name ?: ""
        val again = playing == key
        stop()
        if (again) return
        val attrs = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM)
            .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build()
        val dir = Repo.use(ctx) { s, _ -> s.soundsDir }
        val sources = if (name != null) listOfNotNull(Sounds.resolve(dir, name)?.let { Uri.fromFile(it) })
        else listOfNotNull(
            try {
                RingtoneManager.getActualDefaultRingtoneUri(ctx, RingtoneManager.TYPE_ALARM)
                    ?: RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM)
            } catch (_: Exception) {
                null
            },
            Uri.fromFile(Sounds.ensureDefault(dir)),
        )
        for (src in sources) {
            try {
                player = MediaPlayer().apply {
                    setAudioAttributes(attrs)
                    setDataSource(ctx, src)
                    setOnCompletionListener { stop() }
                    prepare()
                    start()
                }
                playing = key
                return
            } catch (_: Exception) {
                player?.release()
                player = null
            }
        }
        toast(ctx, "알람음을 재생할 수 없습니다.")
    }

    fun stop() {
        player?.release()
        player = null
        playing = null
    }
}

/**
 * 알람음 목록(스크롤). 기본 알람음은 맨 위 고정.
 * [편집]: 줄마다 ≡ 끌기(순서 저장), 이름 바꾸기, 삭제. onRenamed는 이름이 바뀌거나(새 이름) 지워졌을 때(null) 불린다.
 */
@Composable
fun SoundScreen(mode: SoundMode, onBack: () -> Unit, onRenamed: (old: String, new: String?) -> Unit = { _, _ -> }) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val preview = remember { Preview(ctx) }
    DisposableEffect(Unit) { onDispose { preview.stop() } }
    var version by remember { mutableIntStateOf(0) }
    val saved = remember(version) { Repo.use(ctx) { s, _ -> SoundLib.ordered(s) } }
    var names by remember(saved) { mutableStateOf(saved) }
    val uses = remember(version) { Repo.use(ctx) { s, _ -> saved.associateWith { SoundLib.uses(s, it) } } }
    val pick = mode as? SoundMode.Pick
    var sel by remember { mutableStateOf(pick?.selected) }
    var editing by remember { mutableStateOf(false) }
    var renaming by remember { mutableStateOf<String?>(null) }
    var deleting by remember { mutableStateOf<String?>(null) }

    fun close() {
        preview.stop()
        pick?.onPick?.invoke(sel)
        onBack()
    }
    BackHandler { if (editing) editing = false else close() }

    fun changed(old: String, new: String?) {
        if (sel == old) sel = new
        onRenamed(old, new)
        version++
        Repo.changed()
    }

    val adder = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        uri ?: return@rememberLauncherForActivityResult
        scope.launch {
            try {
                val added = withContext(Dispatchers.IO) {
                    val name = displayName(ctx, uri) ?: "sound"
                    // 복사는 잠금 밖에서(큰 파일이어도 알람 처리가 기다리지 않게), 잠금 안에서는 이름만 붙인다
                    val dir = Repo.use(ctx) { s, _ -> s.soundsDir }
                    val staged = ctx.contentResolver.openInputStream(uri)!!.use { input -> SoundLib.stage(dir, input) }
                    try {
                        Repo.use(ctx) { s, _ -> SoundLib.add(s, name, staged) }
                    } finally {
                        staged.delete()  // 이미 옮겨졌으면 아무 일도 없다
                    }
                }
                if (pick != null) sel = added
                version++
                toast(ctx, "알람음을 추가했습니다: $added")
            } catch (e: Exception) {
                toast(ctx, "알람음 추가 실패: ${errorText(e)}")
            }
        }
    }

    val listState = rememberLazyListState()
    val reorder = rememberReorderableLazyListState(listState) { from, to ->
        val i = names.indexOf(from.key)
        val j = names.indexOf(to.key)
        if (i >= 0 && j >= 0) names = names.toMutableList().apply { add(j, removeAt(i)) }
    }

    GalaxyBackground {
        Column(Modifier.fillMaxSize()) {
            Row(
                Modifier.fillMaxWidth().statusBarsPadding().height(56.dp).padding(horizontal = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                IconButton(onClick = { if (editing) editing = false else close() }) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, "뒤로", tint = G.Text)
                }
                Text("알람음", fontSize = 20.sp, fontWeight = FontWeight.Bold, color = G.Text, modifier = Modifier.weight(1f))
                if (!editing) IconButton(onClick = { adder.launch(arrayOf("audio/*")) }) { Icon(Icons.Default.Add, "알람음 추가", tint = G.Text) }
                if (names.isNotEmpty()) TextButton(onClick = { preview.stop(); editing = !editing }) {
                    Text(if (editing) "완료" else "편집", fontSize = 16.sp, fontWeight = FontWeight.Bold)
                }
            }
            LazyColumn(Modifier.weight(1f).fillMaxWidth(), state = listState, contentPadding = PaddingValues(16.dp)) {
                item(key = "\u0000default") {
                    CardSegment(Seg.of(0, names.size + 1)) {
                        SoundRow(null, pick != null && !editing, sel == null, preview, editing, Modifier, null, {}, {}) {
                            if (!editing) sel = null
                        }
                    }
                }
                itemsIndexed(names, key = { _, n -> n }) { i, n ->
                    ReorderableItem(reorder, key = n, enabled = editing) { dragging ->
                        val pos = if (dragging) Seg.Single else Seg.of(i + 1, names.size + 1)
                        CardSegment(pos, Modifier.then(if (dragging) Modifier.background(Color.Transparent) else Modifier)) {
                            SoundRow(
                                n, pick != null && !editing, sel == n, preview, editing,
                                Modifier.draggableHandle(onDragStopped = {
                                    val from = saved.indexOf(n)
                                    val to = names.indexOf(n)
                                    if (from >= 0 && to >= 0 && from != to) {
                                        try {
                                            Repo.use(ctx) { s, _ -> SoundLib.move(s, n, to - from) }
                                        } catch (e: IllegalArgumentException) {
                                            toast(ctx, errorText(e))
                                        }
                                        version++
                                    }
                                }),
                                uses[n], { renaming = n }, { deleting = n },
                            ) { if (!editing) sel = n }
                        }
                    }
                }
                if (names.isEmpty()) item(key = "hint") {
                    Text(
                        "위의 + 단추로 휴대폰에 있는 소리 파일을 알람음으로 추가할 수 있습니다.", color = G.Sub, fontSize = 13.sp,
                        modifier = Modifier.padding(top = 16.dp, start = 8.dp, end = 8.dp),
                    )
                }
            }
            if (pick != null && !editing) {
                PillButton("확인", { close() }, Modifier.fillMaxWidth().navigationBarsPadding().padding(16.dp))
            }
        }
    }

    renaming?.let { old ->
        var stem by remember(old) { mutableStateOf(old.substringBeforeLast('.', old)) }
        var err by remember(old) { mutableStateOf<String?>(null) }
        AlertDialog(
            onDismissRequest = { renaming = null }, containerColor = Color.White,
            title = { Text("이름 바꾸기") },
            text = {
                Column {
                    OutlinedTextField(stem, { stem = it; err = null }, singleLine = true, shape = RoundedCornerShape(14.dp),
                        suffix = { if ('.' in old) Text("." + old.substringAfterLast('.'), color = G.Sub) })
                    Text("이 알람음을 쓰는 알람의 설정도 함께 바뀝니다.", fontSize = 12.sp, color = G.Sub, modifier = Modifier.padding(top = 6.dp))
                    err?.let { Text(it, color = G.Error, fontSize = 13.sp, modifier = Modifier.padding(top = 6.dp)) }
                }
            },
            confirmButton = {
                TextButton(onClick = {
                    try {
                        preview.stop()
                        val new = Repo.use(ctx) { s, _ -> SoundLib.rename(s, old, stem) }
                        renaming = null
                        if (new != old) changed(old, new)
                    } catch (e: IllegalArgumentException) {
                        err = e.message
                    }
                }) { Text("바꾸기") }
            },
            dismissButton = { TextButton(onClick = { renaming = null }) { Text("취소") } },
        )
    }
    deleting?.let { name ->
        val n = uses[name] ?: 0
        AlertDialog(
            onDismissRequest = { deleting = null }, containerColor = Color.White,
            title = { Text("알람음 삭제") },
            text = { Text(if (n > 0) "이 알람음을 쓰는 알람 ${n}개는 기본 알람음으로 바뀝니다. 삭제할까요?" else "[$name]을 삭제할까요?") },
            confirmButton = {
                TextButton(onClick = {
                    deleting = null
                    try {
                        preview.stop()
                        Repo.use(ctx) { s, _ -> SoundLib.delete(s, name) }
                        changed(name, null)
                    } catch (e: IllegalArgumentException) {
                        toast(ctx, errorText(e))
                    }
                }) { Text("삭제", color = G.Error) }
            },
            dismissButton = { TextButton(onClick = { deleting = null }) { Text("취소") } },
        )
    }
}

@Composable
private fun SoundRow(
    name: String?, radio: Boolean, selected: Boolean, preview: Preview, editing: Boolean, handle: Modifier,
    uses: Int?, onRename: () -> Unit, onDelete: () -> Unit, onClick: () -> Unit,
) {
    Row(
        Modifier.fillMaxWidth().clickable(onClick = onClick).padding(start = 16.dp, end = 8.dp, top = 6.dp, bottom = 6.dp).heightIn(min = 52.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (editing && name != null) {
            Box(handle.size(40.dp), contentAlignment = Alignment.Center) { Icon(Icons.Default.Menu, "끌어서 순서 바꾸기", tint = G.Sub) }
            Spacer(Modifier.width(4.dp))
        } else if (radio) {
            RadioButton(selected, onClick, colors = RadioButtonDefaults.colors(selectedColor = G.Accent))
            Spacer(Modifier.width(4.dp))
        }
        Column(Modifier.weight(1f)) {
            Text(soundDisplay(name), fontSize = 16.sp, color = if (editing && name == null) G.Off else G.Text, maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (name != null && uses != null && uses > 0) Text("알람 ${uses}개에서 사용 중", fontSize = 12.sp, color = G.Sub)
        }
        if (editing) {
            if (name != null) {
                IconButton(onClick = onRename) { Icon(Icons.Default.Edit, "이름 바꾸기", tint = G.Sub) }
                IconButton(onClick = onDelete) { Icon(Icons.Default.Delete, "삭제", tint = G.Error) }
            }
        } else {
            val playing = preview.playing == (name ?: "")
            IconButton(onClick = { preview.toggle(name) }) {
                Box(
                    Modifier.size(34.dp).clip(CircleShape).background(if (playing) G.Accent else G.Plain),
                    contentAlignment = Alignment.Center,
                ) {
                    if (playing) Box(Modifier.size(11.dp).background(Color.White))
                    else Icon(Icons.Default.PlayArrow, "미리 듣기", tint = G.Accent, modifier = Modifier.size(22.dp))
                }
            }
        }
    }
}
