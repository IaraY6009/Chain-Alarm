package com.sst.chainalarm

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.content.FileProvider
import com.sst.chainalarm.core.isNewer
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

/** GitHub Releases에서 새 APK를 받아 시스템 설치 화면을 연다. */
object Updater {
    const val API_URL = "https://api.github.com/repos/IaraY6009/Chain-Alarm/releases/latest"
    const val ASSET = "ChainAlarm.apk"

    data class Release(val version: String, val url: String, val size: Long)

    /** 프로세스당 한 번만 자동 확인(화면 전환마다 다시 확인하지 않음). */
    @Volatile var autoChecked = false
        private set
    @Volatile var latest: Release? = null
        private set

    private fun open(url: String): HttpURLConnection = (URL(url).openConnection() as HttpURLConnection).apply {
        connectTimeout = 10_000
        readTimeout = 30_000
        instanceFollowRedirects = true
        setRequestProperty("User-Agent", "ChainAlarm-Updater")
    }

    suspend fun check(current: String): Release? = withContext(Dispatchers.IO) {
        autoChecked = true
        val c = open(API_URL).apply { setRequestProperty("Accept", "application/vnd.github+json") }
        try {
            val doc = JSONObject(c.inputStream.bufferedReader().use { it.readText() })
            val tag = doc.getString("tag_name")
            var found: Release? = null
            if (isNewer(tag, current)) {
                val assets = doc.getJSONArray("assets")
                for (i in 0 until assets.length()) {
                    val a = assets.getJSONObject(i)
                    if (a.optString("name") == ASSET) {
                        found = Release(tag.trimStart('v', 'V'), a.getString("browser_download_url"), a.optLong("size"))
                    }
                }
            }
            latest = found
            found
        } catch (e: Exception) {
            null
        } finally {
            c.disconnect()
        }
    }

    suspend fun download(ctx: Context, rel: Release): File = withContext(Dispatchers.IO) {
        val dir = File(ctx.cacheDir, "updates").apply { mkdirs() }
        dir.listFiles()?.forEach { it.delete() } // 이전에 받은 파일 정리
        val f = File(dir, ASSET)
        var c = open(rel.url)
        try {
            // 다른 프로토콜로의 리다이렉트는 자동으로 따라가지 않으므로 직접 처리
            var hops = 0
            while (c.responseCode in 300..399 && hops++ < 5) {
                val loc = c.getHeaderField("Location") ?: throw IllegalStateException("다운로드 주소를 찾을 수 없습니다.")
                c.disconnect()
                c = open(loc)
            }
            if (c.responseCode != 200) throw IllegalStateException("다운로드 실패 (HTTP ${c.responseCode})")
            c.inputStream.use { input -> f.outputStream().use { input.copyTo(it) } }
        } finally {
            c.disconnect()
        }
        val head = f.inputStream().use { val b = ByteArray(2); it.read(b); b }
        if (head[0] != 'P'.code.toByte() || head[1] != 'K'.code.toByte() || (rel.size > 0 && f.length() != rel.size)) {
            f.delete()
            throw IllegalStateException("내려받은 파일이 올바르지 않습니다. 잠시 후 다시 시도하세요.")
        }
        f
    }

    /** 설치 화면을 연다. 설치 권한이 없으면 설정 화면으로 보내고 false. */
    fun install(ctx: Context, apk: File): Boolean {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && !ctx.packageManager.canRequestPackageInstalls()) {
            ctx.startActivity(
                Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${ctx.packageName}"))
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            )
            return false
        }
        val uri = FileProvider.getUriForFile(ctx, "${ctx.packageName}.files", apk)
        ctx.startActivity(
            Intent(Intent.ACTION_VIEW).setDataAndType(uri, "application/vnd.android.package-archive")
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK),
        )
        return true
    }
}
