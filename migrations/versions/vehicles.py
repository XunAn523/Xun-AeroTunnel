"""Independent vehicle geometries. Preserve the existing Cayman comparison contract."""
from alembic import op

revision='002'
down_revision='001'

def upgrade():
    op.get_bind().exec_driver_sql("""
    SET LOCAL search_path TO aero,public;
    CREATE TABLE vehicle (
        id text PRIMARY KEY, name text NOT NULL, spec jsonb NOT NULL, geometry jsonb NOT NULL,
        source_artifact text REFERENCES artifact, created_at timestamptz NOT NULL DEFAULT now()
    );
    INSERT INTO vehicle VALUES ('cayman-987-2','Porsche Cayman S (987.2)',
        '{"name":"Porsche Cayman S (987.2)","wheelbase_mm":2415}',
        '{"area_m2":1.992355,"wheelbase_m":2.415}',NULL,now());
    ALTER TABLE run ADD COLUMN vehicle_id text NOT NULL DEFAULT 'cayman-987-2' REFERENCES vehicle;
    ALTER TABLE job ADD COLUMN vehicle_id text REFERENCES vehicle;
    CREATE INDEX vehicle_run ON run(vehicle_id,verified_at);
    CREATE VIEW vehicle_load AS
    SELECT * FROM eligible_load
    UNION ALL
    SELECT r.id,r.profile_hash,r.manifest_sha,r.quality,-avg(l.lift_n) AS down_n,
           avg(l.front_n) AS front_n,avg(l.rear_n) AS rear_n,avg(l.drag_n) AS drag_n,
           avg(l.cd) AS cd,avg(l.cl) AS cl,avg(l.pitch_nm) AS pitch_nm
    FROM run r JOIN vehicle v ON v.id=r.vehicle_id
    JOIN load_step l ON l.run_id=r.id AND l.step BETWEEN 901 AND 1000
    WHERE r.status='verified' AND r.profile_id='road-108-v1' AND r.baseline_id=r.id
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
