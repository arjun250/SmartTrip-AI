"""Track the date an expense was incurred."""
from alembic import op
import sqlalchemy as sa

revision = '0003_expense_dates'
down_revision = '0002_trip_preferences'
branch_labels = None
depends_on = None

def upgrade():
    op.add_column('expenses',sa.Column('spent_on',sa.Date(),nullable=True))
    op.execute("UPDATE expenses SET spent_on = CURRENT_DATE WHERE spent_on IS NULL")

def downgrade():
    op.drop_column('expenses','spent_on')
