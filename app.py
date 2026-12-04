import urllib.parse
import streamlit as st
from openai import OpenAI

# Configuration de la page
st.set_page_config(page_title="Kora", page_icon="🔹", layout="centered")

# Design CSS personnalisé pour un rendu pro et épuré
st.markdown(
    """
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
""",
    unsafe_allow_html=True,
)

# Récupération sécurisée de la clé API
API_KEY = st.secrets["OPENROUTER_API_KEY"]

# Adresse complète d'OpenRouter (avec /api/v1)
URL_API = "https://openrouter.ai" + "/api/v1"

client = OpenAI(
    base_url=URL_API,
    api_key=API_KEY,
)

# Menu latéral sobre
with st.sidebar:
    st.markdown("### Kora")
    if st.button("Nouvelle discussion", use_container_width=True):
        st.session_state.messages = []
        st.rerun()
    st.divider()
    st.caption(
        "Kora s'adapte à vos besoins : rédaction, révisions, montage vidéo et"
        " création d'images."
    )
    st.info("💡 Astuce : Tapez `/image` suivi d'une description pour générer une image.")

# En-tête épuré
st.markdown('<p class="main-title">Kora</p>', unsafe_allow_html=True)
st.markdown(
    '<p class="subtitle">Que souhaitez-vous accomplir aujourd\'hui ?</p>',
    unsafe_allow_html=True,
)

# Le cerveau naturel et polyvalent de Kora
PROMPT_SYSTEME = """
Tu es Kora. Tu parles de manière fluide, directe, naturelle et professionnelle, comme un assistant humain très compétent.
N'utilise jamais de formules robotiques ("En tant qu'IA...", "Voici la réponse à votre demande...", "Bien sûr !"). Va droit au but.
Adapte-toi automatiquement à ce que l'utilisateur envoie :
- Description d'un objet -> Rédige une annonce claire, honnête et attractive pour Vinted ou Leboncoin.
- Cours ou texte -> Crée une fiche de synthèse structurée suivie de 3 questions rapides pour tester ses connaissances.
- CV ou candidature -> Reformule le texte avec un ton professionnel et percutant.
- Idée de vidéo ou demande de montage -> Agis comme un monteur vidéo pro : écris le script rythmé et fournis un plan de montage détaillé (timecodes, plans visuels, transitions, effets sonores, musique et sous-titres dynamiques pour CapCut/Premiere).
- Demande d'image sans la commande /image -> Propose un prompt visuel très détaillé en anglais et rappelle à l'utilisateur qu'il peut taper "/image" suivi de sa description pour la générer directement ici.
- Question générale -> Réponds de façon concise, utile et bien structurée.
"""

# Initialisation de la mémoire
if "messages" not in st.session_state or len(st.session_state.messages) == 0:
    st.session_state.messages = [{"role": "system", "content": PROMPT_SYSTEME}]

# Affichage des messages (texte et images)
for message in st.session_state.messages:
    if message["role"] != "system":
        avatar_icon = "👤" if message["role"] == "user" else "🔹"
        with st.chat_message(message["role"], avatar=avatar_icon):
            if message.get("type") == "image":
                st.image(message["content"], caption=message.get("caption", ""))
            else:
                st.markdown(message["content"])

# Barre de saisie en bas
if prompt := st.chat_input("Écrivez votre message ou /image..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user", avatar="👤"):
        st.markdown(prompt)

    with st.chat_message("assistant", avatar="🔹"):
        # Mode Génération d'Image
        if prompt.lower().startswith("/image"):
            description = prompt[6:].strip()
            if not description:
                msg = (
                    "Précisez ce que vous voulez dessiner après `/image` (ex :"
                    " `/image un paysage futuriste la nuit`)."
                )
                st.markdown(msg)
                st.session_state.messages.append(
                    {"role": "assistant", "content": msg}
                )
            else:
                with st.spinner("Création de l'image en cours..."):
                    prompt_encode = urllib.parse.quote(description)
                    url_image = f"https://pollinations.ai{prompt_encode}?nologo=true"
                    st.image(url_image, caption=description)
                    st.session_state.messages.append({
                        "role": "assistant",
                        "type": "image",
                        "content": url_image,
                        "caption": description,
                    })

        # Mode Discussion / Montage / Rédaction
        else:
            with st.spinner("Rédaction en cours..."):
                try:
                    # On filtre uniquement les messages texte pour l'API OpenRouter
                    historique_texte = [
                        {"role": m["role"], "content": m["content"]}
                        for m in st.session_state.messages
                        if m.get("type") != "image"
                    ]
                    response = client.chat.completions.create(
                        model="meta-llama/llama-3.3-70b-instruct:free",
                        messages=historique_texte,
                    )
                    reponse_ia = response.choices[0].message.content
                    st.markdown(reponse_ia)
                    st.session_state.messages.append(
                        {"role": "assistant", "content": reponse_ia}
                    )
                except Exception as e:
                    st.error(f"Impossible de joindre le serveur : {e}")
