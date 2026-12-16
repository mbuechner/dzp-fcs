FROM docker.io/library/maven:3-amazoncorretto-25@sha256:268b61031df9f2df64eca05a16bba56daae015ee976f3c5baa469db7d682536c AS build
WORKDIR /build
COPY pom.xml .
COPY src ./src
ARG SOURCE_DATE_EPOCH
RUN if [ -n "${SOURCE_DATE_EPOCH}" ]; then \
      set -- "-Dproject.build.outputTimestamp=${SOURCE_DATE_EPOCH}"; \
    fi \
 && mvn -B -ntp "$@" package

# Tomcat 9 provides the javax.servlet API required by the WAR.
FROM docker.io/library/tomcat:11-jre25-temurin-noble@sha256:df9e08b459b7cb8bc9a98820f5a61cb8e88686c0af20f12716fe3f8dc2b72512 AS tomcat
RUN rm -rf "${CATALINA_HOME}/native-jni-lib" "${CATALINA_HOME}/webapps.dist" \
           "${CATALINA_HOME}/webapps/"*

FROM docker.io/library/amazoncorretto:25@sha256:a63dc70f13a34fb06b083223f4576b1f69ee7f0275d1a2344f6d51cb10f612b4
LABEL maintainer="Michael Büchner <m.buechner@dnb.de>"

# The Corretto image still contains expat 2.8.3. Use a fixed AL2023 snapshot.
RUN dnf --releasever=2023.12.20261211 -y upgrade expat && dnf clean all

ENV CATALINA_HOME=/usr/local/tomcat \
    DZP_FCS_CONTEXT_PATH=/
ENV PATH="${CATALINA_HOME}/bin:${PATH}"
WORKDIR ${CATALINA_HOME}
COPY --from=tomcat /usr/local/tomcat/ ./

# The entrypoint deploys this one WAR using the configured context path.
COPY --from=build /build/target/dzp-fcs.war /build/target/dzp-fcs-sbom.json ./dzp-fcs/
COPY config/docker-entrypoint.sh /usr/local/bin/dzp-fcs-entrypoint.sh

# Resolve connector and web.xml ${ENV_NAME:-default} values directly through Tomcat.
COPY config/tomcat/server.xml ./conf/server.xml
RUN sed -i 's/\r$//' /usr/local/bin/dzp-fcs-entrypoint.sh \
 && printf '\n%s\n' \
    'org.apache.tomcat.util.digester.PROPERTY_SOURCE=org.apache.tomcat.util.digester.EnvironmentPropertySource' \
    >> "${CATALINA_HOME}/conf/catalina.properties" \
 && mkdir -p logs temp webapps work \
 && chgrp -R 0 logs temp webapps work \
 && chmod -R g=u logs temp webapps work

# The entrypoint deploys the WAR and Tomcat writes here even on a read-only root.
VOLUME ["/usr/local/tomcat/webapps", "/usr/local/tomcat/work", "/usr/local/tomcat/temp", "/usr/local/tomcat/logs"]
EXPOSE 8080
USER 10001:0
ENTRYPOINT ["sh", "/usr/local/bin/dzp-fcs-entrypoint.sh"]
CMD ["catalina.sh", "run"]
