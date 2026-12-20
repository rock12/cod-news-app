package com.codnews.app.ui

import android.content.Intent
import android.net.Uri
import android.widget.Toast
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material.icons.outlined.BookmarkBorder
import androidx.compose.material3.*
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
import com.codnews.app.data.NewsFilter
import com.codnews.app.data.NewsItem
import com.codnews.app.data.NewsRepository
import com.codnews.app.ui.theme.*
import kotlinx.coroutines.launch
import java.time.Duration
import java.time.Instant

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun NewsScreen(repository: NewsRepository) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var items by remember { mutableStateOf(repository.getCachedFeed()?.items.orEmpty()) }
    var bookmarks by remember { mutableStateOf(repository.getBookmarks()) }
    var isLoading by remember { mutableStateOf(false) }
    var errorMessage by remember { mutableStateOf<String?>(null) }
    var selectedFilter by remember { mutableStateOf(NewsFilter.ALL) }
    var searchQuery by remember { mutableStateOf("") }
    var selectedItem by remember { mutableStateOf<NewsItem?>(null) }
    var showSettings by remember { mutableStateOf(false) }

    fun refresh() {
        if (isLoading) return
        scope.launch {
            isLoading = true
            errorMessage = null
            repository.fetchFeed().fold(
                onSuccess = { feed ->
                    items = feed.items
                },
                onFailure = { err ->
                    errorMessage = err.message ?: "Ошибка загрузки"
                }
            )
            isLoading = false
        }
    }

    LaunchedEffect(Unit) {
        if (items.isEmpty() || repository.shouldAutoFetchNews()) {
            refresh()
        }
    }

    val filteredItems = remember(items, bookmarks, selectedFilter, searchQuery) {
        items.filter { item ->
            val matchesFilter = when (selectedFilter) {
                NewsFilter.ALL -> true
                NewsFilter.OFFICIAL -> item.isOfficial
                NewsFilter.TWITTER -> item.sourceType == "twitter"
                NewsFilter.LEAKS -> item.isLeak
                NewsFilter.PATCHNOTES -> item.sourceType == "patchnotes"
                NewsFilter.BOOKMARKS -> item.id in bookmarks
            }
            val q = searchQuery.trim()
            val matchesQuery = q.isEmpty() ||
                item.titleRu.contains(q, ignoreCase = true) ||
                item.textRu.contains(q, ignoreCase = true) ||
                item.sourceName.contains(q, ignoreCase = true)
            matchesFilter && matchesQuery
        }
    }

    Scaffold(
        containerColor = CodBg,
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text(
                            text = "COD НОВОСТИ",
                            fontWeight = FontWeight.Bold,
                            color = CodOrange
                        )
                        Text(
                            text = "Сайт разработчиков и Twitter/X на русском",
                            style = MaterialTheme.typography.labelSmall,
                            color = CodTextMuted
                        )
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(containerColor = CodBg),
                actions = {
                    IconButton(onClick = { refresh() }) {
                        Icon(Icons.Default.Refresh, contentDescription = "Обновить", tint = CodTextPrimary)
                    }
                    IconButton(onClick = { showSettings = true }) {
                        Icon(Icons.Default.Settings, contentDescription = "Настройки", tint = CodTextPrimary)
                    }
                }
            )
        }
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
        ) {
            OutlinedTextField(
                value = searchQuery,
                onValueChange = { searchQuery = it },
                placeholder = { Text("Поиск по новостям...", color = CodTextMuted) },
                leadingIcon = { Icon(Icons.Default.Search, contentDescription = null, tint = CodTextMuted) },
                trailingIcon = {
                    if (searchQuery.isNotEmpty()) {
                        IconButton(onClick = { searchQuery = "" }) {
                            Icon(Icons.Default.Clear, contentDescription = "Очистить", tint = CodTextMuted)
                        }
                    }
                },
                singleLine = true,
                shape = RoundedCornerShape(12.dp),
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp, vertical = 6.dp)
            )

            Row(
                modifier = Modifier
                    .horizontalScroll(rememberScrollState())
                    .padding(horizontal = 16.dp, vertical = 6.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                NewsFilter.entries.forEach { filter ->
                    FilterChip(
                        selected = selectedFilter == filter,
                        onClick = { selectedFilter = filter },
                        label = { Text(filter.label) },
                        colors = FilterChipDefaults.filterChipColors(
                            selectedContainerColor = CodOrange,
                            selectedLabelColor = CodBg
                        )
                    )
                }
            }

            if (errorMessage != null) {
                Surface(
                    color = CodSurfaceAlt,
                    shape = RoundedCornerShape(10.dp),
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 16.dp, vertical = 6.dp)
                        .clickable { showSettings = true }
                ) {
                    Text(
                        text = errorMessage!!,
                        color = CodAmber,
                        style = MaterialTheme.typography.bodySmall,
                        modifier = Modifier.padding(12.dp)
                    )
                }
            }

            PullToRefreshBox(
                isRefreshing = isLoading,
                onRefresh = { refresh() },
                modifier = Modifier.fillMaxSize()
            ) {
                if (filteredItems.isEmpty() && !isLoading) {
                    Box(
                        modifier = Modifier.fillMaxSize(),
                        contentAlignment = Alignment.Center
                    ) {
                        Text(
                            text = if (selectedFilter == NewsFilter.BOOKMARKS)
                                "В избранном пока пусто"
                            else
                                "Новостей не найдено",
                            color = CodTextMuted
                        )
                    }
                } else {
                    LazyColumn(
                        contentPadding = PaddingValues(16.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp),
                        modifier = Modifier.fillMaxSize()
                    ) {
                        items(filteredItems, key = { it.id }) { item ->
                            NewsCard(
                                item = item,
                                isBookmarked = item.id in bookmarks,
                                onToggleBookmark = {
                                    bookmarks = repository.toggleBookmark(item.id)
                                },
                                onClick = { selectedItem = item }
                            )
                        }
                    }
                }
            }
        }
    }

    selectedItem?.let { item ->
        NewsDetailSheet(
            item = item,
            onDismiss = { selectedItem = null },
            onOpenUrl = { url ->
                val trimmed = url.trim()
                if (!trimmed.startsWith("http://") && !trimmed.startsWith("https://")) {
                    Toast.makeText(context, "Некорректная ссылка", Toast.LENGTH_SHORT).show()
                } else {
                    runCatching {
                        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(trimmed)))
                    }.onFailure {
                        Toast.makeText(context, "Не найден браузер для открытия ссылки", Toast.LENGTH_SHORT).show()
                    }
                }
            },
            onShare = { news ->
                runCatching {
                    val shareIntent = Intent(Intent.ACTION_SEND).apply {
                        type = "text/plain"
                        putExtra(Intent.EXTRA_TEXT, "${news.titleRu}\n\n${news.url}")
                    }
                    context.startActivity(Intent.createChooser(shareIntent, "Поделиться новостью"))
                }.onFailure {
                    Toast.makeText(context, "Не удалось открыть меню отправки", Toast.LENGTH_SHORT).show()
                }
            }
        )
    }

    if (showSettings) {
        SettingsDialog(
            currentUrl = repository.getFeedUrl(),
            cacheSize = repository.getCacheSizeMb(),
            onClearCache = {
                repository.clearCache()
            },
            onDismiss = { showSettings = false },
            onSave = { newUrl ->
                repository.setFeedUrl(newUrl)
                showSettings = false
                refresh()
            }
        )
    }
}

@Composable
private fun NewsCard(
    item: NewsItem,
    isBookmarked: Boolean,
    onToggleBookmark: () -> Unit,
    onClick: () -> Unit
) {
    Card(
        colors = CardDefaults.cardColors(containerColor = CodSurface),
        shape = RoundedCornerShape(14.dp),
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
                modifier = Modifier.fillMaxWidth()
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    val badgeColor = when {
                        item.isOfficial -> CodOrange
                        item.isLeak -> androidx.compose.ui.graphics.Color(0xFFB388FF)
                        else -> CodAmber
                    }
                    Box(
                        modifier = Modifier
                            .clip(RoundedCornerShape(6.dp))
                            .background(badgeColor.copy(alpha = 0.16f))
                            .padding(horizontal = 8.dp, vertical = 3.dp)
                    ) {
                        Text(
                            text = if (item.isLeak) "${item.sourceName} · СЛИВ/СЛУХ" else item.sourceName,
                            color = badgeColor,
                            style = MaterialTheme.typography.labelSmall,
                            fontWeight = FontWeight.SemiBold
                        )
                    }
                    Text(
                        text = formatRelativeTime(item.publishedAt),
                        color = CodTextMuted,
                        style = MaterialTheme.typography.labelSmall
                    )
                }
                IconButton(
                    onClick = onToggleBookmark,
                    modifier = Modifier.size(28.dp)
                ) {
                    Icon(
                        imageVector = if (isBookmarked) Icons.Filled.Bookmark else Icons.Outlined.BookmarkBorder,
                        contentDescription = "В избранное",
                        tint = if (isBookmarked) CodOrange else CodTextMuted
                    )
                }
            }

            if (!item.imageUrl.isNullOrBlank()) {
                Spacer(modifier = Modifier.height(10.dp))
                AsyncImage(
                    model = item.imageUrl,
                    contentDescription = null,
                    contentScale = ContentScale.Crop,
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(170.dp)
                        .clip(RoundedCornerShape(10.dp))
                )
            }

            Spacer(modifier = Modifier.height(10.dp))
            Text(
                text = item.titleRu,
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.Bold,
                color = CodTextPrimary
            )
            if (item.textRu != item.titleRu) {
                Spacer(modifier = Modifier.height(6.dp))
                Text(
                    text = item.textRu,
                    style = MaterialTheme.typography.bodyMedium,
                    color = CodTextMuted,
                    maxLines = 3,
                    overflow = TextOverflow.Ellipsis
                )
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun NewsDetailSheet(
    item: NewsItem,
    onDismiss: () -> Unit,
    onOpenUrl: (String) -> Unit,
    onShare: (NewsItem) -> Unit
) {
    var showOriginal by remember(item.id) { mutableStateOf(false) }

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        containerColor = CodSurface
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp)
                .padding(bottom = 28.dp)
        ) {
            Text(
                text = item.sourceName,
                color = CodOrange,
                style = MaterialTheme.typography.labelMedium,
                fontWeight = FontWeight.Bold
            )
            Spacer(modifier = Modifier.height(6.dp))
            Text(
                text = if (showOriginal) item.originalTitle else item.titleRu,
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.Bold,
                color = CodTextPrimary
            )
            Spacer(modifier = Modifier.height(12.dp))
            if (!item.imageUrl.isNullOrBlank()) {
                AsyncImage(
                    model = item.imageUrl,
                    contentDescription = null,
                    contentScale = ContentScale.Crop,
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(200.dp)
                        .clip(RoundedCornerShape(12.dp))
                )
                Spacer(modifier = Modifier.height(12.dp))
            }
            Text(
                text = if (showOriginal) item.originalText else item.textRu,
                style = MaterialTheme.typography.bodyLarge,
                color = CodTextPrimary
            )
            Spacer(modifier = Modifier.height(16.dp))
            Row(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.fillMaxWidth()
            ) {
                OutlinedButton(
                    onClick = { showOriginal = !showOriginal },
                    modifier = Modifier.weight(1f)
                ) {
                    Text(if (showOriginal) "На русском" else "Оригинал")
                }
                OutlinedButton(
                    onClick = { onShare(item) },
                    modifier = Modifier.weight(1f)
                ) {
                    Text("Поделиться")
                }
            }
            Spacer(modifier = Modifier.height(8.dp))
            Button(
                onClick = { onOpenUrl(item.url) },
                colors = ButtonDefaults.buttonColors(containerColor = CodOrange, contentColor = CodBg),
                modifier = Modifier.fillMaxWidth()
            ) {
                Text("Открыть источник", fontWeight = FontWeight.Bold)
            }
        }
    }
}

@Composable
private fun SettingsDialog(
    currentUrl: String,
    cacheSize: String,
    onClearCache: () -> Unit,
    onDismiss: () -> Unit,
    onSave: (String) -> Unit
) {
    var urlInput by remember { mutableStateOf(currentUrl) }
    var currentCache by remember { mutableStateOf(cacheSize) }

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = CodSurface,
        title = { Text("Настройки ленты", color = CodTextPrimary) },
        text = {
            Column {
                Text(
                    text = "Укажите ссылку на ваш файл news.json (GitHub Pages работает без VPN):",
                    style = MaterialTheme.typography.bodySmall,
                    color = CodTextMuted
                )
                Spacer(modifier = Modifier.height(10.dp))
                OutlinedTextField(
                    value = urlInput,
                    onValueChange = { urlInput = it },
                    singleLine = true,
                    label = { Text("URL ленты") }
                )
                Spacer(modifier = Modifier.height(14.dp))
                OutlinedButton(
                    onClick = {
                        onClearCache()
                        currentCache = "0.0 МБ"
                    },
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text("Очистить кэш ($currentCache)", color = CodTextPrimary)
                }
            }
        },
        confirmButton = {
            Button(
                onClick = { onSave(urlInput) },
                colors = ButtonDefaults.buttonColors(containerColor = CodOrange, contentColor = CodBg)
            ) {
                Text("Сохранить")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text("Отмена", color = CodTextMuted)
            }
        }
    )
}

private fun formatRelativeTime(isoString: String): String {
    if (isoString.isBlank()) return ""
    return runCatching {
        val instant = Instant.parse(isoString)
        val minutes = Duration.between(instant, Instant.now()).toMinutes()
        when {
            minutes < 1 -> "только что"
            minutes < 60 -> "$minutes мин назад"
            minutes < 1440 -> "${minutes / 60} ч назад"
            else -> "${minutes / 1440} дн назад"
        }
    }.getOrDefault("")
}
