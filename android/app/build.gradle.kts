plugins { id("mralgox.android.application") }

android {
    namespace = "com.mralgox.trade"
    defaultConfig {
        applicationId = "com.mralgox.trade"
        versionCode = 1
        versionName = "0.0.1"
    }

    // Two packages that install side by side and cannot be mistaken for each other.
    // The live flavour carries no trading ability of its own: the server decides.
    flavorDimensions += "mode"
    productFlavors {
        create("shadow") {
            dimension = "mode"
            applicationIdSuffix = ".shadow"
        }
        create("live") { dimension = "mode" }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"))
        }
    }
}

dependencies {
    implementation(project(":core:model"))
    implementation(project(":core:designsystem"))
    implementation(platform(libs.compose.bom))
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.compose.ui)
    implementation(libs.compose.ui.tooling.preview)
    debugImplementation(libs.compose.ui.tooling)
    implementation(libs.hilt.android)
    ksp(libs.hilt.compiler)
    testImplementation(libs.junit)
}
