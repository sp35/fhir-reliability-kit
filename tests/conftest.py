import os
import socket
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]


def wait_http(url: str, process: subprocess.Popen | None = None) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process and process.poll() is not None:
            raise RuntimeError(f"server exited with {process.returncode}")
        try:
            if httpx.get(url, timeout=1).status_code == 200:
                return
        except httpx.TransportError:
            pass
        time.sleep(0.05)
    raise TimeoutError(url)


@pytest.fixture(scope="session")
def infrastructure():
    from testcontainers.core.container import DockerContainer
    from testcontainers.postgres import PostgresContainer
    from testcontainers.redis import RedisContainer

    if "DOCKER_HOST" not in os.environ:
        endpoint = subprocess.check_output(
            ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"], text=True
        ).strip()
        os.environ["DOCKER_HOST"] = endpoint
    with ExitStack() as stack:
        postgres = stack.enter_context(PostgresContainer("postgres:16.8-alpine", driver="psycopg"))
        redis = stack.enter_context(
            RedisContainer("redis:7.4.2-alpine").with_command("redis-server --appendonly yes")
        )
        provider = stack.enter_context(
            DockerContainer("wiremock/wiremock:3.12.1").with_exposed_ports(8080)
        )
        provider_url = (
            f"http://{provider.get_container_host_ip()}:{provider.get_exposed_port(8080)}"
        )
        wait_http(provider_url + "/__admin/health")
        yield {
            "database_url": postgres.get_connection_url().replace("+psycopg", ""),
            "redis_url": f"redis://{redis.get_container_host_ip()}:{redis.get_exposed_port(6379)}/0",
            "provider_url": provider_url,
        }


class RunningSystem:
    def __init__(self, infrastructure, log_dir: Path) -> None:
        self.infrastructure = infrastructure
        self.log_dir = log_dir
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        self.app_url = f"http://127.0.0.1:{self.port}"
        self.env = {
            **os.environ,
            "FRK_DATABASE_URL": infrastructure["database_url"],
            "FRK_REDIS_URL": infrastructure["redis_url"],
            "FRK_PROVIDER_URL": infrastructure["provider_url"],
            "FRK_TEST_CONTROL": "1",
        }
        self.processes = []
        self.logs = []
        self.start_api()

    def spawn(self, command: list[str], label: str):
        log = (self.log_dir / f"{label}-{len(self.logs)}.log").open("w")
        self.logs.append(log)
        process = subprocess.Popen(
            command, cwd=ROOT, env=self.env, stdout=log, stderr=subprocess.STDOUT
        )
        self.processes.append(process)
        return process

    def start_api(self):
        self.api = self.spawn(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "reference_app.api:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(self.port),
            ],
            "api",
        )
        wait_http(self.app_url + "/health", self.api)

    def restart_api(self):
        self.api.terminate()
        self.api.wait(timeout=5)
        self.start_api()

    def start_worker(self):
        return self.spawn([sys.executable, "-m", "reference_app.worker"], "worker")

    def close(self):
        for process in reversed(self.processes):
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
        for log in self.logs:
            log.close()


@pytest.fixture
def system(infrastructure, tmp_path):
    running = RunningSystem(infrastructure, tmp_path)
    try:
        yield running
    finally:
        running.close()
