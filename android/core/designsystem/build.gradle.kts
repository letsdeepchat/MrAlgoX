plugins { id("mralgox.android.library") }

android { namespace = "com.mralgox.core.designsystem" }

dependencies {
    implementation(platform(libs.compose.bom))
    api(libs.compose.material3)
}
