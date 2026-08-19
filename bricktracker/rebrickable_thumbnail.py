import json
import logging
import os
from io import BytesIO
from urllib.error import HTTPError

from flask import current_app
from PIL import Image
from rebrick import lego
import requests
from werkzeug.utils import secure_filename

from . import rebrickable_catalog
from .exceptions import DownloadException, ErrorException, NotFoundException

logger = logging.getLogger(__name__)

# Search-result thumbnails only need to look good at grid size - some
# Rebrickable set photos are several MB at multi-megapixel resolution
# (confirmed live: one sample was 364KB at 2881x2160) just to render a
# 120px grid thumbnail. Caching a small resized copy avoids re-downloading
# the original on every search.
THUMBNAIL_MAX_DIMENSION = 300


# Path to a set's cached thumbnail file, whether or not it exists yet
def thumbnail_path(set_number: str, /) -> str:
    folder = current_app.config['REBRICKABLE_THUMBNAILS_FOLDER']

    if not os.path.isabs(folder):
        folder = os.path.join(current_app.root_path, folder)

    filename = '{set}.jpg'.format(set=secure_filename(set_number))

    return os.path.join(folder, filename)


# A set's image URL, from the local catalog when available (no
# Rebrickable round-trip at all), otherwise fetched fresh from Rebrickable
# - always server-side rather than trusting a client-supplied URL, so this
# can't become an open image proxy for arbitrary hosts.
def _fetch_image_url(set_number: str, /) -> str:
    cached_url = rebrickable_catalog.image_url(set_number)
    if cached_url is not None:
        return cached_url or current_app.config['REBRICKABLE_IMAGE_NIL']

    try:
        response = lego.get_set(
            set_number,
            api_key=current_app.config['REBRICKABLE_API_KEY'],
        )
        data = json.loads(response.read())

    except HTTPError as e:
        if e.code == 404:
            raise NotFoundException('Set {set} was not found on Rebrickable'.format(  # noqa: E501
                set=set_number,
            ))
        else:
            raise ErrorException(e)

    except Exception as e:
        raise ErrorException(e)

    return data.get('set_img_url') or current_app.config['REBRICKABLE_IMAGE_NIL']  # noqa: E501


# Return the local path to a set's cached thumbnail, generating it on
# first use. Raises NotFoundException/ErrorException/DownloadException on
# failure - callers should fall back to a placeholder rather than break
# the results grid over a single set's image.
def ensure_thumbnail(set_number: str, /) -> str:
    path = thumbnail_path(set_number)

    if os.path.exists(path):
        return path

    url = _fetch_image_url(set_number)

    response = requests.get(url, timeout=10)
    if not response.ok:
        raise DownloadException('Could not download image for set {set} ({url})'.format(  # noqa: E501
            set=set_number,
            url=url,
        ))

    try:
        image = Image.open(BytesIO(response.content))
        image = image.convert('RGB')
        image.thumbnail((THUMBNAIL_MAX_DIMENSION, THUMBNAIL_MAX_DIMENSION))
    except Exception as e:
        raise ErrorException(e)

    os.makedirs(os.path.dirname(path), exist_ok=True)

    # Write to a temp file then rename atomically, so a concurrent request
    # for the same uncached set never sees a partially-written file.
    tmp_path = '{path}.tmp'.format(path=path)
    image.save(tmp_path, 'JPEG', quality=85)
    os.replace(tmp_path, path)

    logger.info('Cached Rebrickable search thumbnail for set {set}'.format(
        set=set_number,
    ))

    return path
