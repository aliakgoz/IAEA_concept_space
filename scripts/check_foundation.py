"""Run the complete local foundation suite on disposable Linux services."""

import os
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from contextlib import ExitStack
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def executable(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise SystemExit(f"Missing test binary in PATH: {name}")
    return str(Path(path).absolute())


def private_file(path: Path, value: str) -> Path:
    path.write_text(value, encoding="utf-8")
    path.chmod(0o600)
    return path


def local_ports(count: int) -> list[int]:
    with ExitStack() as stack:
        listeners = [stack.enter_context(socket.socket()) for _ in range(count)]
        for listener in listeners:
            listener.bind(("127.0.0.1", 0))
        return [listener.getsockname()[1] for listener in listeners]


def stop(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=30)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=10)


def wait_for_services(servers):
    deadline = time.monotonic() + 90
    for name, port, process in servers:
        while process.poll() is None and time.monotonic() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=1):
                    break
            except OSError:
                time.sleep(0.2)
        else:
            raise SystemExit(f"{name} did not start. Check the local binary and system requirements.")


def run_services(directory: Path, stack: ExitStack, *, storage_only=False) -> dict[str, str]:
    pg, objects, console, bolt, http, grpc, cache = local_ports(7)
    base = {key: os.environ[key] for key in ("PATH", "LANG", "JAVA_HOME") if key in os.environ}
    base.update(HOME=str(directory), NO_PROXY="127.0.0.1,localhost", TZ="UTC")
    env = dict(base)
    servers = []

    def setup(name, command, *, settings=None):
        result = subprocess.run(
            command, cwd=directory, env=settings or base, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=90, check=False,
        )
        if result.returncode:
            raise SystemExit(f"Test setup failed for {name} (exit {result.returncode})")

    def launch(name, port, command, **settings):
        log = stack.enter_context((directory / f"{name}.log").open("wb"))
        process = subprocess.Popen(
            command, cwd=directory, env={**base, **settings}, stdout=log,
            stderr=subprocess.STDOUT, start_new_session=True,
        )
        stack.callback(stop, process)
        servers.append((name, port, process))

    password = secrets.token_urlsafe(40)
    setup("PostgreSQL", [
        executable("initdb"), "-D", "pg", "-U", "esku_test_admin", "--auth=scram-sha-256",
        "--locale=C", "--encoding=UTF8", "--pwfile", str(private_file(directory / "pg.pass", password)),
    ])
    launch("PostgreSQL", pg, [
        executable("postgres"), "-D", "pg", "-h", "127.0.0.1", "-p", str(pg),
        "-c", "unix_socket_directories=",
    ])
    env.update(
        PGPASSWORD=password,
        ESKU_TEST_POSTGRES_DSN=f"host=127.0.0.1 port={pg} user=esku_test_admin dbname=postgres "
                               "connect_timeout=5 sslmode=disable require_auth=scram-sha-256",
    )

    key, secret = secrets.token_hex(12), secrets.token_urlsafe(40)
    launch("MinIO", objects, [
        executable("minio"), "server", "originals", "--address", f"127.0.0.1:{objects}",
        "--console-address", f"127.0.0.1:{console}",
    ], MINIO_ROOT_USER=key, MINIO_ROOT_PASSWORD=secret, MINIO_UPDATE="off", MINIO_BROWSER="off")
    env.update(
        ESKU_TEST_S3_ENDPOINT=f"http://127.0.0.1:{objects}",
        ESKU_TEST_S3_ACCESS_KEY=key, ESKU_TEST_S3_SECRET_KEY=secret,
    )
    if storage_only:
        wait_for_services(servers)
        return env

    env.update(
        ESKU_TEST_MINIO_CLI=executable("minio-client"), ESKU_TEST_TEMPORAL_CLI=executable("temporal"),
    )

    password = secrets.token_urlsafe(40)
    configuration = private_file(
        directory / "redis.conf",
        f'bind 127.0.0.1\nport {cache}\nrequirepass {password}\nsave ""\nappendonly no\n',
    )
    launch("Redis", cache, [executable("redis-server"), str(configuration)])
    env.update(ESKU_TEST_REDIS_PORT=str(cache), ESKU_TEST_REDIS_PASSWORD=password)

    key = secrets.token_urlsafe(40)
    setup("Qdrant TLS", [
        executable("openssl"), "req", "-x509", "-nodes", "-newkey", "rsa:2048", "-days", "1",
        "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1",
        "-keyout", "qdrant.key", "-out", "qdrant.pem",
    ])
    launch(
        "Qdrant", http, [executable("qdrant"), "--disable-telemetry"],
        QDRANT__SERVICE__HOST="127.0.0.1", QDRANT__SERVICE__HTTP_PORT=str(http),
        QDRANT__SERVICE__GRPC_PORT=str(grpc), QDRANT__SERVICE__API_KEY=key,
        QDRANT__SERVICE__JWT_RBAC="true", QDRANT__SERVICE__ENABLE_TLS="true", QDRANT__TLS__CERT=str(directory / "qdrant.pem"),
        QDRANT__TLS__KEY=str(directory / "qdrant.key"),
    )
    env.update(ESKU_TEST_QDRANT_PORT=str(http), ESKU_TEST_QDRANT_API_KEY=key,
               ESKU_TEST_QDRANT_CA=str(directory / "qdrant.pem"))

    # Use a clean distribution. Never run administration commands in a supplied data directory.
    distribution = Path(os.environ["ESKU_NEO4J_DIST"]).resolve()
    home = directory / "neo4j"
    for folder in ("bin", "lib"):
        shutil.copytree(distribution / folder, home / folder)
    for folder in ("conf", "data", "logs", "run", "plugins", "import", "licenses"):
        (home / folder).mkdir()
    for filename in ("server-logs.xml", "user-logs.xml"):
        shutil.copyfile(distribution / "conf" / filename, home / "conf" / filename)
    private_file(home / "conf/neo4j.conf", (
        f"server.default_listen_address=127.0.0.1\nserver.bolt.listen_address=127.0.0.1:{bolt}\n"
        "server.bolt.enabled=true\nserver.http.enabled=false\nserver.https.enabled=false\n"
        "dbms.usage_report.enabled=false\nserver.memory.heap.initial_size=256m\n"
        "server.memory.heap.max_size=512m\nserver.memory.pagecache.size=128m\n"
    ))
    password = secrets.token_urlsafe(40)
    setup("Neo4j", [str(home / "bin/neo4j-admin"), "dbms", "set-initial-password", password])
    launch("Neo4j", bolt, [str(home / "bin/neo4j"), "console"])
    env.update(ESKU_TEST_NEO4J_PORT=str(bolt), ESKU_TEST_NEO4J_PASSWORD=password)

    wait_for_services(servers)
    return env


def main() -> None:
    if not os.environ.get("ESKU_PDF_PYTHON"):
        raise SystemExit("Set ESKU_PDF_PYTHON to the locked PDF interpreter")
    if not os.environ.get("ESKU_NEO4J_DIST"):
        raise SystemExit("Set ESKU_NEO4J_DIST to an unpacked Neo4j Community distribution")
    for binary in ("psql", "pg_dump", "java", "gitleaks"):
        executable(binary)
    for command in (["git", "--log-opts=HEAD"], ["dir"]):
        subprocess.run(
            [executable("gitleaks"), *command, "--no-banner", "--redact", "."],
            cwd=ROOT, check=True,
        )
    with tempfile.TemporaryDirectory(prefix="esku-") as temp, ExitStack() as stack:
        directory = Path(temp)
        report = directory / "tests.xml"
        env = run_services(directory, stack)
        env["ESKU_PDF_PYTHON"] = os.environ["ESKU_PDF_PYTHON"]
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "--tb=short", "--junitxml", str(report), "tests"],
            cwd=ROOT, env=env, timeout=600, check=False,
        )
        if result.returncode:
            raise SystemExit(result.returncode)
        if ET.parse(report).find(".//skipped") is not None:
            raise SystemExit("Foundation checks require all integrations. A test was skipped.")
    print("Local foundation checks passed. Disposable services stopped.")


if __name__ == "__main__":
    main()
