package com.codnews.app.data

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.content.FileProvider
import coil.Coil
import coil.annotation.ExperimentalCoilApi
import com.codnews.app.BuildConfig
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.Locale

class NewsRepository(private val context: Context) {
    private val prefs = context.getSharedPreferences("cod_news_prefs", Context.MODE_PRIVATE)

    companion object {
        private const val KEY_FEED_URL = "feed_url"
        private const val KEY_CACHED_JSON = "cached_json"
        private const val KEY_CACHED_NEWS_HASH = "cached_news_hash"
        private const val KEY_LAST_NEWS_FETCH = "last_news_fetch"
        private const val KEY_CACHED_LOADOUTS = "cached_loadouts"
        private const val KEY_CACHED_LOADOUTS_HASH = "cached_loadouts_hash"
        private const val KEY_LAST_LOADOUTS_FETCH = "last_loadouts_fetch"
        private const val KEY_BOOKMARKS = "bookmarks"
        private const val AUTO_FETCH_INTERVAL_MS = 10 * 60 * 1000L // 10 минут
        const val DEFAULT_FEED_URL = "https://rock12.github.io/cod-news-app/news.json"
    }

    fun getFeedUrl(): String {
        return prefs.getString(KEY_FEED_URL, DEFAULT_FEED_URL) ?: DEFAULT_FEED_URL
    }

    fun setFeedUrl(url: String) {
        prefs.edit().putString(KEY_FEED_URL, url.trim()).apply()
    }

    fun getBookmarks(): Set<String> {
        return prefs.getStringSet(KEY_BOOKMARKS, emptySet()) ?: emptySet()
    }

    fun toggleBookmark(id: String): Set<String> {
        val current = getBookmarks().toMutableSet()
        if (!current.add(id)) {
            current.remove(id)
        }
        prefs.edit().putStringSet(KEY_BOOKMARKS, current).apply()
        return current
    }

    fun shouldAutoFetchNews(): Boolean {
        val last = prefs.getLong(KEY_LAST_NEWS_FETCH, 0L)
        return System.currentTimeMillis() - last > AUTO_FETCH_INTERVAL_MS
    }

    fun shouldAutoFetchLoadouts(): Boolean {
        val last = prefs.getLong(KEY_LAST_LOADOUTS_FETCH, 0L)
        return System.currentTimeMillis() - last > AUTO_FETCH_INTERVAL_MS
    }

    fun getCachedFeed(): NewsFeed? {
        val raw = prefs.getString(KEY_CACHED_JSON, null) ?: return null
        return runCatching { parseFeedJson(raw) }.getOrNull()
    }

    suspend fun fetchFeed(customUrl: String? = null): Result<NewsFeed> = withContext(Dispatchers.IO) {
        val targetUrl = (customUrl ?: getFeedUrl()).trim()
        if (targetUrl.contains("USERNAME.github.io")) {
            return@withContext Result.failure(
                IllegalStateException("Укажите ваш URL ленты GitHub Pages в настройках (⚙)")
            )
        }
        runCatchingCancellable {
            val body = httpGetText(targetUrl)
            val feed = parseFeedJson(body)
            val newHash = sha256(body)
            val oldHash = prefs.getString(KEY_CACHED_NEWS_HASH, null)
            // Записываем во флеш-память ТОЛЬКО если лента реально изменилась
            val editor = prefs.edit().putLong(KEY_LAST_NEWS_FETCH, System.currentTimeMillis())
            if (newHash != oldHash) {
                editor.putString(KEY_CACHED_JSON, body).putString(KEY_CACHED_NEWS_HASH, newHash)
            }
            editor.apply()
            feed
        }
    }

    private fun deriveSiblingUrl(fileName: String): String {
        val newsUrl = getFeedUrl()
        return if (newsUrl.endsWith("news.json")) {
            newsUrl.removeSuffix("news.json") + fileName
        } else {
            newsUrl.trimEnd('/') + "/$fileName"
        }
    }

    fun getCachedLoadouts(): List<WeaponLoadout> {
        val raw = prefs.getString(KEY_CACHED_LOADOUTS, null) ?: return emptyList()
        return runCatching { parseLoadoutsJson(raw) }.getOrDefault(emptyList())
    }

    suspend fun fetchLoadouts(): Result<List<WeaponLoadout>> = withContext(Dispatchers.IO) {
        val targetUrl = deriveSiblingUrl("loadouts.json")
        if (targetUrl.contains("USERNAME.github.io")) {
            return@withContext Result.failure(
                IllegalStateException("Укажите ваш URL ленты GitHub Pages в настройках (⚙)")
            )
        }
        runCatchingCancellable {
            val body = httpGetText(targetUrl)
            val list = parseLoadoutsJson(body)
            val newHash = sha256(body)
            val oldHash = prefs.getString(KEY_CACHED_LOADOUTS_HASH, null)
            val editor = prefs.edit().putLong(KEY_LAST_LOADOUTS_FETCH, System.currentTimeMillis())
            if (newHash != oldHash) {
                editor.putString(KEY_CACHED_LOADOUTS, body).putString(KEY_CACHED_LOADOUTS_HASH, newHash)
            }
            editor.apply()
            list
        }
    }

    suspend fun checkForAppUpdate(): AppUpdateInfo? = withContext(Dispatchers.IO) {
        val versionUrl = deriveSiblingUrl("version.json")
        if (versionUrl.contains("USERNAME.github.io")) return@withContext null
        runCatchingCancellable {
            val body = httpGetText(versionUrl)
            val obj = JSONObject(body)
            val remoteCode = obj.optInt("version_code", 0)
            val remoteName = obj.safeString("version_name")
            val apkUrl = obj.safeString("apk_url")
            if (remoteCode > BuildConfig.VERSION_CODE && apkUrl.startsWith("https://")) {
                AppUpdateInfo(remoteCode, remoteName, apkUrl)
            } else {
                null
            }
        }.getOrNull()
    }

    suspend fun downloadAndInstallUpdate(apkUrl: String): Result<Unit> = withContext(Dispatchers.IO) {
        runCatchingCancellable {
            val parsedUrl = URL(apkUrl)
            require(parsedUrl.protocol.equals("https", ignoreCase = true)) {
                "Небезопасная ссылка на обновление (требуется HTTPS)"
            }
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O &&
                !context.packageManager.canRequestPackageInstalls()
            ) {
                val settingsIntent = Intent(
                    Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                    Uri.parse("package:${context.packageName}")
                ).apply {
                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                }
                context.startActivity(settingsIntent)
                throw IllegalStateException("Разрешите установку из неизвестных источников и повторите")
            }

            val updatesDir = File(context.cacheDir, "updates").apply { mkdirs() }
            // Удаляем старые APK перед скачиванием, чтобы не копить мусор
            updatesDir.listFiles()?.forEach { it.delete() }
            val apkFile = File(updatesDir, "cod-news-update.apk")

            val conn = (parsedUrl.openConnection() as? HttpURLConnection
                ?: throw IllegalArgumentException("Неподдерживаемый протокол: ${parsedUrl.protocol}")).apply {
                connectTimeout = 15_000
                readTimeout = 30_000
                instanceFollowRedirects = true
            }
            try {
                if (conn.responseCode !in 200..299) {
                    throw IllegalStateException("HTTP ${conn.responseCode} при скачивании обновления")
                }
                conn.inputStream.use { input ->
                    apkFile.outputStream().use { output ->
                        input.copyTo(output)
                    }
                }
            } catch (t: Throwable) {
                apkFile.delete()
                throw t
            } finally {
                conn.disconnect()
            }

            val uri = FileProvider.getUriForFile(
                context,
                "${context.packageName}.fileprovider",
                apkFile
            )
            val intent = Intent(Intent.ACTION_VIEW).apply {
                setDataAndType(uri, "application/vnd.android.package-archive")
                addFlags(
                    Intent.FLAG_GRANT_READ_URI_PERMISSION or
                        Intent.FLAG_ACTIVITY_NEW_TASK or
                        Intent.FLAG_ACTIVITY_CLEAR_TOP
                )
            }
            context.startActivity(intent)
        }
    }

    fun getCacheSizeMb(): String {
        val bytes = dirSize(context.cacheDir)
        val mb = bytes / (1024.0 * 1024.0)
        return String.format(Locale.US, "%.1f МБ", mb)
    }

    @OptIn(ExperimentalCoilApi::class)
    fun clearCache() {
        runCatching {
            val loader = Coil.imageLoader(context)
            loader.memoryCache?.clear()
            loader.diskCache?.clear()
        }
        File(context.cacheDir, "updates").deleteRecursively()
    }

    private fun dirSize(dir: File): Long {
        if (!dir.exists()) return 0L
        return dir.walkTopDown().filter { it.isFile }.sumOf { it.length() }
    }

    private fun httpGetText(url: String): String {
        val parsed = URL(url)
        require(parsed.protocol.equals("https", ignoreCase = true) || parsed.protocol.equals("http", ignoreCase = true)) {
            "Неподдерживаемый протокол URL: ${parsed.protocol}"
        }
        val conn = (parsed.openConnection() as? HttpURLConnection
            ?: throw IllegalArgumentException("Ожидался HTTP/HTTPS URL")).apply {
            connectTimeout = 12_000
            readTimeout = 12_000
            requestMethod = "GET"
            instanceFollowRedirects = true
            setRequestProperty("Accept", "application/json")
        }
        return try {
            val code = conn.responseCode
            if (code !in 200..299) {
                throw IllegalStateException("HTTP $code при загрузке данных")
            }
            conn.inputStream.bufferedReader(Charsets.UTF_8).use { it.readText() }
        } finally {
            conn.disconnect()
        }
    }

    private inline fun <T> runCatchingCancellable(block: () -> T): Result<T> {
        return try {
            Result.success(block())
        } catch (ce: CancellationException) {
            throw ce
        } catch (t: Throwable) {
            Result.failure(t)
        }
    }

    private fun JSONObject.safeString(key: String, fallback: String = ""): String {
        return if (isNull(key)) fallback else optString(key, fallback)
    }

    private fun sha256(text: String): String {
        val digest = MessageDigest.getInstance("SHA-256").digest(text.toByteArray(Charsets.UTF_8))
        return digest.joinToString("") { "%02x".format(it) }
    }

    private fun parseFeedJson(raw: String): NewsFeed {
        val root = JSONObject(raw)
        val updatedAt = root.safeString("updated_at")
        val arr = root.optJSONArray("items")
        val items = mutableListOf<NewsItem>()
        val seenIds = HashSet<String>()
        if (arr != null) {
            for (i in 0 until arr.length()) {
                val obj = arr.optJSONObject(i) ?: continue
                val url = obj.safeString("url")
                val id = obj.safeString("id").ifBlank { "${i}_${url.hashCode()}" }
                if (!seenIds.add(id)) continue
                val img = obj.safeString("image_url").takeIf { it.isNotBlank() }
                val origTitle = obj.safeString("original_title")
                val origText = obj.safeString("original_text")
                items.add(
                    NewsItem(
                        id = id,
                        sourceName = obj.safeString("source_name"),
                        sourceType = obj.safeString("source_type"),
                        isOfficial = obj.optBoolean("is_official", false),
                        isLeak = obj.optBoolean("is_leak", false),
                        url = url,
                        originalTitle = origTitle,
                        originalText = origText,
                        titleRu = obj.safeString("title_ru").ifBlank { origTitle },
                        textRu = obj.safeString("text_ru").ifBlank { origText },
                        imageUrl = img,
                        publishedAt = obj.safeString("published_at")
                    )
                )
            }
        }
        return NewsFeed(updatedAt = updatedAt, items = items)
    }

    private fun parseLoadoutsJson(raw: String): List<WeaponLoadout> {
        val root = JSONObject(raw)
        val arr = root.optJSONArray("loadouts") ?: return emptyList()
        val list = mutableListOf<WeaponLoadout>()
        val seenIds = HashSet<String>()
        for (i in 0 until arr.length()) {
            val obj = arr.optJSONObject(i) ?: continue
            val weapon = obj.safeString("weapon")
            val id = obj.safeString("id").ifBlank { "${i}_${weapon.hashCode()}" }
            if (!seenIds.add(id)) continue
            val attsArr = obj.optJSONArray("attachments")
            val atts = mutableListOf<AttachmentItem>()
            if (attsArr != null) {
                for (j in 0 until attsArr.length()) {
                    val a = attsArr.optJSONObject(j) ?: continue
                    atts.add(AttachmentItem(slot = a.safeString("slot"), name = a.safeString("name")))
                }
            }
            list.add(
                WeaponLoadout(
                    id = id,
                    weapon = weapon,
                    weaponClass = obj.safeString("weapon_class", "AR").ifBlank { "AR" },
                    tier = obj.safeString("tier", "META").ifBlank { "META" },
                    roleRu = obj.safeString("role_ru"),
                    source = obj.safeString("source"),
                    attachments = atts
                )
            )
        }
        return list
    }
}
