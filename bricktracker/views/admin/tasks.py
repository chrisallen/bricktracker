import hmac
import logging
from functools import wraps
from typing import Any, Callable

from flask import (
    Blueprint,
    Response as FlaskResponse,
    copy_current_request_context,
    current_app,
    jsonify,
    request,
)
from werkzeug.exceptions import Unauthorized
from werkzeug.wrappers.response import Response

from ... import bulk_instructions
from ... import exchange_rates
from ... import rebrickable_sync
from ... import task_status
from ...rebrickable_catalog import download_and_import
from ...retired_list import BrickRetiredList
from ...sql_integrity import BrickIntegrityCheck
from ...theme_list import BrickThemeList

logger = logging.getLogger(__name__)

admin_tasks_page = Blueprint(
    'admin_tasks',
    __name__,
    url_prefix='/admin/tasks'
)


# Cron-friendly triggers for Feature 2 (bulk instructions) and Feature 3
# (Rebrickable sync), meant to be called via plain `curl` from an Unraid
# User Scripts cron job - no browser, no login session. Auth is a
# dedicated bearer token (BK_TASK_TRIGGER_TOKEN), checked independently
# of BK_AUTHENTICATION_PASSWORD/BK_AUTHENTICATION_KEY, since .env.sample
# already documents those as not fully protecting socket-triggered
# actions. An empty/unset token makes every route here unreachable.
def require_task_token(function: Callable, /) -> Callable:
    @wraps(function)
    def wrapper(*args, **kwargs):
        token = current_app.config.get('TASK_TRIGGER_TOKEN', '')
        provided = request.headers.get('Authorization', '')

        if not token or not hmac.compare_digest(
            provided, 'Bearer {token}'.format(token=token),
        ):
            raise Unauthorized()

        return function(*args, **kwargs)

    return wrapper


def _is_dry_run() -> bool:
    return request.args.get('dry_run', '').strip().lower() in (
        'true', '1', 'yes', 'on',
    )


# Shared "start the lock, run work in the background, record the result"
# dispatch used by every trigger route below - the only thing that differs
# between tasks is which work() function runs and what name guards it.
def _dispatch(name: str, work: Callable[[], Any], /) -> tuple[FlaskResponse, int]:  # noqa: E501
    if not task_status.start(name):
        return jsonify({'status': 'already_running', 'task': name}), 409

    @copy_current_request_context
    def do_work() -> None:
        try:
            result = work()
            task_status.finish(name, result=result)
        except Exception as e:
            logger.exception('{name} cron task failed'.format(name=name))
            task_status.finish(name, error=str(e))

    current_app.config['_SOCKET'].socket.start_background_task(do_work)

    return jsonify({'status': 'started', 'task': name}), 202


# GET rather than POST is a deliberate departure from REST semantics, made
# for cron-friendliness (a plain `curl` call, no body/method fuss) - do
# not "fix" this to POST. Applies to every trigger route in this file.
@admin_tasks_page.route('/bulk-instructions', methods=['GET'])
@require_task_token
def trigger_bulk_instructions() -> Response | FlaskResponse:
    if _is_dry_run():
        return jsonify(bulk_instructions.run_batch(dry_run=True))

    return _dispatch('bulk_instructions', bulk_instructions.run_batch)


@admin_tasks_page.route('/bulk-instructions/status', methods=['GET'])
@require_task_token
def bulk_instructions_status() -> FlaskResponse:
    return jsonify(task_status.get('bulk_instructions'))


@admin_tasks_page.route('/sync-rebrickable', methods=['GET'])
@require_task_token
def trigger_sync_rebrickable() -> Response | FlaskResponse:
    if _is_dry_run():
        return jsonify(rebrickable_sync.run_sync_all_users(dry_run=True))

    return _dispatch('sync_rebrickable', rebrickable_sync.run_sync_all_users)


@admin_tasks_page.route('/sync-rebrickable/status', methods=['GET'])
@require_task_token
def sync_rebrickable_status() -> FlaskResponse:
    return jsonify(task_status.get('sync_rebrickable'))


# The four routes below (catalog/themes/retired-sets refresh, database
# optimize) wrap the exact same functions their existing manual admin
# buttons already call - no new refresh/optimize logic. They share their
# task_status lock name with those manual routes (see
# views/admin/rebrickable_catalog.py, theme.py, retired.py, database.py),
# so a manual click and a cron-triggered run can never overlap each other
# either. Unlike bulk-instructions/sync-rebrickable, these are
# wholesale-replace or maintenance operations with no meaningful "preview"
# - dry_run is intentionally not supported here.
def _refresh_catalog_work() -> dict:
    download_and_import()
    return {'done': True}


@admin_tasks_page.route('/refresh-catalog', methods=['GET'])
@require_task_token
def trigger_refresh_catalog() -> Response | FlaskResponse:
    return _dispatch('refresh_catalog', _refresh_catalog_work)


@admin_tasks_page.route('/refresh-catalog/status', methods=['GET'])
@require_task_token
def refresh_catalog_status() -> FlaskResponse:
    return jsonify(task_status.get('refresh_catalog'))


def _refresh_themes_work() -> dict:
    BrickThemeList().update()
    BrickThemeList(force=True)
    return {'done': True}


@admin_tasks_page.route('/refresh-themes', methods=['GET'])
@require_task_token
def trigger_refresh_themes() -> Response | FlaskResponse:
    return _dispatch('refresh_themes', _refresh_themes_work)


@admin_tasks_page.route('/refresh-themes/status', methods=['GET'])
@require_task_token
def refresh_themes_status() -> FlaskResponse:
    return jsonify(task_status.get('refresh_themes'))


def _refresh_retired_sets_work() -> dict:
    BrickRetiredList().update()
    BrickRetiredList(force=True)
    return {'done': True}


@admin_tasks_page.route('/refresh-retired-sets', methods=['GET'])
@require_task_token
def trigger_refresh_retired_sets() -> Response | FlaskResponse:
    return _dispatch('refresh_retired_sets', _refresh_retired_sets_work)


@admin_tasks_page.route('/refresh-retired-sets/status', methods=['GET'])
@require_task_token
def refresh_retired_sets_status() -> FlaskResponse:
    return jsonify(task_status.get('refresh_retired_sets'))


def _optimize_database_work() -> dict:
    BrickIntegrityCheck().optimize_database()
    return {'done': True}


@admin_tasks_page.route('/optimize-database', methods=['GET'])
@require_task_token
def trigger_optimize_database() -> Response | FlaskResponse:
    return _dispatch('optimize_database', _optimize_database_work)


@admin_tasks_page.route('/optimize-database/status', methods=['GET'])
@require_task_token
def optimize_database_status() -> FlaskResponse:
    return jsonify(task_status.get('optimize_database'))


def _refresh_exchange_rates_work() -> dict:
    exchange_rates.refresh()
    return {'done': True}


@admin_tasks_page.route('/refresh-exchange-rates', methods=['GET'])
@require_task_token
def trigger_refresh_exchange_rates() -> Response | FlaskResponse:
    return _dispatch('refresh_exchange_rates', _refresh_exchange_rates_work)


@admin_tasks_page.route('/refresh-exchange-rates/status', methods=['GET'])
@require_task_token
def refresh_exchange_rates_status() -> FlaskResponse:
    return jsonify(task_status.get('refresh_exchange_rates'))
