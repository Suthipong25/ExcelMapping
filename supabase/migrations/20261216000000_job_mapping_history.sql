-- Job Mapping history: one row per processing run + one row per Job No of that run.
-- Run once in Supabase: Dashboard > SQL Editor > paste > Run.

create table if not exists public.runs (
  id          bigint generated always as identity primary key,
  created_at  timestamptz not null default now(),
  report_date date,                                   -- from the SS file name (yyyy.mm.dd), null if not found
  ss_file     text not null,
  ir_file     text not null,
  rr_file     text not null,
  ss_total    numeric(16,2) not null,
  ir_total    numeric(16,2) not null,
  rr_total    numeric(16,2) not null,
  jobs        integer not null check (jobs >= 0),
  green       integer not null check (green >= 0),
  yellow      integer not null check (yellow >= 0),
  red         integer not null check (red >= 0),
  summary     jsonb not null,                         -- the whole summary screen, as the app computed it
  xlsx_path   text                                    -- object in storage bucket 'results'; null if the upload failed
);

create table if not exists public.run_jobs (
  run_id      bigint not null references public.runs(id) on delete cascade,
  seq         integer not null,                       -- row order of the Job Mapping sheet
  job_no      text not null,
  ref_doc     text not null,
  inv_no      text,
  customer    text,
  inv_date    text,                                   -- kept as text dd/mm/yyyy (may hold several lines / sources)
  sales       text,
  ss          numeric(16,2),
  ir          numeric(16,2),
  rr          numeric(16,2),
  diff        numeric(16,2),
  color       text not null check (color in ('green', 'yellow', 'red', 'none')),
  ss_has_inv  boolean not null,
  primary key (run_id, seq)
);
create index if not exists run_jobs_job_no on public.run_jobs (job_no);
create index if not exists run_jobs_run_color on public.run_jobs (run_id, color);

-- Only the local app (service_role key, server side) may touch these tables; anon/authenticated get nothing.
alter table public.runs enable row level security;
alter table public.run_jobs enable row level security;

-- Newer Supabase projects do not auto-grant new tables to the API roles: only the server (service_role) gets access.
grant usage on schema public to service_role;
grant select, insert, update, delete on public.runs, public.run_jobs to service_role;
grant usage, select on all sequences in schema public to service_role;

-- Save a run and all its rows in one transaction: either everything is stored or nothing.
create or replace function public.save_run(run jsonb, jobs jsonb)
returns bigint
language plpgsql
set search_path = public
as $$
declare
  new_id bigint;
begin
  insert into runs (report_date, ss_file, ir_file, rr_file, ss_total, ir_total, rr_total, jobs, green, yellow, red, summary, xlsx_path)
  values ((run->>'report_date')::date, run->>'ss_file', run->>'ir_file', run->>'rr_file',
          (run->>'ss_total')::numeric, (run->>'ir_total')::numeric, (run->>'rr_total')::numeric,
          (run->>'jobs')::int, (run->>'green')::int, (run->>'yellow')::int, (run->>'red')::int, run->'summary',
          run->>'xlsx_path')
  returning id into new_id;

  insert into run_jobs (run_id, seq, job_no, ref_doc, inv_no, customer, inv_date, sales, ss, ir, rr, diff, color, ss_has_inv)
  select new_id, j.seq, j.job_no, j.ref_doc, j.inv_no, j.customer, j.inv_date, j.sales, j.ss, j.ir, j.rr, j.diff, j.color, j.ss_has_inv
  from jsonb_to_recordset(jobs) as j(seq int, job_no text, ref_doc text, inv_no text, customer text, inv_date text, sales text,
                                     ss numeric, ir numeric, rr numeric, diff numeric, color text, ss_has_inv boolean);
  return new_id;
end;
$$;

revoke all on function public.save_run(jsonb, jsonb) from public, anon, authenticated;
grant execute on function public.save_run(jsonb, jsonb) to service_role;

-- Private bucket for the result .xlsx files; the app hands out short-lived signed links.
insert into storage.buckets (id, name, public) values ('results', 'results', false)
on conflict (id) do nothing;
