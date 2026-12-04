import streamlit as st
from openai import OpenAI
import urllib.parse
import json
import os
import hashlib

# Configuration de la page
st.set_page_config(page_title="Kora", page_icon="🔹", layout="centered")

# Design CSS personnalisé
st.markdown("""
    <style>
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {visibility: hidden;}
    
    .main-title {
        font-size: 2.2rem;
        font-weight: 700;
        letter-spacing: -0.5px;
        margin-bottom: 0px;
    }
    .subtitle {
        font-size: 1rem;
        color: #8e8ea0;
        margin-bottom: 2rem;
    }
    </style>
""", unsafe_allow_html=True)

# --- GESTION DES COMPTES UTILISATEURS ---
FICHIER_USERS = "users.json"

def charger_utilisateurs():
    if os.path.exists(FICHIER_USERS):
        with open(FICHIER_USERS, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def sauvegarder_utilisateurs(users):
    with open(FICHIER_USERS, "w", encoding="utf-8") as f:
        json.dump(users, f, ensure_ascii=False, indent=2)

def hasher_mdp(mdp):
    return hashlib.sha256(mdp.encode()).hexdigest()

if "utilisateur" not in st.session_state:
    st.session_state.utilisateur = None

# --- CONFIGURATION API ---
API_KEY = st.secrets["OPENROUTER_API_KEY"]
URL_API = "https://openrouter.ai/api/v1"

client = OpenAI(
    base_url=URL_API,
    api_key=API_KEY,
)

# --- BARRE LATÉRALE : COMPTE & PERSONNALISATION ---
with st.sidebar:
    st.markdown("### 🔹 Kora")
    
    # Espace Compte
    if st.session_state.utilisateur is None:
        onglet_connexion, onglet_inscription = st.tabs(["Connexion", "Inscription"])
        
        with onglet_connexion:
            user_login = st.text_input("Nom d'utilisateur", key="login_user")
            mdp_login = st.text_input("Mot de passe", type="password", key="login_mdp")
            if st.button("Se connecter", use_container_width=True):
                users = charger_utilisateurs()
                if user_login in users and users[user_login]["mdp"] == hasher_mdp(mdp_login):
                    st.session_state.utilisateur = user_login
                    st.session_state.messages = []
                    st.rerun()
                else:
                    st.error("Identifiants incorrects.")
                    
        with onglet_inscription:
            new_user = st.text_input("Choisir un pseudo", key="reg_user")
            new_mdp = st.text_input("Choisir un mot de passe", type="password", key="reg_mdp")
            if st.button("Créer un compte", use_container_width=True):
                users = charger_utilisateurs()
                if not new_user or not new_mdp:
                    st.warning("Remplissez tous les champs.")
                elif new_user in users:
                    st.error("Ce pseudo est déjà pris.")
                else:
                    users[new_user] = {
                        "mdp": hasher_mdp(new_mdp),
                        "langue": "Français",
                        "ton": "Professionnel et direct",
                        "infos_perso": ""
                    }
                    sauvegarder_utilisateurs(users)
                    st.success("Compte créé ! Connectez-vous.")
    else:
        users = charger_utilisateurs()
        profil = users.get(st.session_state.utilisateur, {
            "langue": "Français",
            "ton": "Professionnel et direct",
            "infos_perso": ""
        })
        
        st.success(f"Connecté : **{st.session_state.utilisateur}**")
        if st.button("Se déconnecter", use_container_width=True):
            st.session_state.utilisateur = None
            st.session_state.messages = []
            st.rerun()

    st.divider()
    
    # Paramètres de personnalisation
    st.markdown("### ⚙️ Personnalisation")
    
    # Sélecteur de langue
    options_langues = [
        "Français",
        "English (Anglais)",
        "Español (Espagnol)",
        "العربية (Arabe)",
        "Deutsch (Allemand)",
        "Italiano (Italien)",
        "Português (Portugais)"
    ]
    langue_defaut = profil.get("langue", "Français") if st.session_state.utilisateur else "Français"
    index_langue = options_langues.index(langue_defaut) if langue_defaut in options_langues else 0
    langue_choisie = st.selectbox("Langue de réponse :", options_langues, index=index_langue)
    
    # Sélecteur de ton
    options_ton = [
        "Professionnel et direct",
        "Décontracté et amical",
        "Créatif et inspirant",
        "Concis (réponses courtes)"
    ]
    ton_defaut = profil.get("ton", "Professionnel et direct") if st.session_state.utilisateur else "Professionnel et direct"
    index_ton = options_ton.index(ton_defaut) if ton_defaut in options_ton else 0
    ton_choisi = st.selectbox("Style de réponse :", options_ton, index=index_ton)
    
    # Infos personnalisées
    infos_defaut = profil.get("infos_perso", "") if st.session_state.utilisateur else ""
    infos_perso = st.text_area(
        "Ce que Kora doit savoir sur vous :",
        value=infos_defaut,
        placeholder="Ex: Tutoie-moi, je fais des vidéos YouTube, j'aime les réponses structurées...",
        height=85
    )
    
    creativite = st.slider("Créativité de l'IA", 0.0, 1.0, 0.7, 0.1)
    
    # Sauvegarde automatique des préférences si connecté
    if st.session_state.utilisateur:
        if (langue_choisie != profil.get("langue") or 
            ton_choisi != profil.get("ton") or 
            infos_perso != profil.get("infos_perso")):
            users[st.session_state.utilisateur]["langue"] = langue_choisie
            users[st.session_state.utilisateur]["ton"] = ton_choisi
            users[st.session_state.utilisateur]["infos_perso"] = infos_perso
            sauvegarder_utilisateurs(users)

    st.divider()
    if st.button("🗑️ Nouvelle discussion", use_container_width=True):
        st.session_state.messages = []
        st.rerun()
        
    st.info("💡 Astuce : Tapez `/image` suivi d'une description pour générer une image.")

# --- EN-TÊTE PRINCIPAL ---
nom_affiche = f", {st.session_state.utilisateur}" if st.session_state.utilisateur else ""
st.markdown('<p class="main-title">Kora</p>', unsafe_allow_html=True)
st.markdown(f'<p class="subtitle">Que souhaitez-vous accomplir aujourd\'hui{nom_affiche} ?</p>', unsafe_allow_html=True)

# --- CONSTRUCTION DYNAMIQUE DU CERVEAU DE KORA ---
PROMPT_SYSTEME = f"""
Tu es Kora. Tu parles de manière fluide, naturelle et pertinente, comme un assistant humain très compétent.
N'utilise jamais de formules robotiques ("En tant qu'IA...", "Voici la réponse à votre demande...", "Bien sûr !"). Va droit au but.

LANGUE OBLIGATOIRE POUR TES RÉPONSES : {langue_choisie}
STYLE DEMANDÉ PAR L'UTILISATEUR : {ton_choisi}
INFORMATIONS SUR L'UTILISATEUR : {infos_perso if infos_perso else "Aucune information particulière."}

Adapte-toi automatiquement à ce que l'utilisateur envoie :
- Description d'un objet -> Rédige une annonce claire, honnête et attractive pour Vinted ou Leboncoin.
- Cours ou texte -> Crée une fiche de synthèse structurée suivie de 3 questions rapides pour tester ses connaissances.
- CV ou candidature -> Reformule le texte avec un ton percutant.
- Idée de vidéo ou demande de montage -> Agis comme un monteur vidéo pro : écris le script rythmé et fournis un plan de montage détaillé (timecodes, plans visuels, transitions, effets sonores, musique et sous-titres dynamiques pour CapCut/Premiere).
- Demande d'image sans la commande /image -> Propose un prompt visuel détaillé et rappelle à l'utilisateur qu'il peut taper "/image" suivi de sa description pour la générer directement ici.
- Question générale -> Réponds de façon utile et bien structurée.
"""

# Initialisation ou mise à jour du prompt système
if "messages" not in st.session_state or len(st.session_state.messages) == 0:
    st.session_state.messages = [{"role": "system", "content": PROMPT_SYSTEME}]
else:
    st.session_state.messages[0]["content"] = PROMPT_SYSTEME

# --- AFFICHAGE DE LA CONVERSATION ---
for message in st.session_state.messages:
    if message["role"] != "system":
        avatar_icon = "👤" if message["role"] == "user" else "🔹"
        with st.chat_message(message["role"], avatar=avatar_icon):
            if message.get("type") == "image":
                st.image(message["content"], caption=message.get("caption", ""))
            else:
                st.markdown(message["content"])

# --- ZONE DE SAISIE ---
if prompt := st.chat_input("Écrivez votre message ou /image..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user", avatar="👤"):
        st.markdown(prompt)

    with st.chat_message("assistant", avatar="🔹"):
        # Mode Génération d'Image
        if prompt.lower().startswith("/image"):
            description = prompt[6:].strip()
            if not description:
                msg = "Précisez ce que vous voulez dessiner après `/image` (ex : `/image un paysage futuriste la nuit`)."
                st.markdown(msg)
                st.session_state.messages.append({"role": "assistant", "content": msg})
            else:
                with st.spinner("Création de l'image en cours..."):
                    prompt_encode = urllib.parse.quote(description)
                    url_image = f"https://image.pollinations.ai/prompt/{prompt_encode}?nologo=true"
                    st.image(url_image, caption=description)
                    st.session_state.messages.append({
                        "role": "assistant",
                        "type": "image",
                        "content": url_image,
                        "caption": description
                    })
                    
        # Mode Discussion / Montage / Rédaction
        else:
            with st.spinner("Rédaction en cours..."):
                try:
                    historique_texte = []
                    for m in st.session_state.messages:
                        if m.get("type") != "image":
                            historique_texte.append({"role": m["role"], "content": m["content"]})

                    response = client.chat.completions.create(
                        model="openrouter/free",
                        messages=historique_texte,
                        temperature=creativite
                    )
                    reponse_ia = response.choices[0].message.content
                    st.markdown(reponse_ia)
                    st.session_state.messages.append({"role": "assistant", "content": reponse_ia})
                except Exception as e:
                    st.error(f"Impossible de joindre le serveur : {e}")
