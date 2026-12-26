#!/bin/sh
set -e
echo 'Updating ClamAV signatures...'
freshclam --quiet || echo 'freshclam failed; using bundled signatures'
exec python -m modules.messaging.scan_worker