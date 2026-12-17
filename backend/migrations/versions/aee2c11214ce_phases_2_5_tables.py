"""phases 2-5 tables

Revision ID: aee2c11214ce
Revises: 2de77c9ef84f
Create Date: 2026-12-13 23:07:41.700602

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'aee2c11214ce'
down_revision = '2de77c9ef84f'
branch_labels = None
depends_on = None


def upgrade():
    # Tables are created in dependency order: hospitals first, because a request
    # points at a hospital, and rounds after requests, because a request points
    # at its current round. That last link is added below.
    op.create_table('hospitals',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('name', sa.String(length=160), nullable=True),
    sa.Column('address', sa.String(length=300), nullable=True),
    sa.Column('phone', sa.String(length=20), nullable=True),
    sa.Column('contact_email', sa.String(length=254), nullable=True),
    sa.Column('representative_name', sa.String(length=120), nullable=True),
    sa.Column('latitude', sa.Numeric(precision=9, scale=4), nullable=True),
    sa.Column('longitude', sa.Numeric(precision=9, scale=4), nullable=True),
    sa.Column('arrival_instructions', sa.Text(), nullable=True),
    sa.Column('status', sa.Enum('PENDING', 'APPROVED', 'REJECTED', 'SUSPENDED', name='hospital_status'), server_default='PENDING', nullable=False),
    sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('reviewed_by', sa.UUID(), nullable=True),
    sa.Column('rejection_reason', sa.Text(), nullable=True),
    sa.Column('suspension_reason', sa.Text(), nullable=True),
    sa.Column('suspended_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('latitude BETWEEN -90 AND 90', name='ck_hospital_lat'),
    sa.CheckConstraint('longitude BETWEEN -180 AND 180', name='ck_hospital_lon'),
    sa.ForeignKeyConstraint(['reviewed_by'], ['users.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id')
    )
    with op.batch_alter_table('hospitals', schema=None) as batch_op:
        batch_op.create_index('ix_hospitals_status', ['status'], unique=False)

    op.create_table('blood_requests',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('hospital_id', sa.UUID(), nullable=False),
    sa.Column('patient_reference', sa.String(length=60), nullable=False),
    sa.Column('blood_group', sa.Enum('A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-', name='request_blood_group'), nullable=False),
    sa.Column('component', sa.Enum('WHOLE_BLOOD', 'PACKED_RED_CELLS', 'PLATELETS', 'PLASMA', name='blood_component'), nullable=False),
    sa.Column('units_required', sa.Integer(), nullable=False),
    sa.Column('acceptance_target', sa.Integer(), nullable=False),
    sa.Column('target_history', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
    sa.Column('urgency', sa.Enum('ROUTINE', 'URGENT', 'CRITICAL', name='request_urgency'), nullable=False),
    sa.Column('required_by', sa.DateTime(timezone=True), nullable=False),
    sa.Column('requisition_stored_name', sa.String(length=80), nullable=True),
    sa.Column('requisition_original_name', sa.String(length=200), nullable=True),
    sa.Column('status', sa.Enum('OPEN', 'ALERTING', 'PARTIALLY_ACCEPTED', 'ACCEPTED', 'FULFILLED', 'NO_DONOR_FOUND', 'CANCELLED', 'EXPIRED', name='request_status'), server_default='OPEN', nullable=False),
    sa.Column('next_wave_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('round_started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('round_deadline_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_wave_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('current_radius_km', sa.Integer(), server_default='5', nullable=False),
    sa.Column('current_wave_number', sa.Integer(), server_default='0', nullable=False),
    sa.Column('current_round_id', sa.UUID(), nullable=True),
    sa.Column('cancellation_reason', sa.Text(), nullable=True),
    sa.Column('fulfilled_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('acceptance_target > 0', name='ck_requests_target'),
    sa.CheckConstraint('current_wave_number >= 0', name='ck_requests_wave'),
    sa.CheckConstraint('units_required > 0', name='ck_requests_units'),
    sa.ForeignKeyConstraint(['hospital_id'], ['hospitals.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('blood_requests', schema=None) as batch_op:
        batch_op.create_index('ix_requests_hospital', ['hospital_id', 'created_at'], unique=False)
        batch_op.create_index('ix_requests_status_wave', ['status', 'next_wave_at'], unique=False)
        batch_op.create_index('uq_requests_active_patient', ['hospital_id', 'patient_reference'], unique=True, postgresql_where=sa.text("status NOT IN ('FULFILLED', 'CANCELLED', 'EXPIRED')"))

    op.create_table('mobilisation_rounds',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('request_id', sa.UUID(), nullable=False),
    sa.Column('round_number', sa.Integer(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deadline_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.Enum('RUNNING', 'ENDED', name='round_status'), server_default='RUNNING', nullable=False),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('end_reason', sa.Enum('DEADLINE', 'TARGET_REACHED', 'CANCELLED', 'FULFILLED', 'EXPIRED', 'REPLACED', name='round_end_reason'), nullable=True),
    sa.ForeignKeyConstraint(['request_id'], ['blood_requests.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('request_id', 'round_number', name='uq_round_number')
    )
    with op.batch_alter_table('mobilisation_rounds', schema=None) as batch_op:
        batch_op.create_index('ix_rounds_request', ['request_id'], unique=False)

    # The request points at its current round, and a round points at its request.
    # The link on the request is added here, after both tables exist.
    op.create_foreign_key(
        'fk_requests_current_round', 'blood_requests', 'mobilisation_rounds',
        ['current_round_id'], ['id']
    )

    op.create_table('system_settings',
    sa.Column('key', sa.String(length=80), nullable=False),
    sa.Column('value', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('key')
    )

    # Operational defaults, stored in the database so they can be changed
    # without a code change. Whole blood and red cells use 120 days; platelet
    # and plasma intervals stay empty until a qualified medical officer sets them.
    settings_table = sa.table(
        'system_settings',
        sa.column('key', sa.String),
        sa.column('value', postgresql.JSONB),
    )
    op.bulk_insert(settings_table, [
        {'key': 'wave_interval_minutes',
         'value': {'CRITICAL': 15, 'URGENT': 30, 'ROUTINE': 120}},
        {'key': 'round_deadline_minutes',
         'value': {'CRITICAL': 45, 'URGENT': 180, 'ROUTINE': 720}},
        {'key': 'radius_sequence_km', 'value': [5, 10, 20]},
        {'key': 'wave_size', 'value': 10},
        {'key': 'alert_limit_per_7_days', 'value': 2},
        {'key': 'donation_interval_days',
         'value': {'WHOLE_BLOOD': 120, 'PACKED_RED_CELLS': 120,
                   'PLATELETS': None, 'PLASMA': None}},
        {'key': 'age_range', 'value': {'min': 18, 'max': 65}},
        {'key': 'unknown_history_policy', 'value': 'exclude'},
    ])

    op.create_table('audit_logs',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('actor_user_id', sa.UUID(), nullable=True),
    sa.Column('action', sa.String(length=80), nullable=False),
    sa.Column('target_type', sa.String(length=40), nullable=True),
    sa.Column('target_id', sa.UUID(), nullable=True),
    sa.Column('detail', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['actor_user_id'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('audit_logs', schema=None) as batch_op:
        batch_op.create_index('ix_audit_logs_actor', ['actor_user_id', 'created_at'], unique=False)

    op.create_table('donor_profiles',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('full_name', sa.String(length=120), nullable=True),
    sa.Column('phone', sa.String(length=20), nullable=True),
    sa.Column('email', sa.String(length=254), nullable=True),
    sa.Column('blood_group', sa.Enum('A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-', name='blood_group'), nullable=True),
    sa.Column('date_of_birth', sa.Date(), nullable=True),
    sa.Column('latitude', sa.Numeric(precision=9, scale=4), nullable=True),
    sa.Column('longitude', sa.Numeric(precision=9, scale=4), nullable=True),
    sa.Column('location_label', sa.String(length=120), nullable=True),
    sa.Column('is_available', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('alerts_enabled', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('last_donation_date', sa.Date(), nullable=True),
    sa.Column('donation_source', sa.Enum('UNKNOWN', 'DONOR', 'HOSPITAL', name='donation_source'), server_default='UNKNOWN', nullable=False),
    sa.Column('consent_status', sa.Enum('GRANTED', 'WITHDRAWN', name='consent_status'), server_default='WITHDRAWN', nullable=False),
    sa.Column('consent_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('consent_version', sa.String(length=20), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("date_of_birth < (CURRENT_DATE - INTERVAL '18 years')", name='ck_donor_age'),
    sa.CheckConstraint('latitude BETWEEN -90 AND 90', name='ck_donor_lat'),
    sa.CheckConstraint('longitude BETWEEN -180 AND 180', name='ck_donor_lon'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id')
    )
    with op.batch_alter_table('donor_profiles', schema=None) as batch_op:
        batch_op.create_index('ix_donor_profiles_blood_group', ['blood_group'], unique=False)

    op.create_table('request_events',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('request_id', sa.UUID(), nullable=False),
    sa.Column('event_type', sa.String(length=60), nullable=False),
    sa.Column('old_status', sa.String(length=40), nullable=True),
    sa.Column('new_status', sa.String(length=40), nullable=True),
    sa.Column('actor_user_id', sa.UUID(), nullable=True),
    sa.Column('detail', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['actor_user_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['request_id'], ['blood_requests.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('request_events', schema=None) as batch_op:
        batch_op.create_index('ix_request_events_request', ['request_id', 'created_at'], unique=False)

    op.create_table('consent_records',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('donor_id', sa.UUID(), nullable=False),
    sa.Column('status', sa.Enum('GRANTED', 'WITHDRAWN', name='consent_event_status'), nullable=False),
    sa.Column('version', sa.String(length=20), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['donor_id'], ['donor_profiles.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('consent_records', schema=None) as batch_op:
        batch_op.create_index('ix_consent_records_donor', ['donor_id', 'created_at'], unique=False)

    op.create_table('contact_access_logs',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('request_id', sa.UUID(), nullable=False),
    sa.Column('hospital_id', sa.UUID(), nullable=False),
    sa.Column('hospital_user_id', sa.UUID(), nullable=True),
    sa.Column('donor_id', sa.UUID(), nullable=False),
    sa.Column('action', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['donor_id'], ['donor_profiles.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['hospital_id'], ['hospitals.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['hospital_user_id'], ['users.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['request_id'], ['blood_requests.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('contact_access_logs', schema=None) as batch_op:
        batch_op.create_index('ix_contact_access_request', ['request_id', 'created_at'], unique=False)

    op.create_table('donation_outcomes',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('request_id', sa.UUID(), nullable=False),
    sa.Column('donor_id', sa.UUID(), nullable=False),
    sa.Column('outcome', sa.Enum('ARRIVED', 'COMPLETED', 'NOT_COMPLETED', name='donation_outcome_type'), nullable=False),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('recorded_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['donor_id'], ['donor_profiles.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['recorded_by'], ['users.id'], ),
    sa.ForeignKeyConstraint(['request_id'], ['blood_requests.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('donation_outcomes', schema=None) as batch_op:
        batch_op.create_index('ix_outcomes_request', ['request_id', 'created_at'], unique=False)

    op.create_table('donor_matches',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('request_id', sa.UUID(), nullable=False),
    sa.Column('round_id', sa.UUID(), nullable=False),
    sa.Column('donor_id', sa.UUID(), nullable=False),
    sa.Column('distance_km', sa.Numeric(precision=6, scale=2), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['donor_id'], ['donor_profiles.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['request_id'], ['blood_requests.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['round_id'], ['mobilisation_rounds.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('request_id', 'donor_id', name='uq_match_request_donor')
    )
    with op.batch_alter_table('donor_matches', schema=None) as batch_op:
        batch_op.create_index('ix_matches_round', ['round_id'], unique=False)

    op.create_table('donor_responses',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('request_id', sa.UUID(), nullable=False),
    sa.Column('donor_id', sa.UUID(), nullable=False),
    sa.Column('round_id', sa.UUID(), nullable=True),
    sa.Column('state', sa.Enum('ALERTED', 'ACCEPTED', 'CONTACTED', 'ARRIVAL_CONFIRMED', 'DONATION_COMPLETED', 'DECLINED', 'WITHDRAWN', 'DID_NOT_ARRIVE', 'DONATION_NOT_COMPLETED', name='response_state'), nullable=False),
    sa.Column('notified_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('responded_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('contacted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('arrived_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('outcome_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['donor_id'], ['donor_profiles.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['request_id'], ['blood_requests.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['round_id'], ['mobilisation_rounds.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('request_id', 'donor_id', name='uq_response_request_donor')
    )
    with op.batch_alter_table('donor_responses', schema=None) as batch_op:
        batch_op.create_index('ix_responses_state', ['request_id', 'state'], unique=False)

    op.create_table('hospital_documents',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('hospital_id', sa.UUID(), nullable=False),
    sa.Column('doc_type', sa.Enum('LICENCE', 'REQUISITION', name='hospital_document_type'), nullable=False),
    sa.Column('stored_filename', sa.String(length=80), nullable=False),
    sa.Column('original_name', sa.String(length=200), nullable=True),
    sa.Column('content_type', sa.String(length=80), nullable=True),
    sa.Column('size_bytes', sa.Integer(), nullable=False),
    sa.Column('uploaded_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['hospital_id'], ['hospitals.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('stored_filename')
    )
    op.create_table('hospital_verifications',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('hospital_id', sa.UUID(), nullable=False),
    sa.Column('status', sa.Enum('PENDING', 'APPROVED', 'REJECTED', 'SUSPENDED', name='verification_status'), nullable=False),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.Column('actor_id', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['hospital_id'], ['hospitals.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('hospital_verifications', schema=None) as batch_op:
        batch_op.create_index('ix_hospital_verifications_hospital', ['hospital_id'], unique=False)

    op.create_table('notification_deliveries',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('request_id', sa.UUID(), nullable=False),
    sa.Column('round_id', sa.UUID(), nullable=True),
    sa.Column('donor_id', sa.UUID(), nullable=False),
    sa.Column('channel', sa.Enum('IN_APP', 'PUSH', 'EMAIL', name='notification_channel'), nullable=False),
    sa.Column('purpose', sa.Enum('MOBILISATION', 'REQUEST_UPDATE', name='delivery_purpose'), server_default='MOBILISATION', nullable=False),
    sa.Column('status', sa.Enum('PENDING', 'PROCESSING', 'SENT', 'DELIVERED', 'FAILED', 'EXPIRED', name='delivery_status'), server_default='PENDING', nullable=False),
    sa.Column('attempts', sa.Integer(), server_default='0', nullable=False),
    sa.Column('idempotency_key', sa.String(length=140), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('processing_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_error', sa.Text(), nullable=True),
    sa.Column('next_retry_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['donor_id'], ['donor_profiles.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['request_id'], ['blood_requests.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['round_id'], ['mobilisation_rounds.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('idempotency_key'),
    sa.UniqueConstraint('request_id', 'donor_id', 'channel', 'purpose', name='uq_delivery_target')
    )
    with op.batch_alter_table('notification_deliveries', schema=None) as batch_op:
        batch_op.create_index('ix_deliveries_donor', ['donor_id', 'created_at'], unique=False)
        batch_op.create_index('ix_deliveries_status', ['status', 'next_retry_at'], unique=False)

    op.create_table('notification_subscriptions',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('donor_id', sa.UUID(), nullable=False),
    sa.Column('endpoint', sa.String(length=500), nullable=False),
    sa.Column('p256dh', sa.String(length=200), nullable=False),
    sa.Column('auth', sa.String(length=100), nullable=False),
    sa.Column('user_agent', sa.String(length=200), nullable=True),
    sa.Column('active', sa.Boolean(), server_default='true', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['donor_id'], ['donor_profiles.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('endpoint')
    )
    with op.batch_alter_table('notification_subscriptions', schema=None) as batch_op:
        batch_op.create_index('ix_subscriptions_donor', ['donor_id', 'active'], unique=False)

    op.create_table('notifications',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('request_id', sa.UUID(), nullable=True),
    sa.Column('delivery_id', sa.UUID(), nullable=True),
    sa.Column('title', sa.String(length=140), nullable=False),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('read_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['delivery_id'], ['notification_deliveries.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['request_id'], ['blood_requests.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('delivery_id')
    )
    with op.batch_alter_table('notifications', schema=None) as batch_op:
        batch_op.create_index('ix_notifications_user', ['user_id', 'read_at', 'created_at'], unique=False)

    # ### end Alembic commands ###


def downgrade():
    op.drop_constraint('fk_requests_current_round', 'blood_requests', type_='foreignkey')
    with op.batch_alter_table('notifications', schema=None) as batch_op:
        batch_op.drop_index('ix_notifications_user')

    op.drop_table('notifications')
    with op.batch_alter_table('notification_subscriptions', schema=None) as batch_op:
        batch_op.drop_index('ix_subscriptions_donor')

    op.drop_table('notification_subscriptions')
    with op.batch_alter_table('notification_deliveries', schema=None) as batch_op:
        batch_op.drop_index('ix_deliveries_status')
        batch_op.drop_index('ix_deliveries_donor')

    op.drop_table('notification_deliveries')
    with op.batch_alter_table('hospital_verifications', schema=None) as batch_op:
        batch_op.drop_index('ix_hospital_verifications_hospital')

    op.drop_table('hospital_verifications')
    op.drop_table('hospital_documents')
    with op.batch_alter_table('donor_responses', schema=None) as batch_op:
        batch_op.drop_index('ix_responses_state')

    op.drop_table('donor_responses')
    with op.batch_alter_table('donor_matches', schema=None) as batch_op:
        batch_op.drop_index('ix_matches_round')

    op.drop_table('donor_matches')
    with op.batch_alter_table('donation_outcomes', schema=None) as batch_op:
        batch_op.drop_index('ix_outcomes_request')

    op.drop_table('donation_outcomes')
    with op.batch_alter_table('contact_access_logs', schema=None) as batch_op:
        batch_op.drop_index('ix_contact_access_request')

    op.drop_table('contact_access_logs')
    with op.batch_alter_table('consent_records', schema=None) as batch_op:
        batch_op.drop_index('ix_consent_records_donor')

    op.drop_table('consent_records')
    with op.batch_alter_table('request_events', schema=None) as batch_op:
        batch_op.drop_index('ix_request_events_request')

    op.drop_table('request_events')
    with op.batch_alter_table('donor_profiles', schema=None) as batch_op:
        batch_op.drop_index('ix_donor_profiles_blood_group')

    op.drop_table('donor_profiles')
    with op.batch_alter_table('audit_logs', schema=None) as batch_op:
        batch_op.drop_index('ix_audit_logs_actor')

    op.drop_table('audit_logs')
    op.drop_table('system_settings')
    with op.batch_alter_table('mobilisation_rounds', schema=None) as batch_op:
        batch_op.drop_index('ix_rounds_request')

    op.drop_table('mobilisation_rounds')
    with op.batch_alter_table('blood_requests', schema=None) as batch_op:
        batch_op.drop_index('uq_requests_active_patient', postgresql_where=sa.text("status NOT IN ('FULFILLED', 'CANCELLED', 'EXPIRED')"))
        batch_op.drop_index('ix_requests_status_wave')
        batch_op.drop_index('ix_requests_hospital')

    op.drop_table('blood_requests')

    with op.batch_alter_table('hospitals', schema=None) as batch_op:
        batch_op.drop_index('ix_hospitals_status')

    op.drop_table('hospitals')
    # ### end Alembic commands ###
