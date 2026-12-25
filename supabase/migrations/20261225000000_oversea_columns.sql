-- History keeps the OVERSEA LIST columns and Net Profit.
-- Run once in Supabase (SQL Editor), BEFORE deploying the code that goes with it. Older runs stay NULL.

alter table public.run_jobs
  add column if not exists tax     text,
  add column if not exists voucher text,
  add column if not exists dncn    text,
  add column if not exists dn_no   text,
  add column if not exists profit  numeric(16,2);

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

  insert into run_jobs (run_id, seq, job_no, ref_doc, inv_no, customer, inv_date, sales, ss, ir, rr, diff, color, ss_has_inv,
                        tax, voucher, dncn, dn_no, profit)
  select new_id, j.seq, j.job_no, j.ref_doc, j.inv_no, j.customer, j.inv_date, j.sales, j.ss, j.ir, j.rr, j.diff, j.color, j.ss_has_inv,
         j.tax, j.voucher, j.dncn, j.dn_no, j.profit
  from jsonb_to_recordset(jobs) as j(seq int, job_no text, ref_doc text, inv_no text, customer text, inv_date text, sales text,
                                     ss numeric, ir numeric, rr numeric, diff numeric, color text, ss_has_inv boolean,
                                     tax text, voucher text, dncn text, dn_no text, profit numeric);
  return new_id;
end;
$$;

revoke all on function public.save_run(jsonb, jsonb) from public, anon, authenticated;
grant execute on function public.save_run(jsonb, jsonb) to service_role;
