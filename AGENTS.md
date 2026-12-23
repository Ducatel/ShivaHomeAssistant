# Shiva Home Assistant Integration - Agent Guide

This document helps AI agents (like opencode) understand how to work with this repository.

## 📦 Project Overview

This is a **custom Home Assistant integration** for **Shiva Menage**, a French service for managing home services (cleaning, etc.). The integration allows users to monitor their account balance, hours worked, and fiscal year information through Home Assistant sensors.

## 🛠️ Development Environment

### Package Manager
- **Tool**: `uv` (Ultra-fast Python package manager)
- **Website**: https://github.com/astral-sh/uv
- **Installation**: `curl -LsSf https://astral.sh/uv/install.sh | sh` (Linux/macOS) or `powershell -c "irm https://astral.sh/uv/install.ps1 | iex"` (Windows)

### Virtual Environment
- **Tool**: Python venv managed by `uv`
- **Location**: `.venv/` in the project root
- **Activation**:
  - **Windows (PowerShell)**: `.\.venv\Scripts\Activate.ps1`
  - **Linux/macOS (bash)**: `source .venv/bin/activate`

### Python Version
- **Required**: Python 3.14
- **Recommended**: Python 3.14(used in development)

## 📁 Project Structure

```
ShivaHomeAssistant/
├── custom_components/
│   └── shiva/
│       ├── __init__.py          # Integration setup/teardown
│       ├── api.py               # API client for Shiva (authentication, data fetching)
│       ├── config_flow.py       # Configuration UI flow
│       ├── const.py             # Constants and configuration keys
│       ├── coordinator.py       # Data update coordinator with retry logic
│       ├── estimation.py        # Weekly planning parsing + hours/cost estimation
│       └── sensor.py            # Sensor platform implementation
│       ├── strings.json         # Translation source (English): config/options/entity names
│       ├── translations/        # en.json, fr.json — UI translations (same pattern as Kelio)
│       └── manifest.json       # Integration metadata
├── tests/
│   ├── conftest.py             # Docker fixtures for the container test
│   ├── test_api.py             # API client unit tests
│   ├── test_estimation.py      # Planning/estimation unit tests
│   ├── test_container_integration.py  # End-to-end test (Docker + HA)
│   └── requirements.txt        # Test dependencies
├── pytest.ini                  # Test configuration (pythonpath, asyncio)
├── README.md                  # User documentation
├── AGENTS.md                  # This file - for AI agents
└── .venv/                     # Virtual environment (excluded from git)
```

## 🚀 Common Commands

### Setup Development Environment
```powershell
# Create virtual environment with uv
uv venv .venv

# Activate the virtual environment (Windows)
.\.venv\Scripts\Activate.ps1

# Activate the virtual environment (Linux/macOS)
source .venv/bin/activate

# Install development dependencies
uv pip install aiohttp pytest pytest-asyncio
# NOTE: When adding new dependencies, add them to the appropriate requirements file:
# - Runtime / development dependencies → requirements.txt (root)
# - Test‑only dependencies → tests/requirements.txt
```

### Install Home Assistant for Testing
```powershell
# Install Home Assistant (required for tests)
uv pip install "homeassistant"
```

### Run Tests
```powershell
# Install test dependencies
uv pip install -r tests/requirements.txt

# Run all tests (Windows)
uv run pytest tests/ -v

# Run all tests (Linux/macOS)
uv run pytest tests/ -v

# Run tests with shorter output
uv run pytest tests/ -v --tb=short

# Run specific test file
uv run pytest tests/test_api.py -v

# Run specific test
uv run pytest tests/test_api.py::test_async_login_success -v
```

### Run Linting/Type Checking
```powershell
# Note: This project doesn't currently have linting configured
# If you want to add it, consider:
# - ruff for linting
# - mypy for type checking
```

## 📝 Key Files and Their Purpose

### `custom_components/shiva/const.py`
- Contains all constants used by the integration
- API endpoints, OAuth configuration, sensor types
- Configuration keys (CONF_EMAIL, CONF_PASSWORD, etc.)
- **Important**: `DEFAULT_SCAN_INTERVAL_HOURS = 1`; the scan interval option is expressed in **hours** (legacy `scan_interval` in seconds is converted on setup)

### `custom_components/shiva/api.py`
- **ShivaClient**: Main API client class
  - Authenticates via OAuth2 authorization-code flow with PKCE against `login.shiva.fr`
  - Fills the ASP.NET login form (CSRF token + credentials) to obtain the authorization code
  - Exchanges the code for access/refresh tokens and refreshes them when the API returns 401
- **Authentication Flow**:
  1. Start an OAuth2 authorize request (PKCE S256) against `https://login.shiva.fr/authorize`
  2. Get the login page (`LoginMode=Password`) and extract the CSRF token and ReturnUrl
  3. Submit the login form with credentials and CSRF token; the redirect chain must land on `portail.shiva.fr` with `code` and `state`
  4. Exchange the code for tokens at `https://login.shiva.fr/token` (PKCE verifier); `offline_access` provides a refresh token
  5. Call the Shiva API with `Authorization: Bearer <access_token>`; on 401, refresh the token once, then fall back to a full login
- **Key Methods**:
  - `async_login()`: Authenticate with Shiva
  - `async_get_home_info()`: Get home page info
  - `async_get_data()`: Get all Shiva data

### `custom_components/shiva/coordinator.py`
- **ShivaCoordinator**: Manages data updates with retry logic
- Inherits from Home Assistant's `DataUpdateCoordinator`
- **Retry Logic**: Exponential backoff (1s, 2s, 4s) with max 3 retries
- **Important**: Authentication errors (`ShivaAuthenticationError`) are NOT retried, to avoid hammering the login endpoint and risking an account lockout
- **Key Methods**:
  - `_async_update_data()`: Fetch and update data
  - `_async_fetch_data_with_retry()`: Fetch with retry logic

### `custom_components/shiva/sensor.py`
- **ShivaSensor**: Sensor entity for Home Assistant
- Creates sensors for: balance, hours_current_month, fiscal_year
- **Key Features**:
  - Extracts values from API data using `value_path`
  - Filters sensitive data (agences, fichesPaie, intervenants) from state attributes
  - Handles availability (returns True even for 0 values)

### `custom_components/shiva/config_flow.py`
- **ConfigFlow**: Handles integration configuration via UI
- **ShivaOptionsFlow**: Handles configuration options (scan_interval)
- **Key Features**:
  - Validates credentials before creating config entry
  - Sets unique ID based on email
  - Allows configuring scan_interval in options

### `custom_components/shiva/__init__.py`
- Integration setup and teardown
- **Key Functions**:
  - `async_setup_entry()`: Set up integration from config entry
  - `async_unload_entry()`: Clean up integration

## 🔧 Configuration

### Integration Configuration
- **Required**: Email and password
- **Optional** (in the options flow):
  - `scan_interval_hours`: update interval in **hours** (default 1, 1–168; legacy `scan_interval` in seconds is converted)
  - `prix_horaire`: hourly price in €/h
  - `frais_fixes`: fixed monthly fees in € (default 0)
  - `planning_hebdo`: weekly slots, e.g. `jeudi=3, samedi=1.5` (days in French or English, decimals with a dot; the comma is the slot separator)
  - `credit_impot`: boolean — when enabled, estimated costs are divided by 2 (50% tax credit); raw costs stay in `cout_brut_*` data keys exposed as `cout_avant_deduction` attributes

### Sensor Types (defined in const.py)
```python
SENSOR_TYPES = {
    "balance": {
        "name": "Solde du compte",
        "unit": "€",
        "icon": "mdi:currency-eur",
        "value_path": "activiteInfos.soldeClient",
    },
    "hours_current_month": {
        "name": "Heures du mois courant",
        "unit": "h",
        "icon": "mdi:clock-outline",
        "value_path": "activiteInfos.cumulHeuresFacture",
    },
    # Created only when cost estimation is configured (planning + price)
    "heures_estime_mois_courant": {
        "name": "Heures estimées du mois", "unit": "h", "icon": "mdi:clock-edit-outline",
    },
    "heures_estime_mois_suivant": {
        "name": "Heures estimées du mois suivant", "unit": "h", "icon": "mdi:calendar-clock-outline",
    },
    "cout_estime_mois_courant": {
        "name": "Coût estimé du mois", "unit": "€", "icon": "mdi:calculator-variant",
    },
    "cout_estime_mois_suivant": {
        "name": "Coût estimé du mois suivant", "unit": "€", "icon": "mdi:calendar-clock",
    },
}
```

### Cost Estimation (coordinator.py + estimation.py)
- Enabled when both `planning_hebdo` (parsable) and `prix_horaire` are configured; `coordinator.estimation_enabled` gates the cost sensors creation in `sensor.py`
- Current month: `(max(cumulHeuresFacture, planned hours since month start) + planned hours from tomorrow to end of month) × prix_horaire + frais_fixes` — Shiva invoices at month end, so the elapsed planned slots cover done-but-uninvoiced sessions, and the max avoids double counting when Shiva did invoice (also covers extra billed sessions)
- Next month: `(all planned hours of the month) × prix_horaire + frais_fixes`
- When `credit_impot` is on, the displayed costs are the raw ones divided by 2; raw costs (`cout_brut_mois_*`) are exposed as attributes
- Estimates are refreshed on every coordinator update (with the 1-hour scan interval, a day change is picked up within an hour)

### Removed sensors
- `fiscal_year` ("Année fiscale") was removed in 0.3.0 as not useful; the API payload still contains `activiteInfos.attestationFiscale` and `api.py` still extracts `fiscal_year` in its data dict, but no entity is created for it

## 🧪 Testing

### Test Dependencies
- pytest>=7.0.0
- pytest-asyncio>=0.21.0
- aiohttp>=3.8.0
- homeassistant

### Test Coverage
- **API Tests** (`test_api.py`): 8 tests — OIDC login flow (PKCE, CSRF, ReturnUrl, state), token exchange/refresh, error handling
- **Estimation Tests** (`test_estimation.py`): 12 tests — planning parsing, hours/cost computation, tax credit
- **Coordinator Tests** (`test_coordinator.py`): 6 tests — update, retry logic, auth errors not retried, estimation wiring
- **Config Flow Tests** (`test_config_flow.py`): 8 tests — user flow (success, invalid auth, cannot connect, duplicate), options flow (save, legacy key cleanup, invalid planning)
- **Setup Tests** (`test_init.py`): 5 tests — setup/unload, missing credentials, token restore/persistence, estimation gating
- **Sensor Tests** (`test_sensor.py`): 9 tests — value extraction, attributes allowlist, cost/hours sensors, availability
- **Container integration test** (`test_container_integration.py`): 1 test — requires Docker and a `.env` with `LOGIN`/`PASSWORD` (Home Assistant credentials); excluded from CI
- Overall coverage: ~95% (`pytest --cov`)

### Testing on Windows
`pytest-homeassistant-custom-component` imports Unix-only modules (`fcntl`,
`termios`, `resource`) at plugin load time. The venv needs a
`.venv/Lib/site-packages/sitecustomize.py` stubbing those modules on
`sys.platform == "win32"` (created once after `uv venv`; see the file in an
existing venv). `tests/conftest.py` also neutralises pytest-socket because
the asyncio socketpair emulation uses AF_INET on Windows; CI runs on Linux
where none of this is needed.

### Running Tests in CI
```yaml
# Example GitHub Actions workflow
name: Tests
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.14"
      - name: Install uv
        run: curl -LsSf https://astral.sh/uv/install.sh | sh
      - name: Install dependencies
        run: uv pip install -r tests/requirements.txt
      - name: Run tests
        run: uv run pytest tests/ -v
```

## 🐛 Debugging

### Enable Debug Logging in Home Assistant
1. Go to **Settings** > **System** > **Logging**
2. Add a new logger:
   - Logger: `custom_components.shiva`
   - Level: Debug

### Common Issues

#### Authentication Failures
- **Cause**: Invalid credentials, CSRF token or ReturnUrl not found, unexpected redirect, state mismatch
- **Debug**: Check logs for "CSRF token", "Login failed", "state mismatch"
- **Solution**: Verify credentials, check if Shiva changed their login flow

#### API Call Failures
- **Cause**: Network issues, rate limiting, API changes
- **Debug**: Check logs for "API call failed", "HTTP status"
- **Solution**: Add retry logic (already implemented), check API endpoints

#### Sensors Showing as Unavailable
- **Cause**: `available` property returns False
- **Debug**: Check if `coordinator.last_update_success` is True and `native_value` is not None
- **Note**: Sensors with value 0 are considered available

#### Missing Data in Sensors
- **Cause**: `value_path` doesn't match API response structure
- **Debug**: Check `home_info` in sensor's `extra_state_attributes`
- **Solution**: Update `value_path` in `SENSOR_TYPES`

## 📚 API Information

### Authentication
- **Method**: OAuth2 authorization code with PKCE against `https://login.shiva.fr`
  - Authorize: `https://login.shiva.fr/authorize`
  - Token: `https://login.shiva.fr/token`
  - Login form: `https://login.shiva.fr/login` (`LoginMode=Password`)
- **Portal URL**: `https://portail.shiva.fr` (OAuth redirect target)

### API Endpoints
- **Base URL**: `https://staext-api.domiagroup.io`
- **Home Info**: `/clients/accueil/recuperer-infos`
- **Personal Info**: `/clients/informations-personnelles/recuperer-informations`
- **Intervenants**: `/clients/intervenants/recuperer-intervenants`

### API Response Structure
```json
{
  "activiteInfos": {
    "dateFacture": "2026-10-18T23:59:59",
    "cumulHeuresFacture": 9,
    "soldeClient": 22.55,
    "attestationFiscale": {
      "id": 123456,
      "anneeFiscale": "2025"
    }
  },
  "agences": [...],
  "fichesPaie": [...]
}
```

## 🔒 Security Considerations

### Sensitive Data
- **Never log**: Passwords, tokens, full API responses with personal data
- **Filtered from state attributes**: agences, fichesPaie, intervenants
- **Masked in logs**: Passwords are logged as `[REDACTED]`

### Credentials Storage
- Stored in Home Assistant's config entries (`core.config_entries` in `.storage/`) — **plaintext at rest**, like any HA integration; file-system access to the HA config directory means access to the credentials
- OAuth access/refresh tokens are also persisted in the config entry (via `on_tokens_updated`) so a full login is not needed after every restart
- Not logged or exposed in the frontend

## 📝 Release Process

1. Update version in `manifest.json`
2. Update changelog in README.md
3. Test with real Shiva credentials
4. Commit changes with message following [Conventional Commits](https://www.conventionalcommits.org/)
5. Create GitHub release
6. Submit to HACS (if applicable)

### Release Titles and Descriptions
When the user asks for help publishing a release, provide **10 possible release titles**, each with its **release description**. Write all titles and descriptions in **English**, using a **cheerful tone** and **emojis**.

## 🤖 AI Agent Tips

### When Working on This Repo:
1. **Always check `const.py` first** - Most configuration is there
2. **Use `uv` for package management** - Don't use pip directly
3. **Activate the venv** before running commands
4. **Install Home Assistant** for testing: `uv pip install "homeassistant>=2024.10.0"`
5. **Run tests** to verify changes: `uv run pytest tests/ -v`

### Common Tasks:
- **Adding a new sensor**: Update `SENSOR_TYPES` in `const.py`
- **Changing API endpoints**: Update `const.py` and `api.py`
- **Modifying update frequency**: Change `DEFAULT_SCAN_INTERVAL` in `const.py`
- **Adding configuration options**: Update `config_flow.py` and `const.py`

### Debugging Tips:
- **Check logs** for `custom_components.shiva`
- **Enable debug logging** in Home Assistant
- **Test API manually** with `test_api.py` (if available)
- **Verify data structure** in sensor's `extra_state_attributes`

## 📞 Support

- **Issues**: https://github.com/Ducatel/ShivaHomeAssistant/issues
- **Documentation**: https://github.com/Ducatel/ShivaHomeAssistant
- **Home Assistant Community**: https://community.home-assistant.io/
