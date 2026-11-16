-- 1. Vector extension, table and index
create extension if not exists vector with schema extensions;

-- table definition
create table public.label_chunks (
  id bigint generated always as identity not null,
  set_id text not null,
  drug_name text not null,
  brand_name text null,
  route text null,
  section text not null,
  chunk_index integer not null,
  effective_date date null,
  content text not null,
  embedding extensions.vector(768) not null,
  constraint label_chunks_pkey primary key (id),
  constraint label_chunks_set_id_section_chunk_index_key unique (set_id, section, chunk_index)
) TABLESPACE pg_default;

create index IF not exists label_chunks_embedding_idx on public.label_chunks using hnsw (embedding extensions.vector_cosine_ops) TABLESPACE pg_default;

-- 2. Let the backend's secret key use the table
grant select, insert, update, delete on public.label_chunks to service_role;

-- 3. Search function
create or replace function match_label_chunks(
  query_embedding vector(768),
  match_count int default 5
)
returns table (
  set_id text, drug_name text, brand_name text, route text,
  section text, chunk_index int, effective_date date,
  content text, similarity float
)
language sql stable
set search_path = public, extensions
as $$
  select
    set_id::text, drug_name::text, brand_name::text, route::text,
    section::text, chunk_index::int, effective_date, content::text,
    1 - (embedding <=> query_embedding) as similarity
  from label_chunks
  order by embedding <=> query_embedding
  limit match_count;
$$;

grant execute on function match_label_chunks(vector, int) to service_role;

-- list distinct drug names
create or replace function list_drugs()
returns table (drug_name text, brand_name text)
language sql stable
set search_path = public
as $$
  select distinct drug_name::text, brand_name::text from label_chunks;
$$;

grant execute on function list_drugs() to service_role;