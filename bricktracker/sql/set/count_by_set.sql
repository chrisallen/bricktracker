-- Count how many owned copies exist for a given set number
SELECT COUNT(*) AS "count" FROM "bricktracker_sets" WHERE "set" = :set
