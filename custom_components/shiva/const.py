"""Constants for the Shiva integration."""

from __future__ import annotations

DOMAIN = "shiva"

# Base URLs
SHIVA_API_BASE = "https://staext-api.domiagroup.io"
SHIVA_AUTH_BASE = "https://connect.shiva.fr"
SHIVA_PORTAL_BASE = "https://portail.shiva.fr"

# OAuth2 configuration
OAUTH_AUTHORIZE_URL = f"{SHIVA_AUTH_BASE}/connect/authorize"
OAUTH_TOKEN_URL = f"{SHIVA_AUTH_BASE}/connect/token"
OAUTH_CLIENT_ID = "portailShiva"
OAUTH_SCOPE = "openid profile offline_access"

# API endpoints
API_HOME_INFO = f"{SHIVA_API_BASE}/clients/accueil/recuperer-infos"
API_PERSONAL_INFO = f"{SHIVA_API_BASE}/clients/informations-personnelles/recuperer-informations"
API_INTERVENANTS = f"{SHIVA_API_BASE}/clients/intervenants/recuperer-intervenants"

# Sensor types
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

# Default scan interval (12 hours)
DEFAULT_SCAN_INTERVAL = 43200

# Configuration keys
CONF_TOKEN = "token"
CONF_TOKEN_EXPIRY = "token_expiry"
CONF_REFRESH_TOKEN = "refresh_token"
CONF_EMAIL = "email"
CONF_PASSWORD = "password"
