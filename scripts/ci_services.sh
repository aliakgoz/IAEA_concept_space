#!/usr/bin/env bash
# Install the test services in a fresh directory on a disposable Linux amd64 runner.
set -euo pipefail

target=${1:?Supply a new installation directory}
mkdir -m 700 "$target"
target=$(realpath "$target")
mkdir "$target/bin" "$target/build"
cd "$target/build"
jobs=${ESKU_BUILD_JOBS:-4}

fetch() {
    local url=$1 digest=$2 file=${1##*/}
    if [[ -n ${ESKU_CI_ARCHIVES:-} && -f $ESKU_CI_ARCHIVES/$file ]]; then
        cp "$ESKU_CI_ARCHIVES/$file" "$file"
    else
        curl --proto '=https' --proto-redir '=https' --fail --silent --show-error \
            --location --retry 3 --max-time 240 --output "$file" "$url"
    fi
    echo "$digest  $file" | sha256sum --check -
}

fetch https://ftp.postgresql.org/pub/source/v17.12/postgresql-17.12.tar.bz2 \
    9cf136a703d8ee2f83465c43be4e9e8e7930c82b0bfba13be7e2537be769ac55
tar -xjf postgresql-17.12.tar.bz2
(
    cd postgresql-17.12
    ./configure --prefix="$target" --without-icu --without-readline --without-zlib >configure.log
    make -s -j "$jobs" && make -s install
)
"$target/bin/postgres" --version

fetch https://dl.google.com/go/go1.24.8.linux-amd64.tar.gz \
    6842c516ca66c89d648a7f1dbe28e28c47b61b59f8f06633eb2ceb1188e9251d
tar -xzf go1.24.8.linux-amd64.tar.gz
# Use the Go checksum database and verify the direct module before building.
export GOTOOLCHAIN=local GOBIN="$target/bin" GOSUMDB=sum.golang.org
export GOROOT="$PWD/go"
module=github.com/minio/minio@v0.0.0-20251015172955-9e49d5e7a648
"$GOROOT/bin/go" mod download -json "$module" >minio.json
python -c 'import json,sys
if json.load(open("minio.json"))["Sum"] != "h1:6TdolSCLSs2nwm8i0PpWDqf9iX2Ty9WQK8wmr7dCnUM=":
    sys.exit("MinIO module digest mismatch")'
"$GOROOT/bin/go" install -p "$jobs" -trimpath "$module"

fetch 'https://deb.debian.org/debian/pool/main/m/minio-client/minio-client_0.0~20250403-3+b3_amd64.deb' \
    6f1bb1e8362275abe837ac9918861b34cdddb1756d343631dd3ac57513a28140
dpkg-deb -x minio-client_*.deb client
install client/usr/bin/minio-client "$target/bin/minio-client"

fetch https://dist.neo4j.org/neo4j-community-5.26.35-unix.tar.gz \
    974b2233bcfe9e7527dbe9aa2e4e5bb648f84156af55d8e986b946dcbb07822b
tar -xzf neo4j-community-5.26.35-unix.tar.gz -C "$target"

fetch https://github.com/qdrant/qdrant/releases/download/v1.20.4/qdrant-x86_64-unknown-linux-musl.tar.gz \
    fedecfafd69993441912f779323b8a016145c05ec00feafc13ca71984c09fe38
tar -xzf qdrant-x86_64-unknown-linux-musl.tar.gz -C "$target/bin" qdrant

fetch https://download.redis.io/releases/redis-8.12.2.tar.gz \
    4e8d8d5d9922eff2357a1c091bf1dc88438c3cded5dd1a826b38d0a8dd667c00
tar -xzf redis-8.12.2.tar.gz
make -s -C redis-8.12.2 -j "$jobs" OPTIMIZATION=-O2 MALLOC=libc BUILD_TLS=no redis-server
install redis-8.12.2/src/redis-server "$target/bin/redis-server"

fetch https://github.com/temporalio/cli/releases/download/v1.10.2/temporal_cli_1.10.2_linux_amd64.tar.gz \
    83393382bc386e64e6b18fd62e2f145662e38a130b075c9c71c4ff65eacf7894
tar -xzf temporal_cli_1.10.2_linux_amd64.tar.gz -C "$target/bin" temporal

fetch https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz \
    551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb
tar -xzf gitleaks_8.30.1_linux_x64.tar.gz -C "$target/bin" gitleaks
