package com.codnews.app.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

val CodOrange = Color(0xFFFF6B00)
val CodAmber = Color(0xFFE5A93C)
val CodBg = Color(0xFF0D0F12)
val CodSurface = Color(0xFF161A20)
val CodSurfaceAlt = Color(0xFF1E242C)
val CodTextPrimary = Color(0xFFEEF2F6)
val CodTextMuted = Color(0xFF9AA4B2)

private val DarkScheme = darkColorScheme(
    primary = CodOrange,
    secondary = CodAmber,
    background = CodBg,
    surface = CodSurface,
    surfaceVariant = CodSurfaceAlt,
    onPrimary = Color.Black,
    onBackground = CodTextPrimary,
    onSurface = CodTextPrimary,
    onSurfaceVariant = CodTextMuted
)

@Composable
fun CodNewsTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = DarkScheme,
        content = content
    )
}
