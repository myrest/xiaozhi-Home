#!/usr/bin/env bash
set -euo pipefail

printf '%s\n' 'Upstream sync is disabled: the rsync workflow can overwrite local server changes.' >&2
printf '%s\n' 'Use Git-based upstream integration after establishing and verifying its baseline.' >&2
exit 1
