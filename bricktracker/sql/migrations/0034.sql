-- description: Make Rebrickable sync per-user

BEGIN TRANSACTION;

ALTER TABLE "bricktracker_users"
ADD COLUMN "rebrickable_user_token" TEXT;

ALTER TABLE "bricktracker_users"
ADD COLUMN "rebrickable_owned_set_list_id" TEXT;

ALTER TABLE "bricktracker_users"
ADD COLUMN "rebrickable_wishlist_list_id" TEXT;

-- Sync state must be scoped per user (each household member syncs to
-- their own Rebrickable account) - safe to drop and recreate since no
-- real sync has ever completed against the previous, global-only shape.
DROP TABLE "bricktracker_rebrickable_sync_state";

CREATE TABLE "bricktracker_rebrickable_sync_state" (
    "id" TEXT NOT NULL,
    "user_id" TEXT NOT NULL,
    "kind" TEXT NOT NULL,
    "reference" TEXT NOT NULL,
    "last_synced_at" TEXT,
    "last_attempt_at" TEXT,
    "last_error" TEXT,
    PRIMARY KEY("id"),
    UNIQUE("user_id", "kind", "reference"),
    FOREIGN KEY("user_id") REFERENCES "bricktracker_users"("id")
);

COMMIT;
