"""Unified production case eligibility without changing the legacy stock selector."""
from alembic import op

revision='005'
down_revision='004'

def search_view(catalog):
    op.get_bind().exec_driver_sql(f"""
    SET LOCAL search_path TO aero,public;
    CREATE OR REPLACE VIEW searchable_chunk AS
    SELECT c.*,s.kind,s.id source_id,s.title,s.run_id,s.comparison_id
    FROM chunk c JOIN document_version v ON v.id=c.version_id AND v.state='active'
    JOIN artifact art ON art.id=v.raw_artifact JOIN blob b ON b.sha=art.sha AND b.state='ready'
    JOIN source s ON s.id=v.source_id AND s.retired_at IS NULL
    WHERE s.kind IN ('project_doc','user_pdf','user_md')
     OR (s.kind='verified_run' AND EXISTS(SELECT FROM {catalog} l WHERE l.id=s.run_id))
     OR (s.kind='comparison' AND EXISTS(
       SELECT FROM comparison cmp JOIN vehicle_load a ON a.id=cmp.reference_id
       JOIN vehicle_load d ON d.id=cmp.candidate_id
       WHERE cmp.id=s.comparison_id AND (d.profile_hash=a.profile_hash OR cmp.values_json->>'condition'='road-108-v1')
     ));""")

def upgrade():
    op.get_bind().exec_driver_sql("""
    SET LOCAL search_path TO aero,public;
    CREATE VIEW case_catalog AS
    SELECT id FROM vehicle_load
    UNION ALL
    SELECT r.id FROM run r
    JOIN job j ON j.id=r.id AND j.run_id=r.id AND j.vehicle_id=r.vehicle_id AND j.state='completed'
    JOIN run base ON base.id=r.baseline_id AND base.status='verified' AND base.assembly_id IS NULL
       AND base.vehicle_id=r.vehicle_id AND base.speed_mps=r.speed_mps AND base.yaw_deg=r.yaw_deg
       AND base.ref_area_m2=r.ref_area_m2
    WHERE r.profile_id='road-speed-v1' AND r.status='verified' AND r.yaw_deg=0
      AND r.first_step=901 AND r.last_step=1000 AND r.manifest_sha IS NOT NULL
      AND r.diagnostics->>'case'=r.id AND r.diagnostics->>'vehicle_id'=r.vehicle_id
      AND r.diagnostics->>'checkMesh_fv'='true'
      AND r.profile_hash=j.payload->>'speed_key' AND r.profile_hash=r.diagnostics->'condition'->>'key'
      AND r.diagnostics->'condition'->>'kmh10'=round(r.speed_mps*36)::int::text
      AND r.assembly_id IS NOT DISTINCT FROM (j.payload->'setup'->>'asset')
      AND (SELECT count(*) FROM load_step l WHERE l.run_id=r.id AND l.step BETWEEN 901 AND 1000)=100;
    GRANT SELECT ON case_catalog TO aero_app;""")
    search_view('case_catalog')

def downgrade():
    search_view('vehicle_load')
    op.get_bind().exec_driver_sql('DROP VIEW aero.case_catalog')
