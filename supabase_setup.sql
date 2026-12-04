-- À coller dans Supabase > SQL Editor > Run (une seule fois)

create table if not exists kora_users (
  pseudo_lower text primary key,
  pseudo       text not null,
  data         jsonb not null default '{}'::jsonb,
  created_at   timestamptz not null default now()
);

create table if not exists kora_convs (
  pseudo_lower text not null,
  conv_id      text not null,
  titre        text not null default 'Nouvelle discussion',
  maj          double precision not null default 0,
  data         jsonb not null default '{}'::jsonb,
  primary key (pseudo_lower, conv_id)
);

create index if not exists kora_convs_recentes on kora_convs (pseudo_lower, maj desc);

-- RLS activée SANS aucune règle : personne ne peut lire/écrire avec la clé publique,
-- seule la clé secrète (côté serveur Streamlit) passe.
alter table kora_users enable row level security;
alter table kora_convs enable row level security;
