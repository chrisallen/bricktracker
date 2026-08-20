import logging
import os
from io import BytesIO

from flask import current_app
from PIL import Image
from werkzeug.datastructures import FileStorage

from .exceptions import ErrorException
from .metadata import BrickMetadata

logger = logging.getLogger(__name__)

# Small enough to stack several side by side on a card without dominating
# it, matching the fixed-size circular treatment in static/styles.css.
AVATAR_SIZE = 128


# Lego set owner metadata
class BrickSetOwner(BrickMetadata):
    kind: str = 'owner'

    # Set state endpoint
    set_state_endpoint: str = 'set.update_owner'

    # Queries
    delete_query: str = 'set/metadata/owner/delete'
    insert_query: str = 'set/metadata/owner/insert'
    select_query: str = 'set/metadata/owner/select'
    update_field_query: str = 'set/metadata/owner/update/field'
    update_set_state_query: str = 'set/metadata/owner/update/state'

    # Path to this owner's avatar file, whether or not it exists yet -
    # always a normalized ".jpg" regardless of the uploaded file's own
    # extension/format, matching the Rebrickable thumbnail cache's approach
    def avatar_path(self, /) -> str:
        folder = current_app.config['AVATARS_FOLDER']

        if not os.path.isabs(folder):
            folder = os.path.join(current_app.root_path, folder)

        return os.path.join(folder, '{id}.jpg'.format(id=self.fields.id))

    # Resize/center-crop the uploaded file to a fixed square and save it,
    # then persist the filename via the existing generic update_field
    def save_avatar(self, file: FileStorage, /) -> None:
        path = self.avatar_path()

        try:
            image = Image.open(BytesIO(file.read()))
            image = image.convert('RGB')

            # Center-crop to a square before resizing, so a non-square
            # upload doesn't get squashed
            width, height = image.size
            side = min(width, height)
            left = (width - side) // 2
            top = (height - side) // 2
            image = image.crop((left, top, left + side, top + side))

            image = image.resize((AVATAR_SIZE, AVATAR_SIZE))
        except Exception as e:
            raise ErrorException(e)

        os.makedirs(os.path.dirname(path), exist_ok=True)

        # Write to a temp file then rename atomically, matching the
        # Rebrickable thumbnail cache's approach
        tmp_path = '{path}.tmp'.format(path=path)
        image.save(tmp_path, 'JPEG', quality=85)
        os.replace(tmp_path, path)

        self.update_field('avatar', value=os.path.basename(path))

        logger.info('Saved avatar for owner {name}'.format(
            name=self.fields.name,
        ))

    # Remove the avatar file (if any) and clear the field. update_field()
    # rejects value=None ("cannot be set to an empty value"), so an empty
    # string is used instead - falsy the same way None is, so every
    # {% if owner.fields.avatar %} check in the templates still works.
    def delete_avatar(self, /) -> None:
        path = self.avatar_path()

        if os.path.isfile(path):
            os.remove(path)

        self.update_field('avatar', value='')
