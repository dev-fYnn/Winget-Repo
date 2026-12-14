import os
import sys


BASE_DIR = sys.path[0]

# Paths / Settings
URL_PACKAGE_DOWNLOAD = "DEFAULT"
PATH_FILES = os.path.join(BASE_DIR, "Files")
PATH_LOGOS = os.path.join(PATH_FILES, "Logos")

PATH_CONFIG = os.path.join(BASE_DIR, "Config")
PATH_DATABASE = os.path.join(PATH_CONFIG, "Database", "Database.db")

# Paths Cert
CERT_FILE = os.path.join(PATH_CONFIG, "SSL", "cert.pem")
KEY_FILE = os.path.join(PATH_CONFIG, "SSL", "key.pem")

# Paths Store
PATH_WINGET_REPOSITORY = os.path.join(BASE_DIR, "Winget_DB")
PATH_WINGET_REPOSITORY_DB = os.path.join(PATH_WINGET_REPOSITORY, "Public", "index.db")
URL_WINGET_REPOSITORY = "https://cdn.winget.microsoft.com/cache/"

# Pre Indexed
PATH_PREINDEXED_FILES = os.path.join(PATH_FILES, "PreIndexed_Files")
PATH_CERTIFICATES = os.path.join(PATH_FILES, "PreIndexed")
PATH_PACKER_TOOL = "DEFAULT"
PATH_SIGNING_TOOL = "DEFAULT"

# Plugins
PATH_PLUGINS = os.path.join(PATH_CONFIG, "Plugins")

# Repository
RELEASE_API_URL = "https://api.github.com/repos/dev-fYnn/Winget-Repo/releases/latest"
RELEASES_URL = "https://github.com/dev-fYnn/Winget-Repo/releases"
CONTAINER_URL = "https://github.com/dev-fYnn/Winget-Repo/pkgs/container/winget-repo"

# 2FA
TWOFA_MAX_ATTEMPTS = 3
TWOFA_PENDING_SECONDS = 300

TOTP_DIGITS = 6
TOTP_PERIOD = 30
TOTP_WINDOW = 1
MAX_FAILS = 5
LOCK_MINUTES = 5
RECOVERY_CODE_COUNT = 8
_RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
