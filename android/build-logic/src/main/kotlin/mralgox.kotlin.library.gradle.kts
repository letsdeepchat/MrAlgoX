// Pure Kotlin module: no Android imports are possible here.
plugins {
    id("org.jetbrains.kotlin.jvm")
    id("org.jlleitschuh.gradle.ktlint")
}

kotlin {
    explicitApi()
    compilerOptions {
        allWarningsAsErrors.set(true)
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.fromTarget(catalogString("java")))
    }
}

java {
    sourceCompatibility = JavaVersion.toVersion(catalogString("java"))
    targetCompatibility = JavaVersion.toVersion(catalogString("java"))
}

ktlint { version.set(catalogString("ktlint")) }

dependencies {
    "testImplementation"(catalog.findLibrary("junit").get())
}
