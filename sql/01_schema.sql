-- Schéma de la base Tawjih : données officielles (SQL) + index RAG (pgvector + plein texte).
-- Règle : chaque chiffre et chaque passage garde sa source (document, page).

CREATE EXTENSION IF NOT EXISTS vector;

-- Provenance ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS documents (
    id          serial PRIMARY KEY,
    nom         text UNIQUE NOT NULL,          -- guide2026.pdf, uj.rnu.tn/fr/formations…
    type        text NOT NULL,                 -- pdf_officiel | page_universite | regles
    url         text,
    sha256      text,
    octets      integer,
    annee       integer,
    collecte_le timestamptz
);

-- Référentiel officiel (guide 2026) --------------------------------------------------------
CREATE TABLE IF NOT EXISTS etablissements (
    id            serial PRIMARY KEY,
    nom_ar        text NOT NULL,
    universite_ar text NOT NULL,
    gouvernorat   text,                          -- Tunis, Sfax… ; NULL = à vérifier (jamais deviné)
    localisation  text,                          -- comment le gouvernorat a été établi
    UNIQUE (nom_ar, universite_ar)
);
ALTER TABLE etablissements ADD COLUMN IF NOT EXISTS gouvernorat text;
ALTER TABLE etablissements ADD COLUMN IF NOT EXISTS localisation text;

CREATE TABLE IF NOT EXISTS filieres (
    code               char(5) PRIMARY KEY,
    intitule_ar        text NOT NULL,
    domaine_ar         text,
    etablissement_id   integer NOT NULL REFERENCES etablissements(id),
    conditions         text,
    restriction        text,
    specialites        text,
    note_etablissement text,
    bonus_geo          boolean NOT NULL DEFAULT true,  -- false : filière de la liste p. 68 (sans bonus de 7 %)
    document_id        integer REFERENCES documents(id),
    page               integer
);
ALTER TABLE filieres ADD COLUMN IF NOT EXISTS bonus_geo boolean NOT NULL DEFAULT true;

-- Une filière ouverte à un type de bac : formule du score T et capacité 2026.
CREATE TABLE IF NOT EXISTS offres (
    code               char(5) REFERENCES filieres(code),
    type_bac           text NOT NULL,
    matiere_exigee     text,
    formule            text,
    formule_a_verifier boolean NOT NULL DEFAULT false,
    capacite           integer,
    document_id        integer REFERENCES documents(id),
    page               integer,
    PRIMARY KEY (code, type_bac)
);

-- Score du dernier orienté, par année. Pas de clé étrangère : l'historique garde aussi des codes
-- fermés depuis (absents du guide 2026).
CREATE TABLE IF NOT EXISTS seuils (
    code        char(5) NOT NULL,
    type_bac    text NOT NULL,
    annee       integer NOT NULL,
    score       numeric(7, 4) NOT NULL CHECK (score BETWEEN 40 AND 240),
    document_id integer REFERENCES documents(id),
    page        integer,
    PRIMARY KEY (code, type_bac, annee)
);

-- Formule globale (FG) par section, et règles du calcul (T, bonus).
CREATE TABLE IF NOT EXISTS formules_fg (
    annee        integer NOT NULL,
    section      text NOT NULL,
    section_ar   text,
    texte        text NOT NULL,
    coefficients jsonb NOT NULL,
    document_id  integer REFERENCES documents(id),
    PRIMARY KEY (annee, section)
);

CREATE TABLE IF NOT EXISTS regles (
    annee       integer PRIMARY KEY,
    contenu     jsonb NOT NULL,
    document_id integer REFERENCES documents(id)
);

-- Index RAG -------------------------------------------------------------------------------
-- Un passage = une section de page, avec sa provenance. Recherche hybride :
-- dense (BGE-M3, 1024 d), clairsemée (poids lexicaux BGE-M3) et plein texte (tsvector).
CREATE TABLE IF NOT EXISTS passages (
    id          bigserial PRIMARY KEY,
    document_id integer NOT NULL REFERENCES documents(id),
    page        integer,
    ordre       integer NOT NULL,              -- position dans le document
    titre       text,                          -- titre de section le plus proche
    langue      text,                          -- ar | fr | mixte
    genre       text NOT NULL,                 -- guide | fiche_filiere | page_universite
    public      text NOT NULL DEFAULT 'tous',  -- bac_tunisien | bac_mission | bac_etranger | tous
    code        char(5),                       -- filière décrite (fiches)
    extraction  text NOT NULL,                 -- pymupdf | transcription_vision | sql | html
    texte       text NOT NULL,
    texte_norm  text NOT NULL,                 -- normalisé comme le NLU (pour le plein texte)
    dense       vector(1024),
    clairseme   sparsevec(250002),
    tsv         tsvector GENERATED ALWAYS AS (to_tsvector('simple', texte_norm)) STORED,
    UNIQUE (document_id, ordre)
);

CREATE INDEX IF NOT EXISTS passages_dense_idx ON passages USING hnsw (dense vector_cosine_ops);
CREATE INDEX IF NOT EXISTS passages_tsv_idx ON passages USING gin (tsv);
CREATE INDEX IF NOT EXISTS passages_public_idx ON passages (public);
CREATE INDEX IF NOT EXISTS seuils_code_idx ON seuils (code);
CREATE INDEX IF NOT EXISTS offres_type_bac_idx ON offres (type_bac);

-- Vue pratique pour le moteur et l'agent : une ligne par (filière, bac) avec le dernier seuil.
DROP VIEW IF EXISTS v_offres;
CREATE VIEW v_offres AS
SELECT o.code, f.intitule_ar, f.domaine_ar, e.nom_ar AS etablissement, e.universite_ar, e.gouvernorat, f.bonus_geo,
       o.type_bac, o.formule, o.formule_a_verifier, o.capacite,
       (SELECT s.score FROM seuils s WHERE s.code = o.code AND s.type_bac = o.type_bac
         ORDER BY s.annee DESC LIMIT 1) AS dernier_seuil,
       (SELECT max(s.annee) FROM seuils s WHERE s.code = o.code AND s.type_bac = o.type_bac) AS annee_seuil
FROM offres o
JOIN filieres f USING (code)
JOIN etablissements e ON e.id = f.etablissement_id;
