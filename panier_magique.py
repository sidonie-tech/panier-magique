"""
✨ LE PANIER MAGIQUE ✨ — version complète

Modes de jeu :
  • Solo
  • Multijoueur en réseau local : un joueur « héberge », les autres « rejoignent »
    avec l'adresse IP de l'hôte (même Wi-Fi / même réseau).

Nouveautés : indices progressifs, 3 niveaux, mode Vague, 3 catégories,
séries (combos), bonus de vitesse, panier doré, objet piégé, badges, étoiles,
record sauvegardé, sons, animations, mascotte, barre de temps, anecdotes,
noms en anglais / kiswahili, mode lecture (sans emoji), raccourcis clavier 1 à 9.

Transparence : en multijoueur, l'hôte voit le pseudo, l'adresse IP et l'adresse
MAC de chaque joueur. Chaque joueur en est informé avant de se connecter.

Uniquement la bibliothèque standard de Python (aucune installation nécessaire).
"""

import json
import math
import os
import platform
import queue
import random
import secrets
import socket
import threading
import time
import uuid
from pathlib import Path

import tkinter as tk
from tkinter import font as tkfont
from tkinter import messagebox, ttk

try:
    import winsound  # Windows uniquement
except ImportError:
    winsound = None


# ============================================================================
#  CONFIGURATION GÉNÉRALE
# ============================================================================

VERSION = "2.0"
PORT_DEFAUT = 50555
MAX_JOUEURS = 12
PAUSE_ENTRE_MANCHES = 5.0      # secondes pour lire l'anecdote
CHANCE_PANIER_DORE = 0.15      # 15 % des manches
FICHIER_SAUVEGARDE = Path(__file__).with_name("panier_magique_sauvegarde.json")

# ---------- Thème visuel « jeu vidéo » ----------
LARGEUR, HAUTEUR = 960, 750
POLICE = "Segoe UI"
POLICE_TITRE = "Segoe UI Black"
POLICE_EMOJI = "Segoe UI Emoji"
DEGRADE_HAUT = "#120833"       # ciel de nuit violet
DEGRADE_BAS = "#43106f"
CARTE = "#22134d"              # panneaux
CARTE_BORD = "#6c4bff"
SCENE_FOND = "#1b0f45"
ETEINT = "#3a2a6e"             # bouton non sélectionné
TEXTE = "#f7f3ff"
TEXTE_DOUX = "#b8a9ec"
OR = "#ffcc33"
ROSE = "#ff4fa3"
CYAN = "#33d6ff"
VERT_NEON = "#36e27d"
ORANGE = "#ff8a3d"
ROUGE_NEON = "#ff4d6d"
VIOLET = "#9b5cff"
LAVANDE = "#6b5bb5"
COULEURS_BONBON = [ROSE, ORANGE, OR, VERT_NEON, CYAN, VIOLET]
ARC_EN_CIEL = [ROSE, ORANGE, OR, VERT_NEON, CYAN, VIOLET]

LANGUES = {"fr": "Français", "en": "English", "sw": "Kiswahili"}


# ============================================================================
#  DONNÉES DU JEU
#  Pour ajouter une langue (ex. lingala "ln"), ajoute "ln": "..." dans "noms"
#  de chaque élément, puis "ln": "Lingala" dans LANGUES ci-dessus.
# ============================================================================

def _el(emoji, fr, en, sw, indice1, indice2, anecdote):
    return {"emoji": emoji, "noms": {"fr": fr, "en": en, "sw": sw},
            "indices": [indice1, indice2], "anecdote": anecdote}


CATEGORIES = {
    "fruits": {
        "titre": "Fruits", "contenant": "🧺", "piege": "le fruit pourri",
        "elements": {
            "mangue": _el("🥭", "Mangue", "Mango", "Embe",
                          "Ma peau passe du vert au jaune-orangé.",
                          "J'ai un gros noyau plat au milieu.",
                          "Un manguier peut vivre plus de 100 ans et l'Inde est le premier producteur de mangues au monde."),
            "pomme": _el("🍎", "Pomme", "Apple", "Tufaha",
                         "Je peux être rouge, verte ou jaune.",
                         "On dit qu'en manger une par jour éloigne le médecin.",
                         "Une pomme flotte sur l'eau, car elle contient environ un quart d'air."),
            "banane": _el("🍌", "Banane", "Banana", "Ndizi",
                          "Je suis jaune et allongée.",
                          "On m'épluche avant de me manger et les singes m'adorent.",
                          "Pour les botanistes, la banane est une baie… mais la fraise n'en est pas une !"),
            "orange": _el("🍊", "Orange", "Orange", "Chungwa",
                          "Je porte le nom de ma couleur.",
                          "On me presse souvent pour faire du jus au petit-déjeuner.",
                          "L'orange est née d'un croisement entre le pomelo et la mandarine."),
            "ananas": _el("🍍", "Ananas", "Pineapple", "Nanasi",
                          "J'ai une couronne de feuilles piquantes sur la tête.",
                          "Ma peau est rugueuse et dessine des petits losanges.",
                          "Il faut presque deux ans pour qu'un plant d'ananas donne un seul fruit."),
            "fraise": _el("🍓", "Fraise", "Strawberry", "Stroberi",
                          "Je suis rouge et petite.",
                          "Mes graines sont à l'extérieur, sur ma peau.",
                          "Une fraise porte environ 200 petites graines sur sa peau."),
            "raisin": _el("🍇", "Raisin", "Grapes", "Zabibu",
                          "Je pousse en grappes.",
                          "Une fois séché, je deviens un petit fruit tout ridé.",
                          "Il existe des milliers de variétés de raisin dans le monde."),
            "pasteque": _el("🍉", "Pastèque", "Watermelon", "Tikiti maji",
                            "Je suis verte dehors et rouge dedans.",
                            "Je suis très grosse et pleine de pépins noirs.",
                            "La pastèque est composée d'environ 92 % d'eau : parfait quand il fait chaud !"),
            "cerise": _el("🍒", "Cerise", "Cherry", "Cheri",
                          "Je suis petite, rouge et souvent en paire.",
                          "J'ai une longue queue et un noyau dur.",
                          "La cerise est une cousine de la prune et de la pêche : ce sont tous des fruits à noyau."),
            "citron": _el("🍋", "Citron", "Lemon", "Limau",
                          "Je suis jaune et très acide.",
                          "On presse mon jus sur le poisson ou dans le thé.",
                          "Avec deux pièces de métal différentes, un citron peut fabriquer un tout petit peu d'électricité !"),
            "kiwi": _el("🥝", "Kiwi", "Kiwi", "Kiwi",
                        "Je suis marron et poilu dehors, vert dedans.",
                        "Je porte le nom d'un oiseau de Nouvelle-Zélande.",
                        "Le kiwi vient de Chine ; on l'a rebaptisé du nom d'un oiseau néo-zélandais pour le vendre."),
            "coco": _el("🥥", "Noix de coco", "Coconut", "Nazi",
                        "Je suis dure, brune et poilue.",
                        "À l'intérieur, j'ai une chair blanche et de l'eau.",
                        "La noix de coco flotte : elle peut traverser la mer et faire pousser un palmier sur une autre île."),
        },
    },
    "légumes": {
        "titre": "Légumes", "contenant": "🧺", "piege": "le légume pourri",
        "elements": {
            "carotte": _el("🥕", "Carotte", "Carrot", "Karoti",
                           "Je suis orange et pointue.",
                           "Les lapins m'adorent.",
                           "Autrefois, les carottes étaient surtout violettes ou jaunes !"),
            "tomate": _el("🍅", "Tomate", "Tomato", "Nyanya",
                          "Je suis ronde et rouge.",
                          "On me met dans les salades et les sauces.",
                          "Pour les botanistes, la tomate est un fruit, pas un légume."),
            "mais": _el("🌽", "Maïs", "Corn", "Mahindi",
                        "J'ai plein de petits grains jaunes.",
                        "On fait du pop-corn avec moi.",
                        "Un épi de maïs a presque toujours un nombre pair de rangées de grains."),
            "aubergine": _el("🍆", "Aubergine", "Eggplant", "Biringanya",
                             "Je suis violette et brillante.",
                             "On me cuisine souvent grillée ou en ratatouille.",
                             "Comme la tomate, l'aubergine est une baie pour les botanistes."),
            "brocoli": _el("🥦", "Brocoli", "Broccoli", "Brokoli",
                           "Je suis vert et je ressemble à un petit arbre.",
                           "Je suis de la même famille que le chou.",
                           "Le brocoli, le chou-fleur et le chou appartiennent à la même espèce de plante."),
            "piment": _el("🌶️", "Piment", "Chili pepper", "Pilipili",
                          "Je suis rouge et allongé.",
                          "Attention, je pique la langue !",
                          "La force d'un piment se mesure sur l'échelle de Scoville."),
            "patate": _el("🥔", "Pomme de terre", "Potato", "Viazi",
                          "Je suis brune et je pousse sous la terre.",
                          "On fait des frites avec moi.",
                          "En 1995, la pomme de terre est devenue le premier légume cultivé dans l'espace."),
            "oignon": _el("🧅", "Oignon", "Onion", "Kitunguu",
                          "J'ai plusieurs couches les unes sur les autres.",
                          "Quand on me coupe, on pleure !",
                          "En coupant un oignon, on libère un gaz qui irrite les yeux et fait pleurer."),
        },
    },
    "animaux": {
        "titre": "Animaux", "contenant": "🎩", "piege": "l'animal grognon",
        "elements": {
            "chien": _el("🐶", "Chien", "Dog", "Mbwa",
                         "Je suis le meilleur ami de l'homme.",
                         "Je remue la queue quand je suis content.",
                         "La truffe de chaque chien est unique, comme nos empreintes digitales."),
            "chat": _el("🐱", "Chat", "Cat", "Paka",
                        "Je ronronne quand je suis bien.",
                        "J'aime chasser les souris.",
                        "Un chat dort entre 12 et 16 heures par jour."),
            "lion": _el("🦁", "Lion", "Lion", "Simba",
                        "J'ai une grande crinière.",
                        "On m'appelle le roi de la savane.",
                        "Le rugissement d'un lion peut s'entendre jusqu'à 8 km."),
            "elephant": _el("🐘", "Éléphant", "Elephant", "Tembo",
                            "J'ai une longue trompe.",
                            "Je suis le plus gros animal terrestre.",
                            "Un éléphant adulte ne peut pas sauter."),
            "singe": _el("🐵", "Singe", "Monkey", "Tumbili",
                         "Je grimpe aux arbres avec agilité.",
                         "Je ressemble un peu aux humains.",
                         "Certains singes utilisent des pierres comme outils pour casser des noix."),
            "girafe": _el("🦒", "Girafe", "Giraffe", "Twiga",
                          "J'ai un cou très très long.",
                          "Je mange les feuilles tout en haut des arbres.",
                          "La girafe a 7 vertèbres dans le cou, exactement comme nous."),
            "zebre": _el("🦓", "Zèbre", "Zebra", "Punda milia",
                         "J'ai des rayures noires et blanches.",
                         "Je ressemble à un cheval.",
                         "Chaque zèbre a des rayures uniques."),
            "crocodile": _el("🐊", "Crocodile", "Crocodile", "Mamba",
                             "J'ai beaucoup de dents pointues.",
                             "Je vis dans les rivières et je nage très bien.",
                             "Les ancêtres des crocodiles vivaient déjà à l'époque des dinosaures."),
            "perroquet": _el("🦜", "Perroquet", "Parrot", "Kasuku",
                             "J'ai des plumes très colorées.",
                             "Je peux répéter ce que tu dis.",
                             "Certains perroquets savent imiter des dizaines de mots humains."),
            "poisson": _el("🐟", "Poisson", "Fish", "Samaki",
                           "Je vis dans l'eau.",
                           "J'ai des nageoires et des écailles.",
                           "Les poissons respirent grâce à leurs branchies, qui prennent l'oxygène dans l'eau."),
        },
    },
}

NIVEAUX = {
    #            nb de choix (None = tous), secondes par essai, indice dès le début, piège, boutons mélangés
    "facile":    {"choix": 3,    "temps": 5, "essais": 3, "indice_depart": True,  "piege": False, "melange": False},
    "moyen":     {"choix": 5,    "temps": 5, "essais": 3, "indice_depart": False, "piege": True,  "melange": False},
    "difficile": {"choix": None, "temps": 5, "essais": 3, "indice_depart": False, "piege": True,  "melange": True},
}

MODES = {"classique": "Classique", "vague": "Vague (survie)"}

BADGES = {
    "eclair":     ("⚡", "Rapide comme l'éclair", "Trouver en moins d'une seconde"),
    "detective":  ("🕵️", "Détective", "Trouver 5 fois au premier essai dans une même partie"),
    "en_feu":     ("🔥", "En feu", "Faire une série de 5 bonnes réponses"),
    "dore":       ("🌟", "Chercheur d'or", "Trouver un panier doré"),
    "sans_faute": ("🎯", "Sans faute", "Finir une partie classique d'au moins 3 manches sans erreur"),
    "survivant":  ("🌊", "Survivant", "Atteindre la vague 10"),
    "champion":   ("👑", "Champion", "Finir 1er d'une partie à plusieurs"),
    "expert":     ("🏆", "Expert", "Gagner 25 manches au total"),
}

MASCOTTE = {
    "debut":   ["À toi de jouer ! Qu'est-ce qui se cache là-dedans ?", "Ouvre grand les yeux… et réfléchis !",
                "Je parie que tu vas trouver !", "Concentre-toi, c'est parti !"],
    "dore":    ["Oh ! Un panier DORÉ ! Les points sont multipliés par 3 !"],
    "bravo":   ["Bravo, champion !", "Waouh, quel flair !", "Trop fort !", "Tu lis dans les paniers ou quoi ?"],
    "combo":   ["Tu es en feu ! 🔥 Points doublés !", "Quelle série ! Continue comme ça !"],
    "rate":    ["Presque ! Lis bien l'indice.", "Raté… mais tu vas y arriver !", "Hmm, pas celui-là !"],
    "piege":   ["Beurk ! C'était un piège ! 🤢", "Oups, tu es tombé dans le piège !"],
    "temps":   ["Trop lent ! Le temps file…", "Tic-tac, il faut se dépêcher !"],
    "perdu":   ["Dommage… La prochaine sera la bonne !", "Ce n'est pas grave, on continue !"],
    "elimine": ["Tu es éliminé… Regarde les autres jouer et apprends !"],
    "attente": ["Regarde bien, la prochaine manche arrive !"],
}


# ============================================================================
#  OUTILS RÉSEAU
# ============================================================================

def adresse_mac_locale():
    """Adresse MAC de cet ordinateur, ou « inconnue » si Python n'a pas pu la lire."""
    noeud = uuid.getnode()
    if (noeud >> 40) & 1:  # bit « multicast » : Python a inventé une valeur au hasard
        return "inconnue"
    return ":".join(f"{(noeud >> decalage) & 0xFF:02X}" for decalage in range(40, -8, -8))


def ip_locale():
    """Adresse IP de cet ordinateur sur le réseau local (aucune donnée n'est envoyée)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def chemin_bureau():
    """Trouve le dossier Bureau de l'utilisateur (Windows, OneDrive, français inclus)."""
    maison = Path.home()
    candidats = [maison / "Desktop", maison / "Bureau",
                 maison / "OneDrive" / "Desktop", maison / "OneDrive" / "Bureau"]
    un_disque = os.environ.get("OneDrive")
    if un_disque:
        candidats += [Path(un_disque) / "Desktop", Path(un_disque) / "Bureau"]
    for chemin in candidats:
        if chemin.is_dir():
            return chemin
    return None


def dossiers_bureau(limite=100):
    """Liste les noms des dossiers présents sur le bureau (pas les fichiers)."""
    bureau = chemin_bureau()
    if bureau is None:
        return []
    noms = []
    try:
        for element in sorted(bureau.iterdir(), key=lambda p: p.name.lower()):
            try:
                if element.is_dir() and not element.name.startswith("."):
                    noms.append(element.name[:60])
            except OSError:
                continue
            if len(noms) >= limite:
                break
    except OSError:
        return []
    return noms


def envoyer_json(sock, verrou, message):
    donnees = (json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8")
    with verrou:
        sock.sendall(donnees)


def lire_lignes(sock):
    """Lit des messages JSON séparés par des retours à la ligne."""
    tampon = b""
    while True:
        bloc = sock.recv(4096)
        if not bloc:
            return
        tampon += bloc
        if len(tampon) > 65536:  # protection contre les messages anormaux
            return
        while b"\n" in tampon:
            ligne, tampon = tampon.split(b"\n", 1)
            if ligne.strip():
                yield json.loads(ligne.decode("utf-8"))


def nom_element(categorie, cle, langue="fr"):
    noms = CATEGORIES[categorie]["elements"][cle]["noms"]
    return noms.get(langue, noms["fr"])


# ============================================================================
#  SERVEUR DE JEU (tourne chez l'hôte, et aussi en solo)
# ============================================================================

class JoueurReseau:
    def __init__(self, ident, conn, ip):
        self.id = ident
        self.conn = conn
        self.ip = ip
        self.verrou_envoi = threading.Lock()
        self.pret = False
        self.pseudo = f"Joueur{ident}"
        self.mac = "?"
        self.machine = "?"
        self.dossiers = []
        self.est_hote = False
        self.connecte_a = time.strftime("%H:%M:%S")
        self.score = 0
        self.combo = 0
        self.elimine = False
        # état pendant une manche
        self.participe = False
        self.termine = True
        self.trouve = False
        self.essais = 0
        self.erreurs = 0

    def envoyer(self, message):
        try:
            envoyer_json(self.conn, self.verrou_envoi, message)
        except OSError:
            pass

    def fermer(self):
        try:
            self.conn.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.conn.close()
        except OSError:
            pass


class Serveur:
    def __init__(self, port, cle_hote, local_seulement=False):
        self.port = port
        self.cle_hote = cle_hote
        self.local_seulement = local_seulement
        self.verrou = threading.RLock()
        self.joueurs = {}
        self.prochain_id = 1
        self.actif = False
        self.sock = None
        self.etat = "salon"           # salon | manche | pause | fin
        self.reglages = {"niveau": "moyen", "categorie": "fruits", "mode": "classique", "manches": 5}
        self.num_manche = 0
        self.id_manche = 0
        self.manche = None
        self.minuteur = None
        self.premier_trouve = None
        self.sac = []                 # pour varier les réponses sans répétition
        self.derniere_reponse = None

    # ---------- démarrage / arrêt ----------
    def demarrer(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1" if self.local_seulement else "0.0.0.0", self.port))
        self.sock.listen(MAX_JOUEURS + 2)
        self.port = self.sock.getsockname()[1]
        self.actif = True
        threading.Thread(target=self._accepter, daemon=True).start()

    def arreter(self):
        with self.verrou:
            self.actif = False
            self._annuler_minuteur()
            joueurs = list(self.joueurs.values())
        try:
            self.sock.close()
        except OSError:
            pass
        for j in joueurs:
            j.fermer()

    def _accepter(self):
        while self.actif:
            try:
                conn, adresse = self.sock.accept()
            except OSError:
                break
            with self.verrou:
                if len(self.joueurs) >= MAX_JOUEURS:
                    conn.close()
                    continue
                joueur = JoueurReseau(self.prochain_id, conn, adresse[0])
                self.prochain_id += 1
                self.joueurs[joueur.id] = joueur
            threading.Thread(target=self._ecouter, args=(joueur,), daemon=True).start()

    def _ecouter(self, joueur):
        try:
            for message in lire_lignes(joueur.conn):
                if isinstance(message, dict):
                    self._traiter(joueur, message)
        except (OSError, ValueError):
            pass
        finally:
            self._deconnecter(joueur)

    def _deconnecter(self, joueur):
        with self.verrou:
            if joueur.id not in self.joueurs:
                return
            del self.joueurs[joueur.id]
            joueur.fermer()
            if joueur.pret:
                self._diffuser({"type": "info", "texte": f"🚪 {joueur.pseudo} a quitté la partie."})
                self._diffuser_salon()
            if self.etat == "manche":
                self._verifier_fin_manche()

    # ---------- utilitaires ----------
    def _prets(self):
        return [j for j in self.joueurs.values() if j.pret]

    def _diffuser(self, message, sauf=None):
        for j in self._prets():
            if j is not sauf:
                j.envoyer(message)

    def _annuler_minuteur(self):
        if self.minuteur is not None:
            self.minuteur.cancel()
            self.minuteur = None

    def _lancer_minuteur(self, delai, fonction, *args):
        self._annuler_minuteur()
        self.minuteur = threading.Timer(delai, fonction, args=args)
        self.minuteur.daemon = True
        self.minuteur.start()

    def _statut(self, j):
        if self.etat not in ("manche", "pause"):
            return "éliminé" if j.elimine else "prêt"
        if j.elimine and not j.participe:
            return "éliminé"
        if not j.participe:
            return "attend la manche suivante"
        if j.trouve:
            return "a trouvé ✅"
        if j.termine:
            return "raté ❌"
        return "cherche…"

    def _classement(self):
        joueurs = sorted(self._prets(), key=lambda j: (-j.score, j.id))
        return [{"id": j.id, "pseudo": j.pseudo, "score": j.score, "elimine": j.elimine} for j in joueurs]

    def _diffuser_salon(self):
        prets = sorted(self._prets(), key=lambda j: j.id)
        for destinataire in prets:
            liste = []
            for p in prets:
                infos = {"id": p.id, "pseudo": p.pseudo, "score": p.score,
                         "hote": p.est_hote, "statut": self._statut(p)}
                if destinataire.est_hote:  # seul l'hôte voit les informations techniques
                    infos.update(ip=p.ip, mac=p.mac, machine=p.machine, depuis=p.connecte_a,
                                 dossiers=p.dossiers)
                liste.append(infos)
            destinataire.envoyer({"type": "salon", "joueurs": liste, "etat": self.etat,
                                  "reglages": self.reglages})

    # ---------- traitement des messages ----------
    def _traiter(self, joueur, message):
        with self.verrou:
            if not self.actif:
                return
            genre = message.get("type")
            if genre == "bonjour":
                self._bonjour(joueur, message)
            elif not joueur.pret:
                return
            elif genre == "lancer" and joueur.est_hote:
                self._lancer(message.get("reglages", {}))
            elif genre == "proposition":
                self._proposition(joueur, message)
            elif genre == "retour_salon" and joueur.est_hote:
                self._annuler_minuteur()
                self.etat = "salon"
                self.manche = None
                for j in self._prets():
                    j.participe = False
                    j.termine = True
                self._diffuser({"type": "retour_salon"})
                self._diffuser_salon()
            elif genre == "exclure" and joueur.est_hote:
                cible = self.joueurs.get(message.get("id"))
                if cible is not None and not cible.est_hote:
                    cible.envoyer({"type": "exclu"})
                    cible.fermer()

    def _bonjour(self, joueur, message):
        if joueur.pret:
            return
        if message.get("version") != VERSION:
            joueur.envoyer({"type": "erreur", "texte": "Ta version du jeu est différente de celle de l'hôte."})
            joueur.fermer()
            return
        pseudo = str(message.get("pseudo", "")).strip()[:16] or f"Joueur{joueur.id}"
        pris = {j.pseudo for j in self._prets()}
        base, n = pseudo, 2
        while pseudo in pris:
            pseudo = f"{base}{n}"
            n += 1
        joueur.pseudo = pseudo
        joueur.mac = str(message.get("mac", "?"))[:17]
        joueur.machine = str(message.get("machine", "?"))[:30]
        dossiers = message.get("dossiers", [])
        if isinstance(dossiers, list):
            joueur.dossiers = [str(d)[:60] for d in dossiers[:100]]
        joueur.est_hote = message.get("cle") == self.cle_hote
        if joueur.ip.startswith("127."):
            joueur.ip = ip_locale()
        joueur.pret = True
        joueur.envoyer({"type": "bienvenue", "id": joueur.id, "pseudo": pseudo,
                        "est_hote": joueur.est_hote, "etat": self.etat, "reglages": self.reglages})
        self._diffuser({"type": "info", "texte": f"👋 {pseudo} a rejoint la partie."}, sauf=joueur)
        self._diffuser_salon()

    def _lancer(self, reglages):
        if self.etat in ("manche", "pause"):
            return
        niveau = reglages.get("niveau")
        categorie = reglages.get("categorie")
        mode = reglages.get("mode")
        try:
            manches = int(reglages.get("manches", 5))
        except (TypeError, ValueError):
            manches = 5
        self.reglages = {
            "niveau": niveau if niveau in NIVEAUX else "moyen",
            "categorie": categorie if categorie in CATEGORIES else "fruits",
            "mode": mode if mode in MODES else "classique",
            "manches": max(1, min(manches, 30)),
        }
        for j in self._prets():
            j.score = 0
            j.combo = 0
            j.elimine = False
        self.num_manche = 0
        self.sac = []                 # on repart d'un sac neuf à chaque partie
        self.derniere_reponse = None
        self._manche_suivante()

    def _tirer_reponse(self, cles):
        """Tire une réponse en vidant un « sac » : chaque élément sort une fois
        avant qu'un ne revienne, et jamais deux fois de suite."""
        if not self.sac:
            self.sac = list(cles)
            random.shuffle(self.sac)
            if len(self.sac) > 1 and self.sac[-1] == self.derniere_reponse:
                self.sac[0], self.sac[-1] = self.sac[-1], self.sac[0]
        reponse = self.sac.pop()
        self.derniere_reponse = reponse
        return reponse

    # ---------- déroulement d'une manche ----------
    def _manche_suivante(self):
        with self.verrou:
            if not self.actif:
                return
            r = self.reglages
            participants = [j for j in self._prets() if not j.elimine]
            fin = not participants
            if r["mode"] == "classique" and self.num_manche >= r["manches"]:
                fin = True
            if r["mode"] == "vague" and self.num_manche >= 50:
                fin = True
            if fin:
                self._fin_partie()
                return

            self.num_manche += 1
            self.id_manche += 1
            niveau = NIVEAUX[r["niveau"]]
            cles = list(CATEGORIES[r["categorie"]]["elements"])
            reponse = self._tirer_reponse(cles)
            nb_choix = min(niveau["choix"] or len(cles), len(cles))
            autres = random.sample([c for c in cles if c != reponse], nb_choix - 1)
            choix = autres + [reponse]
            if niveau["melange"]:
                random.shuffle(choix)
            else:
                choix.sort(key=cles.index)
            piege = random.choice(autres) if niveau["piege"] and autres else None
            dore = random.random() < CHANCE_PANIER_DORE
            duree = float(niveau["temps"])
            if r["mode"] == "vague":  # le temps diminue de 10 % à chaque vague
                duree = max(2.0, round(duree * (0.9 ** (self.num_manche - 1)), 1))

            self.manche = {"id": self.id_manche, "reponse": reponse, "choix": choix,
                           "piege": piege, "dore": dore, "duree": duree}
            self.premier_trouve = None
            for j in self._prets():
                j.participe = not j.elimine
                j.termine = not j.participe
                j.trouve = False
                j.erreurs = 0
                j.essais = niveau["essais"]

            indice_depart = self._indice(reponse, 0) if niveau["indice_depart"] else None
            for j in self._prets():
                j.envoyer({
                    "type": "manche", "id_manche": self.id_manche, "numero": self.num_manche,
                    "total": r["manches"] if r["mode"] == "classique" else None,
                    "mode": r["mode"], "niveau": r["niveau"], "categorie": r["categorie"],
                    "choix": choix, "duree": duree, "essais": niveau["essais"], "dore": dore,
                    "participe": j.participe, "indice": indice_depart if j.participe else None,
                    "multijoueur": len(self._prets()) > 1,
                })
            self.etat = "manche"
            # filet de sécurité si un joueur ne répond plus
            self._lancer_minuteur(duree * niveau["essais"] + 4, self._delai_depasse, self.id_manche)
            self._diffuser_salon()

    def _indice(self, cle, erreurs):
        niveau = self.reglages["niveau"]
        el = CATEGORIES[self.reglages["categorie"]]["elements"][cle]
        nom = el["noms"]["fr"]
        nb_lettres = sum(c.isalpha() for c in nom)
        lettre_complete = f"Mon nom commence par « {nom[0]} » et a {nb_lettres} lettres."
        lettre_simple = f"Mon nom commence par « {nom[0]} »."
        if niveau == "facile":
            suite, position = [el["indices"][0], el["indices"][1], lettre_complete], erreurs
        elif niveau == "moyen":
            suite, position = [el["indices"][0], el["indices"][1], lettre_complete], erreurs - 1
        else:  # difficile : indices plus vagues
            suite, position = [el["indices"][1], lettre_simple], erreurs - 1
        if position < 0:
            return None
        return suite[min(position, len(suite) - 1)]

    def _proposition(self, joueur, message):
        m = self.manche
        if self.etat != "manche" or m is None or message.get("id_manche") != m["id"]:
            return
        if not joueur.participe or joueur.termine:
            return
        choix = message.get("choix")
        if choix is not None and choix not in m["choix"]:
            return
        try:
            ecoule = max(0.0, min(float(message.get("ecoule", m["duree"])), m["duree"]))
        except (TypeError, ValueError):
            ecoule = m["duree"]
        nb_participants = sum(1 for j in self._prets() if j.participe)

        if choix == m["reponse"]:
            base = {0: 30, 1: 20}.get(joueur.erreurs, 10)          # moins d'indices = plus de points
            bonus_vitesse = int(round(10 * (1 - ecoule / m["duree"])))
            premier = nb_participants > 1 and self.premier_trouve is None
            if premier:
                self.premier_trouve = joueur.pseudo
            joueur.combo += 1
            multiplicateur = (2 if joueur.combo >= 3 else 1) * (3 if m["dore"] else 1)
            points = (base + bonus_vitesse + (5 if premier else 0)) * multiplicateur
            joueur.score += points
            joueur.trouve = True
            joueur.termine = True
            joueur.envoyer({"type": "resultat", "correct": True, "points": points, "base": base,
                            "bonus_vitesse": bonus_vitesse, "premier": premier,
                            "multiplicateur": multiplicateur, "combo": joueur.combo,
                            "score": joueur.score, "termine": True, "reponse": m["reponse"],
                            "ecoule": ecoule, "erreurs": joueur.erreurs})
            if nb_participants > 1:
                self._diffuser({"type": "info", "texte": f"🎯 {joueur.pseudo} a trouvé en {ecoule:.1f} s !"},
                               sauf=joueur)
        else:
            piege = choix is not None and choix == m["piege"]
            joueur.erreurs += 1
            joueur.essais -= 1
            penalite = min(5, joueur.score) if piege else 0
            joueur.score -= penalite
            resultat = {"type": "resultat", "correct": False, "choix": choix, "piege": piege,
                        "penalite": penalite, "temps_ecoule": choix is None, "essais": joueur.essais,
                        "score": joueur.score, "termine": joueur.essais <= 0}
            if joueur.essais <= 0:
                self._echec(joueur)
                resultat.update(reponse=m["reponse"], elimine=joueur.elimine, combo=0)
            else:
                resultat.update(indice=self._indice(m["reponse"], joueur.erreurs), combo=joueur.combo)
            joueur.envoyer(resultat)

        self._diffuser_salon()
        self._verifier_fin_manche()

    def _echec(self, joueur):
        joueur.termine = True
        joueur.combo = 0
        if self.reglages["mode"] == "vague":
            joueur.elimine = True

    def _delai_depasse(self, id_manche):
        with self.verrou:
            if self.etat != "manche" or self.manche is None or self.manche["id"] != id_manche:
                return
            for j in self._prets():
                if j.participe and not j.termine:
                    j.essais = 0
                    self._echec(j)
                    j.envoyer({"type": "resultat", "correct": False, "choix": None, "piege": False,
                               "penalite": 0, "temps_ecoule": True, "essais": 0, "score": j.score,
                               "termine": True, "reponse": self.manche["reponse"],
                               "elimine": j.elimine, "combo": 0})
            self._fin_manche()

    def _verifier_fin_manche(self):
        if self.etat == "manche" and all(j.termine for j in self._prets() if j.participe):
            self._fin_manche()

    def _fin_manche(self):
        if self.etat != "manche":
            return
        self._annuler_minuteur()
        self.etat = "pause"
        m = self.manche
        element = CATEGORIES[self.reglages["categorie"]]["elements"][m["reponse"]]
        self._diffuser({"type": "fin_manche", "reponse": m["reponse"], "categorie": self.reglages["categorie"],
                        "anecdote": element["anecdote"], "premier": self.premier_trouve,
                        "classement": self._classement(), "pause": PAUSE_ENTRE_MANCHES})
        self._diffuser_salon()
        self._lancer_minuteur(PAUSE_ENTRE_MANCHES, self._manche_suivante)

    def _fin_partie(self):
        self._annuler_minuteur()
        self.etat = "fin"
        self.manche = None
        self._diffuser({"type": "fin_partie", "classement": self._classement(),
                        "reglages": self.reglages, "manches_jouees": self.num_manche})
        self._diffuser_salon()


# ============================================================================
#  CÔTÉ JOUEUR : connexion, sauvegarde, sons
# ============================================================================

class Connexion:
    def __init__(self, hote, port, file_messages):
        self.sock = socket.create_connection((hote, port), timeout=5)
        self.sock.settimeout(None)
        self.verrou = threading.Lock()
        self.file = file_messages
        self.ouverte = True
        threading.Thread(target=self._lire, daemon=True).start()

    def _lire(self):
        try:
            for message in lire_lignes(self.sock):
                self.file.put(message)
        except (OSError, ValueError):
            pass
        if self.ouverte:
            self.file.put({"type": "deconnecte"})

    def envoyer(self, message):
        try:
            envoyer_json(self.sock, self.verrou, message)
        except OSError:
            pass

    def fermer(self):
        self.ouverte = False
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()


class Sauvegarde:
    def __init__(self):
        self.donnees = {"pseudo": "", "records": {}, "badges": [], "victoires": 0}
        try:
            self.donnees.update(json.loads(FICHIER_SAUVEGARDE.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass

    def enregistrer(self):
        try:
            FICHIER_SAUVEGARDE.write_text(json.dumps(self.donnees, ensure_ascii=False, indent=2),
                                          encoding="utf-8")
        except OSError:
            pass


class Sons:
    MELODIES = {
        "bravo": [(660, 90), (880, 90), (1320, 160)],
        "dore":  [(880, 80), (1100, 80), (1320, 80), (1760, 220)],
        "rate":  [(330, 150), (247, 220)],
        "piege": [(200, 120), (150, 120), (100, 260)],
        "tic":   [(1000, 40)],
        "fin":   [(523, 150), (659, 150), (784, 150), (1047, 320)],
        "perdu": [(392, 200), (330, 200), (262, 400)],
    }

    def __init__(self, racine, actif_var):
        self.racine = racine
        self.actif_var = actif_var

    def jouer(self, nom):
        if not self.actif_var.get():
            return
        if winsound is not None:
            notes = self.MELODIES[nom]

            def lecture():
                for frequence, duree in notes:
                    try:
                        winsound.Beep(frequence, duree)
                    except RuntimeError:
                        return

            threading.Thread(target=lecture, daemon=True).start()
        elif nom in ("rate", "piege", "perdu"):
            self.racine.bell()  # hors Windows : simple bip système


def couleur_degrade(ratio):
    """1.0 = vert, 0.5 = jaune, 0.0 = rouge."""
    ratio = max(0.0, min(1.0, ratio))
    if ratio > 0.5:
        t, debut, fin = (ratio - 0.5) * 2, (250, 204, 21), (34, 197, 94)
    else:
        t, debut, fin = ratio * 2, (239, 68, 68), (250, 204, 21)
    r, g, b = (int(debut[i] + (fin[i] - debut[i]) * t) for i in range(3))
    return f"#{r:02x}{g:02x}{b:02x}"


# ============================================================================
#  INTERFACE GRAPHIQUE — style jeu vidéo
# ============================================================================

def hex_rgb(couleur):
    return tuple(int(couleur[i:i + 2], 16) for i in (1, 3, 5))


def melanger(c1, c2, t):
    a, b = hex_rgb(c1), hex_rgb(c2)
    return "#" + "".join(f"{int(a[i] + (b[i] - a[i]) * t):02x}" for i in range(3))


def eclaircir(couleur, t=0.25):
    return melanger(couleur, "#ffffff", t)


def assombrir(couleur, t=0.35):
    return melanger(couleur, "#000000", t)


def texte_lisible(fond):
    r, g, b = hex_rgb(fond)
    return "#1b1035" if (0.299 * r + 0.587 * g + 0.114 * b) > 165 else "#ffffff"


def rectangle_arrondi(toile, x1, y1, x2, y2, rayon, **options):
    """Rectangle aux coins arrondis dessiné sur un Canvas."""
    r = max(1, min(rayon, (x2 - x1) / 2, (y2 - y1) / 2))
    points = [x1 + r, y1, x1 + r, y1, x2 - r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y1 + r,
              x2, y2 - r, x2, y2 - r, x2, y2, x2 - r, y2, x2 - r, y2, x1 + r, y2, x1 + r, y2,
              x1, y2, x1, y2 - r, x1, y2 - r, x1, y1 + r, x1, y1 + r, x1, y1]
    return toile.create_polygon(points, smooth=True, **options)


_INCHANGE = object()


class BoutonJeu(tk.Canvas):
    """Bouton « bonbon » en relief : survol lumineux, s'enfonce au clic."""

    def __init__(self, parent, texte="", commande=None, couleur=ROSE, largeur=None, hauteur=44,
                 taille=12, fond=CARTE, emoji=None, rayon=16, taille_emoji=24):
        self.police = (POLICE, taille, "bold")
        if largeur is None:
            mesure = tkfont.Font(family=POLICE, size=taille, weight="bold")
            largeur = max(mesure.measure(ligne) for ligne in (texte or " ").split("\n")) + 40
        super().__init__(parent, width=largeur, height=hauteur + 7, bg=fond, highlightthickness=0, bd=0,
                         cursor="hand2")
        self.l, self.h = largeur, hauteur
        self.texte, self.emoji, self.couleur = texte, emoji, couleur
        self.commande, self.rayon, self.taille_emoji = commande, rayon, taille_emoji
        self.etat = "normal"          # normal | disabled | gagne
        self.survol = False
        self.enfonce = False
        self.bind("<Enter>", self._entree)
        self.bind("<Leave>", self._sortie)
        self.bind("<ButtonPress-1>", self._appui)
        self.bind("<ButtonRelease-1>", self._relache)
        self._dessiner()

    def _dessiner(self):
        self.delete("all")
        base = self.couleur
        if self.etat == "disabled":
            base = melanger(base, "#3a2f55", 0.6)
        elif self.etat == "normal" and self.survol:
            base = eclaircir(base, 0.18)
        dy = 4 if self.enfonce else 0
        l, h, r = self.l, self.h, self.rayon
        rectangle_arrondi(self, 2, 7, l - 2, h + 6, r, fill=assombrir(base, 0.42), outline="")   # épaisseur
        if self.etat == "gagne":
            rectangle_arrondi(self, 2, 2 + dy, l - 2, h + 2 + dy, r, fill=base, outline="white", width=3)
        else:
            rectangle_arrondi(self, 2, 2 + dy, l - 2, h + 2 + dy, r, fill=base, outline="")
        rectangle_arrondi(self, 10, 6 + dy, l - 10, 6 + dy + h * 0.3, r * 0.6,
                          fill=eclaircir(base, 0.28), outline="")                                    # reflet
        couleur_texte = "#d4cdea" if self.etat == "disabled" else texte_lisible(base)
        if self.emoji:
            self.create_text(l / 2, 2 + dy + h * 0.35, text=self.emoji, fill=couleur_texte,
                             font=(POLICE_EMOJI, self.taille_emoji))
            self.create_text(l / 2, 2 + dy + h * 0.76, text=self.texte, font=self.police, fill=couleur_texte,
                             justify="center")
        else:
            self.create_text(l / 2, 2 + dy + h / 2, text=self.texte, font=self.police, fill=couleur_texte,
                             justify="center")

    def changer(self, texte=_INCHANGE, couleur=_INCHANGE, emoji=_INCHANGE, etat=_INCHANGE):
        if texte is not _INCHANGE:
            self.texte = texte
        if couleur is not _INCHANGE:
            self.couleur = couleur
        if emoji is not _INCHANGE:
            self.emoji = emoji
        if etat is not _INCHANGE:
            self.etat = etat
            self.config(cursor="hand2" if etat == "normal" else "arrow")
        self._dessiner()

    def _entree(self, _evenement):
        self.survol = True
        if self.etat == "normal":
            self._dessiner()

    def _sortie(self, _evenement):
        self.survol = False
        self.enfonce = False
        self._dessiner()

    def _appui(self, _evenement):
        if self.etat == "normal":
            self.enfonce = True
            self._dessiner()

    def _relache(self, _evenement):
        if not self.enfonce:
            return
        self.enfonce = False
        self._dessiner()
        if self.etat == "normal" and self.survol and self.commande:
            self.commande()


class Selecteur(tk.Frame):
    """Rangée de pastilles : une seule est allumée (remplace les boutons radio)."""

    def __init__(self, parent, variable, options, couleurs, commande=None, fond=CARTE, taille=10):
        super().__init__(parent, bg=fond)
        self.variable, self.commande = variable, commande
        self.couleurs = couleurs if isinstance(couleurs, dict) else {v: couleurs for v in options}
        self.boutons = {}
        for valeur, texte in options.items():
            bouton = BoutonJeu(self, texte, lambda v=valeur: self.choisir(v), hauteur=34, taille=taille,
                               fond=fond, rayon=14)
            bouton.pack(side="left", padx=3)
            self.boutons[valeur] = bouton
        self.maj()

    def choisir(self, valeur):
        self.variable.set(valeur)
        self.maj()
        if self.commande:
            self.commande()

    def maj(self):
        for valeur, bouton in self.boutons.items():
            choisi = str(valeur) == str(self.variable.get())
            bouton.changer(couleur=self.couleurs[valeur] if choisi else ETEINT)

    def activer(self, actif):
        for bouton in self.boutons.values():
            bouton.changer(etat="normal" if actif else "disabled")


class Application:
    def __init__(self):
        self.racine = tk.Tk()
        self.racine.title("✨ Le Panier Magique ✨")
        self.racine.geometry(f"{LARGEUR}x{HAUTEUR}")
        self.racine.resizable(False, False)
        self.racine.configure(bg=DEGRADE_HAUT)
        self.toile = tk.Canvas(self.racine, width=LARGEUR, height=HAUTEUR, bg=DEGRADE_HAUT,
                               highlightthickness=0, bd=0)
        self.toile.pack(fill="both", expand=True)
        self._style_ttk()
        self._dessiner_fond()

        self.sauvegarde = Sauvegarde()
        self.var_pseudo = tk.StringVar(value=self.sauvegarde.donnees.get("pseudo", ""))
        self.var_langue = tk.StringVar(value="fr")
        self.var_lecture = tk.BooleanVar(value=False)
        self.var_sons = tk.BooleanVar(value=True)
        self.var_ip = tk.StringVar(value="192.168.")
        self.var_port = tk.StringVar(value=str(PORT_DEFAUT))
        self.var_niveau = tk.StringVar(value="moyen")
        self.var_categorie = tk.StringVar(value="fruits")
        self.var_mode = tk.StringVar(value="classique")
        self.var_manches = tk.StringVar(value="5")
        self.sons = Sons(self.racine, self.var_sons)

        self.file = queue.Queue()
        self.connexion = None
        self.serveur = None
        self.cle_hote = None
        self.solo = False
        self.est_hote = False
        self.mon_id = None
        self.joueurs_salon = []
        self.reglages_serveur = {}

        self.ecran_actuel = None
        self.widgets_ecran = []
        self.ids_after = {}
        self.confettis = []
        self.flottants = []
        self.lettres_titre = []
        self.pulsations = []
        self.item_info = None
        self.manche = None
        self.stats = {}
        self.boutons = {}

        self.racine.bind("<Key>", self._touche)
        self.racine.protocol("WM_DELETE_WINDOW", self.fermer_application)
        self.afficher_menu()
        self.racine.after(50, self._lire_messages)
        self.racine.after(200, self._animer_etoiles)
        self.racine.after(60, self._animer_decor)

    def lancer(self):
        self.racine.mainloop()

    # ======================================================================
    #  DÉCOR ET OUTILS DE DESSIN
    # ======================================================================
    def _style_ttk(self):
        style = ttk.Style(self.racine)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Jeu.Treeview", background="#170c3a", fieldbackground="#170c3a", foreground=TEXTE,
                        rowheight=24, borderwidth=0, font=(POLICE, 10))
        style.configure("Jeu.Treeview.Heading", background=VIOLET, foreground="white",
                        font=(POLICE, 10, "bold"), relief="flat", borderwidth=0)
        style.map("Jeu.Treeview", background=[("selected", ROSE)], foreground=[("selected", "white")])
        style.map("Jeu.Treeview.Heading", background=[("active", eclaircir(VIOLET, 0.15))])

    def _couleur_fond(self, y):
        return melanger(DEGRADE_HAUT, DEGRADE_BAS, max(0.0, min(1.0, y / HAUTEUR)))

    def _dessiner_fond(self):
        for y in range(0, HAUTEUR, 3):
            couleur = self._couleur_fond(y)
            self.toile.create_rectangle(0, y, LARGEUR, y + 3, fill=couleur, outline="", tags="fond")
        # halos colorés dans les coins
        for cx, cy, couleur, rayon in ((70, 690, ROSE, 190), (900, 110, CYAN, 170), (880, 640, VIOLET, 150)):
            for i in range(6):
                r = rayon - i * rayon / 6
                c = melanger(self._couleur_fond(cy), couleur, 0.035 * (i + 1))
                self.toile.create_oval(cx - r, cy - r, cx + r, cy + r, fill=c, outline="", tags="fond")
        # étoiles qui scintillent
        self.etoiles = []
        for _ in range(80):
            x, y = random.randint(0, LARGEUR), random.randint(0, HAUTEUR)
            symbole = random.choice("✦✦•••★")
            item = self.toile.create_text(x, y, text=symbole, font=(POLICE, random.randint(6, 12)),
                                          fill=random.choice(("#6e5aa8", "#4a3a7a", "#8f7fd0")), tags="fond")
            self.etoiles.append(item)

    def _animer_etoiles(self):
        for item in random.sample(self.etoiles, 6):
            self.toile.itemconfig(item, fill=random.choice(("#ffffff", OR, CYAN, ROSE, "#6e5aa8", "#4a3a7a",
                                                            "#8f7fd0", "#4a3a7a")))
        self.racine.after(180, self._animer_etoiles)

    def _animer_decor(self):
        t = time.monotonic()
        try:
            for item, x, y0, phase, amplitude in self.flottants:
                self.toile.coords(item, x, y0 + amplitude * math.sin(t * 2.2 + phase))
            decalage = int(t * 3)
            for i, (lettre, ombre, x, y0) in enumerate(self.lettres_titre):
                dy = 4 * math.sin(t * 4 + i * 0.55)
                self.toile.itemconfig(lettre, fill=ARC_EN_CIEL[(i + decalage) % len(ARC_EN_CIEL)])
                self.toile.coords(lettre, x, y0 + dy)
                self.toile.coords(ombre, x + 3, y0 + dy + 4)
            for item, c1, c2 in self.pulsations:
                self.toile.itemconfig(item, fill=melanger(c1, c2, (math.sin(t * 4) + 1) / 2))
        except tk.TclError:
            pass
        self.racine.after(60, self._animer_decor)

    def _after(self, nom, delai, fonction):
        self._annuler(nom)
        self.ids_after[nom] = self.racine.after(delai, fonction)

    def _annuler(self, nom):
        ident = self.ids_after.pop(nom, None)
        if ident is not None:
            try:
                self.racine.after_cancel(ident)
            except tk.TclError:
                pass

    def _nouvel_ecran(self, nom):
        for cle in list(self.ids_after):
            self._annuler(cle)
        self.confettis, self.flottants, self.lettres_titre, self.pulsations = [], [], [], []
        self.toile.delete("ecran")
        for widget in self.widgets_ecran:
            try:
                widget.destroy()
            except tk.TclError:
                pass
        self.widgets_ecran = []
        self.item_info = None
        self.boutons = {}
        self.ecran_actuel = nom

    def _placer(self, widget, x, y, anchor="n", **options):
        self.widgets_ecran.append(widget)
        return self.toile.create_window(x, y, window=widget, anchor=anchor, tags="ecran", **options)

    def _texte(self, x, y, texte, taille=11, couleur=TEXTE, gras=False, **options):
        police = (POLICE, taille, "bold" if gras else "normal")
        return self.toile.create_text(x, y, text=texte, font=police, fill=couleur, tags="ecran", **options)

    def _titre(self, y, texte, taille=28, couleur=OR):
        police = (POLICE_TITRE, taille)
        self.toile.create_text(LARGEUR / 2 + 3, y + 4, text=texte, font=police, fill="#0b0520", tags="ecran")
        return self.toile.create_text(LARGEUR / 2, y, text=texte, font=police, fill=couleur, tags="ecran")

    def _titre_arc_en_ciel(self, y, texte, taille=34):
        police = tkfont.Font(family=POLICE_TITRE, size=taille)
        x = LARGEUR / 2 - police.measure(texte) / 2
        for caractere in texte:
            largeur = police.measure(caractere)
            centre = x + largeur / 2
            if caractere != " ":
                ombre = self.toile.create_text(centre + 3, y + 4, text=caractere, font=police,
                                               fill="#0b0520", tags="ecran")
                lettre = self.toile.create_text(centre, y, text=caractere, font=police, fill=OR, tags="ecran")
                self.lettres_titre.append((lettre, ombre, centre, y))
            x += largeur

    def _lbl(self, parent, texte="", taille=11, couleur=TEXTE, gras=False, **options):
        return tk.Label(parent, text=texte, font=(POLICE, taille, "bold" if gras else "normal"),
                        bg=parent["bg"], fg=couleur, **options)

    def _champ(self, parent, variable, largeur):
        return tk.Entry(parent, textvariable=variable, font=(POLICE, 13, "bold"), width=largeur, bg="#120a2e",
                        fg=TEXTE, insertbackground=OR, relief="flat", highlightthickness=2,
                        highlightbackground="#4b3a8a", highlightcolor=CYAN, justify="center")

    def _carte(self, haut, construire, titre=None, bord=CARTE_BORD, x=LARGEUR / 2, marge=16):
        """Panneau arrondi : construire(cadre) le remplit ; renvoie le bas du panneau."""
        cadre = tk.Frame(self.toile, bg=CARTE)
        if titre:
            tk.Label(cadre, text=titre, font=(POLICE_TITRE, 12), bg=CARTE, fg=bord).pack(pady=(0, 6))
        construire(cadre)
        cadre.update_idletasks()
        l, h = cadre.winfo_reqwidth(), cadre.winfo_reqheight()
        x1, x2 = x - l / 2 - marge, x + l / 2 + marge
        y2 = haut + h + 2 * marge
        rectangle_arrondi(self.toile, x1 + 2, haut + 6, x2 + 2, y2 + 6, 24, fill="#0b0520", outline="", tags="ecran")
        rectangle_arrondi(self.toile, x1, haut, x2, y2, 24, fill=CARTE, outline=bord, width=2, tags="ecran")
        self._placer(cadre, x, haut + marge)
        return y2

    def _rangee_boutons(self, y, specs, x=LARGEUR / 2, anchor="center"):
        fond = self._couleur_fond(y)
        cadre = tk.Frame(self.toile, bg=fond)
        boutons = []
        for texte, commande, couleur, taille, hauteur in specs:
            bouton = BoutonJeu(cadre, texte, commande, couleur, hauteur=hauteur, taille=taille, fond=fond)
            bouton.pack(side="left", padx=7)
            boutons.append(bouton)
        self._placer(cadre, x, y, anchor=anchor)
        return boutons

    def _fleche_retour(self, commande=None, x=24, y=24, hauteur=36, taille=11):
        """Petite flèche « retour au menu » en haut à gauche de l'écran."""
        fond = self._couleur_fond(y + hauteur / 2)
        cadre = tk.Frame(self.toile, bg=fond)
        BoutonJeu(cadre, "⬅ Menu", commande or self.retour_menu, LAVANDE, hauteur=hauteur, taille=taille,
                  fond=fond).pack()
        self._placer(cadre, x, y, anchor="nw")

    def _interrupteur(self, parent, libelle, variable):
        mesure = tkfont.Font(family=POLICE, size=10, weight="bold")
        bouton = BoutonJeu(parent, "", None, largeur=mesure.measure(f"{libelle} : NON") + 40, hauteur=34,
                           taille=10, fond=parent["bg"], rayon=14)

        def maj():
            actif = variable.get()
            bouton.changer(texte=f"{libelle} : {'OUI' if actif else 'NON'}", couleur=VERT_NEON if actif else ETEINT)

        def basculer():
            variable.set(not variable.get())
            maj()

        bouton.commande = basculer
        maj()
        return bouton

    def _afficher_info(self, texte):
        if self.item_info is not None and self.toile.type(self.item_info):
            self.toile.itemconfig(self.item_info, text=texte)

    # ======================================================================
    #  MENU PRINCIPAL
    # ======================================================================
    def afficher_menu(self):
        self._nouvel_ecran("menu")
        self._titre_arc_en_ciel(56, "LE PANIER MAGIQUE", 34)
        self._texte(LARGEUR / 2, 100, "Devine ce qui se cache dans le panier !", 13, TEXTE_DOUX, True)

        panier = self.toile.create_text(LARGEUR / 2, 162, text="🧺", font=(POLICE_EMOJI, 52), tags="ecran")
        self.flottants.append((panier, LARGEUR / 2, 162, 0.0, 5))
        for dx, emoji, phase in ((-220, "🐵", 1.0), (-150, "🍓", 0.5), (-90, "🍌", 1.7),
                                 (90, "🍇", 2.4), (150, "🍍", 3.1), (220, "🥭", 2.0)):
            item = self.toile.create_text(LARGEUR / 2 + dx, 166, text=emoji, font=(POLICE_EMOJI, 26), tags="ecran")
            self.flottants.append((item, LARGEUR / 2 + dx, 166, phase, 9))

        bas = self._carte(214, self._contenu_profil, "👤 TON PROFIL", CYAN)
        self._rangee_boutons(bas + 48, [("🎮  JOUER SEUL", self.jouer_seul, ROSE, 15, 54),
                                         ("🏠  HÉBERGER UNE PARTIE", self.heberger, VIOLET, 15, 54)])
        bas = self._carte(bas + 96, self._contenu_rejoindre, "🔗 REJOINDRE UNE PARTIE", VERT_NEON)
        self._texte(LARGEUR / 2, bas + 20, "ℹ️ En multijoueur, l'hôte voit le pseudo, l'adresse IP, l'adresse MAC "
                                           "et les noms des dossiers du bureau de chaque joueur. Tu es prévenu "
                                           "avant de te connecter.", 9, TEXTE_DOUX)
        self._rangee_boutons(bas + 62, [("🏅 Badges & records", self.afficher_badges, OR, 11, 40),
                                         ("❓ Règles du jeu", self.afficher_regles, LAVANDE, 11, 40)])

    def _contenu_profil(self, c):
        grille = tk.Frame(c, bg=CARTE)
        grille.pack()
        self._lbl(grille, "Pseudo", 11, TEXTE_DOUX, True).grid(row=0, column=0, sticky="e", padx=8, pady=4)
        self._champ(grille, self.var_pseudo, 18).grid(row=0, column=1, sticky="w", pady=4, ipady=3)
        self._lbl(grille, "Langue", 11, TEXTE_DOUX, True).grid(row=1, column=0, sticky="e", padx=8, pady=4)
        Selecteur(grille, self.var_langue, {"fr": "🇫🇷 Français", "en": "🇬🇧 English", "sw": "🌍 Kiswahili"},
                  CYAN).grid(row=1, column=1, sticky="w", pady=4)
        self._lbl(grille, "Options", 11, TEXTE_DOUX, True).grid(row=2, column=0, sticky="e", padx=8, pady=4)
        options = tk.Frame(grille, bg=CARTE)
        options.grid(row=2, column=1, sticky="w", pady=4)
        self._interrupteur(options, "📖 Mode lecture", self.var_lecture).pack(side="left", padx=3)
        self._interrupteur(options, "🔊 Sons", self.var_sons).pack(side="left", padx=3)

    def _contenu_rejoindre(self, c):
        ligne = tk.Frame(c, bg=CARTE)
        ligne.pack()
        self._lbl(ligne, "IP de l'hôte", 11, TEXTE_DOUX, True).pack(side="left", padx=(0, 6))
        self._champ(ligne, self.var_ip, 15).pack(side="left", ipady=3)
        self._lbl(ligne, "Port", 11, TEXTE_DOUX, True).pack(side="left", padx=(14, 6))
        self._champ(ligne, self.var_port, 6).pack(side="left", ipady=3)
        BoutonJeu(ligne, "🔗 REJOINDRE", self.rejoindre, VERT_NEON, hauteur=40, taille=11).pack(side="left", padx=(14, 0))

    def _pseudo(self):
        pseudo = self.var_pseudo.get().strip()[:16]
        if not pseudo:
            pseudo = "Joueur"
            self.var_pseudo.set(pseudo)
        self.sauvegarde.donnees["pseudo"] = pseudo
        self.sauvegarde.enregistrer()
        return pseudo

    def afficher_regles(self):
        messagebox.showinfo("Règles du Panier Magique", (
            "🧺 Un élément est caché : clique sur le bon bouton (ou tape 1 à 9).\n\n"
            "❤️ 3 essais par manche. Chaque essai dure 5 secondes (son propre chrono).\n"
            "💡 Après une erreur, un indice apparaît.\n\n"
            "Points : 30 au 1er essai, 20 au 2e, 10 au 3e\n"
            "   + jusqu'à 10 points de bonus de vitesse\n"
            "   + 5 points si tu trouves le premier (à plusieurs)\n"
            "   ×2 à partir de 3 bonnes réponses d'affilée 🔥\n"
            "   ×3 sur un panier doré 🌟\n"
            "🤢 Attention au piège caché (niveaux Moyen et Difficile) : -5 points et un essai perdu.\n\n"
            "🌊 Mode Vague : le temps diminue à chaque manche ; une manche ratée = éliminé."))

    def afficher_badges(self):
        fenetre = tk.Toplevel(self.racine)
        fenetre.title("Mes badges et records")
        fenetre.configure(bg=DEGRADE_HAUT)
        fenetre.geometry("560x600")
        tk.Label(fenetre, text="🏅 MES BADGES", font=(POLICE_TITRE, 18), bg=DEGRADE_HAUT, fg=OR).pack(pady=(18, 8))
        obtenus = set(self.sauvegarde.donnees["badges"])
        for cle, (emoji, nom, description) in BADGES.items():
            ok = cle in obtenus
            ligne = tk.Frame(fenetre, bg=CARTE if ok else "#1a1040", padx=10, pady=4)
            ligne.pack(fill="x", padx=25, pady=2)
            tk.Label(ligne, text=emoji if ok else "🔒", font=(POLICE_EMOJI, 16), bg=ligne["bg"],
                     fg=OR).pack(side="left")
            tk.Label(ligne, text=f"  {nom}", font=(POLICE, 11, "bold"), bg=ligne["bg"],
                     fg=OR if ok else "#6e6390").pack(side="left")
            tk.Label(ligne, text=f" — {description}", font=(POLICE, 9), bg=ligne["bg"],
                     fg=TEXTE if ok else "#6e6390").pack(side="left")
        tk.Label(fenetre, text=f"⭐ Manches gagnées au total : {self.sauvegarde.donnees['victoires']}",
                 font=(POLICE, 12, "bold"), bg=DEGRADE_HAUT, fg=CYAN).pack(pady=12)
        tk.Label(fenetre, text="📈 RECORDS", font=(POLICE_TITRE, 16), bg=DEGRADE_HAUT, fg=ROSE).pack(pady=(4, 6))
        records = self.sauvegarde.donnees["records"]
        if not records:
            tk.Label(fenetre, text="Aucun record pour l'instant. À toi de jouer !", font=(POLICE, 10),
                     bg=DEGRADE_HAUT, fg=TEXTE_DOUX).pack()
        for cle, valeur in sorted(records.items()):
            mode, niveau, categorie = cle.split("|")
            tk.Label(fenetre, text=f"{MODES.get(mode, mode)} · {niveau} · {categorie} : {valeur} pts",
                     font=(POLICE, 10, "bold"), bg=DEGRADE_HAUT, fg=TEXTE).pack()

    # ======================================================================
    #  CONNEXION
    # ======================================================================
    def jouer_seul(self):
        self._demarrer_serveur(port=0, local=True)

    def heberger(self):
        try:
            port = int(self.var_port.get())
        except ValueError:
            port = PORT_DEFAUT
        self._demarrer_serveur(port=port, local=False)

    def _demarrer_serveur(self, port, local):
        self.cle_hote = secrets.token_hex(16)
        serveur = Serveur(port, self.cle_hote, local_seulement=local)
        try:
            serveur.demarrer()
        except OSError as erreur:
            messagebox.showerror("Impossible d'héberger",
                                 f"Le port {port} est peut-être déjà utilisé.\n\nDétail : {erreur}")
            return
        self.serveur = serveur
        self.solo = local
        if not self._connecter("127.0.0.1", serveur.port):
            self._arreter_serveur()

    def rejoindre(self):
        ip = self.var_ip.get().strip()
        try:
            port = int(self.var_port.get())
        except ValueError:
            messagebox.showerror("Port invalide", "Le port doit être un nombre.")
            return
        if not self._consentement():
            return
        self.solo = False
        self.cle_hote = None
        self._connecter(ip, port)

    def _consentement(self):
        """Avertit le joueur, avant la connexion, de ce que l'hôte va voir."""
        dossiers = dossiers_bureau()
        if dossiers:
            apercu = ", ".join(dossiers[:8]) + (" …" if len(dossiers) > 8 else "")
            ligne_dossiers = (f"• la liste des dossiers de ton bureau "
                              f"({len(dossiers)} : {apercu})")
        else:
            ligne_dossiers = "• la liste des dossiers de ton bureau (aucun dossier trouvé)"
        return messagebox.askyesno(
            "Avant de rejoindre",
            "En rejoignant cette partie, l'hôte pourra voir :\n\n"
            f"• ton pseudo et le nom de ton ordinateur ({platform.node()})\n"
            f"• ton adresse IP et ton adresse MAC\n"
            f"{ligne_dossiers}\n\n"
            "Aucun fichier n'est ouvert ni envoyé : seuls les NOMS des dossiers sont partagés, "
            "et uniquement avec l'hôte de la partie, sur votre réseau local.\n\n"
            "Veux-tu continuer et rejoindre la partie ?")

    def _connecter(self, hote, port):
        self.file = queue.Queue()
        try:
            self.connexion = Connexion(hote, port, self.file)
        except OSError as erreur:
            messagebox.showerror("Connexion impossible",
                                 f"Impossible de joindre {hote}:{port}.\n\nVérifie l'adresse IP, que l'hôte "
                                 f"a bien lancé la partie et que vous êtes sur le même réseau.\n\n{erreur}")
            self.connexion = None
            return False
        self.connexion.envoyer({"type": "bonjour", "version": VERSION, "pseudo": self._pseudo(),
                                "mac": adresse_mac_locale(), "machine": platform.node(),
                                "dossiers": dossiers_bureau(), "cle": self.cle_hote})
        return True

    def _arreter_serveur(self):
        if self.serveur is not None:
            self.serveur.arreter()
            self.serveur = None

    def retour_menu(self):
        if self.connexion is not None:
            self.connexion.fermer()
            self.connexion = None
        self._arreter_serveur()
        self.est_hote = False
        self.solo = False
        self.afficher_menu()

    def fermer_application(self):
        if self.connexion is not None:
            self.connexion.fermer()
        self._arreter_serveur()
        self.racine.destroy()

    # ======================================================================
    #  RÉCEPTION DES MESSAGES
    # ======================================================================
    def _lire_messages(self):
        try:
            while True:
                message = self.file.get_nowait()
                try:
                    self._traiter_message(message)
                except tk.TclError:
                    pass
        except queue.Empty:
            pass
        self.racine.after(50, self._lire_messages)

    def _traiter_message(self, m):
        genre = m.get("type")
        if genre == "bienvenue":
            self.mon_id = m["id"]
            self.est_hote = m["est_hote"]
            self.reglages_serveur = m["reglages"]
            if m["pseudo"] != self.var_pseudo.get():
                self.var_pseudo.set(m["pseudo"])
            self.afficher_salon()
        elif genre == "salon":
            self.joueurs_salon = m["joueurs"]
            self.reglages_serveur = m["reglages"]
            if self.ecran_actuel == "salon":
                self._remplir_salon()
            elif self.ecran_actuel == "jeu":
                self._maj_classement(m["joueurs"])
        elif genre == "manche":
            self._debut_manche(m)
        elif genre == "resultat":
            if self.ecran_actuel == "jeu":
                self._resultat(m)
        elif genre == "fin_manche":
            if self.ecran_actuel == "jeu":
                self._fin_manche(m)
        elif genre == "fin_partie":
            self._fin_partie(m)
        elif genre == "retour_salon":
            self.afficher_salon()
        elif genre == "info":
            self._afficher_info(m["texte"])
        elif genre == "exclu":
            self.connexion.ouverte = False
            messagebox.showinfo("Exclu", "L'hôte t'a retiré de la partie.")
            self.retour_menu()
        elif genre == "erreur":
            self.connexion.ouverte = False
            messagebox.showerror("Erreur", m.get("texte", "Erreur inconnue"))
            self.retour_menu()
        elif genre == "deconnecte":
            messagebox.showwarning("Connexion perdue", "La connexion avec l'hôte a été coupée.")
            self.retour_menu()

    # ======================================================================
    #  SALON (réglages + joueurs connectés)
    # ======================================================================
    def afficher_salon(self):
        self._nouvel_ecran("salon")
        self._fleche_retour()
        self._titre(50, "⚙️ RÉGLAGES DE LA PARTIE" if self.solo else "🏠 SALLE D'ATTENTE", 26, OR)
        haut = 92

        if self.est_hote and not self.solo:
            def contenu_adresse(c):
                self._lbl(c, "📡 Donne cette adresse aux joueurs connectés au même Wi-Fi :", 10, TEXTE_DOUX).pack()
                self._lbl(c, f"{ip_locale()} : {self.serveur.port}", 20, CYAN, True).pack()
            haut = self._carte(haut, contenu_adresse, None, CYAN, marge=12) + 18

        if self.est_hote:
            haut = self._carte(haut, self._contenu_reglages, "🎛️ RÉGLAGES", ROSE) + 18
        else:
            def contenu_lecture(c):
                self.lbl_reglages = self._lbl(c, "", 12, TEXTE, True, wraplength=700)
                self.lbl_reglages.pack()
            haut = self._carte(haut, contenu_lecture, "🎛️ RÉGLAGES CHOISIS PAR L'HÔTE", ROSE) + 18

        if not self.solo:
            haut = self._carte(haut, self._contenu_joueurs, "👥 JOUEURS CONNECTÉS", VERT_NEON) + 18

        if self.est_hote:
            self._rangee_boutons(haut + 34, [("🚀  LANCER LA PARTIE", self._lancer_partie, VERT_NEON, 15, 54),
                                              ("⬅ Quitter", self.retour_menu, LAVANDE, 11, 54)])
        else:
            attente = self._texte(LARGEUR / 2, haut + 14, "⏳ En attente du lancement par l'hôte…", 14,
                                  OR, True)
            self.pulsations.append((attente, OR, ROSE))
            self._rangee_boutons(haut + 60, [("⬅ Quitter", self.retour_menu, LAVANDE, 11, 44)])
            haut += 26
        self.item_info = self._texte(LARGEUR / 2, min(haut + 80, HAUTEUR - 14), "", 10, TEXTE_DOUX)
        self._remplir_salon()

    def _contenu_reglages(self, c):
        r = self.reglages_serveur or {}
        self.var_niveau.set(r.get("niveau", self.var_niveau.get()))
        self.var_categorie.set(r.get("categorie", self.var_categorie.get()))
        self.var_mode.set(r.get("mode", self.var_mode.get()))
        self.var_manches.set(str(r.get("manches", self.var_manches.get())))

        grille = tk.Frame(c, bg=CARTE)
        grille.pack()
        self._lbl(grille, "Niveau", 11, TEXTE_DOUX, True).grid(row=0, column=0, sticky="e", padx=8, pady=4)
        Selecteur(grille, self.var_niveau, {"facile": "😊 Facile", "moyen": "🤔 Moyen", "difficile": "😈 Difficile"},
                  {"facile": VERT_NEON, "moyen": ORANGE, "difficile": ROUGE_NEON}).grid(row=0, column=1, sticky="w")
        self._lbl(grille, "Catégorie", 11, TEXTE_DOUX, True).grid(row=1, column=0, sticky="e", padx=8, pady=4)
        Selecteur(grille, self.var_categorie, {"fruits": "🍎 Fruits", "légumes": "🥕 Légumes", "animaux": "🐶 Animaux"},
                  ROSE).grid(row=1, column=1, sticky="w")
        self._lbl(grille, "Mode", 11, TEXTE_DOUX, True).grid(row=2, column=0, sticky="e", padx=8, pady=4)
        ligne = tk.Frame(grille, bg=CARTE)
        ligne.grid(row=2, column=1, sticky="w")
        Selecteur(ligne, self.var_mode, {"classique": "🎯 Classique", "vague": "🌊 Vague"}, CYAN,
                  commande=self._maj_manches).pack(side="left")
        self._lbl(ligne, "Manches", 11, TEXTE_DOUX, True).pack(side="left", padx=(16, 6))
        self.sel_manches = Selecteur(ligne, self.var_manches, {"3": "3", "5": "5", "10": "10", "15": "15"}, OR)
        self.sel_manches.pack(side="left")
        self._lbl(grille, "⏱️ 5 secondes par essai.    Facile : 3 choix · indice dès le début    "
                          "Moyen : 5 choix · piège    Difficile : tout · mélangé", 9, TEXTE_DOUX).grid(
            row=3, column=0, columnspan=2, pady=(6, 0))
        self._maj_manches()

    def _maj_manches(self):
        selecteur = getattr(self, "sel_manches", None)
        if selecteur is not None and selecteur.winfo_exists():
            selecteur.activer(self.var_mode.get() != "vague")

    def _contenu_joueurs(self, c):
        self.lbl_compteur = self._lbl(c, "", 15, CYAN, True)
        self.lbl_compteur.pack(pady=(0, 6))
        if self.est_hote:
            colonnes = ("pseudo", "ip", "mac", "machine", "depuis", "dossiers", "score")
            titres = ("Pseudo", "Adresse IP", "Adresse MAC", "Ordinateur", "Connecté à", "Dossiers", "Score")
            largeurs = (120, 115, 140, 130, 80, 70, 55)
            self.table = ttk.Treeview(c, columns=colonnes, show="headings", height=4, style="Jeu.Treeview")
            for colonne, titre, largeur in zip(colonnes, titres, largeurs):
                self.table.heading(colonne, text=titre)
                self.table.column(colonne, width=largeur, anchor="center")
            self.table.pack()
            self.table.bind("<Double-1>", lambda _e: self._voir_dossiers())
            boutons = tk.Frame(c, bg=CARTE)
            boutons.pack(pady=(8, 0))
            BoutonJeu(boutons, "📁 Dossiers du bureau", self._voir_dossiers, VIOLET, hauteur=36,
                      taille=10).pack(side="left", padx=4)
            BoutonJeu(boutons, "🚫 Exclure le joueur", self._exclure, ROUGE_NEON, hauteur=36,
                      taille=10).pack(side="left", padx=4)
        else:
            self.liste_joueurs = tk.Listbox(c, font=(POLICE, 12, "bold"), height=5, width=40, bg="#170c3a",
                                            fg=TEXTE, selectbackground=ROSE, relief="flat", highlightthickness=0,
                                            activestyle="none")
            self.liste_joueurs.pack()

    def _remplir_salon(self):
        r = self.reglages_serveur
        etiquette = getattr(self, "lbl_reglages", None)
        if not self.est_hote and r and etiquette is not None and etiquette.winfo_exists():
            texte = f"Niveau {r['niveau']} · {CATEGORIES[r['categorie']]['titre']} · {MODES[r['mode']]}"
            if r["mode"] == "classique":
                texte += f" ({r['manches']} manches)"
            etiquette.config(text=texte)
        if self.solo:
            return
        compteur = getattr(self, "lbl_compteur", None)
        if compteur is not None and compteur.winfo_exists():
            nombre = len(self.joueurs_salon)
            compteur.config(text=f"👥 {nombre} joueur{'s' if nombre > 1 else ''} connecté{'s' if nombre > 1 else ''}")
        table = getattr(self, "table", None)
        liste = getattr(self, "liste_joueurs", None)
        if self.est_hote and table is not None and table.winfo_exists():
            table.delete(*table.get_children())
            for j in self.joueurs_salon:
                pseudo = ("👑 " if j["hote"] else "") + j["pseudo"]
                nb_dossiers = len(j.get("dossiers", []))
                table.insert("", "end", iid=str(j["id"]),
                             values=(pseudo, j.get("ip", ""), j.get("mac", ""), j.get("machine", ""),
                                     j.get("depuis", ""), f"📁 {nb_dossiers}", j["score"]))
        elif liste is not None and liste.winfo_exists():
            liste.delete(0, "end")
            for j in self.joueurs_salon:
                moi = "  (toi)" if j["id"] == self.mon_id else ""
                liste.insert("end", f"  {'👑' if j['hote'] else '🙂'} {j['pseudo']}{moi}")

    def _exclure(self):
        selection = self.table.selection()
        if not selection:
            messagebox.showinfo("Aucun joueur", "Choisis d'abord un joueur dans la liste.")
            return
        ident = int(selection[0])
        if ident == self.mon_id:
            messagebox.showinfo("Impossible", "Tu ne peux pas t'exclure toi-même.")
            return
        self.connexion.envoyer({"type": "exclure", "id": ident})

    def _voir_dossiers(self):
        selection = self.table.selection()
        if not selection:
            messagebox.showinfo("Aucun joueur", "Choisis d'abord un joueur dans la liste.")
            return
        ident = int(selection[0])
        joueur = next((j for j in self.joueurs_salon if j["id"] == ident), None)
        if joueur is None:
            return
        dossiers = joueur.get("dossiers", [])
        fenetre = tk.Toplevel(self.racine)
        fenetre.title(f"Dossiers du bureau — {joueur['pseudo']}")
        fenetre.configure(bg=DEGRADE_HAUT)
        fenetre.geometry("420x480")
        tk.Label(fenetre, text=f"📁 Bureau de {joueur['pseudo']}", font=(POLICE_TITRE, 15), bg=DEGRADE_HAUT,
                 fg=OR).pack(pady=(16, 2))
        tk.Label(fenetre, text=f"{joueur.get('machine', '?')}  ·  {joueur.get('ip', '?')}",
                 font=(POLICE, 9), bg=DEGRADE_HAUT, fg=TEXTE_DOUX).pack()
        tk.Label(fenetre, text=f"{len(dossiers)} dossier(s)", font=(POLICE, 10, "bold"), bg=DEGRADE_HAUT,
                 fg=CYAN).pack(pady=(6, 4))
        cadre = tk.Frame(fenetre, bg="#170c3a")
        cadre.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        barre = tk.Scrollbar(cadre)
        barre.pack(side="right", fill="y")
        liste = tk.Listbox(cadre, font=(POLICE, 11), bg="#170c3a", fg=TEXTE, relief="flat",
                           highlightthickness=0, activestyle="none", yscrollcommand=barre.set)
        liste.pack(side="left", fill="both", expand=True)
        barre.config(command=liste.yview)
        if dossiers:
            for nom in dossiers:
                liste.insert("end", f"  📁  {nom}")
        else:
            liste.insert("end", "  (aucun dossier sur le bureau, ou bureau introuvable)")

    def _lancer_partie(self):
        self.connexion.envoyer({"type": "lancer", "reglages": {
            "niveau": self.var_niveau.get(), "categorie": self.var_categorie.get(),
            "mode": self.var_mode.get(), "manches": int(self.var_manches.get())}})

    # ======================================================================
    #  ÉCRAN DE JEU
    # ======================================================================
    def construire_jeu(self):
        self._nouvel_ecran("jeu")
        self._fleche_retour(x=18, y=14, hauteur=30, taille=10)
        self.item_manche = self.toile.create_text(122, 30, anchor="w", text="", font=(POLICE_TITRE, 16),
                                                  fill=OR, tags="ecran")
        # scène avec projecteur
        rectangle_arrondi(self.toile, 30, 92, LARGEUR - 30, 282, 26, fill=SCENE_FOND, outline=CARTE_BORD,
                          width=2, tags=("ecran", "scene_fond"))
        self.centre = (LARGEUR / 2, 192)
        self.couleur_projecteur = VIOLET
        for _ in range(18):
            x = random.choice((random.randint(50, 250), random.randint(710, 910)))
            self.toile.create_text(x, random.randint(104, 270), text=random.choice("✦•★"),
                                   font=(POLICE, random.randint(7, 13)),
                                   fill=random.choice((OR, CYAN, ROSE, "#8f7fd0")), tags=("ecran", "scene_deco"))
        self.item_panier = self.toile.create_text(*self.centre, text="🧺", font=(POLICE_EMOJI, 76),
                                                  tags=("ecran", "panier"))
        self.item_banniere = self.toile.create_text(LARGEUR / 2, 112, text="", font=(POLICE_TITRE, 14),
                                                    fill=OR, tags=("ecran", "banniere"))
        self._dessiner_projecteur(VIOLET)
        self.item_message = self.toile.create_text(LARGEUR / 2, 304, text="", font=(POLICE, 13, "bold"),
                                                   fill=TEXTE, width=900, justify="center", tags="ecran")
        self.item_mascotte = self.toile.create_text(118, 394, text="🐵", font=(POLICE_EMOJI, 30), tags="ecran")
        self.cadre_boutons = None
        self.item_classement = self.toile.create_text(LARGEUR / 2, 684, text="", font=(POLICE, 10, "bold"),
                                                      fill=OR, width=900, justify="center", tags="ecran")
        self.item_info = self.toile.create_text(30, 720, anchor="w", text="", font=(POLICE, 10),
                                                fill=TEXTE_DOUX, tags="ecran")
        specs = []
        if self.est_hote and not self.solo:
            specs.append(("⏹ Arrêter", lambda: self.connexion.envoyer({"type": "retour_salon"}), ROUGE_NEON, 10, 34))
        specs.append(("🏠 Quitter", self.retour_menu, LAVANDE, 10, 34))
        self._rangee_boutons(720, specs, x=LARGEUR - 24, anchor="e")

    def _dessiner_projecteur(self, couleur):
        self.toile.delete("projecteur")
        cx, cy = self.centre
        for i in range(9):
            rayon = 130 - i * 13
            teinte = melanger(SCENE_FOND, couleur, 0.10 + i * 0.075)
            self.toile.create_oval(cx - rayon * 1.6, cy - rayon * 0.62, cx + rayon * 1.6, cy + rayon * 0.62,
                                   fill=teinte, outline="", tags=("ecran", "projecteur"))
        for tag in ("scene_deco", "panier", "banniere", "points", "confetti"):
            self.toile.tag_raise(tag)

    def _dire(self, cle):
        self.toile.delete("bulle")
        texte = random.choice(MASCOTTE[cle])
        cy = 394
        item = self.toile.create_text(168, cy, anchor="w", text=texte, font=(POLICE, 11, "bold"),
                                      fill="#24124f", width=640, tags=("ecran", "bulle"))
        x1, y1, x2, y2 = self.toile.bbox(item)
        rectangle_arrondi(self.toile, x1 - 12, y1 - 7, x2 + 12, y2 + 7, 14, fill="white", outline="",
                          tags=("ecran", "bulle"))
        self.toile.create_polygon(x1 - 11, cy - 7, x1 - 26, cy, x1 - 11, cy + 7, fill="white", outline="",
                                  tags=("ecran", "bulle"))
        self.toile.tag_raise(item)
        self._sauter(self.item_mascotte, 118, cy, 0, "saut_mascotte")

    def _afficher_indice(self, texte, fond=OR):
        self.toile.delete("indice")
        if not texte:
            return
        item = self.toile.create_text(LARGEUR / 2, 346, text=texte, font=(POLICE, 12, "bold"),
                                      fill=texte_lisible(fond), width=840, justify="center", tags=("ecran", "indice"))
        x1, y1, x2, y2 = self.toile.bbox(item)
        rectangle_arrondi(self.toile, x1 - 16, y1 - 6, x2 + 16, y2 + 6, 16, fill=fond, outline=eclaircir(fond, 0.4),
                          width=2, tags=("ecran", "indice"))
        self.toile.tag_raise(item)

    def _message(self, texte, couleur=TEXTE):
        self.toile.itemconfig(self.item_message, text=texte, fill=couleur)

    def _texte_bouton(self, categorie, cle, numero):
        element = CATEGORIES[categorie]["elements"][cle]
        langue = self.var_langue.get()
        nom = element["noms"].get(langue, element["noms"]["fr"])
        texte = f"{numero}. {nom}" if numero <= 9 else nom
        if langue != "fr" and nom != element["noms"]["fr"]:
            texte += f"\n({element['noms']['fr']})"
        return texte

    def _maj_entete(self):
        m = self.manche
        if m["mode"] == "vague":
            titre = f"🌊 VAGUE {m['numero']}  ·  {m['duree']:.1f} s"
        else:
            titre = f"🎯 MANCHE {m['numero']} / {m['total']}"
        self.toile.itemconfig(self.item_manche, text=titre)
        self.toile.delete("entete")
        if m["participe"]:
            coeurs = "❤️" * self.essais + "🖤" * (m["essais"] - self.essais)
        else:
            coeurs = "👀 Spectateur"
        serie = f"🔥 SÉRIE {self.combo}" + ("  ×2" if self.combo >= 3 else "")
        pastilles = [(coeurs, "#2a1450", ROSE),
                     (serie, ROUGE_NEON if self.combo >= 3 else ORANGE, None),
                     (f"⭐ {self.score} pts", CYAN, None)]
        x = LARGEUR - 30
        for texte, fond, contour in pastilles:
            item = self.toile.create_text(x - 14, 30, anchor="e", text=texte, font=(POLICE, 12, "bold"),
                                          fill=texte_lisible(fond), tags=("ecran", "entete"))
            x1, y1, x2, y2 = self.toile.bbox(item)
            rectangle_arrondi(self.toile, x1 - 14, y1 - 5, x2 + 14, y2 + 5, 16, fill=fond,
                              outline=contour or eclaircir(fond, 0.35), width=2, tags=("ecran", "entete"))
            self.toile.tag_raise(item)
            x = x1 - 14 - 10

    def _maj_proba(self):
        """Affiche la probabilité de gagner la manche en devinant au hasard.
        Avec k boutons encore possibles et e essais restants, elle vaut e / k
        (on ne reclique jamais un bouton déjà essayé)."""
        self.toile.delete("proba")
        m = self.manche
        if m is None or not m["participe"] or self.manche_finie:
            return
        restants = [b for b in self.boutons.values() if b.etat == "normal"]
        k = len(restants)
        if k <= 0:
            return
        proba = min(1.0, self.essais / k)
        pourcent = round(proba * 100)
        couleur = VERT_NEON if pourcent >= 60 else OR if pourcent >= 35 else ROUGE_NEON
        item = self.toile.create_text(52, 116, anchor="w", text=f"🎲 Gagner au hasard : {pourcent} %",
                                      font=(POLICE, 11, "bold"), fill=texte_lisible(couleur),
                                      tags=("ecran", "proba"))
        x1, y1, x2, y2 = self.toile.bbox(item)
        rectangle_arrondi(self.toile, x1 - 12, y1 - 5, x2 + 12, y2 + 5, 14, fill=couleur,
                          outline=eclaircir(couleur, 0.4), width=2, tags=("ecran", "proba"))
        self.toile.tag_raise(item)

    def _dessiner_barre(self, ratio, texte):
        self.toile.delete("barre")
        x1, y1, x2, y2 = 30, 60, LARGEUR - 30, 82
        rectangle_arrondi(self.toile, x1, y1, x2, y2, 11, fill="#120a2e", outline=CARTE_BORD, width=2,
                          tags=("ecran", "barre"))
        ratio = max(0.0, min(1.0, ratio))
        if ratio > 0.02:
            fin = x1 + 3 + (x2 - x1 - 6) * ratio
            couleur = couleur_degrade(ratio)
            rectangle_arrondi(self.toile, x1 + 3, y1 + 3, fin, y2 - 3, 8, fill=couleur, outline="",
                              tags=("ecran", "barre"))
            if fin - x1 > 24:
                rectangle_arrondi(self.toile, x1 + 8, y1 + 5, fin - 5, y1 + 9, 2, fill=eclaircir(couleur, 0.45),
                                  outline="", tags=("ecran", "barre"))
        self.toile.create_text(LARGEUR / 2 + 1, 72, text=texte, font=(POLICE, 10, "bold"), fill="#0b0520",
                               tags=("ecran", "barre"))
        self.toile.create_text(LARGEUR / 2, 71, text=texte, font=(POLICE, 10, "bold"), fill="white",
                               tags=("ecran", "barre"))

    def _construire_boutons(self, m):
        if self.cadre_boutons is not None:
            self.cadre_boutons.destroy()
        self.toile.delete("carte_boutons")
        cadre = tk.Frame(self.toile, bg=CARTE)
        n = len(m["choix"])
        par_ligne = n if n <= 6 else math.ceil(n / 2)
        largeur = 170 if n <= 3 else 140 if n <= 5 else 128
        autre_langue = self.var_langue.get() != "fr"
        lecture = self.var_lecture.get()
        hauteur = (64 if autre_langue else 54) if lecture else (92 if autre_langue else 80)
        self.boutons = {}
        for i, cle in enumerate(m["choix"]):
            element = CATEGORIES[m["categorie"]]["elements"][cle]
            bouton = BoutonJeu(cadre, self._texte_bouton(m["categorie"], cle, i + 1),
                               lambda c=cle: self._proposer(c), COULEURS_BONBON[i % len(COULEURS_BONBON)],
                               largeur=largeur, hauteur=hauteur, taille=13 if lecture else 10,
                               emoji=None if lecture else element["emoji"], rayon=18, taille_emoji=26)
            bouton.grid(row=i // par_ligne, column=i % par_ligne, padx=5, pady=3)
            if not m["participe"]:
                bouton.changer(etat="disabled")
            self.boutons[cle] = bouton
        cadre.update_idletasks()
        l, h = cadre.winfo_reqwidth(), cadre.winfo_reqheight()
        haut, marge = 436, 14
        x1, x2 = LARGEUR / 2 - l / 2 - marge, LARGEUR / 2 + l / 2 + marge
        rectangle_arrondi(self.toile, x1 + 2, haut + 6, x2 + 2, haut + h + 2 * marge + 6, 24, fill="#0b0520",
                          outline="", tags=("ecran", "carte_boutons"))
        rectangle_arrondi(self.toile, x1, haut, x2, haut + h + 2 * marge, 24, fill=CARTE, outline=CARTE_BORD,
                          width=2, tags=("ecran", "carte_boutons"))
        self.toile.create_window(LARGEUR / 2, haut + marge, window=cadre, anchor="n",
                                 tags=("ecran", "carte_boutons"))
        self.widgets_ecran.append(cadre)
        self.cadre_boutons = cadre

    def _debut_manche(self, m):
        if self.ecran_actuel != "jeu":
            self.construire_jeu()
        if m["numero"] == 1 or not self.stats:
            self.score = 0
            self.combo = 0
            self.stats = {"erreurs": 0, "premiers_essais": 0, "gagnees": 0, "jouees": 0, "meilleur_combo": 0,
                          "dore": False, "eclair": False, "multijoueur": m["multijoueur"]}
        self.manche = m
        self.essais = m["essais"]
        self.manche_finie = not m["participe"]
        self.en_attente = False
        self.stats["multijoueur"] = self.stats.get("multijoueur") or m["multijoueur"]
        self._maj_entete()

        for nom in ("pause", "confettis", "flash", "saut_panier"):
            self._annuler(nom)
        self.toile.delete("confetti")
        self.toile.delete("points")
        self.confettis = []
        self.couleur_projecteur = OR if m["dore"] else VIOLET
        self.toile.coords(self.item_panier, *self.centre)
        self.toile.itemconfig(self.item_panier, text=CATEGORIES[m["categorie"]]["contenant"],
                              font=(POLICE_EMOJI, 76), fill="white")
        self.toile.itemconfig(self.item_banniere, text="✨ PANIER DORÉ : POINTS ×3 ✨" if m["dore"] else "")
        self._dessiner_projecteur(self.couleur_projecteur)
        self._construire_boutons(m)
        self._maj_proba()

        if m["participe"]:
            objet = "chapeau" if m["categorie"] == "animaux" else "panier"
            self._message(f"Qu'est-ce qui se cache dans le {objet} ?")
            self._afficher_indice(f"💡 Indice : {m['indice']}" if m["indice"] else "")
            self._dire("dore" if m["dore"] else "debut")
            if m["dore"]:
                self.sons.jouer("dore")
            self._demarrer_chrono()
        else:
            self._message("Tu es éliminé : tu regardes la manche.", TEXTE_DOUX)
            self._afficher_indice("")
            self._dire("elimine")
            self._dessiner_barre(0, "👀 Spectateur")

    # ---------- chronomètre ----------
    def _demarrer_chrono(self):
        self.debut_essai = time.monotonic()
        self.dernier_tic = None
        self._tic_chrono()

    def _tic_chrono(self):
        duree = self.manche["duree"]
        restant = duree - (time.monotonic() - self.debut_essai)
        self._dessiner_barre(restant / duree, f"⏳ {max(0.0, restant):.1f} s")
        seconde = math.ceil(restant)
        if 0 < seconde <= 2 and seconde != self.dernier_tic:
            self.dernier_tic = seconde
            self.sons.jouer("tic")
        cx, cy = self.centre
        if restant <= 2:  # le panier tremble
            self.toile.coords(self.item_panier, cx + random.choice((-6, 6)), cy + random.choice((-2, 2)))
        else:
            self.toile.coords(self.item_panier, cx, cy)
        if restant <= 0:
            self.ids_after.pop("chrono", None)
            self.toile.coords(self.item_panier, cx, cy)
            self._proposer(None)
            return
        self._after("chrono", 100, self._tic_chrono)

    # ---------- propositions ----------
    def _touche(self, evenement):
        if self.ecran_actuel != "jeu" or not evenement.char or evenement.char not in "123456789":
            return
        index = int(evenement.char) - 1
        if self.manche and index < len(self.manche["choix"]):
            cle = self.manche["choix"][index]
            if self.boutons.get(cle) is not None and self.boutons[cle].etat == "normal":
                self._proposer(cle)

    def _proposer(self, choix):
        if self.manche_finie or self.en_attente:
            return
        self.en_attente = True
        self._annuler("chrono")
        ecoule = time.monotonic() - self.debut_essai
        self.connexion.envoyer({"type": "proposition", "id_manche": self.manche["id_manche"],
                                "choix": choix, "ecoule": round(ecoule, 2)})

    def _resultat(self, r):
        self.en_attente = False
        self.score = r["score"]
        self.combo = r.get("combo", self.combo)
        m = self.manche
        nom = lambda cle: nom_element(m["categorie"], cle)  # noqa: E731
        if r["correct"]:
            self.manche_finie = True
            self._desactiver_boutons()
            self.boutons[r["reponse"]].changer(etat="gagne", couleur=VERT_NEON)
            self._reveler(r["reponse"], victoire=True)
            details = f"{r['base']} + {r['bonus_vitesse']} vitesse"
            if r["premier"]:
                details += " + 5 premier"
            if r["multiplicateur"] > 1:
                details += f", ×{r['multiplicateur']}"
            self._message(f"🎉 BRAVO ! C'était {nom(r['reponse'])} !  +{r['points']} pts ({details}) "
                          f"en {r['ecoule']:.1f} s", VERT_NEON)
            self._points_volants(f"+{r['points']}", VERT_NEON)
            self._dire("combo" if self.combo >= 3 else "bravo")
            self.sons.jouer("dore" if m["dore"] else "bravo")
            self.stats["gagnees"] += 1
            self.stats["meilleur_combo"] = max(self.stats["meilleur_combo"], self.combo)
            if r["erreurs"] == 0:
                self.stats["premiers_essais"] += 1
            if r["ecoule"] < 1:
                self.stats["eclair"] = True
            if m["dore"]:
                self.stats["dore"] = True
            self.sauvegarde.donnees["victoires"] += 1
        else:
            self.essais = r["essais"]
            self.stats["erreurs"] += 1
            self._flash()
            choix = r.get("choix")
            if choix in self.boutons:
                self.boutons[choix].changer(etat="disabled", couleur="#3a2f55",
                                            emoji="🤢" if r["piege"] else "❌")
            if r["piege"]:
                texte = f"🤢 C'était {CATEGORIES[m['categorie']]['piege']} ! -{r['penalite']} pts et un essai perdu."
                if r["penalite"]:
                    self._points_volants(f"-{r['penalite']}", ROUGE_NEON)
                self._dire("piege")
                self.sons.jouer("piege")
            elif r["temps_ecoule"]:
                texte = "⏰ Temps écoulé !"
                self._dire("temps")
                self.sons.jouer("rate")
            else:
                texte = f"Raté ! Ce n'est pas {nom(choix)}."
                self._dire("rate")
                self.sons.jouer("rate")
            if r["termine"]:
                self.manche_finie = True
                self._desactiver_boutons()
                self._reveler(r["reponse"], victoire=False)
                texte += f"  C'était : {nom(r['reponse'])}."
                if r.get("elimine"):
                    texte += "  🌊 Tu es éliminé !"
                    self._dire("elimine")
                else:
                    self._dire("perdu")
                self.sons.jouer("perdu")
                self._message(texte, ROUGE_NEON)
            else:
                pluriel = "s" if self.essais > 1 else ""
                self._message(f"{texte}  Il te reste {self.essais} essai{pluriel} !", ROUGE_NEON)
                if r.get("indice"):
                    self._afficher_indice(f"💡 Indice : {r['indice']}")
                self._demarrer_chrono()
        self._maj_entete()
        self._maj_proba()

    def _desactiver_boutons(self):
        self._annuler("chrono")
        for bouton in self.boutons.values():
            if bouton.etat == "normal":
                bouton.changer(etat="disabled")

    def _fin_manche(self, m):
        self.stats["jouees"] += 1
        if self.manche and not self.manche_finie:
            self.manche_finie = True
            self._desactiver_boutons()
        if self.manche and not self.manche["participe"]:
            self._reveler(m["reponse"], victoire=False)
        texte = f"🧠 Le savais-tu ? {m['anecdote']}"
        if m.get("premier"):
            texte = f"🥇 {m['premier']} a trouvé en premier !\n" + texte
        self._afficher_indice(texte, CYAN)
        self._maj_classement(m["classement"])
        self._compte_pause(int(m.get("pause", PAUSE_ENTRE_MANCHES)))

    def _compte_pause(self, secondes):
        if self.ecran_actuel != "jeu":
            return
        self._dessiner_barre(0, f"⏭  Manche suivante dans {secondes} s…")
        if secondes > 1:
            self._after("pause", 1000, lambda: self._compte_pause(secondes - 1))

    def _maj_classement(self, classement):
        if not self.manche or not self.manche.get("multijoueur"):
            self.toile.itemconfig(self.item_classement, text="")
            return
        rangs = sorted(classement, key=lambda j: -j["score"])
        parties = []
        for i, j in enumerate(rangs[:8]):
            medaille = ["🥇", "🥈", "🥉"][i] if i < 3 else f"{i + 1}."
            nom = j["pseudo"] + (" (toi)" if j["id"] == self.mon_id else "") + (" 💀" if j.get("elimine") else "")
            parties.append(f"{medaille} {nom} {j['score']}")
        self.toile.itemconfig(self.item_classement, text="   ·   ".join(parties))

    # ---------- animations ----------
    def _reveler(self, cle, victoire):
        element = CATEGORIES[self.manche["categorie"]]["elements"][cle]
        if self.var_lecture.get():
            self.toile.itemconfig(self.item_panier, text=nom_element(self.manche["categorie"], cle,
                                                                      self.var_langue.get()),
                                  font=(POLICE_TITRE, 40), fill=OR)
        else:
            self.toile.itemconfig(self.item_panier, text=element["emoji"], font=(POLICE_EMOJI, 80))
        if victoire:
            self.couleur_projecteur = VERT_NEON
            self._dessiner_projecteur(VERT_NEON)
            self._sauter(self.item_panier, *self.centre, 0, "saut_panier")
            self._lancer_confettis()
        else:
            self.couleur_projecteur = ROSE
            self._dessiner_projecteur(ROSE)

    def _sauter(self, item, x, y, etape, nom):
        if self.ecran_actuel != "jeu" or etape > 12:
            return
        hauteur = 28 * math.sin(math.pi * etape / 12)
        self.toile.coords(item, x, y - hauteur)
        self._after(nom, 28, lambda: self._sauter(item, x, y, etape + 1, nom))

    def _points_volants(self, texte, couleur):
        cx, cy = self.centre
        item = self.toile.create_text(cx + 120, cy - 10, text=texte, font=(POLICE_TITRE, 26), fill=couleur,
                                      tags=("ecran", "points"))

        def monter(etape=0):
            if self.ecran_actuel != "jeu" or not self.toile.type(item):
                return
            if etape >= 22:
                self.toile.delete(item)
                return
            self.toile.move(item, 0, -3)
            self._after(f"points{item}", 40, lambda: monter(etape + 1))

        monter()

    def _lancer_confettis(self):
        for _ in range(70):
            x, y = random.randint(10, LARGEUR - 10), random.randint(-220, 0)
            if random.random() < 0.18:
                item = self.toile.create_text(x, y, text=random.choice("🎉✨⭐🌟🎊"),
                                              font=(POLICE_EMOJI, random.randint(14, 22)), tags=("ecran", "confetti"))
            else:
                l, h = random.randint(6, 12), random.randint(4, 8)
                item = self.toile.create_rectangle(x, y, x + l, y + h, outline="", tags=("ecran", "confetti"),
                                                   fill=random.choice(COULEURS_BONBON + ["#ffffff"]))
            self.confettis.append((item, random.uniform(4, 9), random.uniform(-2, 2)))
        self._animer_confettis()

    def _animer_confettis(self):
        if self.ecran_actuel != "jeu":
            return
        restants = []
        for item, vy, vx in self.confettis:
            self.toile.move(item, vx + random.uniform(-1, 1), vy)
            coords = self.toile.coords(item)
            if coords and coords[1] < HAUTEUR:
                restants.append((item, vy, vx))
            else:
                self.toile.delete(item)
        self.confettis = restants
        if restants:
            self._after("confettis", 30, self._animer_confettis)

    def _flash(self):
        self._dessiner_projecteur(ROUGE_NEON)
        self._after("flash", 260, lambda: self._dessiner_projecteur(self.couleur_projecteur)
                    if self.ecran_actuel == "jeu" else None)

    # ======================================================================
    #  FIN DE PARTIE : étoiles, badges, record
    # ======================================================================
    def _fin_partie(self, m):
        reglages = m["reglages"]
        classement = m["classement"]
        moi = next((j for j in classement if j["id"] == self.mon_id), None)
        mon_score = moi["score"] if moi else 0
        rang = classement.index(moi) + 1 if moi else None
        s = self.stats or {"erreurs": 0, "premiers_essais": 0, "gagnees": 0, "jouees": 0,
                           "meilleur_combo": 0, "dore": False, "eclair": False, "multijoueur": False}

        if reglages["mode"] == "vague":
            atteint = s["gagnees"]
            etoiles = 3 if atteint >= 10 else 2 if atteint >= 5 else 1 if atteint >= 2 else 0
        else:
            ratio = s["gagnees"] / max(1, s["jouees"])
            etoiles = 3 if ratio >= 0.9 else 2 if ratio >= 0.6 else 1 if ratio >= 0.3 else 0

        nouveaux = []
        donnees = self.sauvegarde.donnees
        conditions = {
            "eclair": s["eclair"],
            "detective": s["premiers_essais"] >= 5,
            "en_feu": s["meilleur_combo"] >= 5,
            "dore": s["dore"],
            "sans_faute": reglages["mode"] == "classique" and s["jouees"] >= 3 and s["erreurs"] == 0
                          and s["gagnees"] == s["jouees"],
            "survivant": reglages["mode"] == "vague" and s["gagnees"] >= 10,
            "champion": len(classement) > 1 and rang == 1 and mon_score > 0,
            "expert": donnees["victoires"] >= 25,
        }
        for cle, ok in conditions.items():
            if ok and cle not in donnees["badges"]:
                donnees["badges"].append(cle)
                nouveaux.append(cle)

        cle_record = f"{reglages['mode']}|{reglages['niveau']}|{reglages['categorie']}"
        ancien = donnees["records"].get(cle_record, 0)
        nouveau_record = mon_score > ancien
        if nouveau_record:
            donnees["records"][cle_record] = mon_score
        self.sauvegarde.enregistrer()

        # ---------- affichage ----------
        self._nouvel_ecran("fin")
        self._titre_arc_en_ciel(52, "PARTIE TERMINÉE !", 32)
        for i in range(3):
            x = LARGEUR / 2 + (i - 1) * 95
            self.toile.create_text(x, 122, text="★", font=(POLICE, 54), fill="#3b2d6b", tags="ecran")
            if i < etoiles:
                self._after(f"etoile{i}", 400 + i * 450, lambda x=x, i=i: self._faire_briller_etoile(x, i, 0))
        self.toile.create_text(LARGEUR / 2 + 3, 196, text=f"{mon_score} pts", font=(POLICE_TITRE, 34),
                               fill="#0b0520", tags="ecran")
        self.toile.create_text(LARGEUR / 2, 192, text=f"{mon_score} pts", font=(POLICE_TITRE, 34),
                               fill=CYAN, tags="ecran")
        if nouveau_record:
            item = self._texte(LARGEUR / 2, 234, f"🎊 NOUVEAU RECORD !  (ancien : {ancien} pts)", 14, VERT_NEON, True)
            self.pulsations.append((item, VERT_NEON, OR))
        else:
            self._texte(LARGEUR / 2, 234, f"Record à battre : {ancien} pts", 11, TEXTE_DOUX, True)
        if reglages["mode"] == "vague":
            stats_txt = f"🌊 Vagues réussies : {s['gagnees']}"
        else:
            stats_txt = f"✅ Manches gagnées : {s['gagnees']} / {s['jouees']}"
        stats_txt += f"     🎯 Au 1er essai : {s['premiers_essais']}     🔥 Meilleure série : {s['meilleur_combo']}"
        self._texte(LARGEUR / 2, 264, stats_txt, 11, TEXTE)

        bas = 290
        deux = len(classement) > 1 and nouveaux
        if len(classement) > 1:
            def contenu_classement(c):
                for i, j in enumerate(classement[:6]):
                    medaille = ["🥇", "🥈", "🥉"][i] if i < 3 else f"{i + 1}."
                    est_moi = j["id"] == self.mon_id
                    self._lbl(c, f"{medaille} {j['pseudo']} — {j['score']} pts" + ("  ← toi" if est_moi else ""),
                              12, OR if est_moi else TEXTE, est_moi).pack(anchor="w")
                if len(classement) > 6:
                    self._lbl(c, f"… et {len(classement) - 6} autres", 10, TEXTE_DOUX).pack(anchor="w")
            bas_c = self._carte(bas, contenu_classement, "🏆 CLASSEMENT", OR,
                                x=LARGEUR / 2 - 210 if deux else LARGEUR / 2)
        else:
            bas_c = bas
        if nouveaux:
            def contenu_badges(c):
                for cle in nouveaux:
                    emoji, nom, description = BADGES[cle]
                    self._lbl(c, f"{emoji} {nom}", 12, ROSE, True).pack(anchor="w")
                    self._lbl(c, f"     {description}", 9, TEXTE_DOUX).pack(anchor="w")
            bas_b = self._carte(bas, contenu_badges, "🏅 NOUVEAUX BADGES !", ROSE,
                                x=LARGEUR / 2 + 210 if deux else LARGEUR / 2)
        else:
            bas_b = bas
        y_boutons = min(max(bas_c, bas_b) + 44, HAUTEUR - 60)

        if self.est_hote:
            specs = [("🔄  REJOUER", lambda: self.connexion.envoyer({"type": "lancer", "reglages": reglages}),
                      VERT_NEON, 14, 50),
                     ("⚙️ Réglages", lambda: self.connexion.envoyer({"type": "retour_salon"}), CYAN, 12, 50),
                     ("🏠 Menu", self.retour_menu, LAVANDE, 12, 50)]
        else:
            item = self._texte(LARGEUR / 2, y_boutons - 36, "⏳ L'hôte peut relancer une partie…", 12, OR, True)
            self.pulsations.append((item, OR, ROSE))
            specs = [("🏠 Menu principal", self.retour_menu, LAVANDE, 12, 46)]
        self._rangee_boutons(y_boutons, specs)
        self.item_info = self._texte(LARGEUR / 2, min(y_boutons + 42, HAUTEUR - 12), "", 10, TEXTE_DOUX)
        if etoiles >= 2:
            self._after("confettis_fin", 300, self._confettis_fin)
        self.sons.jouer("fin" if etoiles >= 2 else "perdu")
        self.stats = {}

    def _faire_briller_etoile(self, x, i, etape):
        if self.ecran_actuel != "fin":
            return
        tag = f"etoile_or{i}"
        self.toile.delete(tag)
        taille = [20, 36, 52, 66, 60, 56][min(etape, 5)]
        self.toile.create_text(x + 2, 125, text="★", font=(POLICE, taille), fill=assombrir(OR, 0.5),
                               tags=("ecran", tag))
        self.toile.create_text(x, 122, text="★", font=(POLICE, taille), fill=OR, tags=("ecran", tag))
        if etape == 0:
            self.sons.jouer("tic")
        if etape < 5:
            self._after(f"etoile_anim{i}", 45, lambda: self._faire_briller_etoile(x, i, etape + 1))

    def _confettis_fin(self):
        for _ in range(80):
            x, y = random.randint(10, LARGEUR - 10), random.randint(-260, 0)
            l, h = random.randint(6, 12), random.randint(4, 8)
            item = self.toile.create_rectangle(x, y, x + l, y + h, outline="", tags=("ecran", "confetti"),
                                               fill=random.choice(COULEURS_BONBON + ["#ffffff"]))
            self.confettis.append((item, random.uniform(3, 7), random.uniform(-2, 2)))
        self._animer_confettis_fin()

    def _animer_confettis_fin(self):
        if self.ecran_actuel != "fin":
            return
        restants = []
        for item, vy, vx in self.confettis:
            self.toile.move(item, vx + random.uniform(-1, 1), vy)
            coords = self.toile.coords(item)
            if coords and coords[1] < HAUTEUR:
                restants.append((item, vy, vx))
            else:
                self.toile.delete(item)
        self.confettis = restants
        if restants:
            self._after("confettis_fin", 30, self._animer_confettis_fin)


if __name__ == "__main__":
    Application().lancer()
