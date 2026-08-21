import hmac
import logging
from functools import wraps
from typing import Callable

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
from ... import rebrickable_sync
from ... import task_status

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


# GET rather than POST is a deliberate departure from REST semantics, made
# for cron-friendliness (a plain `curl` call, no body/method fuss) - do
# not "fix" this to POST.
@admin_tasks_page.route('/bulk-instructions', methods=['GET'])
@require_task_token
def trigger_bulk_instructions() -> Response | FlaskResponse:
    if _is_dry_run():
        return jsonify(bulk_instructions.run_batch(dry_run=True))

    if not task_status.start('bulk_instructions'):
        return jsonify({
            'status': 'already_running',
            'task': 'bulk_instructions',
        }), 409

    @copy_current_request_context
    def do_work() -> None:
        try:
            result = bulk_instructions.run_batch()
            task_status.finish('bulk_instructions', result=result)
        except Exception as e:
            logger.exception('bulk_instructions cron task failed')
            task_status.finish('bulk_instructions', error=str(e))

    current_app.config['_SOCKET'].socket.start_background_task(do_work)

    return jsonify({'status': 'started', 'task': 'bulk_instructions'}), 202


@admin_tasks_page.route('/bulk-instructions/status', methods=['GET'])
@require_task_token
def bulk_instructions_status() -> FlaskResponse:
    return jsonify(task_status.get('bulk_instructions'))


# Same GET-for-cron departure as above, same reasoning.
@admin_tasks_page.route('/sync-rebrickable', methods=['GET'])
@require_task_token
def trigger_sync_rebrickable() -> Response | FlaskResponse:
    if _is_dry_run():
        return jsonify(rebrickable_sync.run_sync_all_users(dry_run=True))

    if not task_status.start('sync_rebrickable'):
        return jsonify({
            'status': 'already_running',
            'task': 'sync_rebrickable',
        }), 409

    @copy_current_request_context
    def do_work() -> None:
        try:
            result = rebrickable_sync.run_sync_all_users()
            task_status.finish('sync_rebrickable', result=result)
        except Exception as e:
            logger.exception('sync_rebrickable cron task failed')
            task_status.finish('sync_rebrickable', error=str(e))

    current_app.config['_SOCKET'].socket.start_background_task(do_work)

    return jsonify({'status': 'started', 'task': 'sync_rebrickable'}), 202


@admin_tasks_page.route('/sync-rebrickable/status', methods=['GET'])
@require_task_token
def sync_rebrickable_status() -> FlaskResponse:
    return jsonify(task_status.get('sync_rebrickable'))
