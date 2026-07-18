"""create files/jobs tables

Revision ID: 0002_create_files_jobs
Revises: 0001_create_users
Create Date: 2026-07-17

Khop dung model `app.models.file.File` va `app.models.job.Job` /
`JobInputFile` / `JobOutputFile` (muc 6 cua plan). Viet tay (khong dung
autogenerate) de doc lap voi trang thai DB dang chay, giong 0001.

Enum values duoc ghi truc tiep (khong import tu app.models) de migration
khong bi vo neu enum trong model thay doi sau nay.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_create_files_jobs"
down_revision: str | None = "0001_create_users"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

file_source_enum = sa.Enum("upload", "job_output", name="filesource")
job_tool_enum = sa.Enum(
    "merge",
    "split",
    "compress",
    "rotate",
    "delete_pages",
    "pdf_to_image",
    "image_to_pdf",
    "word_to_pdf",
    name="jobtool",
)
job_status_enum = sa.Enum("pending", "running", "success", "failed", name="jobstatus")


def upgrade() -> None:
    # `create_table` tu tao enum type khi gap column dung no lan dau (checkfirst
    # ngam dinh); khong can goi `.create()` rieng o day.
    op.create_table(
        "files",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_path", sa.String(length=1024), nullable=False),
        sa.Column("mime_type", sa.String(length=255), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("source", file_source_enum, nullable=False),
        sa.Column("is_permanent", sa.Boolean(), nullable=False),
        sa.Column("thumbnail_path", sa.String(length=1024), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
    )
    op.create_index("ix_files_user_id", "files", ["user_id"])

    op.create_table(
        "jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("tool", job_tool_enum, nullable=False),
        sa.Column("status", job_status_enum, nullable=False),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("error_message", sa.String(length=1024), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
    )
    op.create_index("ix_jobs_user_id", "jobs", ["user_id"])

    op.create_table(
        "job_input_files",
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("file_id", sa.Uuid(), nullable=False),
        sa.Column("order_index", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("job_id", "file_id"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"]),
        sa.ForeignKeyConstraint(["file_id"], ["files.id"]),
    )

    op.create_table(
        "job_output_files",
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("file_id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("job_id", "file_id"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"]),
        sa.ForeignKeyConstraint(["file_id"], ["files.id"]),
    )


def downgrade() -> None:
    op.drop_table("job_output_files")
    op.drop_table("job_input_files")
    op.drop_index("ix_jobs_user_id", table_name="jobs")
    op.drop_table("jobs")
    op.drop_index("ix_files_user_id", table_name="files")
    op.drop_table("files")

    bind = op.get_bind()
    job_status_enum.drop(bind, checkfirst=True)
    job_tool_enum.drop(bind, checkfirst=True)
    file_source_enum.drop(bind, checkfirst=True)
