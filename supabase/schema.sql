-- KALONJI TV : messages envoyés depuis le formulaire « Nous écrire » du site.
-- À exécuter une fois dans le projet Supabase du client (SQL Editor → Run).
create table if not exists public.messages (
  id          uuid primary key default gen_random_uuid(),
  created_at  timestamptz not null default now(),
  name        text not null check (char_length(name) between 1 and 100),
  email       text check (email is null or char_length(email) <= 200),
  phone       text check (phone is null or char_length(phone) <= 40),
  kind        text not null default 'Message'
              check (kind in ('Message', 'Information / témoignage', 'Invitation / interview', 'Autre')),
  message     text not null check (char_length(message) between 1 and 5000),
  is_read     boolean not null default false,
  archived    boolean not null default false,
  ip_hash     text
);
create index if not exists messages_created_at_idx on public.messages (created_at desc);
create index if not exists messages_ip_hash_idx on public.messages (ip_hash, created_at desc);

-- Personne ne lit ni n'écrit directement dans la table depuis le navigateur :
-- RLS activé sans aucune règle. Seules les fonctions « contact » et
-- « messages-admin » (clé service, côté serveur) y accèdent.
alter table public.messages enable row level security;
revoke all on public.messages from anon, authenticated;
