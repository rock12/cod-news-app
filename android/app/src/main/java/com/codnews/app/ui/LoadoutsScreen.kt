package com.codnews.app.ui

import android.widget.Toast
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Clear
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.codnews.app.data.LoadoutClassFilter
import com.codnews.app.data.NewsRepository
import com.codnews.app.data.WeaponLoadout
import com.codnews.app.ui.theme.*
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LoadoutsScreen(
    repository: NewsRepository,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val clipboard = LocalClipboardManager.current
    val scope = rememberCoroutineScope()

    var loadouts by remember { mutableStateOf(repository.getCachedLoadouts()) }
    var isLoading by remember { mutableStateOf(false) }
    var errorMessage by remember { mutableStateOf<String?>(null) }
    var selectedClass by remember { mutableStateOf(LoadoutClassFilter.ALL) }
    var searchQuery by remember { mutableStateOf("") }

    fun refresh() {
        if (isLoading) return
        scope.launch {
            isLoading = true
            errorMessage = null
            repository.fetchLoadouts().fold(
                onSuccess = { list -> loadouts = list },
                onFailure = { err -> errorMessage = err.message ?: "Ошибка загрузки сборок" }
            )
            isLoading = false
        }
    }

    LaunchedEffect(Unit) {
        if (loadouts.isEmpty() || repository.shouldAutoFetchLoadouts()) {
            refresh()
        }
    }

    val filtered = remember(loadouts, selectedClass, searchQuery) {
        loadouts.filter { item ->
            val matchesClass = selectedClass.code == null ||
                item.weaponClass.equals(selectedClass.code, ignoreCase = true)
            val q = searchQuery.trim()
            val matchesQuery = q.isEmpty() ||
                item.weapon.contains(q, ignoreCase = true) ||
                item.roleRu.contains(q, ignoreCase = true)
            matchesClass && matchesQuery
        }
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(CodBg)
    ) {
        TopAppBar(
            title = {
                Column {
                    Text(
                        text = "СБОРКИ WARZONE",
                        fontWeight = FontWeight.Bold,
                        color = CodOrange
                    )
                    Text(
                        text = "Актуальная мета и обвесы на русском",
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
            }
        )

        OutlinedTextField(
            value = searchQuery,
            onValueChange = { searchQuery = it },
            placeholder = { Text("Поиск оружия (XM4, Kar98k, C9)...", color = CodTextMuted) },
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
            LoadoutClassFilter.entries.forEach { filter ->
                FilterChip(
                    selected = selectedClass == filter,
                    onClick = { selectedClass = filter },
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
            if (filtered.isEmpty() && !isLoading) {
                Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    Text("Сборки не найдены", color = CodTextMuted)
                }
            } else {
                LazyColumn(
                    contentPadding = PaddingValues(16.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                    modifier = Modifier.fillMaxSize()
                ) {
                    items(filtered, key = { it.id }) { loadout ->
                        LoadoutCard(
                            loadout = loadout,
                            onCopy = {
                                val summary = buildString {
                                    appendLine("${loadout.weapon} (${loadout.roleRu})")
                                    loadout.attachments.forEach { att ->
                                        appendLine("• ${att.slot}: ${att.name}")
                                    }
                                }
                                clipboard.setText(AnnotatedString(summary.trim()))
                                Toast.makeText(context, "Сборка ${loadout.weapon} скопирована", Toast.LENGTH_SHORT).show()
                            }
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun LoadoutCard(
    loadout: WeaponLoadout,
    onCopy: () -> Unit
) {
    Card(
        colors = CardDefaults.cardColors(containerColor = CodSurface),
        shape = RoundedCornerShape(14.dp),
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
                modifier = Modifier.fillMaxWidth()
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        Text(
                            text = loadout.weapon,
                            style = MaterialTheme.typography.titleMedium,
                            fontWeight = FontWeight.Bold,
                            color = CodTextPrimary
                        )
                        val tierColor = if (loadout.tier.equals("META", ignoreCase = true)) CodOrange else CodAmber
                        Box(
                            modifier = Modifier
                                .clip(RoundedCornerShape(6.dp))
                                .background(tierColor.copy(alpha = 0.16f))
                                .padding(horizontal = 7.dp, vertical = 2.dp)
                        ) {
                            Text(
                                text = loadout.tier,
                                color = tierColor,
                                style = MaterialTheme.typography.labelSmall,
                                fontWeight = FontWeight.Bold
                            )
                        }
                    }
                    if (loadout.roleRu.isNotBlank()) {
                        Spacer(modifier = Modifier.height(2.dp))
                        Text(
                            text = "${loadout.weaponClass} · ${loadout.roleRu}",
                            style = MaterialTheme.typography.bodySmall,
                            color = CodTextMuted
                        )
                    }
                }

                IconButton(onClick = onCopy) {
                    Icon(
                        imageVector = Icons.Default.ContentCopy,
                        contentDescription = "Скопировать сборку",
                        tint = CodOrange
                    )
                }
            }

            Spacer(modifier = Modifier.height(10.dp))
            HorizontalDivider(color = CodSurfaceAlt)
            Spacer(modifier = Modifier.height(8.dp))

            loadout.attachments.forEach { att ->
                Row(
                    horizontalArrangement = Arrangement.SpaceBetween,
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(vertical = 3.dp)
                ) {
                    Text(
                        text = att.slot,
                        style = MaterialTheme.typography.bodySmall,
                        color = CodTextMuted
                    )
                    Text(
                        text = att.name,
                        style = MaterialTheme.typography.bodySmall,
                        fontWeight = FontWeight.SemiBold,
                        color = CodTextPrimary
                    )
                }
            }
        }
    }
}
