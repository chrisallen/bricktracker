import gzip
import logging
import os
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

from flask import current_app, Flask, g, redirect, request, url_for
from werkzeug.wrappers.response import Response
from werkzeug.middleware.proxy_fix import ProxyFix

from bricktracker.configuration_list import BrickConfigurationList
from bricktracker.login import LoginManager
from bricktracker.navbar import Navbar
from bricktracker.sidecar import BrickSidecar
from bricktracker.sql import close
from bricktracker.telemetry import BrickTelemetry
from bricktracker.template_filters import replace_query_filter
from bricktracker.user_list import BrickUserList
from bricktracker.version import __version__
from bricktracker.views.add import add_page
from bricktracker.views.admin.admin import admin_page
from bricktracker.views.admin.custom_field import admin_custom_field_page
from bricktracker.views.admin.database import admin_database_page
from bricktracker.views.admin.exchange_rates import admin_exchange_rates_page
from bricktracker.views.admin.export import admin_export_page
from bricktracker.views.admin.image import admin_image_page
from bricktracker.views.admin.instructions import admin_instructions_page
from bricktracker.views.admin.owner import admin_owner_page
from bricktracker.views.admin.purchase_location import admin_purchase_location_page  # noqa: E501
from bricktracker.views.admin.rebrickable_catalog import admin_rebrickable_catalog_page  # noqa: E501
from bricktracker.views.admin.retired import admin_retired_page
from bricktracker.views.admin.user import admin_user_page
from bricktracker.views.admin.set import admin_set_page
from bricktracker.views.admin.status import admin_status_page
from bricktracker.views.admin.storage import admin_storage_page
from bricktracker.views.admin.tag import admin_tag_page
from bricktracker.views.admin.tasks import admin_tasks_page
from bricktracker.views.admin.theme import admin_theme_page
from bricktracker.views.data import data_page
from bricktracker.views.discover import discover_page
from bricktracker.views.error import error_404
from bricktracker.views.index import index_page
from bricktracker.views.individual_minifigure import individual_minifigure_page
from bricktracker.views.individual_part import individual_part_page
from bricktracker.views.instructions import instructions_page
from bricktracker.views.account import account_page
from bricktracker.views.login import login_page
from bricktracker.views.minifigure import minifigure_page
from bricktracker.views.part import part_page
from bricktracker.views.purchase_location import purchase_location_page
from bricktracker.views.rebrickable_search import rebrickable_search_page
from bricktracker.views.set import set_page
from bricktracker.views.setup import setup_page
from bricktracker.views.sidecar import sidecar_page
from bricktracker.views.statistics import statistics_page
from bricktracker.views.storage import storage_page
from bricktracker.views.wish import wish_page


def load_env_file() -> None:
    """Load .env file into os.environ with priority: data/.env > .env (root)

    Also stores which BK_ variables were set via Docker environment (before loading .env)
    so we can detect locked variables in the admin panel.
    """
    import json

    data_env = Path('data/.env')
    root_env = Path('.env')

    # Store which BK_ variables were already in environment BEFORE loading .env
    # These are "locked" (set via Docker's environment: directive)
    docker_env_vars = {k: v for k, v in os.environ.items() if k.startswith('BK_')}

    # Store this in a way the admin panel can access it
    # We'll use an environment variable to store the JSON list of locked var names
    os.environ['_BK_DOCKER_ENV_VARS'] = json.dumps(list(docker_env_vars.keys()))

    env_file = None
    if data_env.exists():
        env_file = data_env
        logging.info(f"Loading environment from: {data_env}")
    elif root_env.exists():
        env_file = root_env
        logging.info(f"Loading environment from: {root_env} (consider migrating to data/.env)")

    if env_file:
        # Simple .env parser (no external dependencies needed)
        with open(env_file, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                # Skip comments and empty lines
                if not line or line.startswith('#'):
                    continue
                # Parse key=value
                if '=' in line:
                    key, value = line.split('=', 1)
                    key = key.strip()
                    value = value.strip()
                    # Remove quotes if present
                    if value.startswith('"') and value.endswith('"'):
                        value = value[1:-1]
                    elif value.startswith("'") and value.endswith("'"):
                        value = value[1:-1]
                    # Only set if not already in environment (environment variables take precedence)
                    if key not in os.environ:
                        os.environ[key] = value


def setup_app(app: Flask) -> None:
    # Load .env file before configuration (if not already loaded by Docker Compose)
    load_env_file()

    # Load the configuration
    BrickConfigurationList(app)

    # Generate the anonymous telemetry installation ID exactly once, if
    # telemetry is enabled and no ID exists yet (see bricktracker/telemetry.py)
    BrickTelemetry.generate_installation_id(app)

    # Set the logging level
    if app.config['DEBUG']:
        logging.basicConfig(
            stream=sys.stdout,
            level=logging.DEBUG,
            format='[%(asctime)s] {%(filename)s:%(lineno)d} %(levelname)s - %(message)s',  # noqa: E501
        )
        logging.getLogger().setLevel(logging.DEBUG)
    else:
        logging.basicConfig(
            stream=sys.stdout,
            level=logging.INFO,
            format='[%(asctime)s] %(levelname)s - %(message)s',
        )
        logging.getLogger().setLevel(logging.INFO)

    # Load the navbar
    Navbar(app)

    # Setup the login manager
    LoginManager(app)

    # Configure proxy header handling for reverse proxy deployments (nginx, Apache, etc.)
    # This ensures proper client IP detection and HTTPS scheme recognition
    app.wsgi_app = ProxyFix(
        app.wsgi_app,
        x_for=1,
        x_proto=1,
        x_host=1,
        x_port=1,
        x_prefix=1,
    )

    # Gzip large text responses (a big set page is ~7 MB of HTML, ~0.3 MB
    # gzipped). gunicorn does not compress and not every deployment sits
    # behind a compressing reverse proxy. Stdlib gzip covers this without
    # pulling in flask-compress.
    @app.after_request
    def compress_response(response):  # type: ignore[no-untyped-def]
        if (
            response.status_code == 200
            and not response.direct_passthrough
            and response.content_length is not None
            and response.content_length > 4096
            and 'gzip' not in (response.headers.get('Content-Encoding') or '')
            and response.mimetype in (
                'text/html', 'text/css', 'text/plain',
                'application/json', 'text/javascript',
                'application/javascript', 'image/svg+xml',
            )
            and 'gzip' in request.accept_encodings
        ):
            response.set_data(gzip.compress(response.get_data(), 5))
            response.headers['Content-Encoding'] = 'gzip'
            response.headers.add('Vary', 'Accept-Encoding')

        return response

    # Anonymous pageview telemetry (Usage category) plus opportunistic
    # collection stats (Collection category). No-ops entirely unless the
    # user has opted in. See bricktracker/telemetry.py.
    @app.after_request
    def track_telemetry(response):  # type: ignore[no-untyped-def]
        if request.method == 'GET' and response.status_code == 200:
            name = BrickTelemetry.pageview_name(request.endpoint)

            if name is not None:
                BrickTelemetry.track_pageview(name)
                BrickTelemetry.maybe_send_collection_stats()

        # Checked on every request, not just tracked pageviews. AJAX-driven
        # actions (add to wishlist, add a set, etc.) never match a pageview
        # name above, and would otherwise never give a queued backlog a
        # chance to flush.
        BrickTelemetry.maybe_flush_queue()

        return response

    # Register errors
    app.register_error_handler(404, error_404)

    # Register app routes
    app.register_blueprint(add_page)
    app.register_blueprint(data_page)
    app.register_blueprint(discover_page)
    app.register_blueprint(index_page)
    app.register_blueprint(individual_minifigure_page)
    app.register_blueprint(individual_part_page)
    app.register_blueprint(instructions_page)
    app.register_blueprint(login_page)
    app.register_blueprint(account_page)
    app.register_blueprint(minifigure_page)
    app.register_blueprint(part_page)
    app.register_blueprint(purchase_location_page)
    app.register_blueprint(rebrickable_search_page)
    app.register_blueprint(set_page)
    app.register_blueprint(setup_page)
    app.register_blueprint(sidecar_page)
    app.register_blueprint(statistics_page)
    app.register_blueprint(storage_page)
    app.register_blueprint(wish_page)

    # Register admin routes
    app.register_blueprint(admin_page)
    app.register_blueprint(admin_custom_field_page)
    app.register_blueprint(admin_database_page)
    app.register_blueprint(admin_exchange_rates_page)
    app.register_blueprint(admin_export_page)
    app.register_blueprint(admin_image_page)
    app.register_blueprint(admin_instructions_page)
    app.register_blueprint(admin_retired_page)
    app.register_blueprint(admin_owner_page)
    app.register_blueprint(admin_purchase_location_page)
    app.register_blueprint(admin_rebrickable_catalog_page)
    app.register_blueprint(admin_set_page)
    app.register_blueprint(admin_status_page)
    app.register_blueprint(admin_storage_page)
    app.register_blueprint(admin_tag_page)
    app.register_blueprint(admin_tasks_page)
    app.register_blueprint(admin_theme_page)
    app.register_blueprint(admin_user_page)

    # An helper to make global variables available to the
    # request
    @app.before_request
    def before_request() -> Response | None:
        def request_time() -> str:
            elapsed = time.time() - g.request_start_time
            if elapsed < 1:
                return '{elapsed:.0f}ms'.format(elapsed=elapsed*1000)
            else:
                return '{elapsed:.2f}s'.format(elapsed=elapsed)

        # No accounts created yet: send everything to the first-run setup
        # wizard instead of the normal login page. Replaces the old
        # "no password configured = skip auth entirely" behavior - real
        # accounts are always required now.
        if (
            request.endpoint not in ('setup.setup', 'setup.do_setup', 'static')  # noqa: E501
            and BrickUserList.count() == 0
        ):
            return redirect(url_for('setup.setup'))

        # Login manager
        g.login = LoginManager

        # Execution time
        g.request_start_time = time.time()
        g.request_time = request_time

        # Register the timezone
        g.timezone = ZoneInfo(current_app.config['TIMEZONE'])

        # Version
        g.version = __version__

    # Register custom Jinja2 filters
    app.jinja_env.filters['replace_query'] = replace_query_filter

    # Expose the sidecar feature flag and helper to every template so they can
    # do `{% if sidecar_enabled %}`. Health is best-effort and cached, so this
    # is cheap to evaluate on render and never blocks on a dead sidecar.
    @app.context_processor
    def inject_sidecar() -> dict[str, object]:
        return {
            'sidecar_enabled': BrickSidecar.enabled(),
            'sidecar': BrickSidecar,
        }

    # Show the first-run telemetry splash to authenticated users until they
    # have made a decision (Enable or Disable), then never again.
    @app.context_processor
    def inject_telemetry() -> dict[str, object]:
        return {
            'telemetry_show_splash': (
                LoginManager.is_authenticated()
                and not current_app.config.get('TELEMETRY_PROMPTED')
            ),
        }

    # Make sure all connections are closed at the end
    @app.teardown_request
    def teardown_request(_: BaseException | None) -> None:
        close()

    # Report BrickTracker version + database schema version once at
    # startup (Installation category). No-op unless telemetry is enabled.
    with app.app_context():
        BrickTelemetry.send_installation_info()

        # Always attempt a flush at boot. This picks up anything a previous
        # run left queued (crash, or shutdown mid-interval) without waiting
        # for the next opportunistic check.
        BrickTelemetry.maybe_flush_queue(force=True)
