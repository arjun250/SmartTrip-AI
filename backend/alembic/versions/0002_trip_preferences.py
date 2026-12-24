"""Add transport and accommodation preferences."""
from alembic import op
import sqlalchemy as sa

revision = '0002_trip_preferences'
down_revision = '0001_initial'
branch_labels = None
depends_on = None

def upgrade():
    op.add_column('trips',sa.Column('transport_preference',sa.String(60),nullable=False,server_default='Flexible'))
    op.add_column('trips',sa.Column('accommodation_preference',sa.String(60),nullable=False,server_default='Flexible'))

def downgrade():
    op.drop_column('trips','accommodation_preference')
    op.drop_column('trips','transport_preference')
