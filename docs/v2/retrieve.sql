-- 单项目检索。$1 为本地归一化查询向量，$2 为程序分词并以空格拼接的文本，
-- $3 为允许的 source.kind 列表，$4 为当前参照与候选 run_id 数组，$5 为编码器 ID。
-- $4 为空表示跨已核验算例搜索。无权限或范围不明确应在调用前拒绝，不能传空数组扩大检索。
WITH allowed AS MATERIALIZED (
  SELECT c.* FROM aero.searchable_chunk c
  LEFT JOIN aero.comparison p ON p.id=c.comparison_id
  WHERE c.kind=ANY($3::text[]) AND (
      cardinality($4::text[])=0 OR
      (c.run_id IS NULL AND c.comparison_id IS NULL) OR
      c.run_id=ANY($4::text[]) OR
      (p.reference_id=ANY($4::text[]) AND p.candidate_id=ANY($4::text[]))
  )
), nearest AS (
  SELECT x.id, e.value <=> $1::vector(1024) AS dist
  FROM allowed x JOIN aero.embedding e ON e.chunk_id=x.id
  JOIN aero.embedding_profile ep ON ep.id=e.profile_id AND ep.is_active
  WHERE e.profile_id=$5
  ORDER BY dist,x.id LIMIT 20
), literal AS (
  SELECT x.id,ts_rank_cd(x.lexical,plainto_tsquery('simple',$2)) AS s
  FROM allowed x WHERE x.lexical @@ plainto_tsquery('simple',$2)
  ORDER BY s DESC,x.id LIMIT 20
), votes AS (
  SELECT id, 1.0/(60+row_number() OVER(ORDER BY dist,id)) AS score FROM nearest
  UNION ALL
  SELECT id, 1.0/(60+row_number() OVER(ORDER BY s DESC,id)) FROM literal
), fused AS (
  SELECT id,sum(score) AS score FROM votes GROUP BY id
)
SELECT a.id,a.version_id,a.title,a.locator,a.body,a.content_sha,
       f.score,n.dist,l.s AS keyword_rank
FROM fused f JOIN allowed a USING(id)
LEFT JOIN nearest n USING(id) LEFT JOIN literal l USING(id)
ORDER BY f.score DESC,a.id LIMIT 12;