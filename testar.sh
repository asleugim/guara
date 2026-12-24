#!/usr/bin/env bash
# Roda lint e testes em um contêiner descartável, sem tocar no Home Assistant em uso.
set -euo pipefail
cd "$(dirname "$0")"
docker build -q -t guara-testes -f Dockerfile.testes . >/dev/null
roda() { docker run --rm --cpus 3 --memory 3g -v "$PWD:/projeto:ro" guara-testes "$@"; }
roda sh -c "ruff check --no-cache custom_components tests && ruff format --no-cache --check custom_components tests" & lint=$!
roda python -m pytest -q -p no:cacheprovider -n 4 --timeout 60 --show-capture=no -W ignore --tb=line & testes=$!
falhou=0
wait $lint || falhou=1
wait $testes || falhou=1
exit $falhou
