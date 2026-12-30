plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.plugin.compose")
    id("org.jlleitschuh.gradle.ktlint")
    id("com.google.devtools.ksp")
    id("com.google.dagger.hilt.android")
}

android {
    compileSdk {
        version = release(catalogInt("compile-sdk")) { minorApiLevel = catalogInt("compile-sdk-minor") }
    }
    defaultConfig {
        minSdk = catalogInt("min-sdk")
        targetSdk = catalogInt("target-sdk")
    }
    compileOptions {
        sourceCompatibility = JavaVersion.toVersion(catalogString("java"))
        targetCompatibility = JavaVersion.toVersion(catalogString("java"))
    }
    buildFeatures { compose = true }
    lint {
        warningsAsErrors = true
        // Version freshness is reviewed by hand; a new release must not break an unrelated build.
        disable += setOf("GradleDependency", "NewerVersionAvailable", "AndroidGradlePluginVersion")
    }
}

ktlint {
    version.set(catalogString("ktlint"))
    android.set(true)
}
