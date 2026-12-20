package com.codnews.app

import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Build
import androidx.compose.material.icons.filled.Newspaper
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import com.codnews.app.data.AppUpdateInfo
import com.codnews.app.data.NewsRepository
import com.codnews.app.ui.LoadoutsScreen
import com.codnews.app.ui.NewsScreen
import com.codnews.app.ui.theme.CodBg
import com.codnews.app.ui.theme.CodNewsTheme
import com.codnews.app.ui.theme.CodOrange
import com.codnews.app.ui.theme.CodSurface
import com.codnews.app.ui.theme.CodTextMuted
import com.codnews.app.ui.theme.CodTextPrimary
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()

        setContent {
            CodNewsTheme {
                val repository = remember { NewsRepository(applicationContext) }
                var selectedTab by remember { mutableIntStateOf(0) }
                var updateInfo by remember { mutableStateOf<AppUpdateInfo?>(null) }
                var isDownloadingUpdate by remember { mutableStateOf(false) }
                val scope = rememberCoroutineScope()

                LaunchedEffect(Unit) {
                    updateInfo = repository.checkForAppUpdate()
                }

                Scaffold(
                    containerColor = CodBg,
                    bottomBar = {
                        NavigationBar(containerColor = CodSurface) {
                            NavigationBarItem(
                                selected = selectedTab == 0,
                                onClick = { selectedTab = 0 },
                                icon = { Icon(Icons.Default.Newspaper, contentDescription = "Новости") },
                                label = { Text("Новости") },
                                colors = NavigationBarItemDefaults.colors(
                                    selectedIconColor = CodOrange,
                                    selectedTextColor = CodOrange,
                                    unselectedIconColor = CodTextMuted,
                                    unselectedTextColor = CodTextMuted,
                                    indicatorColor = CodOrange.copy(alpha = 0.15f)
                                )
                            )
                            NavigationBarItem(
                                selected = selectedTab == 1,
                                onClick = { selectedTab = 1 },
                                icon = { Icon(Icons.Default.Build, contentDescription = "Сборки") },
                                label = { Text("Сборки") },
                                colors = NavigationBarItemDefaults.colors(
                                    selectedIconColor = CodOrange,
                                    selectedTextColor = CodOrange,
                                    unselectedIconColor = CodTextMuted,
                                    unselectedTextColor = CodTextMuted,
                                    indicatorColor = CodOrange.copy(alpha = 0.15f)
                                )
                            )
                        }
                    }
                ) { innerPadding ->
                    Box(
                        modifier = Modifier
                            .fillMaxSize()
                            .padding(bottom = innerPadding.calculateBottomPadding())
                    ) {
                        if (selectedTab == 0) {
                            NewsScreen(repository = repository)
                        } else {
                            LoadoutsScreen(repository = repository)
                        }
                    }
                }

                updateInfo?.let { info ->
                    AlertDialog(
                        onDismissRequest = { if (!isDownloadingUpdate) updateInfo = null },
                        containerColor = CodSurface,
                        title = {
                            Text("Доступно обновление ${info.versionName}", color = CodTextPrimary)
                        },
                        text = {
                            Text(
                                text = if (isDownloadingUpdate)
                                    "Скачивание APK... Старый файл кэша будет удалён автоматически."
                                else
                                    "Вышла новая версия приложения. Обновить сейчас?",
                                color = CodTextMuted
                            )
                        },
                        confirmButton = {
                            Button(
                                enabled = !isDownloadingUpdate,
                                onClick = {
                                    isDownloadingUpdate = true
                                    scope.launch {
                                        val res = repository.downloadAndInstallUpdate(info.apkUrl)
                                        isDownloadingUpdate = false
                                        if (res.isSuccess) {
                                            updateInfo = null
                                        }
                                        res.onFailure {
                                            Toast.makeText(
                                                this@MainActivity,
                                                it.message ?: "Ошибка обновления",
                                                Toast.LENGTH_LONG
                                            ).show()
                                        }
                                    }
                                },
                                colors = ButtonDefaults.buttonColors(containerColor = CodOrange, contentColor = CodBg)
                            ) {
                                Text(if (isDownloadingUpdate) "Загрузка..." else "Обновить")
                            }
                        },
                        dismissButton = {
                            if (!isDownloadingUpdate) {
                                TextButton(onClick = { updateInfo = null }) {
                                    Text("Позже", color = CodTextMuted)
                                }
                            }
                        }
                    )
                }
            }
        }
    }
}
