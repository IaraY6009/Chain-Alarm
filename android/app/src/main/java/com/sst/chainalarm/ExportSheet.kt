package com.sst.chainalarm

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.sst.chainalarm.core.TYPE_NAMES
import com.sst.chainalarm.core.Template

/** ⋮ > 내보내기: 내보낼 템플릿 고르기(모두 체크된 채로 시작, 0개면 내보내기 비활성). */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ExportSheet(templates: List<Template>, onDismiss: () -> Unit, onExport: (List<String>) -> Unit) {
    val checked = remember { mutableStateListOf<String>().apply { addAll(templates.map { it.id }) } }
    val all = checked.size == templates.size
    ModalBottomSheet(onDismissRequest = onDismiss, containerColor = Color.White) {
        Column(Modifier.padding(horizontal = 20.dp).navigationBarsPadding()) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("내보내기", fontSize = 20.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                TextButton(onClick = {
                    checked.clear()
                    if (!all) checked.addAll(templates.map { it.id })
                }) { Text(if (all) "전체 해제" else "전체 선택") }
            }
            Text("파일로 내보낼 템플릿을 고르세요.", color = G.Sub, fontSize = 13.sp)
            Spacer(Modifier.height(8.dp))
            LazyColumn(Modifier.heightIn(max = 420.dp)) {
                items(templates, key = { it.id }) { t ->
                    Row(
                        Modifier.fillMaxWidth().clickable { if (t.id in checked) checked.remove(t.id) else checked.add(t.id) }
                            .padding(vertical = 12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        CircleCheck(t.id in checked)
                        Spacer(Modifier.width(14.dp))
                        Column {
                            Text(t.name, fontSize = 16.sp, color = G.Text)
                            Text(TYPE_NAMES[t.type] ?: t.type, fontSize = 12.sp, color = G.Sub)
                        }
                    }
                }
            }
            Spacer(Modifier.height(12.dp))
            PillButton(
                "내보내기 (${checked.size})", { onExport(templates.map { it.id }.filter { it in checked }) },
                Modifier.fillMaxWidth(), enabled = checked.isNotEmpty(),
            )
            Spacer(Modifier.height(16.dp))
        }
    }
}
