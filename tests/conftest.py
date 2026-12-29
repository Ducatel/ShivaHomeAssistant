import os
import subprocess
import time
from pathlib import Path

import pytest
import pytest_socket
import requests
from dotenv import load_dotenv

# pytest-homeassistant-custom-component blocks sockets via
# pytest_socket.disable_socket(allow_unix_socket=True). On Windows, the
# asyncio socketpair emulation uses AF_INET sockets and would be blocked.
# Our tests are hermetic (fake HTTP sessions), so socket blocking is
# neutralised. (pytest_socket hooks are also disabled in pytest.ini.)
pytest_socket.disable_socket = lambda *args, **kwargs: None


# The HA plugin's autouse Bluetooth fixture is incompatible with
# habluetooth 10+. Shiva tests do not use Bluetooth.
@pytest.fixture(scope="session", autouse=True)
def mock_bluetooth_adapters():
    """Disable the unrelated Bluetooth fixture from the HA test plugin."""
    yield


def _wait_for_ha(url: str, timeout: int = 120) -> None:
    """Poll /api/ until Home Assistant answers or timeout expires."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = requests.get(f"{url}/api/", timeout=5)
            if r.status_code in (200, 401):
                return
        except Exception:  # noqa: BLE001, S110 – HA is not up yet, keep polling
            pass
        time.sleep(2)
    raise TimeoutError(f"Home Assistant not ready after {timeout}s (url={url})")

@pytest.fixture(scope="session")
def ha_container():
    """Start Home Assistant with docker-compose and yield the base URL.

    The .env file at the repository root defines HA_PORT and HA_CONFIG_PATH.
    Those variables are loaded into the process environment before invoking docker compose.
    """
    project_root = Path(__file__).resolve().parents[1]
    env_path = project_root / ".env"
    load_dotenv(dotenv_path=env_path)

    ha_port = os.getenv("HA_PORT", "8123")
    ha_config_path = os.getenv("HA_CONFIG_PATH", str(project_root / "ha-config"))

    compose_file = project_root / "docker-compose.yml"
    # Ensure the config directory exists (it may be empty – Home Assistant will create its files)
    Path(ha_config_path).mkdir(parents=True, exist_ok=True)

    # Bring the stack up
    subprocess.run([
        "docker",
        "compose",
        "-f",
        str(compose_file),
        "up",
        "-d",
    ], cwd=project_root, check=True)

    base_url = f"http://localhost:{ha_port}"
    try:
        _wait_for_ha(base_url, timeout=600)
        yield base_url
    finally:
        # Tear down the stack and remove volumes to keep the environment clean
        subprocess.run([
            "docker",
            "compose",
            "-f",
            str(compose_file),
            "down",
            "--volumes",
        ], cwd=project_root, check=False)
