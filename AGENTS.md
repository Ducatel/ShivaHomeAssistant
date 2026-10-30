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
│       └── sensor.py            # Sensor platform implementation
│       └── manifest.json       # Integration metadata
├── tests/
│   ├── __init__.py
│   └── requirements.txt        # Test dependencies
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
- **Important**: `DEFAULT_SCAN_INTERVAL = 3600` (1 hour)

### `custom_components/shiva/api.py`
- **ShivaClient**: Main API client class
  - Handles authentication via form-based login with CSRF tokens
  - Manages cookie consent
  - Fetches data from Shiva API endpoints
- **Authentication Flow**:
  1. Navigate to portal to trigger cookie consent
  2. Get login page and extract CSRF token
  3. Submit login form with credentials and CSRF token
  4. Verify successful authentication via redirect URL
- **Key Methods**:
  - `async_login()`: Authenticate with Shiva
  - `async_get_home_info()`: Get home page info
  - `async_get_data()`: Get all Shiva data

### `custom_components/shiva/coordinator.py`
- **ShivaCoordinator**: Manages data updates with retry logic
- Inherits from Home Assistant's `DataUpdateCoordinator`
- **Retry Logic**: Exponential backoff (1s, 2s, 4s) with max 3 retries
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
- **Optional**: scan_interval (default: 3600 seconds / 1 hour)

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
    "fiscal_year": {
        "name": "Année fiscale",
        "unit": "",
        "icon": "mdi:file-document",
        "value_path": "activiteInfos.attestationFiscale.anneeFiscale",
    },
}
```

## 🧪 Testing

### Test Dependencies
- pytest>=7.0.0
- pytest-asyncio>=0.21.0
- aiohttp>=3.8.0
- homeassistant

### Test Coverage
- **API Tests** (`test_api.py`): 8 tests
  - Authentication (success, failure, CSRF handling)
  - Data fetching
  - Error handling
- **Coordinator Tests** (`test_coordinator.py`): 6 tests
  - Data updates
  - Retry logic with exponential backoff
  - Error handling
- **Sensor Tests** (`test_sensor.py`): 20+ tests
  - Sensor properties (name, unit, icon, etc.)
  - Value extraction
  - Availability logic
  - **Sensitive data filtering** (agences, fichesPaie, intervenants)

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
- **Cause**: Invalid credentials, CSRF token not found, cookie consent not handled
- **Debug**: Check logs for "CSRF token", "cookie consent", "Login failed"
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
- **Method**: Form-based login with CSRF token
- **Login URL**: `https://connect.shiva.fr/Account/Login`
- **Portal URL**: `https://portail.shiva.fr`
- **Cookie Consent URL**: `https://portail.shiva.fr/cookie/consent`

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
- Stored in Home Assistant's config entries (encrypted at rest in HA)
- Not logged or exposed in frontend

## 📝 Release Process

1. Update version in `manifest.json`
2. Update changelog in README.md
3. Test with real Shiva credentials
4. Commit changes with message following [Conventional Commits](https://www.conventionalcommits.org/)
5. Create GitHub release
6. Submit to HACS (if applicable)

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
