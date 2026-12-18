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
    # Cost estimation sensors (only created when estimation is configured)
    "heures_estime_mois_courant": {
        "name": "Heures estimées du mois",
        "unit": "h",
        "icon": "mdi:clock-edit-outline",
    },
    "heures_estime_mois_suivant": {
        "name": "Heures estimées du mois suivant",
        "unit": "h",
        "icon": "mdi:calendar-clock-outline",
    },
    "cout_estime_mois_courant": {
        "name": "Coût estimé du mois",
        "unit": "€",
        "icon": "mdi:calculator-variant",
    },
    "cout_estime_mois_suivant": {
        "name": "Coût estimé du mois suivant",
        "unit": "€",
        "icon": "mdi:calendar-clock",
    },
}

# Default scan interval (1 hour)
DEFAULT_SCAN_INTERVAL_HOURS = 1
MIN_SCAN_INTERVAL_HOURS = 1
MAX_SCAN_INTERVAL_HOURS = 168
# Legacy option key (in seconds) used before 0.3.0
CONF_SCAN_INTERVAL = "scan_interval"

# Cost estimation options
CONF_PRIX_HORAIRE = "prix_horaire"      # €/h of cleaning
CONF_FRAIS_FIXES = "frais_fixes"        # €/month, fixed fees
CONF_PLANNING_HEBDO = "planning_hebdo"  # weekly slots: "jeudi=3, samedi=1.5"
CONF_CREDIT_IMPOT = "credit_impot"      # divide estimated costs by 2 (50% tax credit)

# Top-level keys of the home_info API payload that are safe to expose in the
# sensors' state attributes. Everything else may contain personal data.
SAFE_HOME_INFO_KEYS = ("activiteInfos",)

# Estimated values added by the coordinator when cost estimation is on.
# Keys must match the SENSOR_TYPES keys used by the corresponding sensors.
ESTIMATED_HOURS_CURRENT_MONTH = "heures_estime_mois_courant"
ESTIMATED_HOURS_NEXT_MONTH = "heures_estime_mois_suivant"
# Costs before the tax credit deduction, exposed as attributes
COST_BRUT_CURRENT_MONTH = "cout_brut_mois_courant"
COST_BRUT_NEXT_MONTH = "cout_brut_mois_suivant"

# Configuration keys
CONF_TOKEN = "token"
CONF_TOKEN_EXPIRY = "token_expiry"
CONF_REFRESH_TOKEN = "refresh_token"
CONF_EMAIL = "email"
CONF_PASSWORD = "password"
CONF_SCAN_INTERVAL_HOURS = "scan_interval_hours"
