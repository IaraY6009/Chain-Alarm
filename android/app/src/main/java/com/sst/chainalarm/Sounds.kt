package com.sst.chainalarm

import java.io.File
import java.io.InputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.PI
import kotlin.math.sin

/** 사용자 알람음(sounds 폴더) 관리. 파일 이름 규칙은 PC 버전과 같다. */
object Sounds {
    const val DEFAULT = "default.wav"

    fun list(dir: File): List<String> =
        dir.listFiles()?.filter { it.isFile && it.name != DEFAULT }?.map { it.name }?.sorted() ?: emptyList()

    fun add(dir: File, name: String, input: InputStream): String {
        dir.mkdirs()
        val clean = File(name).name.ifEmpty { "sound" }
        val stem = clean.substringBeforeLast('.', clean)
        val ext = if ('.' in clean) "." + clean.substringAfterLast('.') else ""
        var candidate = clean
        var n = 2
        while (candidate == DEFAULT || File(dir, candidate).exists()) candidate = "$stem($n)$ext".also { n++ }
        File(dir, candidate).outputStream().use { input.copyTo(it) }
        return candidate
    }

    /** 이름에 해당하는 파일. 없거나 null이면 null(= 기본 알람음). */
    fun resolve(dir: File, name: String?): File? {
        if (name.isNullOrEmpty() || File(name).name != name) return null
        return File(dir, name).takeIf { it.isFile }
    }

    /** 시스템 알람음을 쓸 수 없을 때 대체할 880Hz 비프(PC 기본음과 동일). */
    fun ensureDefault(dir: File): File {
        val f = File(dir, DEFAULT)
        if (f.exists()) return f
        dir.mkdirs()
        val rate = 22050
        val pcm = ByteBuffer.allocate(rate * 2).order(ByteOrder.LITTLE_ENDIAN)
        for (i in 0 until rate) {
            val t = i.toDouble() / rate
            val on = (t % 0.25) < 0.15
            pcm.putShort(if (on) (12000 * sin(2 * PI * 880 * t)).toInt().toShort() else 0)
        }
        val data = pcm.array()
        val header = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN).apply {
            put("RIFF".toByteArray()); putInt(36 + data.size); put("WAVE".toByteArray())
            put("fmt ".toByteArray()); putInt(16); putShort(1); putShort(1); putInt(rate); putInt(rate * 2)
            putShort(2); putShort(16); put("data".toByteArray()); putInt(data.size)
        }.array()
        f.outputStream().use { it.write(header); it.write(data) }
        return f
    }
}
