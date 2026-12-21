package com.sst.chainalarm.core

import org.json.JSONArray
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.nio.file.Files
import java.nio.file.StandardCopyOption

/** 사용자 알람음 관리: 표시 순서, 이름 바꾸기, 삭제(템플릿의 알람음 참조도 함께 갱신). 규칙·문구는 PC 버전과 같다. */
object SoundLib {
    const val DEFAULT = "default.wav"
    const val ORDER_FILE = "sound_order.json"
    private val BAD_CHARS = "\\/:*?\"<>|".toSet()

    private const val STAGE_PREFIX = ".incoming-"
    private const val STAGE_MAX_AGE_MS = 10 * 60 * 1000L

    private fun files(store: Store): List<String> =
        store.soundsDir.listFiles()?.filter { it.isFile && it.name != DEFAULT && !it.name.startsWith(STAGE_PREFIX) }
            ?.map { it.name }?.sorted() ?: emptyList()

    private fun readOrder(store: Store): List<String> = try {
        val a = JSONArray(File(store.dir, ORDER_FILE).readText())
        (0 until a.length()).mapNotNull { a.opt(it) as? String }
    } catch (_: Exception) {
        emptyList()
    }

    private fun writeOrder(store: Store, names: List<String>) {
        val tmp = File(store.dir, "$ORDER_FILE.tmp")
        tmp.writeText(JSONArray(names).toString())
        Files.move(tmp.toPath(), File(store.dir, ORDER_FILE).toPath(), StandardCopyOption.REPLACE_EXISTING)
    }

    /** 순서 파일에 있는 것 먼저, 나머지(새로 넣은 것)는 이름순으로 뒤에. 기본음은 빠진다. */
    fun ordered(store: Store): List<String> {
        val files = files(store)
        val head = readOrder(store).distinct().filter { it in files }
        return head + files.filter { it !in head }
    }

    private fun check(store: Store, name: String) {
        require(name != DEFAULT) { "기본 알람음은 바꿀 수 없습니다." }
        require(name in files(store)) { "알람음을 찾을 수 없습니다: $name" }
    }

    fun move(store: Store, name: String, delta: Int) {
        check(store, name)
        val names = ordered(store).toMutableList()
        val i = names.indexOf(name)
        val j = (i + delta).coerceIn(0, names.size - 1)
        if (i != j) {
            names.add(j, names.removeAt(i))
            writeOrder(store, names)
        }
    }

    fun uses(store: Store, name: String): Int = store.templates.sumOf { t ->
        (if (t.anchor?.sound == name) 1 else 0) + t.steps.count { it.sound == name }
    }

    private fun retarget(store: Store, old: String, new: String?): Int {
        var n = 0
        for (t in store.templates.toList()) {
            val a = t.anchor
            val na = if (a != null && a.sound == old) a.copy(sound = new).also { n++ } else a
            val ns = t.steps.map { if (it.sound == old) it.copy(sound = new).also { n++ } else it }
            if (na !== a || ns != t.steps) store.replace(t.copy(anchor = na, steps = ns))
        }
        if (n > 0) store.save()
        return n
    }

    private fun fail(e: IOException): Nothing = throw IllegalArgumentException("알람음 파일을 바꿀 수 없습니다: ${e.message}")

    /** 확장자는 그대로 두고 이름만 바꾼다. 새 파일 이름을 돌려준다. */
    fun rename(store: Store, old: String, newStem: String): String {
        check(store, old)
        val stem = newStem.trim()
        require(stem.isNotEmpty()) { "이름을 입력해 주세요." }
        val ext = if ('.' in old) "." + old.substringAfterLast('.') else ""
        val new = stem + ext
        require(stem.none { it in BAD_CHARS } && stem != "." && stem != ".." && new.lowercase() != DEFAULT) { "쓸 수 없는 이름입니다." }
        if (new == old) return old
        require(!File(store.soundsDir, new).exists()) { "이미 있는 이름입니다." }
        val names = ordered(store).toMutableList()
        try {
            Files.move(File(store.soundsDir, old).toPath(), File(store.soundsDir, new).toPath())
        } catch (e: IOException) {
            fail(e)
        }
        retarget(store, old, new)
        names[names.indexOf(old)] = new
        writeOrder(store, names)
        return new
    }

    /** 파일을 지우고, 이 소리를 쓰던 알람은 기본음으로 바꾼다. 바뀐 알람 수를 돌려준다. */
    fun delete(store: Store, name: String): Int {
        check(store, name)
        val names = ordered(store).toMutableList()
        try {
            Files.delete(File(store.soundsDir, name).toPath())
        } catch (e: IOException) {
            fail(e)
        }
        val n = retarget(store, name, null)
        names.remove(name)
        writeOrder(store, names)
        return n
    }

    /** 파일을 sounds 폴더로 복사하고(같은 이름이 있으면 'a(2).wav') 목록 맨 끝에 둔다. */
    /**
     * 파일 복사(크면 느림)는 데이터 잠금 밖에서: sounds 폴더 안 숨은 임시 파일로 받아 둔다.
     * 실패하면 임시 파일을 지우고 예외를 그대로 올린다. 오래된(앱이 복사 중 꺼져 남은) 임시 파일은 함께 정리한다.
     */
    fun stage(dir: File, input: InputStream): File {
        dir.mkdirs()
        val now = System.currentTimeMillis()
        dir.listFiles()?.filter { it.name.startsWith(STAGE_PREFIX) && now - it.lastModified() > STAGE_MAX_AGE_MS }
            ?.forEach { it.delete() }
        val tmp = File.createTempFile(STAGE_PREFIX, ".tmp", dir)
        try {
            tmp.outputStream().use { input.copyTo(it) }
        } catch (e: Exception) {
            tmp.delete()
            throw e
        }
        return tmp
    }

    /** 잠금 안에서: stage로 받아 둔 파일에 겹치지 않는 이름을 붙이고 목록 맨 끝에 둔다(이름 바꾸기만 하므로 빠름). */
    fun add(store: Store, name: String, staged: File): String {
        val dir = store.soundsDir
        val names = ordered(store)
        val clean = File(name).name.ifEmpty { "sound" }.let { if (it.startsWith(STAGE_PREFIX)) "sound" else it }
        val stem = clean.substringBeforeLast('.', clean)
        val ext = if ('.' in clean) "." + clean.substringAfterLast('.') else ""
        var candidate = clean
        var n = 2
        while (candidate == DEFAULT || File(dir, candidate).exists()) candidate = "$stem($n)$ext".also { n++ }
        val target = File(dir, candidate)
        if (!staged.renameTo(target)) {
            staged.copyTo(target)
            staged.delete()
        }
        writeOrder(store, names.filter { it != candidate } + candidate)
        return candidate
    }

    fun add(store: Store, name: String, input: InputStream): String = add(store, name, stage(store.soundsDir, input))
}
