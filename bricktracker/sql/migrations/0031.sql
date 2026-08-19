-- description: Add users table for multi-user accounts

BEGIN TRANSACTION;

-- Real per-person login accounts. owner_id links a user to an existing
-- Owners tag (bricktracker_metadata_owners) so ownership-scoped edit
-- permissions can reuse that tagging system instead of a new per-table
-- user_id column - visibility of sets/parts/wishes is never restricted,
-- only who may edit/delete them.
CREATE TABLE "bricktracker_users" (
    "id" TEXT NOT NULL,
    "username" TEXT NOT NULL UNIQUE,
    "password_hash" TEXT NOT NULL,
    "is_admin" BOOLEAN NOT NULL DEFAULT 0,
    "owner_id" TEXT,
    "must_change_password" BOOLEAN NOT NULL DEFAULT 0,
    PRIMARY KEY("id"),
    FOREIGN KEY("owner_id") REFERENCES "bricktracker_metadata_owners"("id")
);

COMMIT;
