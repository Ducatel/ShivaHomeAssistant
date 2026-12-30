# Shiva Home Assistant Integration
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz)
[![Validate](https://github.com/Ducatel/ShivaHomeAssistant/actions/workflows/validate.yml/badge.svg)](https://github.com/Ducatel/ShivaHomeAssistant/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/Ducatel/ShivaHomeAssistant)](https://github.com/Ducatel/ShivaHomeAssistant/releases)
[![License](https://img.shields.io/github/license/Ducatel/ShivaHomeAssistant)](LICENSE)
[![codecov](https://codecov.io/gh/Ducatel/ShivaHomeAssistant/graph/badge.svg?token=DHVTHWAPM1)](https://codecov.io/gh/Ducatel/ShivaHomeAssistant)
![Installations](https://img.shields.io/badge/dynamic/json?color=41BDF5&logo=home-assistant&label=installations&cacheSeconds=15600&url=https://analytics.home-assistant.io/custom_integrations.json&query=%24.shiva.total)

A custom Home Assistant integration for monitoring your Shiva Menage account balance and hours.

## Features

This integration allows you to track:
- Your Shiva account balance (solde du compte)
- Current month's hours (heures du mois courant)
- Estimated cost of the current and next month (optional, based on your weekly planning, hourly price and fixed fees, with an optional 50% tax credit deduction)

## Installation

[![Add to Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Ducatel&repository=ShivaHomeAssistant&category=integration)

### HACS (Recommended)

1. Search for "Shiva Menage" in HACS
2. Install the integration
3. Restart Home Assistant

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
- **sensor.shiva_heures_estimees_du_mois** *(optional)*: Estimated hours for the current month (h)
  - Icon: mdi:clock-edit-outline
- **sensor.shiva_heures_estimees_du_mois_suivant** *(optional)*: Estimated hours for the next month (h)
  - Icon: mdi:calendar-clock-outline
- **sensor.shiva_cout_estime_du_mois** *(optional)*: Estimated cost of the current month (€)
  - Icon: mdi:calculator-variant
- **sensor.shiva_cout_estime_du_mois_suivant** *(optional)*: Estimated cost of the next month (€)
  - Icon: mdi:calendar-clock

The estimation sensors only appear when the cost estimation is configured (see below); the cost sensors expose the estimated hours (`heures_estimees`) and, when the tax credit deduction is on, the cost before deduction (`cout_avant_deduction`) as attributes.

Sensor names are localized: the integration ships `strings.json` and `translations/en.json` / `fr.json`, so the configuration UI and the entity names follow the Home Assistant language (English or French).

## Data Update

- By default, the integration updates data every **1 hour**. This is configured in the integration options, **expressed in hours** (1 to 168).
- The data is fetched from the Shiva API: `https://staext-api.domiagroup.io/`
- Authentication uses OAuth2 with PKCE against `https://login.shiva.fr`: the client performs the same authorization-code flow as the web portal, then calls the API with a Bearer access token. A refresh token is obtained and persisted, so the full login only happens when needed

## Cost Estimation

In the integration options you can configure:

| Option | Description |
| --- | --- |
| **Hourly price** (`prix_horaire`, €/h) | Price per hour of cleaning |
| **Fixed fees** (`frais_fixes`, €/month) | Fixed monthly fees added to every estimate (0 by default) |
| **Weekly planning** (`planning_hebdo`) | Recurring weekly slots, e.g. `jeudi=3` or `jeudi=3, samedi=1.5` |
| **Tax credit deduction** (`credit_impot`) | When enabled, the displayed cost is divided by 2 (50% tax credit for personal services); the raw cost stays available in the `cout_avant_deduction` attribute |

The planning format is a list of slots `day=hours` separated by commas, semicolons or new lines. Days can be written in French or English (full names or unambiguous prefixes: `jeudi`, `thursday`, `jeu`, `sam`...). Decimals use a dot (`samedi=1.5`).

With these options set, four additional sensors are created (estimated hours and estimated cost, for the current and the next month):

- **Estimated cost of the current month**: `(consumed hours + remaining planned hours) × hourly price + fixed fees`, divided by 2 if the tax credit is enabled. The consumed hours are `max(invoiced hours, elapsed planned slots)`: since Shiva invoices at the end of the month, sessions already done but not yet invoiced are covered by the planning, and extra sessions billed during the month are not lost.
- **Estimated cost of the next month**: `(all planned hours of the month) × hourly price + fixed fees`, divided by 2 if the tax credit is enabled

The remaining planned hours are counted from tomorrow to the end of the month. The estimation is an approximation — public holidays, vacations or extra sessions outside the planning are not deducted automatically (extra sessions billed by Shiva are however taken into account via the invoiced hours).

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

A test script is provided in `tests/test_api.py`. To use it:

1. Create a `.env` file with your credentials (copy from `.env.example`):
    ```
    LOGIN=your_email@domain.com
    PASSWORD=your_password
    ```
2. Run the tests:
    ```bash
    source .venv/bin/activate
    pytest tests/test_api.py -v
    ```

The API unit tests run against a scripted fake HTTP session, so they do not need the `.env` file or any network access. The `.env` credentials are only used by the container integration test.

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

The tests cover:
- API client: OIDC login flow (PKCE, CSRF token, state validation), token exchange and refresh, error handling
- Cost estimation: weekly planning parsing and hours/cost computation
- Coordinator: retry logic, auth errors not retried, estimation wiring
- Config flow: user flow, options flow, planning validation
- Integration setup/unload and token persistence
- Sensor entities: value extraction, attribute allowlist, availability

Overall coverage is ~95% (reported on [Codecov](https://codecov.io/gh/Ducatel/ShivaHomeAssistant)).

A container integration test (`tests/test_container_integration.py`) is also provided: it spins up Home Assistant via docker-compose, logs in through the HA auth API and checks that the Shiva sensors appear. It requires Docker and a `.env` file with Home Assistant credentials (`LOGIN`/`PASSWORD`).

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
│       ├── estimation.py        # Weekly planning and cost estimation
│       ├── manifest.json        # Integration metadata
│       └── sensor.py            # Sensor platform implementation
├── tests/
│   ├── conftest.py              # Docker fixtures for the container test
│   ├── test_api.py              # API client unit tests
│   ├── test_estimation.py       # Planning/estimation unit tests
│   ├── test_container_integration.py  # End-to-end test (Docker + HA)
│   └── requirements.txt         # Test dependencies
├── pytest.ini                   # Test configuration
├── README.md                    # This file
├── LICENSE                      # MIT License
└── .gitignore                   # Git ignore file
```

## Credits

- Inspired by [ShivaHomeAssistant](https://github.com/Ducatel/ShivaHomeAssistant)
- API reverse engineered from the Shiva web portal (https://portail.shiva.fr)

## License

MIT License - see the [LICENSE](LICENSE) file for details.

# Proudly built with Mistral AI Vibe 🧡

This project was proudly developed with the help of Mistral AI Vibe — from analyzing the network exchange to shipping the final integration, the coding agent did the heavy lifting while the human steered the ship.

If you enjoy this project and would like to sponsor its journey, the author would be absolutely delighted! Your support keeps the commits coming and the adventures going. 💛
