#!/usr/bin/env bash
set -euo pipefail
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
lab_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
exec python3 "$lab_dir/deploy.py"
