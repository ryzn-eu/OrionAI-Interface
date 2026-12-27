plugins {
    kotlin("jvm")
    application
}
kotlin {
    jvmToolchain(17)
    sourceSets["main"].kotlin.srcDir("../shared")
}
sourceSets["main"].resources.srcDir("../resources")
dependencies { implementation("org.json:json:20250517") }
application { mainClass.set("ai.orion.DesktopKt") }
