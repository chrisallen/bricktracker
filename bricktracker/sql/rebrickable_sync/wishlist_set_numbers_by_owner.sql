{#
  Distinct wishlist set numbers tagged to one specific owner. owner_id is
  only ever interpolated from current_user.fields.owner_id (a
  server-resolved value from the authenticated session), never client
  input - no amount of quoting makes a column name safe otherwise.
#}
SELECT DISTINCT "bricktracker_wishes"."set" AS "set"
FROM "bricktracker_wishes"
INNER JOIN "bricktracker_wish_owners"
ON "bricktracker_wishes"."set" IS NOT DISTINCT FROM "bricktracker_wish_owners"."set"
WHERE "bricktracker_wish_owners"."owner_{{ owner_id }}" = 1
