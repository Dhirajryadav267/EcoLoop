"""Reviews for e-waste collections (citizen <-> recycler).

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-06 15:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("reviews", schema=None) as batch_op:
        batch_op.add_column(sa.Column("ewaste_request_id", sa.Uuid(), nullable=True))
        batch_op.alter_column("donation_id", existing_type=sa.Uuid(), nullable=True)
        batch_op.create_foreign_key(batch_op.f("fk_reviews_ewaste_request_id_ewaste_requests"), "ewaste_requests",
                                    ["ewaste_request_id"], ["id"], ondelete="CASCADE")
        batch_op.create_unique_constraint(batch_op.f("uq_reviews_ewaste_request_id_reviewer_role"), ["ewaste_request_id", "reviewer_role"])
        batch_op.drop_constraint(op.f("ck_reviews_valid_reviewer_role"), type_="check")
        batch_op.create_check_constraint("valid_reviewer_role", "reviewer_role IN ('donor', 'ngo', 'citizen', 'recycler')")
        batch_op.create_check_constraint("one_context", "(donation_id IS NULL) <> (ewaste_request_id IS NULL)")


def downgrade() -> None:
    op.execute("DELETE FROM reviews WHERE ewaste_request_id IS NOT NULL")
    with op.batch_alter_table("reviews", schema=None) as batch_op:
        batch_op.drop_constraint(op.f("ck_reviews_one_context"), type_="check")
        batch_op.drop_constraint(op.f("ck_reviews_valid_reviewer_role"), type_="check")
        batch_op.create_check_constraint("valid_reviewer_role", "reviewer_role IN ('donor', 'ngo')")
        batch_op.drop_constraint(batch_op.f("uq_reviews_ewaste_request_id_reviewer_role"), type_="unique")
        batch_op.drop_constraint(batch_op.f("fk_reviews_ewaste_request_id_ewaste_requests"), type_="foreignkey")
        batch_op.alter_column("donation_id", existing_type=sa.Uuid(), nullable=False)
        batch_op.drop_column("ewaste_request_id")
