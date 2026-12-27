# Orion AI 0.1 · Client di prova

Le quattro interfacce inviano richieste HTTPS al Worker di Orion AI. La chat testuale conserva il contesto nella sessione in memoria. I client offrono Flash, Advance, Pime, Magicants e Infinity. Il codice della lingua iniziale arriva dalla stima del Paese di Cloudflare e dalla lingua del dispositivo. Per modificarlo inserire un codice come it, ro, pt-BR o zh-Hant. Le etichette native sono incluse per 14 lingue, con fallback inglese. La cronologia non è sincronizzata. Per conoscere il trattamento dei dati consultare https://orion-ai.it/it/#privacy .

Le app sono prototipi. Login, cronologia persistente, voce, studio delle app e desktop remoto rimangono disponibili nella versione web. Non è stato preparato alcun pacchetto OEX.

## Android

Aprire native come progetto Gradle in Android Studio con SDK 35 e JDK 17. Gradle 8.12.1, task :android:assembleDebug. L’APK di prova è firmato con una chiave locale di debug esclusa dal repository. Android 8 o successivo. Il pacchetto non è destinato allo store.

## Debian e Windows

L’interfaccia è scritta in Kotlin/JVM e Swing. Con Gradle 8.12.1 e JDK 17 eseguire :desktop:run. Debian richiede una JVM con supporto grafico. Installare il pacchetto con apt e avviare orion-ai. Su Windows x64 estrarre tutto lo ZIP e avviare Orion.exe. Conservare le cartelle lib e runtime accanto al programma. Il launcher di prova non è firmato.

## Compilazione diretta su Linux

compile.sh usa KOTLIN_LIB (lib di Gradle 8.12.1), JSON_JAR (org.json 20250517), SDK (directory contenente android.jar di Android 35) e BUILD_TOOLS (build-tools 35.0.0). Richiede Java 21, Node e zip. package.sh usa inoltre LAUNCH4J (Launch4j 3.50, librerie, head e bin per Linux) e JRE_WINDOWS (cartella del runtime Temurin 21 x64 Windows). I file generati restano in build.

## iOS

Aprire ios/Orion.xcodeproj in Xcode 15 o successivo, selezionare un simulatore iOS 16 o successivo. Per un dispositivo fisico impostare il team di firma e un identificatore disponibile. La versione SwiftUI richiede una verifica su macOS prima della distribuzione.
