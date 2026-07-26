
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE SCHEMA aero;
SET LOCAL search_path TO aero, public;

CREATE TABLE project (
    id text PRIMARY KEY, vehicle text NOT NULL, base_tag text NOT NULL,
    profile_id text NOT NULL, event_seq bigint NOT NULL DEFAULT 0
);
INSERT INTO project(id,vehicle,base_tag,profile_id)
VALUES ('cayman-987-2','2011 Cayman S 987.2','cayman-qv8oi07i','cayman-108-v1');
-- 单项目约束在此版本明确限制，升级多项目需引入完整的复合键与访问控制。
ALTER TABLE project ADD CHECK (id='cayman-987-2');

-- 对象内容不可原地替换。只有经过流式回读校验的对象能进入 ready。
CREATE TABLE blob (
    sha text PRIMARY KEY CHECK (sha ~ '^[0-9a-f]{64}$'),
    bytes bigint NOT NULL CHECK(bytes>=0), media_type text NOT NULL,
    bucket text NOT NULL, object_key text NOT NULL, version_id text,
    state text NOT NULL CHECK(state IN ('staging','ready','quarantined','missing','retired')),
    created_at timestamptz NOT NULL DEFAULT now(), verified_at timestamptz,
    UNIQUE(bucket,object_key), CHECK(state<>'ready' OR verified_at IS NOT NULL)
);
CREATE TABLE artifact (
    id text PRIMARY KEY, sha text NOT NULL REFERENCES blob, kind text NOT NULL,
    display_name text NOT NULL, meta jsonb NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX artifact_sha ON artifact(sha);
CREATE TABLE assembly (
    id text PRIMARY KEY, params jsonb NOT NULL, source_sha text NOT NULL,
    template_version text NOT NULL, geo_sha text NOT NULL, checks jsonb NOT NULL
);
CREATE TABLE assembly_file (
    assembly_id text REFERENCES assembly, role text, artifact_id text NOT NULL REFERENCES artifact,
    PRIMARY KEY(assembly_id,role)
);
CREATE TABLE design (
    id text PRIMARY KEY, name text NOT NULL, head_no int NOT NULL DEFAULT 0 CHECK(head_no>=0)
);
CREATE TABLE revision (
    id text PRIMARY KEY, design_id text NOT NULL REFERENCES design, rev_no int NOT NULL CHECK(rev_no>=0),
    parent_revision text REFERENCES revision DEFERRABLE INITIALLY DEFERRED, parent_run text,
    params jsonb NOT NULL, disabled jsonb NOT NULL DEFAULT '[]', assembly_key text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(design_id,rev_no),
    CHECK(num_nonnulls(parent_revision,parent_run)<=1)
);
ALTER TABLE design ADD FOREIGN KEY(id,head_no) REFERENCES revision(design_id,rev_no)
    DEFERRABLE INITIALLY DEFERRED;
-- assembly_key 是规范参数的预期 ID，尚未布尔装配的草稿允许没有对应 assembly。
CREATE TABLE run (
    id text PRIMARY KEY, baseline_id text NOT NULL REFERENCES run DEFERRABLE INITIALLY DEFERRED,
    assembly_id text REFERENCES assembly, profile_id text NOT NULL, profile_hash text NOT NULL,
    status text NOT NULL CHECK(status IN ('mesh_only','importing','verified','legacy','invalid')),
    quality text NOT NULL DEFAULT 'UNRELEASED', verified_at timestamptz,
    solver text NOT NULL, speed_mps double precision NOT NULL, yaw_deg double precision NOT NULL,
    ref_area_m2 double precision NOT NULL CHECK(ref_area_m2>0),
    first_step int, last_step int, manifest_sha text, diagnostics jsonb NOT NULL DEFAULT '{}',
    CHECK(status<>'verified' OR (verified_at IS NOT NULL AND manifest_sha IS NOT NULL
          AND first_step IS NOT NULL AND last_step IS NOT NULL AND first_step<=last_step))
);
ALTER TABLE revision ADD FOREIGN KEY(parent_run) REFERENCES run DEFERRABLE INITIALLY DEFERRED;
CREATE INDEX run_match ON run(assembly_id,profile_hash,verified_at DESC) WHERE status='verified';
CREATE TABLE run_file (
    run_id text REFERENCES run, role text, artifact_id text NOT NULL REFERENCES artifact,
    PRIMARY KEY(run_id,role)
);
CREATE TABLE load_step (
    run_id text REFERENCES run, step int CHECK(step>0), lift_n double precision NOT NULL,
    front_n double precision NOT NULL, rear_n double precision NOT NULL, drag_n double precision NOT NULL,
    pitch_nm double precision NOT NULL, cd double precision NOT NULL, cl double precision NOT NULL,
    res_p double precision NOT NULL, extra jsonb NOT NULL DEFAULT '{}',
    PRIMARY KEY(run_id,step), CHECK(abs(lift_n+front_n+rear_n)<=1e-6)
);
CREATE TABLE station (
    run_id text REFERENCES run, x_mm int, available boolean NOT NULL,
    width_mm int NOT NULL, height_mm int NOT NULL, n_samples int NOT NULL CHECK(n_samples>=0),
    speed_mps double precision, partial_q_m3s double precision,
    PRIMARY KEY(run_id,x_mm),
    CHECK((available AND n_samples>0 AND speed_mps IS NOT NULL AND partial_q_m3s IS NOT NULL)
       OR (NOT available AND n_samples=0 AND speed_mps IS NULL AND partial_q_m3s IS NULL))
);
CREATE TABLE station_sample (
    run_id text, x_mm int, ordinal int, cell_id bigint NOT NULL, y_m double precision NOT NULL,
    z_m double precision NOT NULL, ux double precision NOT NULL, uy double precision NOT NULL,
    uz double precision NOT NULL, p_pa double precision NOT NULL, extra jsonb NOT NULL DEFAULT '{}',
    PRIMARY KEY (run_id,x_mm,ordinal), FOREIGN KEY(run_id,x_mm) REFERENCES station
);
CREATE TABLE comparison (
    id text PRIMARY KEY, reference_id text NOT NULL REFERENCES run, candidate_id text NOT NULL REFERENCES run,
    calc_version text NOT NULL, values_json jsonb NOT NULL, proof jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(reference_id,candidate_id,calc_version)
);
CREATE TABLE comparison_file (
    comparison_id text REFERENCES comparison, role text, artifact_id text NOT NULL REFERENCES artifact,
    PRIMARY KEY(comparison_id,role)
);

CREATE TABLE folder(id text PRIMARY KEY,name text NOT NULL CHECK(length(name) BETWEEN 1 AND 40),version int NOT NULL DEFAULT 1);
CREATE UNIQUE INDEX folder_name ON folder(lower(name));
CREATE TABLE conversation (
    folder_id text REFERENCES folder ON DELETE SET NULL, meta jsonb NOT NULL DEFAULT '{}',
    id text PRIMARY KEY, title text NOT NULL CHECK(char_length(title) BETWEEN 1 AND 60),
    active_revision_id text REFERENCES revision, run_id text REFERENCES run, reference_id text REFERENCES run,
    active_comparison_id text REFERENCES comparison, revision_stack jsonb NOT NULL DEFAULT '[]',
    view_state jsonb NOT NULL DEFAULT '{}', pending_clarification jsonb,
    lock_version bigint NOT NULL DEFAULT 0, last_seq bigint NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(), last_message_at timestamptz,
    pinned_at timestamptz, archived_at timestamptz, CHECK(archived_at IS NULL OR pinned_at IS NULL)
);
CREATE INDEX conv_recent ON conversation((pinned_at IS NOT NULL) DESC,last_message_at DESC,id DESC)
    WHERE archived_at IS NULL AND last_message_at IS NOT NULL;
CREATE INDEX conv_title ON conversation USING gin(title gin_trgm_ops);
CREATE TABLE turn (
    id text PRIMARY KEY, conversation_id text NOT NULL REFERENCES conversation,
    detail jsonb NOT NULL DEFAULT '{}', request_id text NOT NULL, request_hash text NOT NULL, state text NOT NULL
        CHECK(state IN ('accepted','running','clarify','completed','failed','interrupted','cancelled')),
    revision_id text REFERENCES revision, comparison_id text REFERENCES comparison,
    plan jsonb, engine text, context_snapshot jsonb NOT NULL DEFAULT '{}', error_code text,
    created_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz,
    UNIQUE(conversation_id,request_id), UNIQUE(conversation_id,id)
);
CREATE UNIQUE INDEX conv_busy ON turn(conversation_id) WHERE state IN ('accepted','running');
CREATE TABLE message (
    id text PRIMARY KEY, conversation_id text NOT NULL, seq bigint NOT NULL CHECK(seq>0), turn_id text NOT NULL,
    role text NOT NULL CHECK(role IN ('user','assistant','system','tool')), content text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(conversation_id,seq),
    FOREIGN KEY(conversation_id,turn_id) REFERENCES turn(conversation_id,id)
);
CREATE INDEX msg_search ON message USING gin(content gin_trgm_ops);
CREATE TABLE tool_call (
    turn_id text REFERENCES turn, ordinal int, tool text NOT NULL, args_redacted jsonb NOT NULL,
    result_refs jsonb NOT NULL DEFAULT '{}', elapsed_ms int, ok boolean, error_code text,
    PRIMARY KEY(turn_id,ordinal)
);
CREATE TABLE receipt (
    namespace text, idem_key text, request_hash text NOT NULL, result_ref jsonb NOT NULL,
    PRIMARY KEY(namespace,idem_key)
);
CREATE TABLE job (
    id text PRIMARY KEY, kind text NOT NULL CHECK(kind IN ('mesh','solve','ingest','embed','publish','restore')),
    dedupe_key text NOT NULL, stage text NOT NULL, state text NOT NULL
        CHECK(state IN ('queued','leased','running','completed','cancelled','interrupted','failed')),
    revision_id text REFERENCES revision, assembly_id text REFERENCES assembly,
    run_id text REFERENCES run, compare_to text REFERENCES run, comparison_id text REFERENCES comparison,
    payload jsonb NOT NULL DEFAULT '{}', step int NOT NULL DEFAULT 0,
    cancel_requested boolean NOT NULL DEFAULT false, lease_owner text, lease_until timestamptz,
    lease_epoch bigint NOT NULL DEFAULT 0, attempt int NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX queue_claim ON job(kind,created_at,id) WHERE state='queued';
CREATE UNIQUE INDEX queued_once ON job(kind,dedupe_key) WHERE state IN ('queued','leased','running');
CREATE UNIQUE INDEX one_solver ON job((1)) WHERE kind IN ('mesh','solve') AND state IN ('leased','running');
CREATE TABLE conversation_job (
    conversation_id text REFERENCES conversation, job_id text REFERENCES job, turn_id text,
    PRIMARY KEY(conversation_id,job_id), FOREIGN KEY(conversation_id,turn_id) REFERENCES turn(conversation_id,id)
);
-- 多轮可复用同一个候选解，各自保留参照和比较结果。
CREATE TABLE turn_job (
    turn_id text REFERENCES turn, job_id text REFERENCES job, compare_to text NOT NULL REFERENCES run,
    comparison_id text REFERENCES comparison, PRIMARY KEY(turn_id,job_id,compare_to)
);
CREATE TABLE job_file (
    job_id text REFERENCES job, role text, artifact_id text NOT NULL REFERENCES artifact,
    PRIMARY KEY(job_id,role)
);
CREATE TABLE event (
    seq bigint PRIMARY KEY, kind text NOT NULL, target_id text NOT NULL,
    payload jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE outbox (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, topic text NOT NULL, dedupe_key text NOT NULL,
    payload jsonb NOT NULL, sent_at timestamptz, attempt int NOT NULL DEFAULT 0, UNIQUE(topic,dedupe_key)
);
CREATE TABLE view_session (
    id text PRIMARY KEY, view_state jsonb NOT NULL, expires_at timestamptz NOT NULL
);
CREATE TABLE command_ack (
    command_id text PRIMARY KEY, view_id text NOT NULL REFERENCES view_session, status text NOT NULL,
    result jsonb NOT NULL, capture_artifact text REFERENCES artifact, expires_at timestamptz NOT NULL
);
CREATE TABLE migration_item (
    source_kind text, source_key text, source_hash text, target_id text NOT NULL,
    status text NOT NULL, notes jsonb NOT NULL DEFAULT '{}',
    PRIMARY KEY(source_kind,source_key,source_hash)
);

-- 知识检索。历史对话、项目密钥、工具参数均不在 source.kind 允许列表。
CREATE TABLE source (
    id text PRIMARY KEY, kind text NOT NULL CHECK(kind IN ('project_doc','user_pdf','user_md','verified_run','comparison')),
    title text NOT NULL, run_id text REFERENCES run, comparison_id text REFERENCES comparison,
    retired_at timestamptz,
    CHECK((kind='verified_run' AND run_id IS NOT NULL AND comparison_id IS NULL)
       OR (kind='comparison' AND comparison_id IS NOT NULL AND run_id IS NULL)
       OR (kind IN ('project_doc','user_pdf','user_md') AND run_id IS NULL AND comparison_id IS NULL))
);
CREATE TABLE document_version (
    id text PRIMARY KEY, source_id text NOT NULL REFERENCES source, raw_artifact text NOT NULL REFERENCES artifact,
    content_sha text NOT NULL, parser_version text NOT NULL, state text NOT NULL
        CHECK(state IN ('pending','indexing','active','superseded','failed','needs_ocr','retired')),
    created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(source_id,content_sha,parser_version)
);
CREATE UNIQUE INDEX current_doc ON document_version(source_id) WHERE state='active';
CREATE TABLE chunk (
    id text PRIMARY KEY, version_id text NOT NULL REFERENCES document_version, ordinal int NOT NULL,
    page_from int, page_to int, heading text, locator jsonb NOT NULL, body text NOT NULL,
    lexical tsvector NOT NULL, content_sha text NOT NULL, UNIQUE(version_id,ordinal)
);
CREATE INDEX chunk_terms ON chunk USING gin(lexical);
CREATE TABLE embedding_profile (
    id text PRIMARY KEY, model text NOT NULL, revision text NOT NULL, dimensions int NOT NULL CHECK(dimensions=1024),
    spec jsonb NOT NULL, is_active boolean NOT NULL DEFAULT false
);
CREATE UNIQUE INDEX one_encoder ON embedding_profile((1)) WHERE is_active;
CREATE TABLE embedding (
    profile_id text REFERENCES embedding_profile, chunk_id text REFERENCES chunk,
    value vector(1024) NOT NULL, PRIMARY KEY(profile_id,chunk_id)
);
CREATE TABLE retrieval (
    id text PRIMARY KEY, turn_id text NOT NULL REFERENCES turn, profile_id text REFERENCES embedding_profile,
    query_hash text NOT NULL, filters jsonb NOT NULL, duration_ms int, strategy text NOT NULL
);
CREATE TABLE citation (
    message_id text REFERENCES message, ordinal int, retrieval_id text REFERENCES retrieval,
    chunk_id text REFERENCES chunk, run_id text REFERENCES run, comparison_id text REFERENCES comparison,
    field_path text, score double precision, snapshot jsonb NOT NULL,
    PRIMARY KEY(message_id,ordinal), CHECK(num_nonnulls(chunk_id,run_id,comparison_id)=1)
);

-- 基准及候选必须通过应用层完整核验后才写 verified。历史版即使凑够统计窗口也不进入视图。
-- 计算前先检查 1–1000 步完整性。只对 901–1000 步聚合。
CREATE VIEW eligible_load AS
WITH good AS (
  SELECT run_id FROM load_step GROUP BY run_id HAVING count(*)=1000 AND min(step)=1 AND max(step)=1000
)
SELECT r.id,r.profile_hash,r.manifest_sha,r.quality,-avg(l.lift_n) AS down_n,
       avg(l.front_n) AS front_n,avg(l.rear_n) AS rear_n,avg(l.drag_n) AS drag_n,
       avg(l.cd) AS cd,avg(l.cl) AS cl,avg(l.pitch_nm) AS pitch_nm
FROM run r JOIN project p ON p.base_tag=r.baseline_id AND p.profile_id=r.profile_id
JOIN run a ON a.id=p.base_tag AND a.status='verified' AND a.profile_hash=r.profile_hash
JOIN good g ON g.run_id=r.id JOIN good ga ON ga.run_id=a.id
JOIN load_step l ON l.run_id=r.id AND l.step BETWEEN 901 AND 1000
WHERE r.status='verified' AND r.first_step=901 AND r.last_step=1000
  AND r.speed_mps=30 AND r.yaw_deg=0 AND r.ref_area_m2=1.992355
GROUP BY r.id HAVING count(*)=100;
CREATE VIEW searchable_chunk AS
SELECT c.*,s.kind,s.id source_id,s.title,s.run_id,s.comparison_id
FROM chunk c JOIN document_version v ON v.id=c.version_id AND v.state='active'
JOIN artifact art ON art.id=v.raw_artifact JOIN blob b ON b.sha=art.sha AND b.state='ready'
JOIN source s ON s.id=v.source_id AND s.retired_at IS NULL
WHERE s.kind IN ('project_doc','user_pdf','user_md')
 OR (s.kind='verified_run' AND EXISTS(SELECT FROM eligible_load l WHERE l.id=s.run_id))
 OR (s.kind='comparison' AND EXISTS(
   SELECT FROM comparison cmp JOIN eligible_load a ON a.id=cmp.reference_id
   JOIN eligible_load d ON d.id=cmp.candidate_id AND d.profile_hash=a.profile_hash
   WHERE cmp.id=s.comparison_id
 ));

CREATE TABLE record(kind text, id text, data jsonb NOT NULL, updated double precision NOT NULL, PRIMARY KEY(kind,id));
CREATE INDEX record_list ON record(kind,updated DESC);
CREATE TABLE file_index(path text PRIMARY KEY,artifact_id text NOT NULL REFERENCES artifact);
CREATE TABLE preference(key text PRIMARY KEY, data jsonb NOT NULL);
CREATE INDEX chat_folder ON conversation(folder_id, last_message_at DESC);
CREATE INDEX turn_order ON turn(conversation_id,created_at);
ALTER TABLE document_version ADD COLUMN error text;
ALTER TABLE job ADD COLUMN worker_ref text;
