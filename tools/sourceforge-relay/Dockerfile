FROM python:3.12-alpine@sha256:8c37df459620ab644e3142a181e01740087b8ad1b0fe52b82529949098fb8e10
RUN apk add --no-cache bash ca-certificates coreutils diffutils openssh-client rsync \
    && adduser -D -h /home/mirror mirror
WORKDIR /app
COPY scripts/cdn_bundle.py scripts/ota.py scripts/sf-transfer.sh scripts/transfers.py ./scripts/
COPY ota/checksums/ ./ota/checksums/
COPY relay.py known_hosts ./
# An operator can prepare the context with umask 077. The unprivileged
# uploader needs to read these public files without owning them.
RUN chmod -R a+rX /app
USER mirror
EXPOSE 8080
ENTRYPOINT ["python3", "-B", "-u", "relay.py"]
