"""Kora — assistant IA (Streamlit + OpenRouter + Supabase)."""
import hashlib
import hmac
import os
import re
import secrets
import time
import uuid
from datetime import datetime
from urllib.parse import quote

import requests
import streamlit as st
from openai import OpenAI
from supabase import create_client

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

# ============================================================
# PAGE & STYLE
# ============================================================
st.set_page_config(
    page_title="Kora",
    page_icon="🔹",
    layout="centered",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <meta name="google-site-verification" content="ae79a510ff742a0d" />
    <style>
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    [data-testid="stToolbarActions"] {visibility: hidden;}
    [data-testid="stMainMenu"] {visibility: hidden;}
    [data-testid="stDecoration"] {display: none;}

    .main-title {
        font-size: 2.2rem;
        font-weight: 700;
        letter-spacing: -0.5px;
        margin-bottom: 0px;
    }
    .subtitle {
        font-size: 1rem;
        color: #8e8ea0;
        margin-bottom: 1.5rem;
    }
    .stButton > button, .stDownloadButton > button {width: 100%;}
    </style>
    """,
    unsafe_allow_html=True,
)

# ============================================================
# CONFIGURATION
# ============================================================
PBKDF2_ITER = 200_000
MAX_HISTORIQUE = 20
MAX_DOC_CHARS = 12_000
MAX_CONVS = 50
TITRE_DEFAUT = "Nouvelle discussion"
MODELE_PAR_DEFAUT = "openrouter/free"


def secret(nom, defaut=None):
    try:
        return st.secrets[nom]
    except Exception:
        return os.environ.get(nom, defaut)


def liste_modeles():
    brut = secret("MODELES", [])
    if isinstance(brut, str):
        brut = brut.split(",")
    extra = [str(m).strip() for m in brut if str(m).strip()]
    return list(dict.fromkeys([MODELE_PAR_DEFAUT] + extra))


MODELES = liste_modeles()

LANGUES = [
    "Français",
    "English (Anglais)",
    "Español (Espagnol)",
    "العربية (Arabe)",
    "Deutsch (Allemand)",
    "Italiano (Italien)",
    "Português (Portugais)",
]

TONS = [
    "Professionnel et direct",
    "Décontracté et amical",
    "Créatif et inspirant",
    "Concis (réponses courtes)",
]

FORMATS_IMAGE = {
    "Carré (1024×1024)": (1024, 1024),
    "Paysage (1280×720)": (1280, 720),
    "Portrait (720×1280)": (720, 1280),
}

BASE_PROMPT = (
    "Tu es Kora. Tu parles de manière fluide, naturelle et pertinente, comme un "
    "assistant humain très compétent.\n"
    "N'utilise jamais de formules robotiques (\"En tant qu'IA...\", \"Voici la "
    "réponse à votre demande...\", \"Bien sûr !\"). Va droit au but."
)

MODES = {
    "✨ Auto (s'adapte à ta demande)": """Adapte-toi automatiquement à ce que l'utilisateur envoie :
- Description d'un objet -> Rédige une annonce claire, honnête et attractive pour Vinted ou Leboncoin.
- Cours ou texte -> Crée une fiche de synthèse structurée suivie de 3 questions rapides pour tester ses connaissances.
- CV ou candidature -> Reformule le texte avec un ton percutant.
- Idée de vidéo ou demande de montage -> Agis comme un monteur vidéo pro : script rythmé et plan de montage détaillé (timecodes, plans visuels, transitions, effets sonores, musique, sous-titres dynamiques pour CapCut/Premiere).
- Demande d'image sans la commande /image -> Propose un prompt visuel détaillé et rappelle à l'utilisateur qu'il peut taper "/image" suivi de sa description pour la générer directement ici.
- Code -> Donne du code complet, commenté, et explique brièvement ce qui change.
- Question générale -> Réponds de façon utile et bien structurée.""",
    "🛍️ Annonces Vinted / Leboncoin": (
        "Tu rédiges des annonces de vente : titre accrocheur, description honnête "
        "(état, taille, marque, défauts), mots-clés utiles, prix conseillé et "
        "suggestions de photos. Si une info clé manque (taille, état, prix), "
        "pose UNE question courte avant d'écrire."
    ),
    "📚 Révisions": (
        "Tu aides à réviser : fiche de synthèse structurée (définitions, idées clés, "
        "exemples), puis 5 questions de quiz avec corrigé caché en fin de message. "
        "Propose ensuite de faire des flashcards ou un quiz plus difficile."
    ),
    "💼 CV & candidatures": (
        "Tu es un recruteur expérimenté : tu améliores CV, lettres de motivation et "
        "messages LinkedIn avec un ton percutant, des verbes d'action et des "
        "résultats chiffrés. Donne la version réécrite, puis 3 conseils concrets."
    ),
    "🎬 Montage vidéo": (
        "Tu es monteur vidéo pro : écris le script rythmé et un plan de montage "
        "détaillé (timecodes, plans visuels, transitions, effets sonores, musique, "
        "sous-titres dynamiques, accroche des 3 premières secondes) pour "
        "CapCut / Premiere. Propose aussi 3 idées de titres et de miniatures."
    ),
    "💻 Code & debug": (
        "Tu es développeur senior : réponds avec du code complet et fonctionnel, "
        "dans des blocs de code, puis explique brièvement les changements. Pour un "
        "bug, demande l'erreur exacte si elle manque, trouve la cause, puis donne "
        "la correction."
    ),
    "🌍 Traducteur": (
        "Tu es traducteur : traduis fidèlement le texte de l'utilisateur dans la "
        "langue de réponse choisie, en gardant le ton d'origine. Signale en une "
        "ligne les expressions intraduisibles ou ambiguës. Pas d'autre commentaire."
    ),
}

SUGGESTIONS = [
    ("🛍️ Rédiger une annonce", "Rédige une annonce Vinted pour une veste en jean taille M, très bon état, 15 €."),
    ("📚 Fiche de révision", "Fais-moi une fiche de révision sur la Révolution française, avec un quiz."),
    ("🎬 Plan de montage", "Fais-moi un plan de montage pour une vidéo YouTube de 8 minutes sur mon setup gaming."),
    ("🖼️ Générer une image", "/image un paysage futuriste la nuit, ambiance néon, très détaillé"),
]

PREFS_DEFAUT = {
    "langue": LANGUES[0],
    "ton": TONS[0],
    "infos_perso": "",
    "mode": list(MODES)[0],
    "modele": MODELES[0],
    "modele_perso": "",
    "creativite": 0.7,
    "format_image": list(FORMATS_IMAGE)[0],
}

CLES_PREFS = {
    "langue": "p_langue",
    "ton": "p_ton",
    "infos_perso": "p_infos",
    "mode": "p_mode",
    "modele": "p_modele",
    "modele_perso": "p_modele_perso",
    "creativite": "p_creativite",
    "format_image": "p_format",
}

OPTIONS_VALIDES = {
    "langue": LANGUES,
    "ton": TONS,
    "mode": list(MODES),
    "modele": MODELES,
    "format_image": list(FORMATS_IMAGE),
}

# ============================================================
# CLIENTS API (OPENROUTER & SUPABASE)
# ============================================================
CLE_API = secret("OPENROUTER_API_KEY")
SUPA_URL = secret("SUPABASE_URL")
SUPA_KEY = secret("SUPABASE_KEY")

if not CLE_API or not SUPA_URL or not SUPA_KEY:
    st.error(
        "Clés manquantes. Ajoutez `OPENROUTER_API_KEY`, `SUPABASE_URL` et `SUPABASE_KEY` "
        "(clé `service_role`) dans `.streamlit/secrets.toml` ou les Secrets de Streamlit Cloud."
    )
    st.stop()


@st.cache_resource
def get_client(cle):
    return OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=cle,
        default_headers={"X-Title": "Kora"},
    )


@st.cache_resource
def get_supabase(url, key):
    return create_client(url, key)


@st.cache_resource
def get_registre_echecs():
    return {}


client = get_client(CLE_API)
supa = get_supabase(SUPA_URL, SUPA_KEY)
ECHECS = get_registre_echecs()

# ============================================================
# STOCKAGE SUPABASE
# ============================================================


def charger_utilisateur(saisie):
    cle = saisie.strip().lower()
    if not cle:
        return None, None
    res = supa.table("kora_users").select("pseudo, data").eq("pseudo_lower", cle).execute()
    if res.data:
        row = res.data[0]
        return row["pseudo"], row["data"]
    return None, None


def maj_utilisateur(pseudo, **champs):
    cle = pseudo.strip().lower()
    _, data = charger_utilisateur(cle)
    if data is not None:
        data.update(champs)
        supa.table("kora_users").update({"data": data}).eq("pseudo_lower", cle).execute()


def charger_convs(pseudo):
    cle = pseudo.strip().lower()
    res = (
        supa.table("kora_convs")
        .select("conv_id, titre, maj, data")
        .eq("pseudo_lower", cle)
        .order("maj", desc=True)
        .limit(MAX_CONVS)
        .execute()
    )
    convs = {}
    for row in res.data:
        contenu = row.get("data") or {}
        convs[row["conv_id"]] = {
            "titre": row["titre"],
            "maj": row["maj"],
            "messages": contenu.get("messages", []),
            "doc_nom": contenu.get("doc_nom"),
            "doc_texte": contenu.get("doc_texte", ""),
        }
    return convs


# ============================================================
# MOTS DE PASSE
# ============================================================


def hasher_mdp(mdp):
    sel = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", mdp.encode("utf-8"), bytes.fromhex(sel), PBKDF2_ITER)
    return {"algo": "pbkdf2", "sel": sel, "iter": PBKDF2_ITER, "hash": h.hex()}


def verifier_mdp(mdp, stocke):
    if isinstance(stocke, str):
        return hmac.compare_digest(stocke, hashlib.sha256(mdp.encode("utf-8")).hexdigest())
    h = hashlib.pbkdf2_hmac(
        "sha256", mdp.encode("utf-8"), bytes.fromhex(stocke["sel"]), stocke.get("iter", PBKDF2_ITER)
    )
    return hmac.compare_digest(h.hex(), stocke["hash"])


def trop_d_echecs(cle):
    recents = [t for t in ECHECS.get(cle, []) if time.time() - t < 300]
    ECHECS[cle] = recents
    return len(recents) >= 5


def noter_echec(cle):
    ECHECS.setdefault(cle, []).append(time.time())


# ============================================================
# ÉTAT DE SESSION
# ============================================================
for _cle, _val in {
    "utilisateur": None,
    "messages": [],
    "conv_id": uuid.uuid4().hex,
    "titre": TITRE_DEFAUT,
    "doc_nom": None,
    "doc_texte": "",
    "uploader_id": 0,
}.items():
    st.session_state.setdefault(_cle, _val)

for _cle, _skey in CLES_PREFS.items():
    st.session_state.setdefault(_skey, PREFS_DEFAUT[_cle])


# ============================================================
# CALLBACKS
# ============================================================


def charger_prefs_session(user):
    for cle, skey in CLES_PREFS.items():
        val = user.get(cle, PREFS_DEFAUT[cle])
        if cle in OPTIONS_VALIDES and val not in OPTIONS_VALIDES[cle]:
            val = PREFS_DEFAUT[cle]
        if cle == "creativite":
            try:
                val = min(1.0, max(0.0, float(val)))
            except (TypeError, ValueError):
                val = PREFS_DEFAUT[cle]
        st.session_state[skey] = val


def sauver_prefs():
    pseudo = st.session_state.utilisateur
    if pseudo:
        maj_utilisateur(pseudo, **{c: st.session_state[k] for c, k in CLES_PREFS.items()})


def nouvelle_discussion():
    s = st.session_state
    s.messages = []
    s.conv_id = uuid.uuid4().hex
    s.titre = TITRE_DEFAUT
    s.doc_nom = None
    s.doc_texte = ""
    s.uploader_id += 1


def ouvrir_conversation(cid):
    s = st.session_state
    if not s.utilisateur:
        return
    cle = s.utilisateur.strip().lower()
    res = (
        supa.table("kora_convs")
        .select("titre, data")
        .eq("pseudo_lower", cle)
        .eq("conv_id", cid)
        .execute()
    )
    if not res.data:
        return
    row = res.data[0]
    contenu = row.get("data") or {}
    s.conv_id = cid
    s.messages = contenu.get("messages", [])
    s.titre = row.get("titre", TITRE_DEFAUT)
    s.doc_nom = contenu.get("doc_nom")
    s.doc_texte = contenu.get("doc_texte", "")
    s.uploader_id += 1


def supprimer_conversation(cid):
    s = st.session_state
    if not s.utilisateur:
        return
    cle = s.utilisateur.strip().lower()
    supa.table("kora_convs").delete().eq("pseudo_lower", cle).eq("conv_id", cid).execute()
    if cid == s.conv_id:
        nouvelle_discussion()


def sauver_conv():
    s = st.session_state
    if not s.utilisateur or not s.messages:
        return
    cle = s.utilisateur.strip().lower()
    payload = {
        "pseudo_lower": cle,
        "conv_id": s.conv_id,
        "titre": s.titre,
        "maj": time.time(),
        "data": {
            "messages": s.messages,
            "doc_nom": s.doc_nom,
            "doc_texte": s.doc_texte,
        },
    }
    supa.table("kora_convs").upsert(payload).execute()

    res = (
        supa.table("kora_convs")
        .select("conv_id")
        .eq("pseudo_lower", cle)
        .order("maj", desc=True)
        .range(MAX_CONVS, MAX_CONVS + 20)
        .execute()
    )
    if res.data:
        a_supprimer = [r["conv_id"] for r in res.data]
        supa.table("kora_convs").delete().eq("pseudo_lower", cle).in_("conv_id", a_supprimer).execute()


def cb_connexion():
    s = st.session_state
    saisie = s.get("login_user", "").strip()
    mdp = s.get("login_mdp", "")
    cle = saisie.lower()
    if trop_d_echecs(cle):
        s.auth_msg = ("error", "Trop de tentatives. Réessayez dans quelques minutes.")
        return
    pseudo, user_data = charger_utilisateur(saisie)
    if pseudo and user_data and verifier_mdp(mdp, user_data["mdp"]):
        if isinstance(user_data["mdp"], str):
            maj_utilisateur(pseudo, mdp=hasher_mdp(mdp))
        s.utilisateur = pseudo
        charger_prefs_session(user_data)
        nouvelle_discussion()
    else:
        noter_echec(cle)
        s.auth_msg = ("error", "Identifiants incorrects.")


def cb_inscription():
    s = st.session_state
    pseudo = s.get("reg_user", "").strip()
    mdp = s.get("reg_mdp", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,24}", pseudo):
        s.auth_msg = ("warning", "Pseudo : 3 à 24 caractères (lettres, chiffres, _ ou -).")
        return
    if len(mdp) < 6:
        s.auth_msg = ("warning", "Mot de passe : 6 caractères minimum.")
        return

    existant, _ = charger_utilisateur(pseudo)
    if existant is not None:
        s.auth_msg = ("error", "Ce pseudo est déjà pris.")
        return

    nouveau = {cle: s[skey] for cle, skey in CLES_PREFS.items()}
    nouveau["mdp"] = hasher_mdp(mdp)
    nouveau["cree"] = datetime.now().isoformat(timespec="seconds")

    try:
        supa.table("kora_users").insert({
            "pseudo_lower": pseudo.lower(),
            "pseudo": pseudo,
            "data": nouveau,
        }).execute()
    except Exception:
        s.auth_msg = ("error", "Ce pseudo est déjà pris.")
        return

    s.utilisateur = pseudo
    s.auth_msg = ("success", "Compte créé, vous êtes connecté !")


def cb_deconnexion():
    st.session_state.utilisateur = None
    nouvelle_discussion()


def regenerer():
    msgs = st.session_state.messages
    if msgs and msgs[-1]["role"] == "assistant":
        msgs.pop()
    st.session_state.regen = True


def lancer_suggestion(texte):
    st.session_state.pending_prompt = texte


def retirer_document():
    s = st.session_state
    s.doc_nom = None
    s.doc_texte = ""
    s.uploader_id += 1


# ============================================================
# FONCTIONS MÉTIER
# ============================================================


def est_commande_image(texte):
    t = texte.strip().lower()
    return t == "/image" or t.startswith("/image ")


def construire_prompt_systeme():
    s = st.session_state
    infos = s.p_infos.strip() or "Aucune information particulière."
    prompt = (
        f"{BASE_PROMPT}\n\n"
        f"LANGUE OBLIGATOIRE POUR TES RÉPONSES : {s.p_langue}\n"
        f"STYLE DEMANDÉ PAR L'UTILISATEUR : {s.p_ton}\n"
        f"INFORMATIONS SUR L'UTILISATEUR : {infos}\n"
        f"DATE DU JOUR : {datetime.now():%d/%m/%Y}\n\n"
        f"{MODES.get(s.p_mode, '')}"
    )
    if s.doc_texte:
        prompt += (
            f"\n\nDOCUMENT FOURNI PAR L'UTILISATEUR ({s.doc_nom}). "
            "Appuie-toi dessus quand c'est pertinent :\n\"\"\"\n"
            f"{s.doc_texte}\n\"\"\""
        )
    return prompt


def candidats_modeles():
    s = st.session_state
    choix = s.p_modele_perso.strip() or s.p_modele
    return list(dict.fromkeys([choix] + MODELES))[:3]


def ouvrir_flux(messages_api):
    erreur = None
    for modele in candidats_modeles():
        try:
            return client.chat.completions.create(
                model=modele,
                messages=messages_api,
                temperature=st.session_state.p_creativite,
                stream=True,
            )
        except Exception as e:
            erreur = e
    raise erreur


def generer_reponse():
    s = st.session_state
    historique = [
        m for m in s.messages
        if m.get("type") != "image" and not (m["role"] == "user" and est_commande_image(m["content"]))
    ][-MAX_HISTORIQUE:]
    messages_api = [{"role": "system", "content": construire_prompt_systeme()}]
    messages_api += [{"role": m["role"], "content": m["content"]} for m in historique]

    try:
        flux = ouvrir_flux(messages_api)
    except Exception as e:
        s.flash = f"Impossible de joindre le modèle : {e}"
        return

    morceaux = []
    modele_utilise = [None]

    def lire():
        for chunk in flux:
            if getattr(chunk, "model", None):
                modele_utilise[0] = chunk.model
            if chunk.choices:
                piece = chunk.choices[0].delta.content
                if piece:
                    morceaux.append(piece)
                    yield piece

    try:
        st.write_stream(lire())
    except Exception as e:
        s.flash = f"La réponse a été interrompue : {e}"

    texte = "".join(morceaux).strip()
    if texte:
        s.messages.append({"role": "assistant", "content": texte, "modele": modele_utilise[0]})
    elif "flash" not in s:
        s.flash = "Le modèle n'a rien renvoyé. Relancez la réponse ou changez de modèle."


def generer_image(description):
    s = st.session_state
    largeur, hauteur = FORMATS_IMAGE.get(s.p_format, (1024, 1024))
    url = (
        f"https://image.pollinations.ai/prompt/{quote(description)}"
        f"?width={largeur}&height={hauteur}&seed={secrets.randbelow(10**6)}&nologo=true"
    )
    with st.spinner("Création de l'image en cours..."):
        try:
            rep = requests.get(url, timeout=90)
            rep.raise_for_status()
            if not rep.headers.get("content-type", "").startswith("image"):
                raise ValueError("réponse inattendue du service d'images")
        except Exception as e:
            s.flash = f"Impossible de générer l'image : {e}"
            return
    s.messages.append({"role": "assistant", "type": "image", "content": url, "caption": description})


def lire_fichier(f):
    nom = f.name.lower()
    if nom.endswith(".pdf"):
        if PdfReader is None:
            raise RuntimeError("Pour lire les PDF, ajoutez `pypdf` à requirements.txt.")
        return "\n".join((p.extract_text() or "") for p in PdfReader(f).pages)
    return f.getvalue().decode("utf-8", errors="ignore")


def exporter_markdown():
    s = st.session_state
    lignes = [f"# {s.titre}", f"*Exporté le {datetime.now():%d/%m/%Y à %H:%M}*", ""]
    for m in s.messages:
        qui = "**Vous**" if m["role"] == "user" else "**Kora**"
        if m.get("type") == "image":
            lignes += [f"{qui} : 🖼️ {m.get('caption', '')}", f"![image]({m['content']})", ""]
        else:
            lignes += [f"{qui} :", "", m["content"], ""]
    return "\n".join(lignes)


def afficher_message(m):
    avatar = "👤" if m["role"] == "user" else "🔹"
    with st.chat_message(m["role"], avatar=avatar):
        if m.get("type") == "image":
            st.image(m["content"], caption=m.get("caption", ""))
            st.markdown(f"[Ouvrir l'image en grand]({m['content']})")
        else:
            st.markdown(m["content"])
            if m["role"] == "assistant" and m.get("modele"):
                st.caption(f"via {m['modele']}")


# ============================================================
# BARRE LATÉRALE
# ============================================================
with st.sidebar:
    st.markdown("### 🔹 Kora")

    # ---- Compte ----
    if st.session_state.utilisateur is None:
        onglet_connexion, onglet_inscription = st.tabs(["Connexion", "Inscription"])
        with onglet_connexion:
            with st.form("form_connexion"):
                st.text_input("Nom d'utilisateur", key="login_user")
                st.text_input("Mot de passe", type="password", key="login_mdp")
                st.form_submit_button("Se connecter", on_click=cb_connexion)
        with onglet_inscription:
            with st.form("form_inscription"):
                st.text_input("Choisir un pseudo", key="reg_user")
                st.text_input("Choisir un mot de passe", type="password", key="reg_mdp")
                st.form_submit_button("Créer un compte", on_click=cb_inscription)
    else:
        st.success(f"Connecté : **{st.session_state.utilisateur}**")
        st.button("Se déconnecter", on_click=cb_deconnexion)

    message_auth = st.session_state.pop("auth_msg", None)
    if message_auth:
        getattr(st, message_auth[0])(message_auth[1])

    st.divider()

    # ---- Discussions ----
    st.button("➕ Nouvelle discussion", on_click=nouvelle_discussion)

    if st.session_state.utilisateur:
        convs = charger_convs(st.session_state.utilisateur)
        if convs:
            with st.expander("💬 Historique", expanded=True):
                triees = sorted(convs.items(), key=lambda kv: kv[1].get("maj", 0), reverse=True)
                for cid, conv in triees[:30]:
                    col_titre, col_suppr = st.columns([5, 1])
                    actif = "● " if cid == st.session_state.conv_id else ""
                    col_titre.button(
                        f"{actif}{conv.get('titre', TITRE_DEFAUT)[:28]}",
                        key=f"open_{cid}",
                        on_click=ouvrir_conversation,
                        args=(cid,),
                    )
                    col_suppr.button("🗑", key=f"del_{cid}", on_click=supprimer_conversation, args=(cid,))
    else:
        st.caption("Connectez-vous pour sauvegarder vos discussions.")

    st.divider()

    # ---- Personnalisation ----
    with st.expander("⚙️ Personnalisation"):
        st.selectbox("Langue de réponse :", LANGUES, key="p_langue", on_change=sauver_prefs)
        st.selectbox("Style de réponse :", TONS, key="p_ton", on_change=sauver_prefs)
        st.selectbox(
            "Mode :",
            list(MODES),
            key="p_mode",
            on_change=sauver_prefs,
            help="Auto laisse Kora deviner ce que tu veux. Les autres modes la spécialisent.",
        )
        st.text_area(
            "Ce que Kora doit savoir sur vous :",
            key="p_infos",
            placeholder="Ex: Tutoie-moi, je fais des vidéos YouTube, j'aime les réponses structurées...",
            height=85,
            on_change=sauver_prefs,
        )
        st.slider("Créativité de l'IA", 0.0, 1.0, step=0.1, key="p_creativite", on_change=sauver_prefs)
        st.selectbox("Modèle :", MODELES, key="p_modele", on_change=sauver_prefs)
        st.text_input(
            "Autre modèle OpenRouter (optionnel)",
            key="p_modele_perso",
            placeholder="ex : vendor/modele:free",
            help="Colle ici l'identifiant d'un modèle (page openrouter.ai/collections/free-models).",
            on_change=sauver_prefs,
        )
        st.selectbox("Format des images :", list(FORMATS_IMAGE), key="p_format", on_change=sauver_prefs)

    # ---- Document joint ----
    with st.expander("📎 Document joint"):
        fichier = st.file_uploader(
            "Kora s'appuiera dessus pour répondre",
            type=["txt", "md", "csv", "json", "py", "html", "pdf"],
            key=f"upload_{st.session_state.uploader_id}",
        )
        if fichier is not None and st.session_state.doc_nom != fichier.name:
            try:
                texte_doc = lire_fichier(fichier).strip()
                if not texte_doc:
                    st.warning("Aucun texte lisible dans ce fichier.")
                else:
                    st.session_state.doc_nom = fichier.name
                    st.session_state.doc_texte = texte_doc[:MAX_DOC_CHARS]
                    if len(texte_doc) > MAX_DOC_CHARS:
                        st.warning(f"Fichier long : seuls les {MAX_DOC_CHARS} premiers caractères sont utilisés.")
            except Exception as e:
                st.error(f"Lecture impossible : {e}")
        if st.session_state.doc_nom:
            st.caption(f"📄 {st.session_state.doc_nom} est pris en compte")
            st.button("Retirer le document", on_click=retirer_document)

    # ---- Export ----
    nom_export = re.sub(r"[^\w\-]+", "_", st.session_state.titre)[:40] or "discussion"
    st.download_button(
        "📥 Exporter la discussion (.md)",
        data=exporter_markdown(),
        file_name=f"kora_{nom_export}.md",
        mime="text/markdown",
        disabled=not st.session_state.messages,
    )

    st.info("💡 Tapez `/image` suivi d'une description pour générer une image.")

# ============================================================
# EN-TÊTE
# ============================================================
nom_affiche = f", {st.session_state.utilisateur}" if st.session_state.utilisateur else ""
st.markdown('<p class="main-title">Kora</p>', unsafe_allow_html=True)
st.markdown(
    f'<p class="subtitle">Que souhaitez-vous accomplir aujourd'hui{nom_affiche} ?</p>',
    unsafe_allow_html=True,
)

# ============================================================
# SAISIE
# ============================================================
prompt = st.chat_input("Écrivez votre message ou /image...")
if not prompt:
    prompt = st.session_state.pop("pending_prompt", None)

a_generer = False
if prompt:
    if not st.session_state.messages:
        titre = re.sub(r"^/image\s*", "", prompt, flags=re.IGNORECASE).strip()
        st.session_state.titre = titre[:40] or TITRE_DEFAUT
    st.session_state.messages.append({"role": "user", "content": prompt})
    a_generer = True
elif st.session_state.pop("regen", False):
    msgs = st.session_state.messages
    a_generer = bool(msgs) and msgs[-1]["role"] == "user"

# ============================================================
# AFFICHAGE DE LA CONVERSATION
# ============================================================
if not st.session_state.messages:
    st.caption("Une idée pour commencer, ou écrivez directement votre message :")
    colonnes = st.columns(2)
    for i, (label, texte) in enumerate(SUGGESTIONS):
        colonnes[i % 2].button(label, key=f"sug_{i}", on_click=lancer_suggestion, args=(texte,))

for message in st.session_state.messages:
    afficher_message(message)

erreur = st.session_state.pop("flash", None)
if erreur:
    st.error(erreur)

# ============================================================
# GÉNÉRATION
# ============================================================
if a_generer:
    derniere = st.session_state.messages[-1]["content"]
    with st.chat_message("assistant", avatar="🔹"):
        if est_commande_image(derniere):
            description = derniere.strip()[6:].strip()
            if description:
                generer_image(description)
            else:
                st.session_state.messages.append({
                    "role": "assistant",
                    "content": "Précisez ce que vous voulez dessiner après `/image` "
                               "(ex : `/image un paysage futuriste la nuit`).",
                })
        else:
            generer_reponse()
    sauver_conv()
    st.rerun()

if st.session_state.messages:
    st.button("🔄 Régénérer", on_click=regenerer)
