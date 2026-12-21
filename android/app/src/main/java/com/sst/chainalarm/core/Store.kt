package com.sst.chainalarm.core

import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

const val SCHEMA = 1
const val LOG_MAX = 200

data class Snooze(val templateId: String, val index: Int, val due: Double)
data class LogEntry(val templateId: String, val index: Int, val at: Double, val action: String)

/** 울렸지만 아직 응답(완료/미루기)하지 않은 알람. 프로세스가 죽어도 남도록 저장한다. */
data class PendingRing(val templateId: String, val index: Int, val time: Double)

class State(
    val bases: MutableMap<String, Double> = mutableMapOf(),
    val snoozes: MutableList<Snooze> = mutableListOf(),
    var lastSeen: Double? = null,
    val log: MutableList<LogEntry> = mutableListOf(),
    val pending: MutableList<PendingRing> = mutableListOf(),
) {
    fun toJson(): JSONObject = JSONObject()
        .put("bases", JSONObject().also { o -> bases.forEach { (k, v) -> o.put(k, v) } })
        .put("snoozes", JSONArray(snoozes.map {
            JSONObject().put("template_id", it.templateId).put("index", it.index).put("due", it.due)
        }))
        .put("last_seen", lastSeen ?: JSONObject.NULL)
        .put("log", JSONArray(log.map {
            JSONObject().put("template_id", it.templateId).put("index", it.index)
                .put("at", it.at).put("action", it.action)
        }))
        .put("pending", JSONArray(pending.map {
            JSONObject().put("template_id", it.templateId).put("index", it.index).put("time", it.time)
        }))

    companion object {
        private fun num(v: Any?): Double {
            if (v !is Number) throw IllegalArgumentException("숫자가 아닙니다")
            return v.toDouble()
        }

        fun fromJson(o: JSONObject): State {
            val st = State()
            o.optJSONObject("bases")?.let { b -> b.keys().forEach { st.bases[it] = num(b.get(it)) } }
                ?: require(!o.has("bases")) { "bases 형식 오류" }
            o.optJSONArray("snoozes")?.let { a ->
                for (i in 0 until a.length()) {
                    val s = a.get(i) as? JSONObject ?: throw IllegalArgumentException("snooze 형식 오류")
                    val tid = s.get("template_id") as? String ?: throw IllegalArgumentException("snooze 형식 오류")
                    val idx = s.get("index") as? Int ?: throw IllegalArgumentException("snooze 형식 오류")
                    st.snoozes.add(Snooze(tid, idx, num(s.get("due"))))
                }
            } ?: require(!o.has("snoozes")) { "snoozes 형식 오류" }
            if (o.has("last_seen") && !o.isNull("last_seen")) st.lastSeen = num(o.get("last_seen"))
            o.optJSONArray("pending")?.let { a ->
                for (i in 0 until a.length()) {
                    val p = a.get(i) as? JSONObject ?: throw IllegalArgumentException("pending 형식 오류")
                    val tid = p.get("template_id") as? String ?: throw IllegalArgumentException("pending 형식 오류")
                    val idx = p.get("index") as? Int ?: throw IllegalArgumentException("pending 형식 오류")
                    st.pending.add(PendingRing(tid, idx, num(p.get("time"))))
                }
            }
            o.optJSONArray("log")?.let { a ->
                for (i in 0 until a.length()) {
                    val e = a.optJSONObject(i) ?: continue
                    st.log.add(LogEntry(e.optString("template_id"), e.optInt("index"), e.optDouble("at"), e.optString("action")))
                }
            }
            return st
        }
    }
}

/** UTF-8 BOM(메모장 등이 붙임)을 뗀 JSON 객체. 너무 깊은 중첩도 형식 오류로 처리한다. */
fun parseJsonObject(text: String): JSONObject = try {
    JSONObject(text.removePrefix("\uFEFF"))
} catch (e: Exception) {
    throw IllegalArgumentException("JSON 파일을 읽을 수 없습니다.")
} catch (e: StackOverflowError) {
    throw IllegalArgumentException("파일 구조가 너무 깊어 읽을 수 없습니다.")
}

fun parseTemplates(text: String): List<Template> {
    val doc = parseJsonObject(text)
    val arr = doc.optJSONArray("templates") ?: throw IllegalArgumentException("Chain Alarm 템플릿 파일 형식이 아닙니다.")
    val schema = if (doc.has("schema")) doc.get("schema") else SCHEMA
    if (schema !is Int || schema > SCHEMA) {
        throw IllegalArgumentException("더 새로운 버전에서 만든 파일입니다. 앱을 업데이트한 뒤 다시 시도하세요.")
    }
    return (0 until arr.length()).map {
        val o = arr.get(it) as? JSONObject ?: throw IllegalArgumentException("템플릿 형식이 올바르지 않습니다.")
        Template.fromJson(o)
    }
}

/** data.json(템플릿) / state.json(실행 상태) 저장소. 스레드 안전하지 않음: Repo에서 동기화한다. */
class Store(val dir: File) {
    var templates: MutableList<Template> = mutableListOf()
    var state = State()
    var recovered: MutableList<File> = mutableListOf()
    /** 손상된 data.json을 백업하지 못함 -> 덮어쓰지 않는다. */
    var dataReadonly = false
    val soundsDir: File get() = File(dir, "sounds")

    private fun backup(f: File): Boolean {
        val stamp = SimpleDateFormat("yyyyMMdd-HHmmss-SSS", Locale.US).format(Date())
        val dst = File(dir, "${f.name}.$stamp.bak")
        if (!f.renameTo(dst)) {
            // 이름 변경이 실패하면 복사본이라도 남긴다(다음 저장 때 원본을 덮어써도 백업은 남음)
            try {
                f.copyTo(dst, overwrite = false)
            } catch (_: Exception) {
                return false
            }
        }
        recovered.add(dst)
        return true
    }

    private fun <T> loadFile(name: String, parse: (String) -> T): T? {
        val f = File(dir, name)
        if (!f.exists()) return null
        val ok = try {
            return parse(f.readText())
        } catch (e: Exception) {
            backup(f)
        } catch (e: StackOverflowError) {
            backup(f)
        }
        if (!ok && name == "data.json") dataReadonly = true
        return null
    }

    fun load() {
        dir.mkdirs()
        soundsDir.mkdirs()
        recovered = mutableListOf()
        templates = loadFile("data.json") { parseTemplates(it) }?.toMutableList() ?: mutableListOf()
        state = loadFile("state.json") { State.fromJson(parseJsonObject(it)) } ?: State()
    }

    private fun writeAtomic(name: String, text: String) {
        val tmp = File(dir, "$name.tmp")
        FileOutputStream(tmp).use { out ->
            out.write(text.toByteArray(Charsets.UTF_8))
            out.fd.sync()
        }
        Files.move(tmp.toPath(), File(dir, name).toPath(), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE)
    }

    /** data=false면 실행 상태(state.json)만 저장. */
    fun save(data: Boolean = true) {
        dir.mkdirs()
        if (data && !dataReadonly) writeAtomic("data.json", exportJson())
        writeAtomic("state.json", state.toJson().toString(2))
    }

    fun get(id: String): Template? = templates.firstOrNull { it.id == id }

    fun add(t: Template) {
        templates.add(t)
    }

    fun replace(t: Template) {
        val i = templates.indexOfFirst { it.id == t.id }
        if (i >= 0) templates[i] = t
    }

    fun remove(id: String) {
        templates.removeAll { it.id == id }
        state.bases.remove(id)
        state.snoozes.removeAll { it.templateId == id }
        state.pending.removeAll { it.templateId == id }
    }

    fun addLog(templateId: String, index: Int, action: String, at: Double) {
        state.log.add(LogEntry(templateId, index, at, action))
        while (state.log.size > LOG_MAX) state.log.removeAt(0)
    }

    /** 목록에서 id의 템플릿을 toIndex 자리로 옮긴다(범위 밖이면 끝으로 자름, 없는 id는 무시). */
    fun move(id: String, toIndex: Int) {
        val i = templates.indexOfFirst { it.id == id }
        if (i < 0) return
        val t = templates.removeAt(i)
        templates.add(toIndex.coerceIn(0, templates.size), t)
    }

    /** ids가 있으면 그 템플릿만(목록 순서 유지), 없으면 전부. */
    fun exportJson(ids: Collection<String>? = null): String = JSONObject().put("schema", SCHEMA)
        .put("templates", JSONArray(templates.filter { ids == null || it.id in ids }.map { it.toJson() })).toString(2)

    fun importJson(text: String): Int {
        val new = parseTemplates(text)
        val ids = templates.map { it.id }.toMutableSet()
        for (t in new) {
            val id = if (t.id in ids) newId() else t.id
            ids.add(id)
            templates.add(t.copy(id = id, enabled = false))
        }
        return new.size
    }
}
