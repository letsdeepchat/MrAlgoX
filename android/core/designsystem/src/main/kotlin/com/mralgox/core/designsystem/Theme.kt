package com.mralgox.core.designsystem

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

/** Shadow is blue and live is amber, so the two builds never look alike. */
enum class TradingMode { SHADOW, LIVE }

private val ShadowLight = lightColorScheme(primary = Color(0xFF1B5FAA), onPrimary = Color.White)
private val ShadowDark = darkColorScheme(primary = Color(0xFFA6C8FF), onPrimary = Color(0xFF00315F))
private val LiveLight = lightColorScheme(primary = Color(0xFF8A5100), onPrimary = Color.White)
private val LiveDark = darkColorScheme(primary = Color(0xFFFFB86E), onPrimary = Color(0xFF4A2800))

@Composable
fun MrAlgoXTheme(
    mode: TradingMode,
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit,
) {
    val colours =
        when (mode) {
            TradingMode.SHADOW -> if (darkTheme) ShadowDark else ShadowLight
            TradingMode.LIVE -> if (darkTheme) LiveDark else LiveLight
        }
    MaterialTheme(colorScheme = colours, content = content)
}
