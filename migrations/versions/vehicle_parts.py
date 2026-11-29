"""Allow only installed parts linked to the registered source car and verified baseline."""
from alembic import op
revision='004'
down_revision='003'

def upgrade():
    op.get_bind().exec_driver_sql("""
    SET LOCAL search_path TO aero,public;
    CREATE OR REPLACE VIEW vehicle_load AS
    SELECT * FROM eligible_load
    UNION ALL
    SELECT r.id,r.profile_hash,r.manifest_sha,r.quality,-avg(l.lift_n) AS down_n,
           avg(l.front_n) AS front_n,avg(l.rear_n) AS rear_n,avg(l.drag_n) AS drag_n,
           avg(l.cd) AS cd,avg(l.cl) AS cl,avg(l.pitch_nm) AS pitch_nm
    FROM run r JOIN vehicle v ON v.id=r.vehicle_id
    JOIN load_step l ON l.run_id=r.id AND l.step BETWEEN 901 AND 1000
    WHERE r.status='verified' AND r.profile_id='road-108-v1' AND (
          (r.assembly_id IS NULL AND r.baseline_id=r.id AND NOT (r.diagnostics ? 'variant')) OR
          (r.assembly_id IS NOT NULL AND EXISTS(
             SELECT 1 FROM run base JOIN assembly a ON a.id=r.assembly_id
              WHERE base.id=r.baseline_id AND base.id=base.baseline_id AND base.assembly_id IS NULL
                AND base.status='verified' AND base.vehicle_id=r.vehicle_id AND base.profile_id=r.profile_id
                AND base.ref_area_m2=r.ref_area_m2 AND base.yaw_deg=r.yaw_deg AND base.speed_mps=r.speed_mps
                AND a.source_sha=v.geometry->'stl_sha256'->>'body'
                AND a.geo_sha<>a.source_sha AND a.checks->>'vehicle_id'=v.id
                AND r.diagnostics->'variant'->>'assembly_id'=a.id
                AND r.diagnostics->'variant'->>'baseline'=base.id
                AND r.diagnostics->'variant'->'parameters'=a.params
                AND r.diagnostics->'part_checks' IS NOT NULL)))
      AND v.id<>'cayman-987-2' AND r.solver='v2412' AND r.first_step=901 AND r.last_step=1000
      AND r.speed_mps=30 AND r.yaw_deg=0 AND r.ref_area_m2=(v.geometry->>'area_m2')::float8
      AND r.diagnostics->>'source_sha256'=v.geometry->>'source_sha256'
      AND (r.diagnostics->>'wheelbase_m')::float8=(v.geometry->>'wheelbase_m')::float8
      AND (r.diagnostics->>'density_kg_m3')::float8=1.2
      AND EXISTS (SELECT 1 FROM load_step s WHERE s.run_id=r.id
             HAVING count(*)=1000 AND min(step)=1 AND max(step)=1000)
    GROUP BY r.id HAVING count(*)=100;
    """)

def downgrade():
    raise RuntimeError('Restore a verified backup into a new volume')
