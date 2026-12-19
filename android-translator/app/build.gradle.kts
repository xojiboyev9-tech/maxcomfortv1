import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "uz.tarjimon.overlay"
    compileSdk = 35

    defaultConfig {
        applicationId = "uz.tarjimon.overlay"
        minSdk = 29          // Android 10 — ichki ovozni yozib olish shu versiyadan boshlab bor
        targetSdk = 35
        versionCode = 1
        versionName = "1.0"
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            // Shaxsiy foydalanish uchun: release ham debug kaliti bilan imzolanadi
            signingConfig = signingConfigs.getByName("debug")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}
