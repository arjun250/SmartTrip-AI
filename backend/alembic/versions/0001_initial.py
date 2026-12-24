"""Initial SmartTrip schema."""
from alembic import op
import sqlalchemy as sa

revision = '0001_initial'
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('users', sa.Column('id',sa.Integer(),primary_key=True),sa.Column('name',sa.String(120),nullable=False),sa.Column('email',sa.String(255),nullable=False),sa.Column('password_hash',sa.String(255),nullable=False),sa.Column('created_at',sa.DateTime(),nullable=False))
    op.create_index('ix_users_email','users',['email'],unique=True)
    op.create_table('trips',sa.Column('id',sa.Integer(),primary_key=True),sa.Column('user_id',sa.Integer(),sa.ForeignKey('users.id',ondelete='CASCADE'),nullable=False),sa.Column('title',sa.String(180),nullable=False),sa.Column('origin',sa.String(180),nullable=False),sa.Column('destination',sa.String(180),nullable=False),sa.Column('start_date',sa.Date(),nullable=False),sa.Column('end_date',sa.Date(),nullable=False),sa.Column('travelers',sa.Integer(),nullable=False),sa.Column('budget',sa.Float(),nullable=False),sa.Column('travel_type',sa.String(40),nullable=False),sa.Column('preferences',sa.Text(),nullable=False),sa.Column('itinerary',sa.Text(),nullable=False),sa.Column('created_at',sa.DateTime(),nullable=False))
    op.create_index('ix_trips_user_id','trips',['user_id'])
    op.create_table('expenses',sa.Column('id',sa.Integer(),primary_key=True),sa.Column('trip_id',sa.Integer(),sa.ForeignKey('trips.id',ondelete='CASCADE'),nullable=False),sa.Column('category',sa.String(40),nullable=False),sa.Column('label',sa.String(180),nullable=False),sa.Column('amount',sa.Float(),nullable=False))
    op.create_index('ix_expenses_trip_id','expenses',['trip_id'])
    op.create_table('chat_sessions',sa.Column('id',sa.Integer(),primary_key=True),sa.Column('user_id',sa.Integer(),sa.ForeignKey('users.id',ondelete='CASCADE'),nullable=False),sa.Column('title',sa.String(160),nullable=False))
    op.create_index('ix_chat_sessions_user_id','chat_sessions',['user_id'])
    op.create_table('chat_messages',sa.Column('id',sa.Integer(),primary_key=True),sa.Column('session_id',sa.Integer(),sa.ForeignKey('chat_sessions.id',ondelete='CASCADE'),nullable=False),sa.Column('role',sa.String(20),nullable=False),sa.Column('content',sa.Text(),nullable=False),sa.Column('created_at',sa.DateTime(),nullable=False))
    op.create_index('ix_chat_messages_session_id','chat_messages',['session_id'])

def downgrade():
    op.drop_index('ix_chat_messages_session_id',table_name='chat_messages'); op.drop_table('chat_messages')
    op.drop_index('ix_chat_sessions_user_id',table_name='chat_sessions'); op.drop_table('chat_sessions')
    op.drop_index('ix_expenses_trip_id',table_name='expenses'); op.drop_table('expenses')
    op.drop_index('ix_trips_user_id',table_name='trips'); op.drop_table('trips')
    op.drop_index('ix_users_email',table_name='users'); op.drop_table('users')
