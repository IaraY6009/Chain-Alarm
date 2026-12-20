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

fun parseTemplates(text: String): List<Template> {
    val doc = try {
        JSONObject(text)
    } catch (e: Exception) {
        throw IllegalArgumentException("JSON 파일을 읽을 수 없습니다.")
    }
    val arr = doc.optJSONArray("templates") ?: throw IllegalArgumentException("Chain Alarm 템플릿 파일 형식이 아닙니다.")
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
    val soundsDir: File get() = File(dir, "sounds")

    private fun backup(f: File): File {
        val stamp = SimpleDateFormat("yyyyMMdd-HHmmss-SSS", Locale.US).format(Date())
        val dst = File(dir, "${f.name}.$stamp.bak")
        if (!f.renameTo(dst)) {
            // 이름 변경이 실패하면 복사본이라도 남긴 뒤 원본을 비운다(다음 저장 때 덮어써도 백업은 남음)
            try {
                f.copyTo(dst, overwrite = false)
            } catch (_: Exception) {
            }
        }
        recovered.add(dst)
        return dst
    }

    private fun <T> loadFile(name: String, parse: (String) -> T): T? {
        val f = File(dir, name)
        if (!f.exists()) return null
        return try {
            parse(f.readText())
        } catch (e: Exception) {
            backup(f)
            null
        }
    }

    fun load() {
        dir.mkdirs()
        soundsDir.mkdirs()
        recovered = mutableListOf()
        templates = loadFile("data.json") { parseTemplates(it) }?.toMutableList() ?: mutableListOf()
        state = loadFile("state.json") { State.fromJson(JSONObject(it)) } ?: State()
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
        if (data) writeAtomic("data.json", exportJson())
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

    fun exportJson(): String = JSONObject().put("schema", SCHEMA)
        .put("templates", JSONArray(templates.map { it.toJson() })).toString(2)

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
