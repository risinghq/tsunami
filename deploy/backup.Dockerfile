FROM postgres:19-alpine

RUN apk add --no-cache restic rclone \
 && adduser -D -u 10001 backup \
 && install -d -o backup /backup

COPY deploy/backup/tsdhn-backup /usr/local/bin/tsdhn-backup

USER backup
WORKDIR /backup
ENTRYPOINT ["tsdhn-backup"]
CMD ["schedule"]
