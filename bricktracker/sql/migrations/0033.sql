-- description: Add sync state tracking table for Rebrickable sync

BEGIN TRANSACTION;

CREATE TABLE "bricktracker_rebrickable_sync_state" (
    "id" TEXT NOT NULL,
    "kind" TEXT NOT NULL,
    "reference" TEXT NOT NULL,
    "last_synced_at" TEXT,
    "last_attempt_at" TEXT,
    "last_error" TEXT,
    PRIMARY KEY("id"),
    UNIQUE("kind", "reference")
);

COMMIT;
