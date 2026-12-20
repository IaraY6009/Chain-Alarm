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

    private fun open(url: String): HttpURLConnection = (URL(url).openConnection() as HttpURLConnection).apply {
        connectTimeout = 10_000
        readTimeout = 30_000
        instanceFollowRedirects = true
        setRequestProperty("User-Agent", "ChainAlarm-Updater")
    }

    suspend fun check(current: String): Release? = withContext(Dispatchers.IO) {
        try {
            val c = open(API_URL).apply { setRequestProperty("Accept", "application/vnd.github+json") }
            val doc = JSONObject(c.inputStream.bufferedReader().use { it.readText() })
            val tag = doc.getString("tag_name")
            if (!isNewer(tag, current)) return@withContext null
            val assets = doc.getJSONArray("assets")
            for (i in 0 until assets.length()) {
                val a = assets.getJSONObject(i)
                if (a.optString("name") == ASSET) {
                    return@withContext Release(tag.trimStart('v', 'V'), a.getString("browser_download_url"), a.optLong("size"))
                }
            }
            null
        } catch (e: Exception) {
            null
        }
    }

    suspend fun download(ctx: Context, rel: Release): File = withContext(Dispatchers.IO) {
        val dir = File(ctx.cacheDir, "updates").apply { mkdirs() }
        val f = File(dir, ASSET)
        var c = open(rel.url)
        // GitHub은 다른 호스트로 리다이렉트하므로 수동으로도 따라간다
        var hops = 0
        while (c.responseCode in 300..399 && hops++ < 5) c = open(c.getHeaderField("Location"))
        if (c.responseCode != 200) throw IllegalStateException("다운로드 실패 (HTTP ${c.responseCode})")
        c.inputStream.use { input -> f.outputStream().use { input.copyTo(it) } }
        val head = f.inputStream().use { val b = ByteArray(2); it.read(b); b }
        if (head[0] != 'P'.code.toByte() || head[1] != 'K'.code.toByte() || (rel.size > 0 && f.length() != rel.size)) {
            f.delete()
            throw IllegalStateException("내려받은 파일이 올바르지 않습니다.")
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
