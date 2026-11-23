-- Synthetic, deterministic seed data. All people and emails are invented (example.com).
-- IDs are derived with md5() so eval cases can reference them stably.
-- "Now" for evals is pinned to 2026-11-21T12:00:00-05:00 (see docs/CONTRACTS.md).

insert into public.organizations (id, name, slug, timezone)
values (md5('org-nsbe')::uuid, 'NSBE Demo Chapter', 'nsbe-demo', 'America/New_York');

-- Officers (log in locally via OTP; emails are caught by the local Mailpit/Inbucket inbox).
insert into public.profiles (id, organization_id, full_name, email, role) values
  (md5('officer-1')::uuid, md5('org-nsbe')::uuid, 'Taylor Officer', 'officer1@example.com', 'officer'),
  (md5('officer-2')::uuid, md5('org-nsbe')::uuid, 'Morgan Officer', 'officer2@example.com', 'officer'),
  (md5('officer-3')::uuid, md5('org-nsbe')::uuid, 'Riley Officer', 'officer3@example.com', 'officer');

-- 40 members. Includes two deliberately similar names (Jordan Lee / Jordan Leigh).
with names(n, full_name) as (
  select * from (values
    (1,'Jordan Lee'),(2,'Jordan Leigh'),(3,'Amara Okafor'),(4,'Darius Grant'),(5,'Imani Brooks'),
    (6,'Kofi Mensah'),(7,'Zara Williams'),(8,'Malik Johnson'),(9,'Nia Thompson'),(10,'Elijah Carter'),
    (11,'Aaliyah Davis'),(12,'Jamal Robinson'),(13,'Simone Harris'),(14,'Andre Mitchell'),
    (15,'Kiara Lewis'),(16,'Tobi Adeyemi'),(17,'Chloe Bennett'),(18,'Marcus Reed'),(19,'Ayana Scott'),
    (20,'Isaiah Walker'),(21,'Destiny Young'),(22,'Xavier King'),(23,'Naomi Wright'),
    (24,'Caleb Green'),(25,'Jada Adams'),(26,'Omar Nelson'),(27,'Leila Baker'),(28,'Trevor Hill'),
    (29,'Maya Campbell'),(30,'Kendrick Moore'),(31,'Sade Ogunleye'),(32,'Victor Allen'),
    (33,'Brianna Hall'),(34,'Dominic Price'),(35,'Ebony Ward'),(36,'Felix Turner'),
    (37,'Gabrielle Ross'),(38,'Hassan Ali'),(39,'Ines Diallo'),(40,'Julian Foster')
  ) v
)
insert into public.profiles (id, organization_id, full_name, email, role)
select md5('member-' || n)::uuid, md5('org-nsbe')::uuid, full_name,
       lower(replace(full_name, ' ', '.')) || '@example.com', 'member'
from names;

-- 12 past events and 2 upcoming. Two similarly named Python workshops exist on purpose.
with ev(n, title, starts, location, descr) as (
  select * from (values
    (1, 'GBM: Fall Kickoff',            '2026-09-03 18:00', 'Towne 100',     'First general body meeting of the semester.'),
    (2, 'Resume Workshop',              '2026-09-10 18:30', 'Levine 307',    'Bring a printed resume for peer review.'),
    (3, 'Python Workshop',              '2026-09-17 18:00', 'Moore 216',     'Intro to Python for engineers.'),
    (4, 'Industry Panel: Software',     '2026-09-24 18:00', 'Wu and Chen',   'Panel with alumni in software roles.'),
    (5, 'Career Fair Prep',             '2026-10-01 18:00', 'Levine 307',    'Elevator pitches and booth strategy.'),
    (6, 'Study Hall',                   '2026-10-08 19:00', 'Van Pelt 4F',   'Quiet group study before midterms.'),
    (7, 'Mock Interviews',              '2026-10-15 18:00', 'Towne 309',     'Behavioral and technical mock interviews.'),
    (8, 'Python Workshop II',           '2026-10-22 18:00', 'Moore 216',     'Data analysis with pandas.'),
    (9, 'Hackathon Info Session',       '2026-10-29 18:30', 'Levine 101',    'Team formation for the spring hackathon.'),
    (10,'Pancake Social',               '2026-11-05 10:00', 'Houston Hall',  'Breakfast social for members.'),
    (11,'GBM: Elections',               '2026-11-12 18:00', 'Towne 100',     'Officer elections for next year.'),
    (12,'Alumni Mixer',                 '2026-11-20 18:00', 'Perelman Quad', 'Networking with chapter alumni.'),
    (13,'Winter Study Jam',             '2026-12-03 19:00', 'Van Pelt 4F',   'Finals study session.'),
    (14,'GBM: Semester Wrap-Up',        '2026-12-08 18:00', 'Towne 100',     'Last general body meeting of the semester.')
  ) v
)
insert into public.events (id, organization_id, title, description, location, starts_at, ends_at,
                           checkin_opens_at, checkin_closes_at, checkin_token, resources, status, created_by)
select md5('event-' || n)::uuid, md5('org-nsbe')::uuid, title, descr, location,
       (starts || ' America/New_York')::timestamptz,
       (starts || ' America/New_York')::timestamptz + interval '90 minutes',
       (starts || ' America/New_York')::timestamptz - interval '30 minutes',
       (starts || ' America/New_York')::timestamptz + interval '2 hours',
       'demo-token-' || n,
       case when n in (2, 3, 8) then
         jsonb_build_array(jsonb_build_object('label', 'Slides', 'url', 'https://example.com/slides/' || n),
                           jsonb_build_object('label', 'Feedback form', 'url', 'https://example.com/feedback/' || n))
       else '[]'::jsonb end,
       case when n <= 12 then 'completed' else 'scheduled' end,
       md5('officer-1')::uuid
from ev;

-- Deterministic attendance for past events (~45% of members per event, officers always attend).
insert into public.attendance (event_id, profile_id, first_checked_in_at)
select e.id, p.id, e.starts_at + ((abs(hashtext(e.id::text || p.id::text)) % 40) || ' minutes')::interval
from public.events e
cross join public.profiles p
where e.status = 'completed'
  and (p.role = 'officer' or abs(hashtext(p.id::text || e.id::text)) % 100 < 45);

-- Submission log: one verified submission per attendance row...
insert into public.checkin_submissions (event_id, profile_id, submitted_email, verified, source, submitted_at)
select a.event_id, a.profile_id, p.email, true, 'qr', a.first_checked_in_at
from public.attendance a join public.profiles p on p.id = a.profile_id;

-- ...plus duplicate re-scans for some rows (must not change attendance)...
insert into public.checkin_submissions (event_id, profile_id, submitted_email, verified, source, submitted_at)
select a.event_id, a.profile_id, p.email, true, 'qr', a.first_checked_in_at + interval '3 minutes'
from public.attendance a join public.profiles p on p.id = a.profile_id
where abs(hashtext(a.profile_id::text || 'dup' || a.event_id::text)) % 100 < 12;

-- ...plus unverified/unknown submissions that never became attendance.
insert into public.checkin_submissions (event_id, profile_id, submitted_email, verified, source, submitted_at)
select e.id, null, 'guest' || g || '.' || substr(e.id::text, 1, 4) || '@example.com', false, 'qr',
       e.starts_at + interval '10 minutes'
from public.events e cross join generate_series(1, 2) g
where e.status = 'completed' and abs(hashtext(e.id::text || g)) % 3 = 0;
