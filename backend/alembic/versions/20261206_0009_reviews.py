"""Ratings and reviews between food donors and NGOs.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-06 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "reviews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("donation_id", sa.Uuid(), nullable=False),
        sa.Column("reviewer_user_id", sa.Uuid(), nullable=True),
        sa.Column("reviewer_role", sa.String(length=8), nullable=False),
        sa.Column("subject_user_id", sa.Uuid(), nullable=True),
        sa.Column("subject_organization_id", sa.Uuid(), nullable=True),
        sa.Column("rating", sa.SmallInteger(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("hidden_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("hidden_reason", sa.String(length=300), nullable=True),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name=op.f("ck_reviews_rating_range")),
        sa.CheckConstraint("reviewer_role IN ('donor', 'ngo')", name=op.f("ck_reviews_valid_reviewer_role")),
        sa.CheckConstraint("(subject_user_id IS NULL) <> (subject_organization_id IS NULL)", name=op.f("ck_reviews_one_subject")),
        sa.ForeignKeyConstraint(["donation_id"], ["food_donations.id"], name=op.f("fk_reviews_donation_id_food_donations"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewer_user_id"], ["users.id"], name=op.f("fk_reviews_reviewer_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["subject_user_id"], ["users.id"], name=op.f("fk_reviews_subject_user_id_users"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subject_organization_id"], ["organizations.id"], name=op.f("fk_reviews_subject_organization_id_organizations"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reviews")),
        sa.UniqueConstraint("donation_id", "reviewer_role", name=op.f("uq_reviews_donation_id_reviewer_role")),
    )
    op.create_index("ix_reviews_subject_user", "reviews", ["subject_user_id", "created_at"], unique=False)
    op.create_index("ix_reviews_subject_org", "reviews", ["subject_organization_id", "created_at"], unique=False)
    if op.get_bind().dialect.name == "postgresql":
        op.execute('ALTER TABLE public."reviews" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    op.drop_index("ix_reviews_subject_org", table_name="reviews")
    op.drop_index("ix_reviews_subject_user", table_name="reviews")
    op.drop_table("reviews")
