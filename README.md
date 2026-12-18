# Shiva Home Assistant Integration

A custom Home Assistant integration for monitoring your Shiva Menage account balance and hours.

## Features

This integration allows you to track:
- Your Shiva account balance (solde du compte)
- Current month's hours (heures du mois courant)
- Fiscal year information (année fiscale)

## Installation

### HACS (Recommended)

1. Add this repository as a custom repository in HACS:
   - Go to HACS > Settings > Add custom repository
   - Repository: `https://github.com/Ducatel/ShivaHomeAssistant`
   - Category: Integration
2. Search for "Shiva Menage" in HACS
3. Install the integration
4. Restart Home Assistant

### Manual Installation

1. Copy the `custom_components/shiva` directory to your Home Assistant `custom_components` directory
2. Restart Home Assistant
3. Add the Shiva integration through the Home Assistant UI

## Configuration

1. Go to **Settings** > **Devices & Services** > **Add Integration**
2. Search for "Shiva Menage" (or "Shiva" in French)
3. Enter your Shiva account credentials:
   - Email: Your Shiva account email address
   - Password: Your Shiva account password
4. Submit and wait for the connection to be established
5. If successful, you will see the integration added to your Devices & Services list

## Sensors

The integration creates the following sensors:

- **sensor.shiva_solde_du_compte**: Your current account balance in euros (€)
  - State class: Total
  - Icon: mdi:currency-eur
- **sensor.shiva_heures_du_mois_courant**: Hours used in the current month (h)
  - State class: Total
  - Icon: mdi:clock-outline
- **sensor.shiva_annee_fiscale**: Current fiscal year
  - Icon: mdi:file-document

## Data Update

- By default, the integration updates data every **1 hour (3600 seconds)**. This can be configured in the integration options.
- The data is fetched from the Shiva API: `https://staext-api.domiagroup.io/`
- Authentication uses OAuth2 with PKCE against `https://login.shiva.fr`: the client performs the same authorization-code flow as the web portal, then calls the API with a Bearer access token. A refresh token is obtained and persisted, so the full login only happens when needed

## API Information

### API Endpoints

- **Authentication (OIDC)**: `https://login.shiva.fr/authorize` + `https://login.shiva.fr/token` - OAuth2 authorization code with PKCE; the login form (`https://login.shiva.fr/login`, `LoginMode=Password`) is filled with the CSRF token extracted from the page
- **Home Info API**: `https://staext-api.domiagroup.io/clients/accueil/recuperer-infos` - Retrieves balance and hours
- **Personal Info API**: `https://staext-api.domiagroup.io/clients/informations-personnelles/recuperer-informations`
- **Intervenants API**: `https://staext-api.domiagroup.io/clients/intervenants/recuperer-intervenants`

### Response Structure

The `/clients/accueil/recuperer-infos` endpoint returns:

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

## Troubleshooting

### "Invalid credentials" error

- Double-check your email and password
- Ensure your Shiva account is active and not locked
- Try logging in manually at https://portail.shiva.fr to verify your credentials

### "Cannot connect" error

- Check your internet connection
- The Shiva API might be temporarily unavailable
- Verify that you can access https://portail.shiva.fr from your Home Assistant server

### Sensors show as unavailable

- Wait for the first update cycle to complete (up to 1 hour)
- Check the Home Assistant logs for errors:
  - Go to **Settings** > **System** > **Logs**
  - Filter for "shiva" to see integration-specific messages

### Enable debug logging

1. Go to **Settings** > **System** > **Logging**
2. Add a new logger with:
   - Logger: `custom_components.shiva`
   - Level: Debug
3. Check the logs for detailed information about API calls and data updates

## Development

### Prerequisites

- [uv](https://github.com/astral-sh/uv) - Python package manager
- Python 3.10 or higher

### Setup Development Environment

```bash
# Install uv (if not already installed)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Clone the repository
git clone https://github.com/Ducatel/ShivaHomeAssistant.git
cd ShivaHomeAssistant

# Or manually:
uv venv .venv
source .venv/bin/activate
uv pip install aiohttp python-dotenv
```

### Testing the API

A test script is provided in `test_api.py`. To use it:

1. Create a `.env` file with your credentials (copy from `.env.example`):
    ```
    LOGIN=your_email@domain.com
    PASSWORD=your_password
    ```
2. Run the test:
    ```bash
    bash scripts/test.sh
    # or
    source .venv/bin/activate
    python test_api.py
    ```

This script will:
1. Attempt to authenticate using your credentials
2. Fetch data from the Shiva API
3. Display the balance, hours, and fiscal year information

### Running Unit Tests

Unit tests are provided in the `tests/` directory. To run them:

1. Install test dependencies:
    ```bash
    pip install -r tests/requirements.txt
    ```
2. Run all tests:
    ```bash
    pytest tests/ -v
    ```
3. Or use the provided script:
    ```bash
    # On Windows (PowerShell)
    .\scripts\run_tests.ps1
    
    # On Linux/macOS
    bash scripts/run_tests.sh
    ```

The tests cover:
- API client authentication and data retrieval
- Coordinator retry logic with exponential backoff
- Sensor value extraction and availability
- Sensitive data filtering in state attributes

### Project Structure

```
ShivaHomeAssistant/
├── custom_components/
│   └── shiva/
│       ├── __init__.py          # Integration setup and teardown
│       ├── api.py               # API client for Shiva
│       ├── config_flow.py       # Configuration UI flow
│       ├── const.py             # Constants and configuration keys
│       ├── coordinator.py       # Data update coordinator
│       └── sensor.py            # Sensor platform implementation
├── custom_components/shiva/
│   └── manifest.json           # Integration metadata
├── README.md                   # This file
├── LICENSE                     # MIT License
└── .gitignore                  # Git ignore file
```

## Credits

- Inspired by [UrbanSolarEnergyHomeAssistant](https://github.com/Ducatel/UrbanSolarEnergyHomeAssistant)
- API reverse engineered from the Shiva web portal (https://portail.shiva.fr)

## License

MIT License - see the [LICENSE](LICENSE) file for details.
