plugins { `java-library` }

dependencies {
    api("com.fasterxml.jackson.core:jackson-databind")
    api("com.fasterxml.jackson.datatype:jackson-datatype-jsr310")
    api("org.slf4j:slf4j-api")

    compileOnly("org.springframework.boot:spring-boot-autoconfigure")
    compileOnly("org.springframework.boot:spring-boot-starter-web")
    compileOnly("org.springframework.boot:spring-boot-starter-validation")
    compileOnly("org.springframework:spring-jdbc")
    compileOnly("org.springframework:spring-tx")
    compileOnly("org.springframework.kafka:spring-kafka")
    compileOnly("io.micrometer:micrometer-core")
    compileOnly("io.micrometer:micrometer-tracing")

    testImplementation("org.springframework.boot:spring-boot-starter-web")
}
