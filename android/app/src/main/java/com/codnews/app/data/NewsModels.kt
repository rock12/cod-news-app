package com.codnews.app.data

data class NewsItem(
    val id: String,
    val sourceName: String,
    val sourceType: String, // official_site, patchnotes, twitter, community
    val isOfficial: Boolean,
    val isLeak: Boolean = false,
    val url: String,
    val originalTitle: String,
    val originalText: String,
    val titleRu: String,
    val textRu: String,
    val imageUrl: String?,
    val publishedAt: String
)

data class NewsFeed(
    val updatedAt: String,
    val items: List<NewsItem>
)

enum class NewsFilter(val label: String) {
    ALL("Все"),
    OFFICIAL("Официальное"),
    TWITTER("Twitter / X"),
    LEAKS("Сливы и слухи"),
    PATCHNOTES("Патчноуты"),
    BOOKMARKS("Избранное")
}

data class AttachmentItem(
    val slot: String,
    val name: String
)

data class WeaponLoadout(
    val id: String,
    val weapon: String,
    val weaponClass: String, // AR, SMG, Sniper, LMG
    val tier: String,        // META, A-Tier
    val roleRu: String,
    val source: String,
    val attachments: List<AttachmentItem>
)

enum class LoadoutClassFilter(val label: String, val code: String?) {
    ALL("Все", null),
    AR("Штурмовые (AR)", "AR"),
    SMG("ПП (SMG)", "SMG"),
    SNIPER("Снайперские", "Sniper"),
    LMG("Пулемёты (LMG)", "LMG")
}

data class AppUpdateInfo(
    val versionCode: Int,
    val versionName: String,
    val apkUrl: String
)
