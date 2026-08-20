INSERT INTO "bricktracker_rebrickable_sync_state" (
    "id",
    "user_id",
    "kind",
    "reference",
    "last_synced_at",
    "last_attempt_at",
    "last_error"
) VALUES (
    :id,
    :user_id,
    :kind,
    :reference,
    :last_synced_at,
    :last_attempt_at,
    :last_error
)
ON CONFLICT("user_id", "kind", "reference")
DO UPDATE SET
    -- A failed attempt (last_synced_at bound to NULL) must never clobber
    -- an earlier success - only ever move this forward.
    "last_synced_at" = COALESCE(:last_synced_at, "bricktracker_rebrickable_sync_state"."last_synced_at"),  -- noqa: E501
    "last_attempt_at" = :last_attempt_at,
    "last_error" = :last_error
WHERE "bricktracker_rebrickable_sync_state"."user_id" IS NOT DISTINCT FROM :user_id
AND "bricktracker_rebrickable_sync_state"."kind" IS NOT DISTINCT FROM :kind
AND "bricktracker_rebrickable_sync_state"."reference" IS NOT DISTINCT FROM :reference
