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
    // Security overrides on top of the Boot 3.5.16 BOM (Trivy CRITICAL findings, 2026-12-04; see docs/troubleshooting).
    extra["tomcat.version"] = "10.1.62"
    extra["netty.version"] = "4.1.141.Final"
    extra["jackson-bom.version"] = "2.21.7"
    extra["postgresql.version"] = "42.7.12"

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
