package com.codnews.app.data

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.nio.charset.StandardCharsets
import java.security.MessageDigest

object Translator {
    private const val MAX_CACHE_ENTRIES = 250
    private val cacheLock = Any()
    private val cache = object : LinkedHashMap<String, String>(64, 0.75f, true) {
        override fun removeEldestEntry(eldest: MutableMap.MutableEntry<String, String>?): Boolean {
            return size > MAX_CACHE_ENTRIES
        }
    }
    private var cacheFile: File? = null
    private var dirtyWrites = 0
    private var cacheLoaded = false

    private val drumMag = Regex("""(?i)\b(\d+)\s*Round Drum Mag\b""")
    private val drum = Regex("""(?i)\b(\d+)\s*Round Drum\b""")
    private val mag = Regex("""(?i)\b(\d+)\s*Round Mag(?:azine)?\b""")
    private val highVelocity = Regex("""(?i)\bHigh Velocity\b""")
    private val slugRounds = Regex("""(?i)\bSlug Rounds\b""")
    private val noStock = Regex("""(?i)\bNo Stock\b""")
    private val barrel = Regex("""(?i)\bBarrel\b""")
    private val stockpad = Regex("""(?i)\bStockpad\b""")
    private val stock = Regex("""(?i)\bStock\b""")
    private val suppressor = Regex("""(?i)\bSuppressor\b""")
    private val laser = Regex("""(?i)\bLaser\b""")
    private val grip = Regex("""(?i)\bGrip\b""")

    fun init(context: Context) {
        cacheFile = File(context.filesDir, "translation_cache.json")
    }

    fun unescape(text: String): String {
        if (text.isEmpty() || '&' !in text) return text
        return text
            .replace("&amp;", "&")
            .replace("&quot;", "\"")
            .replace("&#39;", "'")
            .replace("&apos;", "'")
            .replace("&lt;", "<")
            .replace("&gt;", ">")
            .replace("&nbsp;", " ")
    }

    fun needsRussian(text: String): Boolean {
        if (text.isEmpty()) return false
        var latinCount = 0
        var cyrCount = 0
        for (ch in text) {
            when (ch) {
                in 'A'..'Z', in 'a'..'z' -> latinCount++
                in '\u0400'..'\u04FF' -> {
                    cyrCount++
                    if (cyrCount >= 4) return false
                }
            }
        }
        return latinCount >= 4
    }

    fun itemNeedsRussian(titleRu: String, textRu: String, originalTitle: String, originalText: String): Boolean {
        val title = titleRu.ifBlank { originalTitle }
        val body = textRu.ifBlank { originalText }
        return needsRussian(title) || needsRussian(body)
    }

    fun translateIfNeeded(text: String): String {
        val clean = unescape(text).trim()
        if (!needsRussian(clean)) return clean
        cached(clean)?.let { return it }
        val translated = translateToRussian(clean).ifBlank { clean }
        if (translated != clean && !needsRussian(translated)) {
            putCache(clean, translated)
        }
        return if (needsRussian(translated)) clean else translated
    }

    fun translateToRussian(text: String): String {
        val clean = unescape(text).trim()
        if (clean.isEmpty()) return clean
        cached(clean)?.let { return it }
        val chunks = splitChunks(clean, 900)
        val translated = chunks.map { chunk ->
            translateChunk(chunk) ?: return clean
        }
        val result = translated.joinToString(" ").trim()
        return if (needsRussian(result)) clean else result
    }

    fun persistCache() {
        val file = cacheFile ?: return
        val snapshot: Map<String, String>
        synchronized(cacheLock) {
            if (!cacheLoaded || dirtyWrites == 0) return
            snapshot = LinkedHashMap(cache)
            dirtyWrites = 0
        }
        runCatching {
            val obj = JSONObject()
            snapshot.forEach { (key, value) -> obj.put(key, value) }
            val tmp = File(file.parentFile, "${file.name}.tmp")
            tmp.writeText(obj.toString(), Charsets.UTF_8)
            if (!tmp.renameTo(file)) {
                file.writeText(obj.toString(), Charsets.UTF_8)
                tmp.delete()
            }
        }
    }

    fun weaponClassRu(code: String): String = when (code.trim()) {
        "AR" -> "Штурмовая"
        "SMG" -> "ПП"
        "Sniper" -> "Снайперская"
        "Marksman" -> "Марксман"
        "LMG" -> "Пулемёт"
        "Shotgun" -> "Дробовик"
        "Pistol" -> "Пистолет"
        else -> code
    }

    fun translateAttachmentName(name: String): String {
        var text = unescape(name).trim()
        if (text.isEmpty()) return text
        text = drumMag.replace(text, "Барабанный магазин на $1")
        text = drum.replace(text, "Барабан на $1")
        text = mag.replace(text, "Магазин на $1")
        text = highVelocity.replace(text, "высокоскоростные")
        text = slugRounds.replace(text, "пулевые патроны")
        text = noStock.replace(text, "Без приклада")
        text = barrel.replace(text, "ствол")
        text = stockpad.replace(text, "затыльник")
        text = stock.replace(text, "приклад")
        text = suppressor.replace(text, "глушитель")
        text = laser.replace(text, "лазер")
        text = grip.replace(text, "рукоятка")
        return text
    }

    private fun splitChunks(text: String, limit: Int): List<String> {
        if (text.length <= limit) return listOf(text)
        val chunks = mutableListOf<String>()
        var current = StringBuilder()
        text.split(Regex("""(?<=[.!?])\s+""")).forEach { part ->
            if (current.length + part.length + 1 <= limit) {
                if (current.isNotEmpty()) current.append(' ')
                current.append(part)
            } else {
                if (current.isNotEmpty()) chunks.add(current.toString())
                current = StringBuilder(part.take(limit))
            }
        }
        if (current.isNotEmpty()) chunks.add(current.toString())
        return chunks.ifEmpty { listOf(text.take(limit)) }
    }

    private fun translateChunk(text: String): String? {
        val encoded = URLEncoder.encode(text, StandardCharsets.UTF_8.name())
        val url = "https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=ru&dt=t&q=$encoded"
        val conn = (URL(url).openConnection() as? HttpURLConnection) ?: return null
        return try {
            conn.connectTimeout = 8_000
            conn.readTimeout = 8_000
            conn.requestMethod = "GET"
            conn.instanceFollowRedirects = true
            conn.setRequestProperty("User-Agent", "Mozilla/5.0")
            if (conn.responseCode !in 200..299) return null
            val body = conn.inputStream.bufferedReader(Charsets.UTF_8).use { it.readText() }
            parseGtx(body)
        } catch (_: Exception) {
            null
        } finally {
            conn.disconnect()
        }
    }

    private fun parseGtx(raw: String): String? {
        return runCatching {
            val root = JSONArray(raw)
            val sentences = root.optJSONArray(0) ?: return null
            buildString {
                for (i in 0 until sentences.length()) {
                    val part = sentences.optJSONArray(i) ?: continue
                    append(part.optString(0))
                }
            }.trim().ifBlank { null }
        }.getOrNull()
    }

    private fun cached(text: String): String? {
        ensureCacheLoaded()
        val key = sha256(text)
        synchronized(cacheLock) {
            return cache[key]
        }
    }

    private fun putCache(source: String, translated: String) {
        ensureCacheLoaded()
        val key = sha256(source)
        synchronized(cacheLock) {
            cache[key] = translated
            dirtyWrites++
        }
        if (dirtyWrites >= 4) persistCache()
    }

    private fun ensureCacheLoaded() {
        if (cacheLoaded) return
        synchronized(cacheLock) {
            if (cacheLoaded) return
            loadCacheLocked()
            cacheLoaded = true
        }
    }

    private fun loadCacheLocked() {
        val file = cacheFile ?: return
        if (!file.exists()) return
        runCatching {
            val obj = JSONObject(file.readText(Charsets.UTF_8))
            cache.clear()
            val keys = obj.keys()
            while (keys.hasNext()) {
                val key = keys.next()
                cache[key] = obj.optString(key)
            }
            dirtyWrites = 0
        }
    }

    private fun sha256(text: String): String {
        val digest = MessageDigest.getInstance("SHA-256").digest(text.toByteArray(Charsets.UTF_8))
        return digest.joinToString("") { "%02x".format(it) }
    }
}
