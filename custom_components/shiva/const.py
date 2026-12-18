"""Constants for the Shiva integration."""

from __future__ import annotations

DOMAIN = "shiva"

# Base URLs
SHIVA_API_BASE = "https://staext-api.domiagroup.io"
# OIDC authority of the current Shiva portal (the API only accepts tokens
# issued by login.shiva.fr; connect.shiva.fr is the legacy portal server)
SHIVA_AUTH_BASE = "https://login.shiva.fr"
SHIVA_PORTAL_BASE = "https://portail.shiva.fr"

# OAuth2 configuration (per https://login.shiva.fr/.well-known/openid-configuration)
OAUTH_AUTHORIZE_URL = f"{SHIVA_AUTH_BASE}/authorize"
OAUTH_TOKEN_URL = f"{SHIVA_AUTH_BASE}/token"
OAUTH_CLIENT_ID = "portailShiva"
OAUTH_SCOPE = "openid profile offline_access"
OAUTH_REDIRECT_URI = "https://portail.shiva.fr"

# Login page: the portal defaults to an email OTP flow, but a classic
# password login exists and is selected with LoginMode=Password
LOGIN_URL = f"{SHIVA_AUTH_BASE}/login"
LOGIN_MODE_PASSWORD = "Password"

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

# Default scan interval (1 hour)
DEFAULT_SCAN_INTERVAL = 3600
# Minimum scan interval accepted in the options flow (5 minutes)
MIN_SCAN_INTERVAL = 300

# Top-level keys of the home_info API payload that are safe to expose in the
# sensors' state attributes. Everything else may contain personal data.
SAFE_HOME_INFO_KEYS = ("activiteInfos",)

# Configuration keys
CONF_TOKEN = "token"
CONF_TOKEN_EXPIRY = "token_expiry"
CONF_REFRESH_TOKEN = "refresh_token"
CONF_EMAIL = "email"
CONF_PASSWORD = "password"
CONF_SCAN_INTERVAL = "scan_interval"
