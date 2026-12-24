"""Persist estimates used to schedule outbound and return travel days."""
from alembic import op
import sqlalchemy as sa

revision = '0004_trip_travel_estimates'
down_revision = '0003_expense_dates'
branch_labels = None
depends_on = None

def upgrade():
    op.add_column('trips', sa.Column('outbound_duration_hours', sa.Float(), nullable=True))
    op.add_column('trips', sa.Column('return_duration_hours', sa.Float(), nullable=True))
    op.add_column('trips', sa.Column('outbound_distance_km', sa.Float(), nullable=True))
    op.add_column('trips', sa.Column('return_distance_km', sa.Float(), nullable=True))

def downgrade():
    op.drop_column('trips', 'return_distance_km')
    op.drop_column('trips', 'outbound_distance_km')
    op.drop_column('trips', 'return_duration_hours')
    op.drop_column('trips', 'outbound_duration_hours')
