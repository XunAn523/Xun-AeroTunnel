import {PGlite} from '@electric-sql/pglite';
import {vector} from '@electric-sql/pglite-pgvector';
import {pg_trgm} from '@electric-sql/pglite/contrib/pg_trgm';
import fs from 'node:fs';
import assert from 'node:assert/strict';
let db=new PGlite({extensions:{vector,pg_trgm}});
let load=path=>fs.readFileSync(path,'utf8');
try{
 await db.exec(load('docs/v2/schema.sql'));
 await db.exec('SET search_path TO aero,public');
 const q=async (sql,args=[])=>(await db.query(sql,args)).rows;
 console.log(await q("select version(), (select extversion from pg_extension where extname='vector') vector_version"));
 const base='cayman-qv8oi07i',wing='cayman-dpnz8f04',tags=[base,wing,'cayman-gedr0024','cayman-xvfp60dq','cayman-zt4ns2ji','legacy','mesh','incomplete','other'];
 for(const tag of tags){
   let state=tag==='mesh'?'mesh_only':tag==='legacy'?'legacy':'verified';
   let rows=load('results/'+(tag.startsWith('cayman-')?tag:base)+'/iterations.csv').trim().split(/\r?\n/);
   let names=rows.shift().replace(/^\uFEFF/,'').split(',');
   let positions='Time lift_N front_down_N rear_down_N drag_N pitch_Nm Cd Cl res_p'.split(' ').map(k=>names.indexOf(k));assert(!positions.includes(-1));
   await q("insert into run(id,baseline_id,profile_id,profile_hash,status,verified_at,solver,speed_mps,yaw_deg,ref_area_m2,first_step,last_step,manifest_sha) values($1,$2,'cayman-108-v1',$3,$4,now(),'v2412',30,0,1.992355,901,1000,$5)",[tag,base,tag==='other'?'mismatch':'same',state,'fixture']);
   if(tag==='mesh')continue;
   if(tag==='incomplete')rows=rows.slice(1);
   let data=rows.map(line=>{let v=line.split(',');return positions.map(i=>Number(v[i]))});
   await q('insert into load_step (run_id,step,lift_n,front_n,rear_n,drag_n,pitch_nm,cd,cl,res_p) select $1,(x->>0)::int,'+Array.from({length:8},(_,i)=>'(x->>'+(i+1)+')::float8').join(',')+' from jsonb_array_elements($2::jsonb) x',[tag,JSON.stringify(data)]);
 }
 const good=await q('select id,down_n,drag_n from eligible_load order by id');
 assert.equal(good.length,5);assert(good.every(k=>k.id.startsWith('cayman-')));
 const a=good.find(k=>k.id===base),b=good.find(k=>k.id===wing);
 assert.equal((b.down_n-a.down_n).toFixed(2),'173.51');assert.equal((b.drag_n-a.drag_n).toFixed(2),'49.35');
 console.log('PASS 5000 real steps, 4 negative controls, +173.51 N / +49.35 N');
 await db.exec("insert into blob(sha,bytes,media_type,bucket,object_key,state,verified_at) values(repeat('a',64),8,'text/plain','fixture','a','ready',now());insert into artifact(id,sha,kind,display_name) values('r',repeat('a',64),'raw','raw');insert into embedding_profile values('e','fixture','v1',1024,'{}',true)");
 const vec='[1,'+'0,'.repeat(1022)+'0]';
 for(const tag of tags){
   await q("insert into source(id,kind,title,run_id) values($1,'verified_run',$1,$1)",[tag]);
   await q("insert into document_version(id,source_id,raw_artifact,content_sha,parser_version,state) values($1,$1,'r','a','p1','active')",[tag]);
   await q("insert into chunk(id,version_id,ordinal,locator,body,lexical,content_sha) values($1,$1,1,'{}','test',to_tsvector('simple','尾翼 负载'),'a')",[tag]);
   await q("insert into embedding values('e',$1,$2::vector)",[tag,vec])
 }
 let retrieve=async ids=>q(load('docs/v2/retrieve.sql'),[vec,'尾翼',['verified_run'],ids,'e']);
 assert.equal((await retrieve([])).length,5);
 let hits=await retrieve([base,wing]);assert.equal(hits.length,2);assert.equal(hits[0].dist,0);assert(hits[0].keyword_rank>0);
 await q("update source set retired_at=now() where id=$1",[wing]);assert.equal((await retrieve([base,wing])).length,1);
 console.log('PASS hybrid query with synthetic vectors, scope, retirement');
 await db.exec("insert into conversation(id,title) values ('c','测试');insert into turn(id,conversation_id,request_id,request_hash,state) values ('t','c','r','hash','running')");
 await assert.rejects(q("insert into turn(id,conversation_id,request_id,request_hash,state) values ('t2','c','r2','hash','accepted')"),e=>e.code==='23505');
 await db.exec("insert into job(id,kind,dedupe_key,stage,state) values ('j1','mesh','a','mesh','running')");
 await assert.rejects(q("insert into job(id,kind,dedupe_key,stage,state) values ('j2','solve','b','solve','leased')"),e=>e.code==='23505');
 console.log('PASS one running turn / one CFD worker');
} catch(e){console.error(e.message,e.position,e.detail,e.stack?.split('\n').slice(-3));process.exitCode=1}finally{await db.close()}
