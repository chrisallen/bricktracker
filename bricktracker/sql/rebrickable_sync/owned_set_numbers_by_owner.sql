{#
  Distinct owned set numbers tagged to one specific owner. owner_id is only
  ever interpolated from current_user.fields.owner_id (a server-resolved
  value from the authenticated session), never client input - no amount
  of quoting makes a column name safe otherwise.
#}
SELECT DISTINCT "bricktracker_sets"."set" AS "set"
FROM "bricktracker_sets"
INNER JOIN "bricktracker_set_owners"
ON "bricktracker_sets"."id" IS NOT DISTINCT FROM "bricktracker_set_owners"."id"
WHERE "bricktracker_set_owners"."owner_{{ owner_id }}" = 1
