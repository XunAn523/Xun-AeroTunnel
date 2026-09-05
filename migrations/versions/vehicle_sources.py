"""Expose eligible vehicle evidence in the existing versioned search view."""
from alembic import op

revision='003'
down_revision='002'

def upgrade():
    op.get_bind().exec_driver_sql("""
    SET LOCAL search_path TO aero,public;
    CREATE OR REPLACE VIEW searchable_chunk AS
    SELECT c.*,s.kind,s.id source_id,s.title,s.run_id,s.comparison_id
    FROM chunk c JOIN document_version v ON v.id=c.version_id AND v.state='active'
    JOIN artifact art ON art.id=v.raw_artifact JOIN blob b ON b.sha=art.sha AND b.state='ready'
    JOIN source s ON s.id=v.source_id AND s.retired_at IS NULL
    WHERE s.kind IN ('project_doc','user_pdf','user_md')
     OR (s.kind='verified_run' AND EXISTS(SELECT FROM vehicle_load l WHERE l.id=s.run_id))
     OR (s.kind='comparison' AND EXISTS(
       SELECT FROM comparison cmp JOIN vehicle_load a ON a.id=cmp.reference_id
       JOIN vehicle_load d ON d.id=cmp.candidate_id
       WHERE cmp.id=s.comparison_id AND (d.profile_hash=a.profile_hash OR cmp.values_json->>'condition'='road-108-v1')
     ));""")

def downgrade():
    raise RuntimeError('Restore a verified backup into a new volume')
