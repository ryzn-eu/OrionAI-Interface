plugins {
    id("com.android.application")
    kotlin("android")
}
android {
    namespace = "ai.orion.horizon"
    compileSdk = 35
    defaultConfig {
        applicationId = "ai.orion.horizon"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "0.1"
    }
    sourceSets["main"].apply {
        java.srcDirs("src/main/kotlin", "../shared")
        assets.srcDirs("../resources")
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}
kotlin { jvmToolchain(17) }
