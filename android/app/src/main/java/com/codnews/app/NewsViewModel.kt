package com.codnews.app

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.codnews.app.data.AppUpdateInfo
import com.codnews.app.data.NewsItem
import com.codnews.app.data.NewsRepository
import com.codnews.app.data.Translator
import com.codnews.app.data.WeaponLoadout
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

class NewsViewModel(application: Application) : AndroidViewModel(application) {
    val repository = NewsRepository(application)

    var newsItems by mutableStateOf<List<NewsItem>>(emptyList())
        private set
    var bookmarks by mutableStateOf(repository.getBookmarks())
        private set
    var newsLoading by mutableStateOf(false)
        private set
    var newsError by mutableStateOf<String?>(null)
        private set

    var loadouts by mutableStateOf<List<WeaponLoadout>>(emptyList())
        private set
    var loadoutsLoading by mutableStateOf(false)
        private set
    var loadoutsError by mutableStateOf<String?>(null)
        private set

    var updateInfo by mutableStateOf<AppUpdateInfo?>(null)
    var cacheSize by mutableStateOf("…")
        private set

    private val translateMutex = Mutex()
    private val translatingIds = HashSet<String>()
    private var loadoutsStarted = false

    init {
        viewModelScope.launch {
            val cached = withContext(Dispatchers.IO) { repository.getCachedFeed() }
            if (cached != null) {
                newsItems = cached.items
            }
            if (cached == null || repository.shouldAutoFetchNews()) {
                refreshNews()
            }
            delay(1_200)
            updateInfo = repository.checkForAppUpdate()
        }
    }

    fun refreshNews() {
        if (newsLoading) return
        viewModelScope.launch {
            newsLoading = true
            newsError = null
            repository.fetchFeed().fold(
                onSuccess = { feed -> newsItems = feed.items },
                onFailure = { err ->
                    newsError = err.message ?: "Ошибка загрузки"
                }
            )
            newsLoading = false
        }
    }

    fun ensureLoadoutsLoaded() {
        if (loadoutsStarted) return
        loadoutsStarted = true
        viewModelScope.launch {
            val cached = withContext(Dispatchers.IO) { repository.getCachedLoadouts() }
            if (cached.isNotEmpty()) {
                loadouts = cached
            }
            if (cached.isEmpty() || repository.shouldAutoFetchLoadouts()) {
                refreshLoadouts()
            }
        }
    }

    fun refreshLoadouts() {
        if (loadoutsLoading) return
        viewModelScope.launch {
            loadoutsLoading = true
            loadoutsError = null
            repository.fetchLoadouts().fold(
                onSuccess = { list -> loadouts = list },
                onFailure = { err ->
                    loadoutsError = err.message ?: "Ошибка загрузки сборок"
                }
            )
            loadoutsLoading = false
        }
    }

    fun toggleBookmark(id: String) {
        bookmarks = repository.toggleBookmark(id)
    }

    fun translateVisible(item: NewsItem) {
        if (!Translator.itemNeedsRussian(item.titleRu, item.textRu, item.originalTitle, item.originalText)) {
            return
        }
        if (!translatingIds.add(item.id)) return
        viewModelScope.launch {
            try {
                translateMutex.withLock {
                    val current = newsItems.firstOrNull { it.id == item.id } ?: return@withLock
                    if (!Translator.itemNeedsRussian(
                            current.titleRu,
                            current.textRu,
                            current.originalTitle,
                            current.originalText
                        )
                    ) {
                        return@withLock
                    }
                    val translated = repository.translateItem(current)
                    newsItems = newsItems.map { existing ->
                        if (existing.id == translated.id) translated else existing
                    }
                }
            } finally {
                translatingIds.remove(item.id)
            }
        }
    }

    fun refreshCacheSize() {
        viewModelScope.launch {
            cacheSize = withContext(Dispatchers.IO) { repository.getCacheSizeMb() }
        }
    }

    fun clearCache() {
        viewModelScope.launch(Dispatchers.IO) {
            repository.clearCache()
            withContext(Dispatchers.Main) {
                cacheSize = "0.0 МБ"
            }
        }
    }

    fun saveFeedUrl(url: String) {
        repository.setFeedUrl(url)
        refreshNews()
    }

    override fun onCleared() {
        Translator.persistCache()
        super.onCleared()
    }
}
