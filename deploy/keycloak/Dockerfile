# syntax=docker/dockerfile:1.6
FROM quay.io/keycloak/keycloak:26.8.2-5@sha256:8671e6d0c04be1cbad611282a4f01180c548af08a2b028686b00245e90c24406

# Fail if an upstream refresh moves the JAR or introduces another Guava copy.
# Quarkus records the original path in its classpath index.
RUN set -- /opt/keycloak/lib/lib/main/com.google.guava.guava-*.jar && \
    test "$#" -eq 1 && \
    test "$1" = /opt/keycloak/lib/lib/main/com.google.guava.guava-33.6.0-jre.jar && \
    test -f "$1"

# CVE-2026-102554 is fixed in the replacement JAR. Its embedded metadata
# identifies the actual version, independently of the original path.
ADD --checksum=sha256:b530942257fb935f8b2cfaa5f8eb5bd59c555fd8e8d01b8ce98912e077ea606c \
    --chown=1000:0 --chmod=0644 \
    https://repo.maven.apache.org/maven2/com/google/guava/guava/33.7.2-jre/guava-33.7.2-jre.jar \
    /opt/keycloak/lib/lib/main/com.google.guava.guava-33.6.0-jre.jar

RUN /opt/keycloak/bin/kc.sh build --db=postgres --health-enabled=true
