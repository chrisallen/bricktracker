import os
from typing import Any

from flask import current_app

from .config_manager import ConfigManager

# Folders the app writes to at runtime - each must exist and be writable
# for the corresponding feature to work.
_FOLDER_CONFIG_KEYS = [
    'INSTRUCTIONS_FOLDER',
    'SETS_FOLDER',
    'PARTS_FOLDER',
    'MINIFIGURES_FOLDER',
    'AVATARS_FOLDER',
    'REBRICKABLE_THUMBNAILS_FOLDER',
]


def _check(name: str, status: str, message: str, /) -> dict[str, str]:
    return {'name': name, 'status': status, 'message': message}


# Every health check, as a flat list of {name, status, message}. status is
# one of 'ok' | 'warning' | 'error'. Read-only - never raises, so a broken
# environment shows up as a check result rather than crashing the Admin
# page that displays it.
def run_checks() -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []

    # Reuse the existing config-sanity checks (missing API key, pagination
    # sizes) rather than re-implementing them.
    validation = ConfigManager().validate_config()

    for issue in validation.get('issues', []):
        checks.append(_check('Configuration', 'error', issue))

    for warning in validation.get('warnings', []):
        checks.append(_check('Configuration', 'warning', warning))

    if not validation.get('issues') and not validation.get('warnings'):
        checks.append(_check(
            'Configuration', 'ok', 'No configuration issues found',
        ))

    for key in _FOLDER_CONFIG_KEYS:
        path = current_app.config.get(key, '')

        if not path:
            continue

        if not os.path.exists(path):
            checks.append(_check(
                key, 'error',
                'Folder "{path}" does not exist'.format(path=path),
            ))
        elif not os.access(path, os.W_OK):
            checks.append(_check(
                key, 'error',
                'Folder "{path}" is not writable'.format(path=path),
            ))
        else:
            checks.append(_check(
                key, 'ok', 'Folder "{path}" exists and is writable'.format(
                    path=path,
                ),
            ))

    database_path = current_app.config.get('DATABASE_PATH', '')

    if database_path:
        database_dir = os.path.dirname(database_path) or '.'

        if not os.path.exists(database_dir):
            checks.append(_check(
                'DATABASE_PATH', 'error',
                'Database folder "{path}" does not exist'.format(
                    path=database_dir,
                ),
            ))
        elif not os.access(database_dir, os.W_OK):
            checks.append(_check(
                'DATABASE_PATH', 'error',
                'Database folder "{path}" is not writable'.format(
                    path=database_dir,
                ),
            ))
        else:
            checks.append(_check(
                'DATABASE_PATH', 'ok',
                'Database folder "{path}" exists and is writable'.format(
                    path=database_dir,
                ),
            ))

    if not current_app.config.get('AUTHENTICATION_KEY', ''):
        checks.append(_check(
            'AUTHENTICATION_KEY', 'warning',
            'Not set - real accounts need this for sessions to work',
        ))
    else:
        checks.append(_check('AUTHENTICATION_KEY', 'ok', 'Set'))

    if not current_app.config.get('TASK_TRIGGER_TOKEN', ''):
        checks.append(_check(
            'TASK_TRIGGER_TOKEN', 'warning',
            'Not set - the cron-triggered /admin/tasks/* endpoints are unreachable until this is configured',  # noqa: E501
        ))
    else:
        checks.append(_check('TASK_TRIGGER_TOKEN', 'ok', 'Set'))

    return checks
