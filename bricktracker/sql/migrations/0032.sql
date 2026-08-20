-- description: Add avatar column to owners

BEGIN TRANSACTION;

ALTER TABLE "bricktracker_metadata_owners"
ADD COLUMN "avatar" TEXT;

COMMIT;
