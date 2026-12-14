import java.util.Properties
import java.util.Base64

plugins {
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

val releaseKeysFile = rootProject.file(
    System.getenv("LYNVERIS_ANDROID_SIGNING_PROPERTIES") ?: "key.properties"
)
val releaseKeys = Properties()
val dartDefines = (project.findProperty("dart-defines") as? String).orEmpty()
    .split(",").mapNotNull { encoded ->
        runCatching { String(Base64.getDecoder().decode(encoded), Charsets.UTF_8) }.getOrNull()
    }
// Flutter test builds a generated listener target, so inspect its native-report define too.
val integrationBuild = dartDefines.any {
    it.startsWith("INTEGRATION_TEST_SHOULD_REPORT_RESULTS_TO_NATIVE=")
}
val localRelease = "LYNVERIS_LOCAL_RELEASE=true" in dartDefines
val pilotDebugSigning = "LYNVERIS_HOSTED_ANDROID=true" in dartDefines &&
    !localRelease && System.getenv("LYNVERIS_PILOT_DEBUG_SIGNING") == "true"
val qaBuild = project.findProperty("lynverisQa") == "true" ||
    (project.findProperty("target") as? String)?.contains("integration_test") == true ||
    integrationBuild
if (releaseKeysFile.exists()) {
    releaseKeysFile.inputStream().use { releaseKeys.load(it) }
}

android {
    namespace = "vn.lynveris.lynveris"
    compileSdk = flutter.compileSdkVersion
    ndkVersion = flutter.ndkVersion

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        applicationId = when {
            qaBuild -> "vn.lynveris.lynveris.qa"
            localRelease -> "vn.lynveris.lynveris.local"
            else -> "vn.lynveris.lynveris"
        }
        manifestPlaceholders["lynverisLabel"] = when {
            qaBuild -> "Lynveris QA"
            localRelease -> "Lynveris Local"
            else -> "Lynveris"
        }
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        minSdk = flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        // Uses the version code from pubspec.yaml. When using split APKs, 1000 * ABI_VERSION
        // is added automatically by Flutter. (https://developer.android.com/studio/build/configure-apk-splits#configure-APK-versions)
        // You can force using the value of versionCode by specifying the `-P force-version-code-ignoring-abi=true`
        // flag during build.
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    signingConfigs {
        if (releaseKeysFile.exists()) {
            create("release") {
                keyAlias = releaseKeys["keyAlias"] as String
                keyPassword = releaseKeys["keyPassword"] as String
                storeFile = file(releaseKeys["storeFile"] as String)
                storePassword = releaseKeys["storePassword"] as String
            }
        }
    }
    buildTypes {
        configureEach {
            manifestPlaceholders["lynverisNetworkConfig"] = if (name == "release" && !localRelease)
                "@xml/network_security_config_https" else "@xml/network_security_config"
        }
        release {
            signingConfig = signingConfigs.findByName("release")
                ?: if (pilotDebugSigning) signingConfigs.getByName("debug") else null
        }
    }
}

gradle.taskGraph.whenReady {
    if (!releaseKeysFile.exists() && !pilotDebugSigning && allTasks.any { it.name.contains("Release") }) {
        throw GradleException("Release signing required: create android/key.properties; see README. Debug builds need no release key.")
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

flutter {
    source = "../.."
}

dependencies {
    // JVM unit tests for LinkExtractor (pure Kotlin): ./gradlew :app:testDebugUnitTest
    testImplementation("junit:junit:4.12")
}
