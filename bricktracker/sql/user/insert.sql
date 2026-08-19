INSERT INTO "bricktracker_users" (
    "id",
    "username",
    "password_hash",
    "is_admin",
    "owner_id",
    "must_change_password"
) VALUES (
    :id,
    :username,
    :password_hash,
    :is_admin,
    :owner_id,
    :must_change_password
)
