"""Preserve historical delete behavior and lookup indexes."""

from alembic import op
from sqlalchemy import inspect


revision = "0002_legacy_references"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

REFERENCES = {
    "bookmark_site": [("category_id", "bookmark_category", "CASCADE")],
    "chatter_comment": [
        ("chatter_id", "chatter", "CASCADE"),
        ("parent_id", "chatter_comment", "CASCADE"),
        ("github_user_id", "github_user", "SET NULL"),
    ],
    "comment": [
        ("post_id", "post", "CASCADE"),
        ("parent_id", "comment", "CASCADE"),
        ("github_user_id", "github_user", "SET NULL"),
    ],
    "message": [
        ("parent_id", "message", "CASCADE"),
        ("github_user_id", "github_user", "SET NULL"),
    ],
    "photo": [("album_id", "album", "CASCADE")],
    "post": [("category_id", "category", "SET NULL")],
    "post_tag": [("post_id", "post", "CASCADE"), ("tag_id", "tag", "CASCADE")],
}

LOOKUP_INDEXES = [
    ("bookmark_site", "category_id"),
    ("chatter_comment", "github_user_id"),
    ("post", "category_id"),
    ("visitor", "created_at"),
    ("visitor", "ip"),
]


def update_foreign_keys(preserve_legacy):
    inspector = inspect(op.get_bind())
    # SQLite reflects the initial migration's foreign keys without names.
    naming = {"fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s"}
    for table, references in REFERENCES.items():
        existing = {
            (tuple(key["constrained_columns"]), key["referred_table"], tuple(key["referred_columns"])): key["name"]
            for key in inspector.get_foreign_keys(table)
        }
        with op.batch_alter_table(table, naming_convention=naming) as batch:
            for column, parent, action in references:
                name = existing[(column,), parent, ("id",)] or f"fk_{table}_{column}_{parent}"
                batch.drop_constraint(name, type_="foreignkey")
                batch.create_foreign_key(
                    name, parent, [column], ["id"], ondelete=action if preserve_legacy else None
                )


def upgrade():
    update_foreign_keys(preserve_legacy=True)
    for table, column in LOOKUP_INDEXES:
        op.create_index(f"ix_{table}_{column}", table, [column])


def downgrade():
    for table, column in reversed(LOOKUP_INDEXES):
        op.drop_index(f"ix_{table}_{column}", table_name=table)
    update_foreign_keys(preserve_legacy=False)
