plugins {
    alias(libs.plugins.spring.boot) apply false
    alias(libs.plugins.spring.dependency.management) apply false
}

val springCloudVersion = libs.versions.spring.cloud.get()
val testcontainersVersion = libs.versions.testcontainers.get()
val springBootVersion = libs.versions.spring.boot.get()

allprojects {
    group = "com.devops.ticketing"
    version = "0.1.3"
    repositories { mavenCentral() }
}

subprojects {
    apply(plugin = "java")
    apply(plugin = "io.spring.dependency-management")

    extra["testcontainers.version"] = testcontainersVersion
    // CVE-2026-118028 (CRITICAL, fixed in 11.0.29); drop once the Boot version we use manages Tomcat >= 11.0.29.
    extra["tomcat.version"] = "11.0.29"
    // Boot 4.0.10 manages Framework 7.0.11, Tomcat 11.0.27, Netty 4.2.20, PostgreSQL 42.7.14: the Boot 3.5 pins (tomcat/netty/jackson/postgresql) are gone.

    configure<io.spring.gradle.dependencymanagement.dsl.DependencyManagementExtension> {
        imports {
            mavenBom("org.springframework.boot:spring-boot-dependencies:$springBootVersion")
            mavenBom("org.springframework.cloud:spring-cloud-dependencies:$springCloudVersion")
        }
        dependencies {
            dependencySet("org.bouncycastle:1.87") {
                entry("bcprov-jdk18on"); entry("bcpkix-jdk18on"); entry("bcutil-jdk18on")
            }
            dependency("org.xerial.snappy:snappy-java:1.1.10.9")
            dependency("at.yawk.lz4:lz4-java:1.11.4")
        }
    }

    configure<JavaPluginExtension> {
        toolchain { languageVersion.set(JavaLanguageVersion.of(21)) }
    }

    tasks.withType<JavaCompile>().configureEach {
        options.encoding = "UTF-8"
        options.compilerArgs.addAll(listOf("-parameters", "-Xlint:deprecation"))
    }

    dependencies {
        "testImplementation"("org.springframework.boot:spring-boot-starter-test")
        "testRuntimeOnly"("org.junit.platform:junit-platform-launcher")
    }

    // `./gradlew test` = unit tests only. `./gradlew integrationTest` = Testcontainers (needs Docker).
    tasks.named<Test>("test") {
        useJUnitPlatform { excludeTags("integration") }
    }
    tasks.withType<Test>().configureEach {
        testLogging {
            events("passed", "skipped", "failed")
            showStandardStreams = false
            exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL
        }
    }

    val sourceSets = the<SourceSetContainer>()
    tasks.register<Test>("integrationTest") {
        description = "Runs @Tag(\"integration\") Testcontainers tests (requires a Docker daemon)."
        group = "verification"
        testClassesDirs = sourceSets["test"].output.classesDirs
        classpath = sourceSets["test"].runtimeClasspath
        useJUnitPlatform { includeTags("integration") }
        shouldRunAfter(tasks.named("test"))
    }
}
