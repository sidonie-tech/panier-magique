"""
✨ LE PANIER MAGIQUE — version web (téléphones + ordinateurs) ✨

L'hôte lance ce fichier sur un ordinateur :

    python panier_magique_web.py

Le programme affiche une adresse du type  http://192.168.1.12:8000
Les autres joueurs (téléphone ou ordinateur, sur le MÊME Wi-Fi) ouvrent cette
adresse dans leur navigateur. Aucune installation côté joueur.

Exercice de protection des données : l'hôte voit, pour chaque joueur,
le pseudo, l'adresse IP, l'appareil (navigateur), l'adresse MAC (relevée sur
le réseau local via la table ARP) et le nombre de joueurs connectés. Les noms
de dossiers ne sont partagés QUE si le joueur choisit lui-même un dossier.
Chaque joueur est prévenu avant de se connecter.

Bibliothèque standard de Python uniquement.
"""

import json
import os
import queue
import random
import re
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

import panier_data as D

VERSION = "web-2.0"
MAX_JOUEURS = 16
PAUSE_ENTRE_MANCHES = 5.0
CHANCE_PANIER_DORE = 0.15
TAILLE_MAX_FICHIER = 8 * 1024 * 1024          # 8 Mo par fichier reçu
DOSSIER_RECEPTION = "fichiers_recus"           # où l'admin range les fichiers reçus
SECONDES_HORS_LIGNE = 12                        # sans signe de vie -> « déconnecté »
SECONDES_OUBLI = 180                            # puis retiré du tableau après ce délai

CATEGORIES = D.CATEGORIES
NIVEAUX = D.NIVEAUX
MODES = D.MODES
BADGES = D.BADGES
MASCOTTE = D.MASCOTTE
nom_element = D.nom_element


# ============================================================================
#  ADRESSE MAC D'UN JOUEUR DU RÉSEAU LOCAL (via la table ARP de l'hôte)
# ============================================================================

_MAC = re.compile(r"(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}", re.I)


def mac_depuis_arp(ip):
    """Cherche l'adresse MAC associée à une IP dans la table ARP du système.
    Ne marche que pour un appareil du même réseau local. Renvoie 'inconnue'
    si l'IP n'y est pas (ou si la MAC est masquée/aléatoire)."""
    if not ip or ip.startswith("127."):
        return "locale"
    commandes = [["arp", "-a", ip], ["arp", "-n", ip], ["ip", "neigh", "show", ip], ["arp", "-a"]]
    for commande in commandes:
        try:
            sortie = subprocess.run(commande, capture_output=True, text=True, timeout=3).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        for ligne in sortie.splitlines():
            if ip in ligne or commande[-1] != "-a":
                trouve = _MAC.search(ligne)
                if trouve:
                    return trouve.group(0).replace("-", ":").lower()
        if commande[-1] == "-a":  # dernière tentative : on a tout listé sans trouver l'IP
            break
    return "inconnue"


def appareil_depuis_ua(ua):
    """Résume le navigateur / système à partir de l'en-tête User-Agent."""
    if not ua:
        return "?"
    systeme = next((s for s in ("Android", "iPhone", "iPad", "Windows", "Mac", "Linux") if s in ua), "?")
    navigateur = next((n for n in ("Edg", "Chrome", "Firefox", "Safari") if n in ua), "navigateur")
    navigateur = {"Edg": "Edge"}.get(navigateur, navigateur)
    return f"{navigateur} · {systeme}"


# ============================================================================
#  MOTEUR DE JEU (indépendant du transport : il pousse des événements)
# ============================================================================

class Joueur:
    def __init__(self, ident, ip, appareil):
        self.id = ident
        self.token = secrets.token_urlsafe(16)
        self.ip = ip
        self.appareil = appareil
        self.mac = "…"
        self.pseudo = f"Joueur{ident}"
        self.dossiers = []
        self.est_hote = False
        self.connecte_a = time.strftime("%H:%M:%S")
        self.date_connexion = time.strftime("%d/%m/%Y %H:%M:%S")   # date + heure
        self.debut = time.monotonic()                              # pour la durée de connexion
        self.file = queue.Queue()
        self.vivant = True
        self.flux_gen = 0                 # pour n'avoir qu'un flux SSE actif à la fois
        self.activite = time.monotonic()  # dernier signe de vie (battement de cœur)
        self.score = 0
        self.combo = 0
        self.elimine = False
        self.participe = False
        self.termine = True
        self.trouve = False
        self.essais = 0
        self.erreurs = 0
        self.manches_jouees = 0           # statistiques de la session
        self.manches_gagnees = 0
        self.fichiers_dispo = []          # catalogue du dossier partagé (option A)

    def envoyer(self, message):
        self.file.put(message)


class Jeu:
    def __init__(self, cle_hote):
        self.cle_hote = cle_hote
        self.verrou = threading.RLock()
        self.joueurs = {}            # token -> Joueur
        self.par_id = {}             # id -> Joueur
        self.prochain_id = 1
        self.etat = "salon"
        self.reglages = {"niveau": "moyen", "categorie": "fruits", "mode": "classique", "manches": 5}
        self.num_manche = 0
        self.id_manche = 0
        self.manche = None
        self.minuteur = None
        self.premier_trouve = None
        self.sac = []
        self.derniere_reponse = None
        self.historique = []              # parties terminées (les plus récentes d'abord)
        self.gagnants = {}                # pseudo -> nombre de victoires (gagnants fréquents)
        self.fichiers = []               # fichiers reçus des joueurs
        self.compteur_fichier = 0
        try:
            os.makedirs(DOSSIER_RECEPTION, exist_ok=True)
        except OSError:
            pass

    # ---------- joueurs ----------
    def ajouter(self, ip, appareil):
        with self.verrou:
            joueur = Joueur(self.prochain_id, ip, appareil)
            self.prochain_id += 1
            self.joueurs[joueur.token] = joueur
            self.par_id[joueur.id] = joueur
            return joueur

    def enregistrer(self, joueur, pseudo, cle, dossiers):
        with self.verrou:
            pseudo = (pseudo or "").strip()[:16] or f"Joueur{joueur.id}"
            pris = {j.pseudo for j in self.joueurs.values() if j is not joueur}
            base, n = pseudo, 2
            while pseudo in pris:
                pseudo, n = f"{base}{n}", n + 1
            joueur.pseudo = pseudo
            joueur.est_hote = bool(cle) and cle == self.cle_hote
            if isinstance(dossiers, list):
                joueur.dossiers = [str(d)[:60] for d in dossiers[:100]]
            self._diffuser({"type": "info", "texte": f"👋 {pseudo} a rejoint la partie."}, sauf=joueur)
            self._diffuser_salon()

    def toucher(self, joueur):
        joueur.activite = time.monotonic()

    def nettoyer_inactifs(self, delai=SECONDES_OUBLI):
        with self.verrou:
            maintenant = time.monotonic()
            for joueur in list(self.joueurs.values()):
                if maintenant - joueur.activite > delai:
                    self.partir(joueur)

    def partir(self, joueur):
        with self.verrou:
            if joueur.token not in self.joueurs:
                return
            del self.joueurs[joueur.token]
            self.par_id.pop(joueur.id, None)
            joueur.vivant = False
            joueur.file.put(None)  # réveille le flux SSE pour qu'il se ferme
            self._diffuser({"type": "info", "texte": f"🚪 {joueur.pseudo} a quitté la partie."})
            self._diffuser_salon()
            if self.etat == "manche":
                self._verifier_fin_manche()

    def _prets(self):
        return list(self.joueurs.values())

    def _diffuser(self, message, sauf=None):
        for j in self._prets():
            if j is not sauf:
                j.envoyer(message)

    # ---------- salon ----------
    def _statut(self, j):
        if self.etat not in ("manche", "pause"):
            return "éliminé" if j.elimine else "prêt"
        if j.elimine and not j.participe:
            return "éliminé"
        if not j.participe:
            return "attend la manche"
        if j.trouve:
            return "a trouvé ✅"
        if j.termine:
            return "raté ❌"
        return "cherche…"

    def _joueurs_jeu(self):
        """Les vrais joueurs (l'hôte est administrateur, il ne joue pas)."""
        return [j for j in self._prets() if not j.est_hote]

    def _classement(self):
        joueurs = sorted(self._joueurs_jeu(), key=lambda j: (-j.score, j.id))
        return [{"id": j.id, "pseudo": j.pseudo, "score": j.score, "elimine": j.elimine} for j in joueurs]

    def etat_salon(self, pour):
        """Vue destinée à un joueur. L'hôte (administrateur) reçoit en plus toutes
        les informations de surveillance : IP, MAC, durée, état, stats, fichiers, historique."""
        maintenant = time.monotonic()
        prets = sorted(self._prets(), key=lambda j: j.id)
        liste = []
        for p in prets:
            infos = {"id": p.id, "pseudo": p.pseudo, "score": p.score,
                     "hote": p.est_hote, "statut": self._statut(p), "moi": p is pour}
            if pour.est_hote:
                if p.mac in ("…",) and not p.ip.startswith("127."):
                    p.mac = mac_depuis_arp(p.ip)
                en_ligne = (maintenant - p.activite) < SECONDES_HORS_LIGNE
                fin = maintenant if en_ligne else p.activite
                taux = round(100 * p.manches_gagnees / p.manches_jouees) if p.manches_jouees else None
                infos.update(ip=p.ip, mac=p.mac, appareil=p.appareil, date=p.date_connexion,
                             depuis=p.connecte_a, dossiers=p.dossiers, en_ligne=en_ligne,
                             duree_s=int(fin - p.debut), jouees=p.manches_jouees,
                             gagnees=p.manches_gagnees, taux=taux,
                             catalogue=p.fichiers_dispo, catalogue_n=len(p.fichiers_dispo))
            liste.append(infos)
        salon = {"type": "salon", "joueurs": liste, "etat": self.etat, "reglages": self.reglages,
                 "nombre": len(self._joueurs_jeu())}
        if pour.est_hote:
            partie = None
            if self.manche is not None:
                partie = {"etat": self.etat, "numero": self.num_manche,
                          "total": self.reglages["manches"] if self.reglages["mode"] == "classique" else None,
                          "mode": self.reglages["mode"], "reponse": self.manche["reponse"],
                          "reponse_nom": nom_element(self.reglages["categorie"], self.manche["reponse"], "fr"),
                          "categorie": self.reglages["categorie"], "premier": self.premier_trouve}
            salon["admin"] = {
                "fichiers": [{k: f[k] for k in ("id", "pseudo", "nom", "taille", "heure")} for f in self.fichiers],
                "historique": self.historique[:12],
                "gagnants": sorted(({"pseudo": p, "victoires": n} for p, n in self.gagnants.items()),
                                   key=lambda x: -x["victoires"]),
                "partie": partie,
            }
        return salon

    def _diffuser_salon(self):
        for j in self._prets():
            j.envoyer(self.etat_salon(j))

    # ---------- minuteur ----------
    def _annuler_minuteur(self):
        if self.minuteur is not None:
            self.minuteur.cancel()
            self.minuteur = None

    def _lancer_minuteur(self, delai, fonction, *args):
        self._annuler_minuteur()
        self.minuteur = threading.Timer(delai, fonction, args=args)
        self.minuteur.daemon = True
        self.minuteur.start()

    # ---------- actions reçues ----------
    def action(self, joueur, genre, message):
        with self.verrou:
            if genre == "lancer" and joueur.est_hote:
                self._lancer(message.get("reglages", {}))
            elif genre in ("proposition", "guess"):
                self._proposition(joueur, message)
            elif genre == "dossiers":
                dossiers = message.get("dossiers", [])
                if isinstance(dossiers, list):
                    joueur.dossiers = [str(d)[:60] for d in dossiers[:200]]
                    self._diffuser_salon()
            elif genre == "catalogue":
                # le joueur a autorisé un dossier : il envoie la liste des fichiers qu'il contient
                fichiers = message.get("fichiers", [])
                cat = []
                if isinstance(fichiers, list):
                    for f in fichiers[:300]:
                        if isinstance(f, dict):
                            try:
                                cat.append({"chemin": str(f.get("chemin", ""))[:300], "taille": int(f.get("taille", 0))})
                            except (TypeError, ValueError):
                                pass
                joueur.fichiers_dispo = cat
                self._diffuser_salon()
            elif genre == "demander_fichier" and joueur.est_hote:
                # l'admin choisit un fichier dans le dossier autorisé d'un joueur (option A)
                cible = self.par_id.get(message.get("id"))
                chemin = str(message.get("chemin", ""))[:300]
                if cible is not None and not cible.est_hote:
                    cible.envoyer({"type": "demande_fichier", "chemin": chemin})
            elif genre == "retour_salon" and joueur.est_hote:
                self._annuler_minuteur()
                self.etat = "salon"
                self.manche = None
                for j in self._prets():
                    j.participe, j.termine = False, True
                self._diffuser({"type": "retour_salon"})
                self._diffuser_salon()
            elif genre == "exclure" and joueur.est_hote:
                cible = self.par_id.get(message.get("id"))
                if cible is not None and not cible.est_hote:
                    cible.envoyer({"type": "exclu"})
                    self.partir(cible)

    def _lancer(self, reglages):
        if self.etat in ("manche", "pause"):
            return
        if not self._joueurs_jeu():
            self._diffuser({"type": "info", "texte": "⚠️ Aucun joueur connecté. Attends qu'un joueur rejoigne."})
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
            j.score = j.combo = 0
            j.elimine = False
        self.num_manche = 0
        self.sac = []
        self.derniere_reponse = None
        self._manche_suivante()

    def _tirer_reponse(self, cles):
        if not self.sac:
            self.sac = list(cles)
            random.shuffle(self.sac)
            if len(self.sac) > 1 and self.sac[-1] == self.derniere_reponse:
                self.sac[0], self.sac[-1] = self.sac[-1], self.sac[0]
        reponse = self.sac.pop()
        self.derniere_reponse = reponse
        return reponse

    # ---------- manches ----------
    def _manche_suivante(self):
        with self.verrou:
            r = self.reglages
            participants = [j for j in self._joueurs_jeu() if not j.elimine]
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
            if r["mode"] == "vague":
                duree = max(2.0, round(duree * (0.9 ** (self.num_manche - 1)), 1))

            self.manche = {"id": self.id_manche, "reponse": reponse, "choix": choix,
                           "piege": piege, "dore": dore, "duree": duree}
            self.premier_trouve = None
            for j in self._prets():
                j.participe = (not j.elimine) and (not j.est_hote)
                j.termine = not j.participe
                j.trouve = False
                j.erreurs = 0
                j.essais = niveau["essais"]

            multi = len(self._joueurs_jeu()) > 1
            indice_depart = self._indice(reponse, 0) if niveau["indice_depart"] else None
            objets = {cle: {"cle": cle, "emoji": CATEGORIES[r["categorie"]]["elements"][cle]["emoji"],
                            "noms": CATEGORIES[r["categorie"]]["elements"][cle]["noms"]} for cle in choix}
            for j in self._prets():
                j.envoyer({
                    "type": "manche", "id_manche": self.id_manche, "numero": self.num_manche,
                    "total": r["manches"] if r["mode"] == "classique" else None,
                    "mode": r["mode"], "niveau": r["niveau"], "categorie": r["categorie"],
                    "contenant": CATEGORIES[r["categorie"]]["contenant"], "objets": objets,
                    "choix": choix, "duree": duree, "essais": niveau["essais"], "dore": dore,
                    "participe": j.participe, "indice": indice_depart if j.participe else None,
                    "multijoueur": multi})
            self.etat = "manche"
            self._lancer_minuteur(duree * niveau["essais"] + 5, self._delai_depasse, self.id_manche)
            self._diffuser_salon()

    def _indice(self, cle, erreurs):
        niveau = self.reglages["niveau"]
        el = CATEGORIES[self.reglages["categorie"]]["elements"][cle]
        nom = el["noms"]["fr"]
        nb = sum(c.isalpha() for c in nom)
        complet = f"Mon nom commence par « {nom[0]} » et a {nb} lettres."
        simple = f"Mon nom commence par « {nom[0]} »."
        if niveau == "facile":
            suite, position = [el["indices"][0], el["indices"][1], complet], erreurs
        elif niveau == "moyen":
            suite, position = [el["indices"][0], el["indices"][1], complet], erreurs - 1
        else:
            suite, position = [el["indices"][1], simple], erreurs - 1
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
        nb = sum(1 for j in self._prets() if j.participe)

        if choix == m["reponse"]:
            base = {0: 30, 1: 20}.get(joueur.erreurs, 10)
            bonus = int(round(10 * (1 - ecoule / m["duree"])))
            premier = nb > 1 and self.premier_trouve is None
            if premier:
                self.premier_trouve = joueur.pseudo
            joueur.combo += 1
            mult = (2 if joueur.combo >= 3 else 1) * (3 if m["dore"] else 1)
            points = (base + bonus + (5 if premier else 0)) * mult
            joueur.score += points
            joueur.trouve = joueur.termine = True
            joueur.envoyer({"type": "resultat", "correct": True, "points": points, "base": base,
                            "bonus_vitesse": bonus, "premier": premier, "multiplicateur": mult,
                            "combo": joueur.combo, "score": joueur.score, "termine": True,
                            "reponse": m["reponse"], "ecoule": ecoule, "erreurs": joueur.erreurs})
            if nb > 1:
                self._diffuser({"type": "info", "texte": f"🎯 {joueur.pseudo} a trouvé en {ecoule:.1f} s !"},
                               sauf=joueur)
        else:
            piege = choix is not None and choix == m["piege"]
            joueur.erreurs += 1
            joueur.essais -= 1
            penalite = min(5, joueur.score) if piege else 0
            joueur.score -= penalite
            res = {"type": "resultat", "correct": False, "choix": choix, "piege": piege,
                   "penalite": penalite, "temps_ecoule": choix is None, "essais": joueur.essais,
                   "score": joueur.score, "termine": joueur.essais <= 0}
            if joueur.essais <= 0:
                self._echec(joueur)
                res.update(reponse=m["reponse"], elimine=joueur.elimine, combo=0)
            else:
                res.update(indice=self._indice(m["reponse"], joueur.erreurs), combo=joueur.combo)
            joueur.envoyer(res)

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
        for j in self._joueurs_jeu():          # statistiques : manches jouées / gagnées
            if j.participe:
                j.manches_jouees += 1
                if j.trouve:
                    j.manches_gagnees += 1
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
        classement = self._classement()
        gagnant = classement[0]["pseudo"] if classement and classement[0]["score"] > 0 else None
        if gagnant:
            self.gagnants[gagnant] = self.gagnants.get(gagnant, 0) + 1
        self.historique.insert(0, {
            "date": time.strftime("%d/%m/%Y %H:%M"), "mode": self.reglages["mode"],
            "niveau": self.reglages["niveau"], "categorie": self.reglages["categorie"],
            "manches": self.num_manche, "gagnant": gagnant,
            "classement": [{"pseudo": c["pseudo"], "score": c["score"]} for c in classement],
        })
        self.historique = self.historique[:30]
        self._diffuser({"type": "fin_partie", "classement": classement,
                        "reglages": self.reglages, "manches_jouees": self.num_manche})
        self._diffuser_salon()

    # ---------- fichiers reçus ----------
    def ajouter_fichier(self, joueur, nom, data):
        with self.verrou:
            nom = os.path.basename(nom or "fichier")
            nom = re.sub(r"[^A-Za-z0-9 ._-]", "_", nom)[:80] or "fichier"
            self.compteur_fichier += 1
            fid = self.compteur_fichier
            chemin = os.path.join(DOSSIER_RECEPTION, f"{fid:03d}_{joueur.id}_{nom}")
            try:
                os.makedirs(DOSSIER_RECEPTION, exist_ok=True)
                with open(chemin, "wb") as f:
                    f.write(data)
            except OSError:
                return None
            enr = {"id": fid, "joueur_id": joueur.id, "pseudo": joueur.pseudo, "nom": nom,
                   "taille": len(data), "heure": time.strftime("%H:%M:%S"), "chemin": chemin}
            self.fichiers.append(enr)
            self._diffuser({"type": "info",
                            "texte": f"📄 {joueur.pseudo} a envoyé « {nom} » ({len(data)} octets)."})
            self._diffuser_salon()
            return enr


# ============================================================================
#  SERVEUR HTTP + FLUX TEMPS RÉEL (Server-Sent Events)
# ============================================================================

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass  # pas de journal bruyant dans la console

    # ---------- utilitaires ----------
    def _ip_client(self):
        avant = self.headers.get("X-Forwarded-For")
        return avant.split(",")[0].strip() if avant else self.client_address[0]

    def _json(self, code, donnees):
        corps = json.dumps(donnees, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def _lire_corps(self):
        try:
            taille = int(self.headers.get("Content-Length", 0))
        except ValueError:
            return {}
        if taille <= 0 or taille > 200000:
            return {}
        try:
            return json.loads(self.rfile.read(taille).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return {}

    def _joueur(self, token):
        return self.server.jeu.joueurs.get(token)

    # ---------- GET ----------
    def do_GET(self):
        chemin = urlparse(self.path)
        if chemin.path in ("/", "/index.html"):
            corps = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(corps)))
            self.end_headers()
            self.wfile.write(corps)
        elif chemin.path == "/api/events":
            self._flux(parse_qs(chemin.query).get("token", [""])[0])
        elif chemin.path == "/api/file":
            self._telecharger(parse_qs(chemin.query))
        else:
            self.send_error(404)

    def _telecharger(self, q):
        """Téléchargement d'un fichier reçu — réservé à l'administrateur (l'hôte)."""
        joueur = self._joueur(q.get("token", [""])[0])
        if joueur is None or not joueur.est_hote:
            self.send_error(403)
            return
        try:
            fid = int(q.get("id", [""])[0])
        except ValueError:
            self.send_error(404)
            return
        enr = next((f for f in self.server.jeu.fichiers if f["id"] == fid), None)
        if enr is None or not os.path.exists(enr["chemin"]):
            self.send_error(404)
            return
        with open(enr["chemin"], "rb") as f:
            data = f.read()
        nom = enr["nom"].replace('"', "")
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", f'attachment; filename="{nom}"')
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _flux(self, token):
        joueur = self._joueur(token)
        if joueur is None:
            self.send_error(403)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        jeu = self.server.jeu
        with jeu.verrou:                                   # un seul flux actif par joueur
            joueur.flux_gen += 1
            gen = joueur.flux_gen
            joueur.activite = time.monotonic()
        try:
            self._ecrire_sse(jeu.etat_salon(joueur))
            if jeu.etat == "manche":                        # rattrape la manche en cours
                self._ecrire_sse({"type": "reprise"})
            while joueur.vivant and joueur.flux_gen == gen:
                try:
                    message = joueur.file.get(timeout=10)
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")         # garde la connexion ouverte
                    self.wfile.flush()
                    joueur.activite = time.monotonic()
                    continue
                if message is None:
                    break
                self._ecrire_sse(message)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        # On ne retire PAS le joueur ici : une coupure du flux est souvent passagère
        # (téléphone en veille, changement de réseau). Le battement de cœur s'en charge.

    def _ecrire_sse(self, message):
        donnees = json.dumps(message, ensure_ascii=False)
        self.wfile.write(f"data: {donnees}\n\n".encode("utf-8"))
        self.wfile.flush()

    # ---------- POST ----------
    def do_POST(self):
        analyse = urlparse(self.path)
        chemin = analyse.path
        jeu = self.server.jeu
        if chemin == "/api/upload":
            self._recevoir_fichier(jeu, parse_qs(analyse.query))
            return
        if chemin == "/api/join":
            corps = self._lire_corps()
            joueur = jeu.ajouter(self._ip_client(), appareil_depuis_ua(self.headers.get("User-Agent", "")))
            jeu.enregistrer(joueur, corps.get("pseudo"), corps.get("cle"), corps.get("dossiers"))
            if joueur.est_hote and not joueur.ip.startswith("127."):
                joueur.mac = "locale"
            self._json(200, {"token": joueur.token, "id": joueur.id, "est_hote": joueur.est_hote,
                             "etat": jeu.etat, "reglages": jeu.reglages, "pseudo": joueur.pseudo})
            return
        corps = self._lire_corps()
        joueur = self._joueur(corps.get("token", ""))
        if joueur is None:
            self._json(403, {"erreur": "inconnu"})
            return
        jeu.toucher(joueur)                       # tout message prouve que le joueur est vivant
        genre = chemin.rsplit("/", 1)[-1]
        if genre == "leave":
            jeu.partir(joueur)
        elif genre != "ping":
            jeu.action(joueur, genre, corps)
        self._json(200, {"ok": True})

    def _recevoir_fichier(self, jeu, q):
        """Un joueur envoie volontairement un fichier ; l'octet brut arrive dans le corps."""
        joueur = self._joueur(q.get("token", [""])[0])
        if joueur is None:
            self._json(403, {"erreur": "inconnu"})
            return
        jeu.toucher(joueur)
        try:
            taille = int(self.headers.get("Content-Length", 0) or 0)
        except ValueError:
            taille = 0
        if taille <= 0 or taille > TAILLE_MAX_FICHIER:
            self._json(413, {"erreur": "taille"})
            return
        data = self.rfile.read(taille)
        nom = q.get("nom", ["fichier"])[0]
        enr = jeu.ajouter_fichier(joueur, nom, data)
        self._json(200, {"ok": enr is not None, "id": enr["id"] if enr else None})


def adresses_locales():
    """Toutes les IPv4 locales plausibles, pour aider l'hôte à donner la bonne."""
    ips = set()
    ips.add(D.ip_locale())
    try:
        for info in __import__("socket").getaddrinfo(__import__("socket").gethostname(), None):
            ip = info[4][0]
            if "." in ip and not ip.startswith("127."):
                ips.add(ip)
    except OSError:
        pass
    return sorted(ips)


def demarrer(port=8000, ouvrir=True):
    cle_hote = secrets.token_urlsafe(12)
    serveur = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    serveur.daemon_threads = True
    serveur.jeu = Jeu(cle_hote)
    port = serveur.server_address[1]
    ips = adresses_locales()
    principale = ips[0] if ips else "127.0.0.1"
    print("\n" + "=" * 60)
    print("  ✨ LE PANIER MAGIQUE — serveur web démarré ✨")
    print("=" * 60)
    print("\n  TOI (l'hôte), ouvre ce lien :")
    print(f"      http://127.0.0.1:{port}/?host={cle_hote}")
    print("\n  LES AUTRES JOUEURS (même Wi-Fi), sur téléphone ou PC :")
    for ip in ips:
        print(f"      http://{ip}:{port}")
    print("\n  (Si le pare-feu demande l'autorisation, accepte-la.)")
    print("  Pour arrêter : Ctrl+C\n")
    def reaper():
        while True:
            time.sleep(5)
            serveur.jeu.nettoyer_inactifs()

    threading.Thread(target=reaper, daemon=True).start()
    if ouvrir:
        try:
            webbrowser.open(f"http://127.0.0.1:{port}/?host={cle_hote}")
        except Exception:
            pass
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt du serveur. À bientôt !")
        serveur.shutdown()


PAGE = """<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
<title>Le Panier Magique</title>
<style>
  :root{
    --haut:#120833; --bas:#43106f; --carte:#22134d; --bord:#6c4bff; --scene:#1b0f45;
    --texte:#f7f3ff; --doux:#b8a9ec; --or:#ffcc33; --rose:#ff4fa3; --cyan:#33d6ff;
    --vert:#36e27d; --orange:#ff8a3d; --rouge:#ff4d6d; --violet:#9b5cff; --eteint:#3a2a6e;
  }
  *{box-sizing:border-box; -webkit-tap-highlight-color:transparent;}
  html,body{margin:0; padding:0; min-height:100%;}
  body{font-family:"Segoe UI",system-ui,-apple-system,Roboto,sans-serif; color:var(--texte);
    background:radial-gradient(circle at 15% 100%, #5a1a8a33, transparent 40%),
               radial-gradient(circle at 90% 0%, #1aa0c033, transparent 40%),
               linear-gradient(160deg,var(--haut),var(--bas)); background-attachment:fixed; min-height:100vh;}
  #app{max-width:760px; margin:0 auto; padding:14px 14px 40px;}
  #app.large{max-width:1060px;}
  h1{font-weight:900; text-align:center; margin:10px 0 2px; font-size:30px; letter-spacing:1px;}
  .arc span{display:inline-block; animation:flotte 2s ease-in-out infinite;}
  @keyframes flotte{0%,100%{transform:translateY(0)} 50%{transform:translateY(-7px)}}
  .sous{text-align:center; color:var(--doux); font-weight:700; margin:0 0 10px;}
  .carte{background:var(--carte); border:2px solid var(--bord); border-radius:22px; padding:16px; margin:12px 0;
    box-shadow:0 6px 0 #0b0520, 0 10px 24px #0004;}
  .carte h2{margin:0 0 12px; font-size:16px; color:var(--cyan); text-transform:uppercase; letter-spacing:1px;}
  label.lig{display:flex; align-items:center; gap:10px; margin:8px 0; font-weight:700; color:var(--doux); flex-wrap:wrap;}
  input[type=text]{flex:1; min-width:0; background:#120a2e; border:2px solid #4b3a8a; border-radius:12px;
    color:var(--texte); font-size:17px; font-weight:700; padding:10px 12px; text-align:center;}
  input[type=text]:focus{outline:none; border-color:var(--cyan);}
  .btn{border:none; border-radius:16px; color:#fff; font-weight:800; font-size:15px; padding:13px 18px; cursor:pointer;
    box-shadow:0 5px 0 #0007; transition:transform .05s, filter .1s; width:100%;}
  .btn:active{transform:translateY(4px); box-shadow:0 1px 0 #0007;}
  .btn.rose{background:var(--rose)} .btn.violet{background:var(--violet)} .btn.vert{background:var(--vert); color:#06351c}
  .btn.cyan{background:var(--cyan); color:#043947} .btn.or{background:var(--or); color:#4a3500}
  .btn.gris{background:var(--eteint)} .btn.rouge{background:var(--rouge)} .btn.orange{background:var(--orange)}
  .rangee{display:flex; gap:10px; flex-wrap:wrap;} .rangee>*{flex:1; min-width:120px;}
  .pastilles{display:flex; gap:8px; flex-wrap:wrap;}
  .pz{border:none; border-radius:13px; padding:9px 12px; font-weight:800; font-size:14px; cursor:pointer;
    background:var(--eteint); color:#fff; box-shadow:0 4px 0 #0006; transition:transform .05s;}
  .pz:active{transform:translateY(3px)} .pz.on{color:#06202b;}
  .note{font-size:12px; color:var(--doux); text-align:center; margin-top:8px; line-height:1.4;}
  .compteur{text-align:center; font-size:22px; font-weight:900; color:var(--cyan); margin:6px 0 12px;}
  table{width:100%; border-collapse:collapse; font-size:13px;}
  .wrap{overflow-x:auto;}
  th,td{padding:7px 8px; text-align:center; white-space:nowrap;} th{color:var(--violet); text-transform:uppercase; font-size:11px;}
  tr{border-bottom:1px solid #ffffff14;} .moi{color:var(--or); font-weight:800;}
  .liste{list-style:none; margin:0; padding:0; font-size:16px; font-weight:700;}
  .liste li{padding:8px 10px; border-radius:10px; background:#170c3a; margin:5px 0;}
  .dlk{color:var(--cyan); cursor:pointer; text-decoration:underline;} .dlk.rouge{color:var(--rouge);}
  .pt{display:inline-block; padding:3px 8px; border-radius:9px; font-weight:800; font-size:12px;}
  .enligne{background:#12351f; color:var(--vert);} .horsligne{background:#3a1420; color:var(--rouge);}
  .entete{display:flex; gap:7px; flex-wrap:wrap; justify-content:center; margin:6px 0;}
  .chip{border-radius:14px; padding:7px 12px; font-weight:800; font-size:14px; border:2px solid #fff3;}
  .barre{height:26px; background:#120a2e; border:2px solid var(--bord); border-radius:13px; overflow:hidden; position:relative; margin:8px 0;}
  .barre .jus{height:100%; width:100%; border-radius:11px; transition:width .12s linear;}
  .barre .tt{position:absolute; inset:0; display:flex; align-items:center; justify-content:center; font-weight:800; font-size:13px; text-shadow:0 1px 2px #000;}
  .scene{background:var(--scene); border:2px solid var(--bord); border-radius:20px; padding:10px; text-align:center; position:relative; overflow:hidden; min-height:150px;}
  .scene .halo{position:absolute; left:50%; top:52%; width:260px; height:150px; transform:translate(-50%,-50%); border-radius:50%;
    background:radial-gradient(ellipse, var(--violet)66, transparent 70%); transition:background .3s;}
  .panier{font-size:84px; position:relative; z-index:2; transition:transform .1s;}
  .banniere{position:absolute; top:6px; left:0; right:0; font-weight:900; color:var(--or); z-index:3;}
  .proba{position:absolute; left:10px; bottom:10px; z-index:3; border-radius:12px; padding:5px 9px; font-weight:800; font-size:13px; border:2px solid #fff4;}
  .msg{text-align:center; font-weight:800; font-size:16px; margin:10px 4px; min-height:22px;}
  .indice{text-align:center; font-weight:700; border-radius:14px; padding:9px 12px; margin:8px 0;}
  .masc{display:flex; align-items:center; gap:8px; margin:8px 0;}
  .masc .tete{font-size:34px;} .bulle{background:#fff; color:#24124f; border-radius:14px; padding:8px 12px; font-weight:700; font-size:14px; flex:1;}
  .grille{display:grid; gap:10px; margin:10px 0;}
  .choix{border:none; border-radius:18px; padding:12px 6px; font-weight:800; cursor:pointer; color:#1b1035; box-shadow:0 5px 0 #0007;
    transition:transform .05s; display:flex; flex-direction:column; align-items:center; gap:3px; min-height:84px; justify-content:center;}
  .choix:active{transform:translateY(4px); box-shadow:0 1px 0 #0007;} .choix .em{font-size:30px;}
  .choix.off{opacity:.5; box-shadow:none; cursor:default;} .choix.bon{outline:3px solid #fff; animation:pulse .5s infinite alternate;}
  @keyframes pulse{to{filter:brightness(1.25)}}
  .classt{text-align:center; font-weight:800; color:var(--or); font-size:13px; margin-top:8px; line-height:1.6;}
  .etoiles{text-align:center; font-size:46px; letter-spacing:6px;} .gros{text-align:center; font-size:34px; font-weight:900; color:var(--cyan);}
  .confetti{position:fixed; top:-20px; z-index:50; pointer-events:none; font-size:18px; transition:transform 2.6s linear, opacity 2.6s;}
  .modal{position:fixed; inset:0; background:#000a; display:flex; align-items:center; justify-content:center; z-index:100; padding:16px;}
  .modal .boite{background:var(--carte); border:2px solid var(--bord); border-radius:20px; padding:20px; max-width:460px;}
  .modal h3{margin:0 0 10px; color:var(--or);} .modal p{color:var(--texte); line-height:1.5; font-size:14px;} .modal .pts{color:var(--doux); font-size:13px;}
  .barre-haut{display:flex; align-items:center; gap:10px; margin-bottom:6px; flex-wrap:wrap;}
  .barre-haut .btn{width:auto; padding:9px 14px; font-size:13px;} .titre-mini{font-weight:900; color:var(--or); font-size:18px;}
  .journal{font-size:12px; color:var(--doux); max-height:150px; overflow:auto; line-height:1.7;}
  .journal div{border-bottom:1px solid #ffffff10; padding:2px 0;}
</style>
</head>
<body>
<div id="app"></div>
<script>
// Chiffrement du Panier Magique — JavaScript pur (même format que chiffrement.py)
// Fonctionne sans crypto.subtle (donc aussi sur un réseau local en HTTP).
(function(global){
  "use strict";
  const K=new Uint32Array([
    0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
    0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
    0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
    0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
    0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
    0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
    0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2]);
  function ror(x,n){return (x>>>n)|(x<<(32-n));}
  function concat(a,b){const o=new Uint8Array(a.length+b.length); o.set(a,0); o.set(b,a.length); return o;}

  function sha256(msg){
    const l=msg.length, bitLen=l*8, withOne=l+1;
    const pad=((56-(withOne%64))+64)%64, total=withOne+pad+8;
    const buf=new Uint8Array(total); buf.set(msg,0); buf[l]=0x80;
    const dv=new DataView(buf.buffer);
    dv.setUint32(total-8, Math.floor(bitLen/0x100000000)); dv.setUint32(total-4, bitLen>>>0);
    const H=new Uint32Array([0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19]);
    const w=new Uint32Array(64);
    for(let i=0;i<total;i+=64){
      for(let t=0;t<16;t++) w[t]=dv.getUint32(i+t*4);
      for(let t=16;t<64;t++){
        const s0=ror(w[t-15],7)^ror(w[t-15],18)^(w[t-15]>>>3);
        const s1=ror(w[t-2],17)^ror(w[t-2],19)^(w[t-2]>>>10);
        w[t]=(w[t-16]+s0+w[t-7]+s1)>>>0;
      }
      let a=H[0],b=H[1],c=H[2],d=H[3],e=H[4],f=H[5],g=H[6],h=H[7];
      for(let t=0;t<64;t++){
        const S1=ror(e,6)^ror(e,11)^ror(e,25), ch=(e&f)^((~e)&g);
        const t1=(h+S1+ch+K[t]+w[t])>>>0;
        const S0=ror(a,2)^ror(a,13)^ror(a,22), maj=(a&b)^(a&c)^(b&c);
        const t2=(S0+maj)>>>0;
        h=g;g=f;f=e;e=(d+t1)>>>0;d=c;c=b;b=a;a=(t1+t2)>>>0;
      }
      H[0]=(H[0]+a)>>>0;H[1]=(H[1]+b)>>>0;H[2]=(H[2]+c)>>>0;H[3]=(H[3]+d)>>>0;
      H[4]=(H[4]+e)>>>0;H[5]=(H[5]+f)>>>0;H[6]=(H[6]+g)>>>0;H[7]=(H[7]+h)>>>0;
    }
    const out=new Uint8Array(32), odv=new DataView(out.buffer);
    for(let i=0;i<8;i++) odv.setUint32(i*4,H[i]>>>0);
    return out;
  }

  function hmacSha256(key,msg){
    if(key.length>64) key=sha256(key);
    const ip=new Uint8Array(64), op=new Uint8Array(64);
    for(let i=0;i<64;i++){const k=i<key.length?key[i]:0; ip[i]=k^0x36; op[i]=k^0x5c;}
    return sha256(concat(op, sha256(concat(ip,msg))));
  }

  function pbkdf2(pass,salt,iters,dklen){
    const blocks=Math.ceil(dklen/32), out=new Uint8Array(blocks*32);
    for(let b=1;b<=blocks;b++){
      const bi=new Uint8Array(4); new DataView(bi.buffer).setUint32(0,b);
      let u=hmacSha256(pass, concat(salt,bi));
      const t=u.slice();
      for(let i=1;i<iters;i++){ u=hmacSha256(pass,u); for(let j=0;j<32;j++) t[j]^=u[j]; }
      out.set(t,(b-1)*32);
    }
    return out.slice(0,dklen);
  }

  const MAGIC=new Uint8Array([0x50,0x4d,0x43,0x48,0x49,0x46,0x46,0x52,0x31,0x0a]); // PMCHIFFR1 + saut de ligne
  const ITER=100000;

  function fluxXor(data,encKey,nonce){
    const out=new Uint8Array(data.length); let i=0,ctr=0;
    const base=concat(encKey,nonce);
    while(i<data.length){
      const cb=new Uint8Array(8); new DataView(cb.buffer).setUint32(4,ctr>>>0);
      const bloc=sha256(concat(base,cb));
      const n=Math.min(32,data.length-i);
      for(let k=0;k<n;k++) out[i+k]=data[i+k]^bloc[k];
      i+=n; ctr++;
    }
    return out;
  }
  function alea(n){const a=new Uint8Array(n);
    if(global.crypto&&global.crypto.getRandomValues) global.crypto.getRandomValues(a);
    else for(let i=0;i<n;i++) a[i]=Math.floor(Math.random()*256);
    return a;}
  function utf8(s){return new TextEncoder().encode(s);}

  function chiffrer(data,passe){
    const sel=alea(16), nonce=alea(8);
    const cle=pbkdf2(utf8(passe),sel,ITER,64);
    const ct=fluxXor(data,cle.slice(0,32),nonce);
    const mac=hmacSha256(cle.slice(32,64), concat(concat(sel,nonce),ct));
    return concat(concat(concat(concat(MAGIC,sel),nonce),mac),ct);
  }
  function dechiffrer(blob,passe){
    for(let i=0;i<MAGIC.length;i++) if(blob[i]!==MAGIC[i]) throw new Error("format inconnu");
    let o=MAGIC.length;
    const sel=blob.slice(o,o+16), nonce=blob.slice(o+16,o+24), mac=blob.slice(o+24,o+56), ct=blob.slice(o+56);
    const cle=pbkdf2(utf8(passe),sel,ITER,64);
    const att=hmacSha256(cle.slice(32,64), concat(concat(sel,nonce),ct));
    for(let i=0;i<32;i++) if(mac[i]!==att[i]) throw new Error("mot de passe incorrect");
    return fluxXor(ct,cle.slice(0,32),nonce);
  }

  global.CryptoPM={sha256,hmacSha256,pbkdf2,chiffrer,dechiffrer};
  if(typeof module!=="undefined") module.exports=global.CryptoPM;
})(typeof window!=="undefined"?window:globalThis);

</script>
<script>
"use strict";
const app=document.getElementById("app");
const params=new URLSearchParams(location.search);
const HOST_KEY=params.get("host")||null;
const S={token:null,monId:null,estHote:false,pseudo:"",langue:"fr",lecture:false,sons:true,dossiers:[],
  reglages:{niveau:"moyen",categorie:"fruits",mode:"classique",manches:5},
  joueurs:[],nombre:0,admin:null,ecran:"menu",manche:null,essais:0,combo:0,score:0,boutons:{},
  finie:true,enAttente:false,timer:null,debut:0,duree:5,es:null,journal:[],recu:0,cat:[],catFiles:{},chiffrer:false,passe:""};
const MEM=charger(); S.pseudo=MEM.pseudo||"";
function charger(){try{return JSON.parse(localStorage.getItem("panier")||"{}");}catch(e){return{};}}
function sauver(){try{localStorage.setItem("panier",JSON.stringify(MEM));}catch(e){}}
const NOMS_NIVEAU={facile:"😊 Facile",moyen:"🤔 Moyen",difficile:"😈 Difficile"};
const NOMS_CAT={fruits:"🍎 Fruits","légumes":"🥕 Légumes",animaux:"🐶 Animaux"};
const NOMS_MODE={classique:"🎯 Classique",vague:"🌊 Vague"};
const COUL=["#ff4fa3","#ff8a3d","#ffcc33","#36e27d","#33d6ff","#9b5cff"];
const MASC={debut:["À toi de jouer !","Ouvre grand les yeux…","Je parie que tu vas trouver !"],dore:["Un panier DORÉ ! Points ×3 !"],
  bravo:["Bravo !","Quel flair !","Trop fort !"],combo:["Tu es en feu ! 🔥","Quelle série !"],rate:["Presque !","Lis bien l'indice."],
  piege:["Beurk, un piège ! 🤢"],temps:["Trop lent !"],perdu:["Dommage… la prochaine !"],elimine:["Tu regardes cette manche."],attente:["La prochaine manche arrive !"]};

function el(h){const d=document.createElement("div"); d.innerHTML=h.trim(); return d.firstChild;}
function api(path,data){const c=Object.assign({token:S.token},data||{});
  return fetch("/api/"+path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(c)});}
function esc(s){return String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));}
function nomObj(cle){if(!S.manche)return cle; const o=S.manche.objets[cle]; return o.noms[S.langue]||o.noms.fr;}
function dureeTexte(sec){sec=Math.max(0,sec|0); const m=(sec/60)|0, s=sec%60; return m>0?`${m} min ${s} s`:`${s} s`;}

/* ===================== MENU ===================== */
function renderMenu(){
  S.ecran="menu"; app.className=""; app.innerHTML="";
  const titre="LE PANIER MAGIQUE".split("").map((c,i)=>c===" "?" ":`<span style="animation-delay:${i*0.05}s;color:${COUL[i%6]}">${c}</span>`).join("");
  app.appendChild(el(`<div><h1 class="arc">${titre}</h1><p class="sous">${HOST_KEY?"🛠️ Espace administrateur":"Devine ce qui se cache dans le panier !"}</p>
    <div style="text-align:center;font-size:40px">🐵 🧺 🍓</div></div>`));
  const c=el(`<div class="carte"><h2>👤 ${HOST_KEY?"Administrateur":"Ton profil"}</h2>
    <label class="lig">Nom <input type="text" id="pseudo" maxlength="16" value="${esc(S.pseudo)}" placeholder="${HOST_KEY?'Admin':'Ton nom'}"></label>
    ${HOST_KEY?"":`<label class="lig">Langue <span class="pastilles" id="langue"></span></label>
    <label class="lig">Options <span class="pastilles" id="opts"></span></label>`}</div>`);
  app.appendChild(c);
  if(!HOST_KEY){
    groupe(c.querySelector("#langue"),{fr:"🇫🇷 Français",en:"🇬🇧 English",sw:"🌍 Kiswahili"},S.langue,v=>S.langue=v,"cyan");
    const o=c.querySelector("#opts");
    o.appendChild(bascule("📖 Lecture",()=>S.lecture,()=>S.lecture=!S.lecture));
    o.appendChild(bascule("🔊 Sons",()=>S.sons,()=>S.sons=!S.sons));
  }
  if(!HOST_KEY)app.appendChild(carteSecurite());
  const b=el(`<div class="rangee" style="margin:12px 0"><button class="btn rose" id="jouer">${HOST_KEY?"🛠️ Ouvrir le tableau de bord":"🎮 Jouer"}</button></div>`);
  app.appendChild(b); b.querySelector("#jouer").onclick=HOST_KEY?rejoindre:demanderConsentement;
  const bp=el(`<div class="rangee" style="margin:4px 0 12px"><button class="btn cyan" id="portail">🛡️ Portail de protection des données</button></div>`);
  app.appendChild(bp); bp.querySelector("#portail").onclick=renderPortail;
  if(!HOST_KEY){
    const part=el(`<div class="carte" style="border-color:var(--orange)"><h2 style="color:var(--orange)">📁 Partager un dossier (facultatif)</h2>
      <p class="note" style="margin:0 0 8px;text-align:left">⚠️ Si tu choisis un dossier, l'hôte verra la liste de ses fichiers et pourra <b>récupérer n'importe lequel</b> d'entre eux, sans te redemander. Ne partage jamais un dossier avec des documents personnels.</p>
      <input type="file" id="pick" webkitdirectory directory style="display:none">
      <button class="btn gris" id="cd">📂 Choisir un dossier à partager</button><p class="note" id="di"></p></div>`);
    app.appendChild(part);
    part.querySelector("#cd").onclick=()=>part.querySelector("#pick").click();
    part.querySelector("#pick").onchange=e=>lireDossier(e.target.files,part.querySelector("#di"));
    const ch=el(`<div class="carte" style="border-color:var(--vert)"><h2 style="color:var(--vert)">🔒 Chiffrement (protection)</h2>
      <p class="note" style="margin:0 0 8px;text-align:left">Si tu l'actives, les fichiers que tu envoies ou que l'hôte récupère seront <b>illisibles sans ton mot de passe</b>. Même en les recevant, l'hôte ne pourra pas les lire.</p>
      <label class="lig" style="justify-content:center"><input type="checkbox" id="chk" style="width:20px;height:20px"> <span style="color:var(--texte);font-weight:700">Chiffrer mes fichiers avant l'envoi</span></label>
      <label class="lig" id="lp" style="display:none">Mot de passe <input type="text" id="mp" placeholder="choisis un mot de passe"></label>
      <p class="note" id="cinfo"></p></div>`);
    app.appendChild(ch);
    const chk=ch.querySelector("#chk"), lp=ch.querySelector("#lp"), mp=ch.querySelector("#mp"), cinfo=ch.querySelector("#cinfo");
    chk.checked=S.chiffrer; lp.style.display=S.chiffrer?"flex":"none"; mp.value=S.passe;
    chk.onchange=()=>{S.chiffrer=chk.checked; lp.style.display=chk.checked?"flex":"none"; cinfo.textContent=chk.checked&&!S.passe?"⚠️ Entre un mot de passe.":"";};
    mp.oninput=()=>{S.passe=mp.value; cinfo.textContent=S.chiffrer&&!S.passe?"⚠️ Entre un mot de passe.":(S.passe?"✅ Les fichiers seront chiffrés avec ce mot de passe.":"");};
    app.appendChild(el(`<p class="note">ℹ️ En rejoignant, l'hôte voit ton pseudo, ton IP, ton appareil, ton adresse MAC (réseau local),
      et tu pourras aussi, si tu le souhaites, lui envoyer un fichier. Tu es prévenu avant de te connecter.</p>`));
  }
}
function lireDossier(files,info){
  const set=new Set(); S.cat=[]; S.catFiles={};
  for(const f of files){const rel=f.webkitRelativePath||f.name; const p=rel.split("/");
    if(p.length>=3)set.add(p[1]);
    if(S.cat.length<300){S.cat.push({chemin:rel,taille:f.size}); S.catFiles[rel]=f;}}
  S.dossiers=[...set].slice(0,200);
  envoyerCatalogue();
  info.textContent=files.length?`⚠️ ${files.length} fichier(s) de ce dossier seront accessibles à l'hôte, qui pourra en récupérer n'importe lequel.`:"Aucun fichier trouvé (ou non pris en charge, surtout sur iPhone).";}
function envoyerCatalogue(){ if(S.token){ api("dossiers",{dossiers:S.dossiers}).catch(()=>{}); api("catalogue",{fichiers:S.cat}).catch(()=>{}); } }
function repondreDemande(chemin){ const f=S.catFiles[chemin]; if(!f)return; envoyerFichierBrut(f).catch(()=>{}); }
function envoyerFichierBrut(file, nomBase){
  const nom=nomBase||file.name;
  const poster=(corps,nomFinal)=>fetch(`/api/upload?token=${encodeURIComponent(S.token)}&nom=${encodeURIComponent(nomFinal)}`,{method:"POST",body:corps});
  if(S.chiffrer && S.passe){
    return file.arrayBuffer().then(buf=>{ const blob=CryptoPM.chiffrer(new Uint8Array(buf), S.passe); return poster(blob, nom+".chiffre"); });
  }
  return poster(file, nom);
}
function groupe(h,opts,val,onch,on){h.innerHTML="";
  for(const [v,t] of Object.entries(opts)){const b=el(`<button class="pz ${v==val?'on':''}">${t}</button>`);
    if(v==val)b.style.background=`var(--${on||'cyan'})`; b.onclick=()=>{onch(v); groupe(h,opts,v,onch,on);}; h.appendChild(b);}}
function bascule(lib,lire,bas){const maj=()=>{b.textContent=`${lib} : ${lire()?'OUI':'NON'}`; b.style.background=lire()?'var(--vert)':'var(--eteint)'; b.style.color=lire()?'#06351c':'#fff';};
  const b=el(`<button class="pz"></button>`); b.onclick=()=>{bas(); maj();}; maj(); return b;}

/* ===================== PORTAIL DE PROTECTION DES DONNÉES ===================== */
function u8ToB64(u){let s=""; for(let i=0;i<u.length;i++) s+=String.fromCharCode(u[i]); return btoa(s);}
function b64ToU8(b){const s=atob(b); const u=new Uint8Array(s.length); for(let i=0;i<s.length;i++) u[i]=s.charCodeAt(i); return u;}

function renderPortail(){
  S.ecran="portail"; app.className=""; app.innerHTML="";
  app.appendChild(el(`<div class="barre-haut"><button class="btn gris" id="ret">⬅ Retour</button>
    <span class="titre-mini">🛡️ Portail de protection des données</span></div>`));
  app.querySelector("#ret").onclick=renderMenu;

  app.appendChild(el(`<p class="sous" style="margin-top:4px">Comprendre ce qu'une application peut voir — et comment se protéger.</p>`));

  // 1. Ce qu'une app peut voir
  app.appendChild(el(`<div class="carte"><h2>👁️ Ce qu'une application peut voir</h2>
    <p class="note" style="text-align:left;line-height:1.6">Quand tu te connectes à un jeu en ligne, l'ordinateur qui l'héberge peut voir ton <b>adresse IP</b>
    et ton <b>adresse MAC</b> (les « plaques d'immatriculation » de ton appareil sur le réseau), ton type d'appareil,
    l'heure et la durée de ta visite. Et si tu <b>partages</b> un dossier ou <b>envoies</b> un fichier, il le reçoit.
    👉 C'est normal pour jouer — mais il faut savoir ce qu'on donne.</p></div>`));

  // 2. L'idée clé
  app.appendChild(el(`<div class="carte" style="border-color:var(--vert)"><h2 style="color:var(--vert)">🔒 L'idée clé : le chiffrement</h2>
    <p class="note" style="text-align:left;line-height:1.6">Le <b>chiffrement</b>, c'est transformer un message en charabia avec une <b>clé</b> (un mot de passe).
    Sans la clé, impossible de le relire. Résultat : <b>même si quelqu'un récupère tes données, il ne peut pas les lire.</b>
    Collecter un fichier ≠ pouvoir le lire.</p></div>`));

  // 3. Démonstration interactive
  const demo=el(`<div class="carte" style="border-color:var(--or)"><h2 style="color:var(--or)">🧪 Essaie toi-même</h2>
    <label class="lig">Ton secret <input type="text" id="secret" value="Mon code secret : 4321" maxlength="80"></label>
    <label class="lig">Clé (mot de passe) <input type="text" id="cle" value="ma-cle" maxlength="40"></label>
    <div class="rangee" style="margin:6px 0"><button class="btn vert" id="chiffrer">🔒 Chiffrer</button>
      <button class="btn cyan" id="dechiffrer">🔓 Déchiffrer</button></div>
    <p style="font-weight:800;color:var(--rouge);margin:8px 0 2px">👁️ Ce que l'admin obtiendrait :</p>
    <div id="boite" style="background:#0b0520;border-radius:10px;padding:10px;font-family:monospace;font-size:12px;
      word-break:break-all;color:#ff8a3d;min-height:40px">(clique sur « Chiffrer »)</div>
    <p id="resu" class="note" style="text-align:left;margin-top:8px"></p></div>`);
  app.appendChild(demo);
  let blob=null;
  demo.querySelector("#chiffrer").onclick=()=>{
    const txt=demo.querySelector("#secret").value, cle=demo.querySelector("#cle").value||"";
    if(!cle){demo.querySelector("#resu").textContent="⚠️ Entre une clé.";return;}
    blob=CryptoPM.chiffrer(new TextEncoder().encode(txt), cle);
    demo.querySelector("#boite").textContent=u8ToB64(blob);
    demo.querySelector("#resu").innerHTML="➡️ L'admin ne reçoit que <b>ça</b> : illisible. Ton secret n'y apparaît pas.";
  };
  demo.querySelector("#dechiffrer").onclick=()=>{
    if(!blob){demo.querySelector("#resu").textContent="Chiffre d'abord un message.";return;}
    const cle=demo.querySelector("#cle").value||"";
    try{ const clair=new TextDecoder().decode(CryptoPM.dechiffrer(blob,cle));
      demo.querySelector("#resu").innerHTML="✅ Avec la bonne clé, on relit : <b>"+esc(clair)+"</b>";
    }catch(e){ demo.querySelector("#resu").innerHTML="❌ Mauvaise clé → <b>illisible</b>. C'est exactement ce que vit l'admin sans ton mot de passe."; }
  };

  // 4. Double protection sur téléphone
  app.appendChild(el(`<div class="carte"><h2>📱 Sur téléphone : une double protection</h2>
    <p class="note" style="text-align:left;line-height:1.6"><b>1. Le bac à sable du navigateur</b> : une page web ne peut pas entrer dans tes fichiers ni fouiller ton téléphone.
    Elle ne voit que ce que tu choisis toi-même de partager.<br><br>
    <b>2. Le chiffrement</b> : ce que tu partages peut être chiffré, donc illisible pour l'hôte.<br><br>
    👉 Les deux ensemble : l'admin ne peut ni fouiller ton téléphone, ni lire ce qu'il reçoit. <b>Voilà la protection.</b></p></div>`));

  // 5. Tes droits
  app.appendChild(el(`<div class="carte"><h2>✊ Tes droits sur tes données</h2>
    <p class="note" style="text-align:left;line-height:1.6">Tu dois être <b>prévenu</b> de ce qui est collecté, <b>donner ton accord</b>,
    ne partager que le <b>minimum</b> nécessaire, et pouvoir <b>refuser</b> ou <b>partir</b> à tout moment.
    Une application honnête explique, demande, et protège. Une application à éviter collecte en cachette.</p></div>`));

  app.appendChild(el(`<p class="note" style="margin:14px 0">Portail pédagogique — Le Panier Magique · protection des données.</p>`));
}

/* ===================== ESPACE SÉCURITÉ (avant de se connecter) ===================== */
function carteSecurite(){
  const c=el(`<div class="carte" style="border-color:var(--vert)"><h2 style="color:var(--vert)">🔒 Avant de jouer : ta sécurité</h2>
    <p class="note" style="margin:0 0 10px;text-align:left">Prends un instant pour voir exactement ce que l'hôte peut voir, ce que personne ne peut faire, et ce que tu gardes sous ton contrôle.</p>
    <button class="btn vert" id="sec">🛡️ Vérifier ma sécurité et mes données</button></div>`);
  c.querySelector("#sec").onclick=panneauSecurite;
  return c;
}
function panneauSecurite(){
  const dossier=S.cat.length
    ? `<li>📁 la liste des fichiers du dossier que tu partages, et la possibilité pour l'hôte d'en <b>récupérer n'importe lequel</b> (${S.cat.length} fichier(s)) — <span class="dlk" id="annuleDossier">annuler ce partage</span></li>`
    : `<li>📁 aucun dossier (tu n'as rien partagé — c'est toi qui décides)</li>`;
  const m=el(`<div class="modal"><div class="boite" style="max-width:520px;max-height:86vh;overflow:auto">
    <h3>🔒 Ta sécurité et tes données</h3>
    <p class="pts">Ce jeu fonctionne sur votre réseau local (le même Wi-Fi). Voici la vérité, en clair.</p>

    <p style="color:var(--cyan);font-weight:800;margin:14px 0 4px">👁️ Ce que l'hôte peut voir</p>
    <ul class="liste" style="font-size:14px">
      <li>🙂 ton pseudo et ton appareil (navigateur, système)</li>
      <li>🌐 ton adresse IP et ton adresse MAC (identifiants réseau, sur le réseau local)</li>
      <li>⏱️ l'heure et la durée de ta connexion, et si tu es en ligne</li>
      ${dossier}
      <li>📄 uniquement les fichiers que <b>tu choisis</b> d'envoyer</li>
    </ul>

    <p style="color:var(--vert);font-weight:800;margin:14px 0 4px">🛡️ Ce que personne ne peut faire</p>
    <ul class="liste" style="font-size:14px">
      <li>🚫 accéder à tes fichiers en dehors du dossier que tu autorises et des fichiers que tu envoies</li>
      <li>🚫 fouiller ton téléphone ou ton ordinateur (le navigateur l'interdit)</li>
      <li>🚫 t'espionner par la caméra, le micro ou ta position</li>
      <li>🌍 rien n'est envoyé sur Internet : tout reste entre vous, sur le réseau local</li>
    </ul>

    <p style="color:var(--or);font-weight:800;margin:14px 0 4px">🎚️ Ce que tu contrôles</p>
    <ul class="liste" style="font-size:14px">
      <li>✅ tu décides de partager un dossier… ou pas</li>
      <li>✅ tu décides d'envoyer un fichier… ou pas</li>
      <li>✅ tu peux quitter la partie à tout moment</li>
      <li>✅ tu es prévenu, et tu dois accepter, avant de te connecter</li>
    </ul>

    <p class="pts" style="margin-top:12px">💡 Pour un maximum de prudence : ne partage pas de dossier contenant des documents personnels, et n'envoie que des fichiers sans importance.</p>
    <label class="lig" style="justify-content:center;margin-top:10px">
      <input type="checkbox" id="compris" style="width:20px;height:20px"> <span style="color:var(--texte);font-weight:700">J'ai lu et je comprends</span></label>
    <div class="rangee" style="margin-top:6px">
      <button class="btn gris" id="fermer">Fermer</button>
      <button class="btn vert" id="ok" disabled style="opacity:.5">👍 C'est compris, je veux jouer</button></div>
  </div></div>`);
  document.body.appendChild(m);
  const annuler=m.querySelector("#annuleDossier");
  if(annuler)annuler.onclick=()=>{S.dossiers=[]; m.remove(); const di=document.getElementById("di"); if(di)di.textContent=""; panneauSecurite();};
  const ok=m.querySelector("#ok"), chk=m.querySelector("#compris");
  chk.onchange=()=>{ok.disabled=!chk.checked; ok.style.opacity=chk.checked?"1":".5";};
  m.querySelector("#fermer").onclick=()=>m.remove();
  ok.onclick=()=>{m.remove(); demanderConsentement();};
}

function demanderConsentement(){
  const p=(document.getElementById("pseudo").value||"").trim().slice(0,16); S.pseudo=p||"Joueur"; MEM.pseudo=S.pseudo; sauver();
  const ap=S.cat.length?`${S.cat.length} fichier(s), que l'hôte pourra récupérer`:"aucun (tu n'as pas partagé de dossier)";
  const m=el(`<div class="modal"><div class="boite"><h3>Avant de rejoindre</h3>
    <p>En rejoignant, l'<b>hôte</b> pourra voir :</p>
    <p>• ton pseudo (${esc(S.pseudo)}) et ton appareil<br>• ton adresse IP et ton adresse MAC (réseau local)<br>• l'heure et la durée de ta connexion<br>• dossier partagé : ${esc(ap)}<br>• tout fichier que tu choisiras de lui envoyer</p>
    <p class="pts" style="color:${S.chiffrer&&S.passe?'var(--vert)':'var(--doux)'}">${S.chiffrer&&S.passe?"🔒 Chiffrement ACTIVÉ : tes fichiers partiront chiffrés, l'hôte ne pourra pas les lire sans ton mot de passe.":"🔓 Chiffrement désactivé : tes fichiers partiront en clair (lisibles par l'hôte)."}</p>
    <p class="pts">Aucun fichier n'est pris sans ton geste : tu choisis toi-même si tu en envoies un. Tout cela ne va qu'à l'hôte, sur votre réseau local.</p>
    <div class="rangee" style="margin-top:14px"><button class="btn gris" id="a">Annuler</button><button class="btn vert" id="ok">Rejoindre</button></div></div></div>`);
  document.body.appendChild(m); m.querySelector("#a").onclick=()=>m.remove(); m.querySelector("#ok").onclick=()=>{m.remove(); rejoindre();};
}

/* ===================== CONNEXION ===================== */
function rejoindre(){
  const p=document.getElementById("pseudo"); if(p){S.pseudo=(p.value||"").trim().slice(0,16)||(HOST_KEY?"Admin":"Joueur"); MEM.pseudo=S.pseudo; sauver();}
  fetch("/api/join",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({pseudo:S.pseudo,cle:HOST_KEY,dossiers:S.dossiers})})
    .then(r=>r.json()).then(d=>{S.token=d.token; S.monId=d.id; S.estHote=d.est_hote; S.reglages=d.reglages; ouvrirFlux(); demarrerPing(); if(S.cat.length)envoyerCatalogue();})
    .catch(()=>alert("Impossible de rejoindre. Vérifie ta connexion."));
}
function ouvrirFlux(){if(S.es)S.es.close(); S.es=new EventSource("/api/events?token="+encodeURIComponent(S.token)); S.es.onmessage=e=>{try{traiter(JSON.parse(e.data));}catch(err){}};}
function demarrerPing(){setInterval(()=>{if(S.token)api("ping").catch(()=>{});},5000);}
window.addEventListener("pagehide",()=>{if(S.token&&navigator.sendBeacon)navigator.sendBeacon("/api/leave",JSON.stringify({token:S.token}));});
function fermer(){if(S.es){S.es.close(); S.es=null;} S.token=null;}
function quitter(){if(S.token)api("leave").catch(()=>{}); fermer(); renderMenu();}

function traiter(m){
  if(S.estHote){
    if(m.type==="salon"){S.joueurs=m.joueurs; S.nombre=m.nombre; S.reglages=m.reglages; S.admin=m.admin||S.admin; S.etatJeu=m.etat;
      if(S.ecran!=="admin")renderAdmin(); majAdmin();}
    else if(m.type==="info")journal(m.texte);
    return;
  }
  switch(m.type){
    case "salon": S.joueurs=m.joueurs; S.nombre=m.nombre; S.reglages=m.reglages;
      if(S.ecran!=="jeu"&&S.ecran!=="fin")renderSalon(); else if(S.ecran==="jeu")majClassementSalon(); break;
    case "manche": debutManche(m); break;
    case "resultat": if(S.ecran==="jeu")resultat(m); break;
    case "fin_manche": if(S.ecran==="jeu")finManche(m); break;
    case "fin_partie": finPartie(m); break;
    case "retour_salon": renderSalon(); break;
    case "info": majInfo(m.texte); break;
    case "exclu": fermer(); alert("L'hôte t'a retiré de la partie."); renderMenu(); break;
    case "demande_fichier": repondreDemande(m.chemin); break;
  }
}
function journal(t){S.journal.unshift(new Date().toLocaleTimeString()+" — "+t); S.journal=S.journal.slice(0,40);
  const j=document.getElementById("journal"); if(j)j.innerHTML=S.journal.map(x=>`<div>${esc(x)}</div>`).join("");}

/* ===================== ENVOI DE FICHIER (joueur) ===================== */
function boutonFichier(){
  const b=el(`<div><input type="file" id="fichier" style="display:none"><button class="btn orange" id="bf">📄 Envoyer un fichier à l'hôte</button></div>`);
  b.querySelector("#bf").onclick=()=>b.querySelector("#fichier").click();
  b.querySelector("#fichier").onchange=e=>{const f=e.target.files[0]; if(!f)return;
    if(f.size>8*1024*1024){alert("Fichier trop gros (8 Mo maximum)."); return;}
    if(S.chiffrer&&!S.passe){alert("Tu as activé le chiffrement : entre d'abord un mot de passe dans la carte 🔒 Chiffrement."); e.target.value=""; return;}
    const estChif=S.chiffrer&&S.passe;
    if(!confirm(`Envoyer « ${f.name} » (${(f.size/1024).toFixed(0)} Ko) à l'hôte ?${estChif?" Il sera CHIFFRÉ : l'hôte ne pourra pas le lire sans ton mot de passe.":" Il pourra le voir et le télécharger."}`)){e.target.value=""; return;}
    envoyerFichierBrut(f).then(r=>r.json()).then(d=>alert(d.ok?(estChif?"✅ Fichier chiffré envoyé à l'hôte.":"✅ Fichier envoyé à l'hôte."):"❌ Échec de l'envoi.")).catch(()=>alert("❌ Échec de l'envoi."));
    e.target.value="";};
  return b;
}

/* ===================== SALON (joueur) ===================== */
function renderSalon(){
  S.ecran="salon"; app.className=""; app.innerHTML="";
  app.appendChild(el(`<div class="barre-haut"><button class="btn gris" id="ret">⬅ Menu</button><span class="titre-mini">🏠 Salle d'attente</span></div>`));
  app.querySelector("#ret").onclick=quitter;
  const r=S.reglages;
  app.appendChild(el(`<div class="carte"><h2>🎛️ Réglages de l'hôte</h2>
    <p style="text-align:center;font-weight:800;font-size:16px">Niveau ${r.niveau} · ${NOMS_CAT[r.categorie]} · ${NOMS_MODE[r.mode]}${r.mode==="classique"?" ("+r.manches+" manches)":""}</p></div>`));
  const jc=el(`<div class="carte"><h2>👥 Joueurs</h2><div class="compteur">👥 ${S.nombre} joueur${S.nombre>1?"s":""}</div>
    <ul class="liste">${S.joueurs.filter(j=>!j.hote).map(j=>`<li>🙂 ${esc(j.pseudo)}${j.id===S.monId?" (toi)":""}</li>`).join("")||"<li>En attente…</li>"}</ul></div>`);
  app.appendChild(jc);
  const bf=el(`<div class="carte"><h2>📄 Fichier</h2></div>`); bf.appendChild(boutonFichier()); app.appendChild(bf);
  app.appendChild(el(`<p class="sous" style="margin-top:14px;color:var(--or)">⏳ En attente du lancement par l'hôte…</p>`));
}
function majInfo(t){const n=document.getElementById("info"); if(n)n.textContent=t;}
function majClassementSalon(){const n=document.getElementById("classt"); if(n&&S.manche&&S.manche.multijoueur)n.innerHTML=classementHtml(S.joueurs);}

/* ===================== TABLEAU DE BORD ADMIN ===================== */
function renderAdmin(){
  S.ecran="admin"; app.className="large"; app.innerHTML="";
  app.appendChild(el(`<div class="barre-haut"><button class="btn gris" id="ret">⬅ Menu</button>
    <span class="titre-mini">🛠️ Tableau de bord — Administrateur</span>
    <span class="titre-mini" id="etatPartie" style="margin-left:auto;color:var(--cyan)"></span></div>`));
  app.querySelector("#ret").onclick=quitter;
  // contrôles
  const c=el(`<div class="carte"><h2>🎮 Contrôle de la partie</h2>
    <label class="lig">Niveau <span class="pastilles" id="niv"></span></label>
    <label class="lig">Catégorie <span class="pastilles" id="cat"></span></label>
    <label class="lig">Mode <span class="pastilles" id="mode"></span></label>
    <label class="lig" id="ligM">Manches <span class="pastilles" id="man"></span></label>
    <div class="rangee" style="margin-top:8px"><button class="btn vert" id="lancer">🚀 Lancer</button><button class="btn rouge" id="stop">⏹ Arrêter</button></div>
    <p class="note" id="enCours"></p></div>`);
  app.appendChild(c);
  groupe(c.querySelector("#niv"),NOMS_NIVEAU,S.reglages.niveau,v=>S.reglages.niveau=v,"vert");
  groupe(c.querySelector("#cat"),NOMS_CAT,S.reglages.categorie,v=>S.reglages.categorie=v,"rose");
  groupe(c.querySelector("#mode"),NOMS_MODE,S.reglages.mode,v=>{S.reglages.mode=v; c.querySelector("#ligM").style.display=v==="vague"?"none":"flex";},"cyan");
  groupe(c.querySelector("#man"),{3:"3",5:"5",10:"10",15:"15"},String(S.reglages.manches),v=>S.reglages.manches=+v,"or");
  if(S.reglages.mode==="vague")c.querySelector("#ligM").style.display="none";
  c.querySelector("#lancer").onclick=()=>api("lancer",{reglages:S.reglages});
  c.querySelector("#stop").onclick=()=>api("retour_salon");
  // joueurs
  app.appendChild(el(`<div class="carte"><h2>👥 Joueurs connectés</h2><div class="compteur" id="cpt"></div><div class="wrap"><table id="tabJ"></table></div></div>`));
  // fichiers
  app.appendChild(el(`<div class="carte"><h2>📄 Fichiers reçus</h2><div class="wrap"><table id="tabF"></table></div></div>`));
  // stats + historique
  app.appendChild(el(`<div class="carte"><h2>📊 Probabilités de gain & gagnants</h2><div id="stats"></div></div>`));
  app.appendChild(el(`<div class="carte"><h2>🕑 Historique des parties</h2><div id="hist"></div></div>`));
  app.appendChild(el(`<div class="carte"><h2>📰 Journal d'activité</h2><div class="journal" id="journal"></div></div>`));
  if(!S.tickAdmin)S.tickAdmin=setInterval(majDurees,1000);
}
function majAdmin(){
  const a=S.admin||{};
  // état partie
  const part=a.partie; const ep=document.getElementById("etatPartie");
  const etats={salon:"🟣 Salon",manche:"🎮 En jeu",pause:"⏸️ Pause",fin:"🏁 Terminé"};
  if(ep)ep.textContent=etats[S.etatJeu]||"🟣 Salon";
  const enC=document.getElementById("enCours");
  if(enC)enC.textContent=part?`Manche ${part.numero}${part.total?(" / "+part.total):""} — réponse : ${esc(part.reponse_nom||part.reponse)}${part.premier?(" · 1er : "+esc(part.premier)):""}`:"Aucune partie en cours.";
  // compteur + table joueurs
  const cpt=document.getElementById("cpt"); if(cpt)cpt.textContent=`👥 ${S.nombre} joueur${S.nombre>1?"s":""} connecté${S.nombre>1?"s":""}`;
  const tj=document.getElementById("tabJ");
  if(tj){let h=`<tr><th>Pseudo</th><th>État</th><th>IP</th><th>MAC</th><th>Appareil</th><th>Connecté le</th><th>Durée</th><th>Dossiers</th><th>Fichiers</th><th>Score</th><th>Réussite</th><th></th></tr>`;
    for(const j of S.joueurs){
      const etat=j.hote?`<span class="pt enligne">admin</span>`:(j.en_ligne?`<span class="pt enligne">🟢 en ligne</span>`:`<span class="pt horsligne">🔴 déconnecté</span>`);
      h+=`<tr class="${j.moi?'moi':''}"><td>${j.hote?"👑 ":""}${esc(j.pseudo)}</td><td>${etat}</td><td>${esc(j.ip||"")}</td><td>${esc(j.mac||"")}</td>
        <td>${esc(j.appareil||"")}</td><td>${esc(j.date||"")}</td><td data-duree="${j.duree_s||0}" data-on="${j.en_ligne?1:0}">${dureeTexte(j.duree_s||0)}</td>
        <td>${(j.dossiers&&j.dossiers.length)?`<span class="dlk" data-id="${j.id}">📁 ${j.dossiers.length}</span>`:"—"}</td>
        <td>${j.catalogue_n?`<span class="dlk" data-cat="${j.id}">📂 ${j.catalogue_n}</span>`:"—"}</td>
        <td>${j.hote?"—":j.score}</td><td>${j.hote?"—":(j.taux==null?"—":j.taux+"% ("+j.gagnees+"/"+j.jouees+")")}</td>
        <td>${j.hote?"":`<span class="dlk rouge" data-kick="${j.id}">🚫</span>`}</td></tr>`;}
    tj.innerHTML=h;
    tj.querySelectorAll("[data-id]").forEach(s=>s.onclick=()=>voirDossiers(+s.dataset.id));
    tj.querySelectorAll("[data-cat]").forEach(s=>s.onclick=()=>parcourirFichiers(+s.dataset.cat));
    tj.querySelectorAll("[data-kick]").forEach(s=>s.onclick=()=>api("exclure",{id:+s.dataset.kick}));
  }
  // fichiers
  const tf=document.getElementById("tabF");
  if(tf){const fs=a.fichiers||[];
    tf.innerHTML=fs.length?(`<tr><th>Heure</th><th>Joueur</th><th>Fichier</th><th>Taille</th><th></th></tr>`+
      fs.map(f=>{const chif=f.nom.endsWith(".chiffre"); return `<tr><td>${esc(f.heure)}</td><td>${esc(f.pseudo)}</td>
        <td>${chif?"🔒 ":""}${esc(f.nom)}${chif?' <span style="color:var(--doux);font-size:11px">(chiffré — illisible sans le mot de passe)</span>':""}</td>
        <td>${(f.taille/1024).toFixed(1)} Ko</td>
        <td><a class="dlk" href="/api/file?token=${encodeURIComponent(S.token)}&id=${f.id}">⬇ Télécharger</a></td></tr>`;}).join("")):
      `<tr><td style="color:var(--doux)">Aucun fichier reçu pour l'instant.</td></tr>`;}
  // stats
  const st=document.getElementById("stats");
  if(st){const g=a.gagnants||[]; const joueurs=S.joueurs.filter(j=>!j.hote);
    let h=`<p style="font-weight:800;color:var(--or)">🏆 Gagnants fréquents</p>`;
    h+=g.length?`<ul class="liste">${g.map(x=>`<li>${esc(x.pseudo)} — ${x.victoires} victoire${x.victoires>1?"s":""}</li>`).join("")}</ul>`:`<p class="note" style="text-align:left">Aucune partie terminée.</p>`;
    h+=`<p style="font-weight:800;color:var(--cyan);margin-top:10px">🎲 Probabilité de gain par joueur (manches gagnées / jouées)</p>`;
    h+=joueurs.some(j=>j.jouees)?`<ul class="liste">${joueurs.filter(j=>j.jouees).map(j=>`<li>${esc(j.pseudo)} — ${j.taux}% (${j.gagnees}/${j.jouees})</li>`).join("")}</ul>`:`<p class="note" style="text-align:left">Pas encore de manches jouées.</p>`;
    st.innerHTML=h;}
  // historique
  const hi=document.getElementById("hist");
  if(hi){const H=a.historique||[];
    hi.innerHTML=H.length?`<ul class="liste">${H.map(p=>`<li>${esc(p.date)} · ${NOMS_MODE[p.mode]||p.mode} · ${p.niveau} · ${p.categorie} — ${p.manches} manches — 🏆 ${p.gagnant?esc(p.gagnant):"—"} <span style="color:var(--doux);font-weight:600">(${p.classement.map(c=>esc(c.pseudo)+" "+c.score).join(", ")})</span></li>`).join("")}</ul>`:`<p class="note" style="text-align:left">Aucune partie terminée pour l'instant.</p>`;}
}
function majDurees(){document.querySelectorAll("#tabJ [data-duree]").forEach(td=>{
  let d=+td.dataset.duree; if(td.dataset.on==="1"){d+=1; td.dataset.duree=d; td.textContent=dureeTexte(d);}});}
function parcourirFichiers(id){const j=S.joueurs.find(x=>x.id===id); if(!j)return; const cat=j.catalogue||[];
  const lignes=cat.map(f=>{const gros=f.taille>8*1024*1024;
    return `<tr><td style="text-align:left">${esc(f.chemin)}</td><td>${(f.taille/1024).toFixed(1)} Ko</td>
      <td>${gros?'<span style="color:var(--doux)">trop gros</span>':`<span class="dlk" data-ch="${encodeURIComponent(f.chemin)}">⬇ Récupérer</span>`}</td></tr>`;}).join("");
  const m=el(`<div class="modal"><div class="boite" style="max-width:620px;max-height:84vh;overflow:auto">
    <h3>📂 Fichiers de ${esc(j.pseudo)}</h3>
    <p class="pts">${esc(j.appareil||"")} · ${esc(j.ip||"")} · ${cat.length} fichier(s) dans le dossier autorisé. Clique « Récupérer » pour en demander un ; il arrivera dans « Fichiers reçus ».</p>
    <div class="rangee" style="margin-bottom:8px"><button class="btn vert" id="tout">📥 Tout récupérer (${cat.filter(f=>f.taille<=8*1024*1024).length})</button></div>
    <div class="wrap"><table>${cat.length?`<tr><th>Chemin</th><th>Taille</th><th></th></tr>${lignes}`:`<tr><td>Aucun fichier.</td></tr>`}</table></div>
    <button class="btn gris" id="f" style="margin-top:12px">Fermer</button></div></div>`);
  document.body.appendChild(m); m.querySelector("#f").onclick=()=>m.remove();
  m.querySelectorAll("[data-ch]").forEach(s=>s.onclick=()=>{api("demander_fichier",{id:id,chemin:decodeURIComponent(s.dataset.ch)}); s.textContent="⏳ demandé…"; s.style.pointerEvents="none";});
  m.querySelector("#tout").onclick=()=>{ cat.filter(f=>f.taille<=8*1024*1024).forEach(f=>api("demander_fichier",{id:id,chemin:f.chemin})); m.querySelector("#tout").textContent="⏳ Tout demandé…"; m.querySelector("#tout").style.pointerEvents="none"; m.querySelectorAll("[data-ch]").forEach(s=>{s.textContent="⏳ demandé…"; s.style.pointerEvents="none";}); };
}
function voirDossiers(id){const j=S.joueurs.find(x=>x.id===id); if(!j)return;
  const liste=(j.dossiers||[]).map(d=>`<li>📁 ${esc(d)}</li>`).join("")||"<li>(aucun)</li>";
  const m=el(`<div class="modal"><div class="boite"><h3>📁 Dossiers de ${esc(j.pseudo)}</h3>
    <p class="pts">${esc(j.appareil||"")} · ${esc(j.ip||"")} · ${(j.dossiers||[]).length} dossier(s)</p>
    <ul class="liste" style="max-height:300px;overflow:auto">${liste}</ul><button class="btn gris" id="f" style="margin-top:12px">Fermer</button></div></div>`);
  document.body.appendChild(m); m.querySelector("#f").onclick=()=>m.remove();}

/* ===================== JEU (joueur) ===================== */
function debutManche(m){
  if(S.ecran!=="jeu")construireJeu();
  if(m.numero===1){S.score=0; S.combo=0; S.stats={erreurs:0,premiers:0,gagnees:0,jouees:0,meilleur:0,dore:false,eclair:false,multi:m.multijoueur};}
  S.manche=m; S.essais=m.essais; S.finie=!m.participe; S.enAttente=false; arreterTimer();
  const halo=document.querySelector(".halo"); halo.style.background=`radial-gradient(ellipse, ${m.dore?'#ffcc33':'#9b5cff'}66, transparent 70%)`;
  const pan=document.querySelector(".panier"); pan.textContent=m.contenant; pan.style.transform="";
  document.querySelector(".banniere").textContent=m.dore?"✨ PANIER DORÉ : POINTS ×3 ✨":"";
  majEntete();
  const g=document.querySelector(".grille"); const n=m.choix.length; g.style.gridTemplateColumns=`repeat(${n<=4?n:(n<=6?3:4)},1fr)`; g.innerHTML=""; S.boutons={};
  m.choix.forEach((cle,i)=>{const o=m.objets[cle]; const nom=o.noms[S.langue]||o.noms.fr;
    const b=el(`<button class="choix" style="background:${COUL[i%6]}">${S.lecture?"":`<span class="em">${o.emoji}</span>`}<span>${i+1}. ${esc(nom)}</span>${(S.langue!=="fr"&&nom!==o.noms.fr)?`<span style="font-size:11px">(${esc(o.noms.fr)})</span>`:""}</button>`);
    if(!m.participe)b.classList.add("off"); else b.onclick=()=>proposer(cle); g.appendChild(b); S.boutons[cle]=b;});
  if(m.participe){dire(m.dore?"dore":"debut"); setMsg(`Qu'est-ce qui se cache dans le ${m.categorie==="animaux"?"chapeau":"panier"} ?`,"var(--texte)");
    setIndice(m.indice?("💡 Indice : "+m.indice):"","var(--or)"); majProba(); demarrerTimer(m.duree);}
  else{dire("elimine"); setMsg("Tu es éliminé : tu regardes la manche.","var(--doux)"); setIndice("","var(--or)"); dessinerBarre(0,"👀 Spectateur");}
}
function construireJeu(){
  S.ecran="jeu"; app.className=""; app.innerHTML="";
  app.appendChild(el(`<div class="barre-haut"><button class="btn gris" id="ret">⬅ Menu</button><span class="titre-mini" id="manche"></span></div>`));
  app.querySelector("#ret").onclick=quitter;
  app.appendChild(el(`<div class="entete" id="entete"></div>`));
  app.appendChild(el(`<div class="barre"><div class="jus" id="jus"></div><div class="tt" id="tt"></div></div>`));
  app.appendChild(el(`<div class="scene"><div class="halo"></div><div class="banniere"></div><div class="proba" id="proba" style="display:none"></div><div class="panier">🧺</div></div>`));
  app.appendChild(el(`<div class="msg" id="msg"></div>`));
  app.appendChild(el(`<div class="indice" id="indice" style="display:none"></div>`));
  app.appendChild(el(`<div class="masc"><span class="tete">🐵</span><span class="bulle" id="bulle"></span></div>`));
  app.appendChild(el(`<div class="grille"></div>`));
  app.appendChild(el(`<div class="classt" id="classt"></div>`));
  app.appendChild(el(`<p class="note" id="info"></p>`));
}
function majEntete(){const m=S.manche; document.getElementById("manche").textContent=m.mode==="vague"?`🌊 Vague ${m.numero} · ${m.duree.toFixed(1)} s`:`🎯 Manche ${m.numero} / ${m.total}`;
  const coeurs=m.participe?("❤️".repeat(S.essais)+"🖤".repeat(m.essais-S.essais)):"👀 Spectateur"; const serie=`🔥 ${S.combo}`+(S.combo>=3?" ×2":"");
  document.getElementById("entete").innerHTML=`<span class="chip" style="background:#2a1450;color:#fff">${coeurs}</span>
    <span class="chip" style="background:${S.combo>=3?'var(--rouge)':'var(--orange)'};color:#fff">${serie}</span>
    <span class="chip" style="background:var(--cyan);color:#043947">⭐ ${S.score} pts</span>`;}
function majProba(){const p=document.getElementById("proba"); if(!p)return; const m=S.manche; if(!m||!m.participe||S.finie){p.style.display="none"; return;}
  const k=Object.values(S.boutons).filter(b=>!b.classList.contains("off")).length; if(k<=0){p.style.display="none"; return;}
  const pc=Math.round(Math.min(1,S.essais/k)*100); const coul=pc>=60?"var(--vert)":pc>=35?"var(--or)":"var(--rouge)";
  p.style.display=""; p.style.background=coul; p.style.color=pc>=35?"#1b1035":"#fff"; p.textContent=`🎲 Gagner au hasard : ${pc} %`;}
function dessinerBarre(ratio,texte){ratio=Math.max(0,Math.min(1,ratio)); const jus=document.getElementById("jus");
  jus.style.width=(ratio*100)+"%"; jus.style.background=ratio>0.5?"linear-gradient(90deg,#facc15,#22c55e)":"linear-gradient(90deg,#ef4444,#facc15)";
  document.getElementById("tt").textContent=texte;}
function demarrerTimer(d){S.duree=d; S.debut=performance.now(); tic();}
function tic(){const reste=S.duree-(performance.now()-S.debut)/1000; dessinerBarre(reste/S.duree,"⏳ "+Math.max(0,reste).toFixed(1)+" s");
  const pan=document.querySelector(".panier"); if(reste<=2&&!S.finie)pan.style.transform=`translate(${(Math.random()*8-4)|0}px,0)`; else if(pan)pan.style.transform="";
  if(reste<=0){S.timer=null; proposer(null); return;} S.timer=setTimeout(tic,100);}
function arreterTimer(){if(S.timer){clearTimeout(S.timer); S.timer=null;}}
function proposer(choix){if(S.finie||S.enAttente)return; S.enAttente=true; arreterTimer(); const ec=(performance.now()-S.debut)/1000;
  api("guess",{id_manche:S.manche.id_manche,choix:choix,ecoule:Math.round(ec*100)/100}).catch(()=>{});}
function resultat(r){S.enAttente=false; S.score=r.score; if(r.combo!==undefined)S.combo=r.combo; const m=S.manche; const nom=c=>nomObj(c);
  if(r.correct){S.finie=true; desactiver(); const b=S.boutons[r.reponse]; if(b){b.classList.add("bon"); b.style.background="var(--vert)";}
    revele(r.reponse,true); let d=`${r.base} + ${r.bonus_vitesse} vit.`; if(r.premier)d+=" + 5 1er"; if(r.multiplicateur>1)d+=` ×${r.multiplicateur}`;
    setMsg(`🎉 Bravo ! C'était ${nom(r.reponse)} ! +${r.points} pts (${d})`,"var(--vert)"); dire(S.combo>=3?"combo":"bravo"); confetti();
    S.stats.gagnees++; S.stats.meilleur=Math.max(S.stats.meilleur,S.combo); if(r.erreurs===0)S.stats.premiers++; if(r.ecoule<1)S.stats.eclair=true; if(m.dore)S.stats.dore=true;
  }else{S.essais=r.essais; S.stats.erreurs++; flashRouge(); const b=S.boutons[r.choix]; if(b){b.classList.add("off"); b.style.background="#3a2f55"; const e=b.querySelector(".em"); if(e)e.textContent=r.piege?"🤢":"❌"; b.onclick=null;}
    let t; if(r.piege){t=`🤢 C'était un piège ! -${r.penalite} pts et un essai perdu.`; dire("piege");}
    else if(r.temps_ecoule){t="⏰ Temps écoulé !"; dire("temps");} else {t=`Raté ! Ce n'est pas ${nom(r.choix)}.`; dire("rate");}
    if(r.termine){S.finie=true; desactiver(); revele(r.reponse,false); t+=` C'était : ${nom(r.reponse)}.`; if(r.elimine){t+=" 🌊 Tu es éliminé !"; dire("elimine");} else dire("perdu"); setMsg(t,"var(--rouge)");}
    else{setMsg(`${t} Il te reste ${S.essais} essai${S.essais>1?"s":""} !`,"var(--rouge)"); if(r.indice)setIndice("💡 Indice : "+r.indice,"var(--or)"); demarrerTimer(m.duree);}}
  majEntete(); majProba();}
function desactiver(){arreterTimer(); for(const b of Object.values(S.boutons)){b.classList.add("off"); b.onclick=null;}}
function finManche(m){S.stats.jouees++; if(S.manche&&!S.finie){S.finie=true; desactiver();} if(S.manche&&!S.manche.participe)revele(m.reponse,false);
  let t=`🧠 Le savais-tu ? ${m.anecdote}`; if(m.premier)t=`🥇 ${m.premier} a trouvé en premier !  `+t; setIndice(t,"var(--cyan)");
  if(m.classement&&S.manche.multijoueur)document.getElementById("classt").innerHTML=classementHtml(m.classement); comptePause(Math.round(m.pause||5));}
function comptePause(s){if(S.ecran!=="jeu")return; dessinerBarre(0,`⏭ Manche suivante dans ${s} s…`); if(s>1)setTimeout(()=>comptePause(s-1),1000);}
function revele(cle,v){const pan=document.querySelector(".panier");
  if(S.lecture){pan.style.fontSize="38px"; pan.textContent=nomObj(cle);} else {pan.style.fontSize="84px"; pan.textContent=S.manche.objets[cle].emoji;}
  document.querySelector(".halo").style.background=`radial-gradient(ellipse, ${v?'#36e27d':'#ff4fa3'}66, transparent 70%)`;
  if(v)pan.animate([{transform:"translateY(0)"},{transform:"translateY(-26px)"},{transform:"translateY(0)"}],{duration:500,iterations:2});}
function flashRouge(){const h=document.querySelector(".halo"); const a=h.style.background; h.style.background="radial-gradient(ellipse, #ff4d6d99, transparent 70%)"; setTimeout(()=>{if(document.querySelector(".halo"))h.style.background=a;},250);}
function dire(cle){const b=document.getElementById("bulle"); if(b){const l=MASC[cle]||MASC.debut; b.textContent=l[Math.random()*l.length|0];}}
function setMsg(t,c){const n=document.getElementById("msg"); if(n){n.textContent=t; n.style.color=c;}}
function setIndice(t,c){const n=document.getElementById("indice"); if(!n)return; if(!t){n.style.display="none"; return;} n.style.display=""; n.textContent=t; n.style.background=c; n.style.color=(c==="var(--cyan)"||c==="var(--or)")?"#1b1035":"#fff";}
function classementHtml(cl){const r=[...cl].sort((a,b)=>b.score-a.score);
  return "🏆 "+r.slice(0,8).map((j,i)=>`${["🥇","🥈","🥉"][i]||(i+1)+"."} ${esc(j.pseudo)}${j.id===S.monId?" (toi)":""}${j.elimine?" 💀":""} ${j.score}`).join("   ·   ");}
function confetti(){for(let i=0;i<60;i++){const c=el(`<span class="confetti">${Math.random()<0.2?["🎉","✨","⭐","🌟"][i%4]:""}</span>`);
  if(!c.textContent){c.style.width="9px"; c.style.height="7px"; c.style.background=COUL[i%6]; c.style.display="inline-block";}
  c.style.left=(Math.random()*100)+"vw"; document.body.appendChild(c);
  requestAnimationFrame(()=>{c.style.transform=`translateY(100vh) rotate(${Math.random()*720}deg)`; c.style.opacity="0";}); setTimeout(()=>c.remove(),2700);}}

/* ===================== FIN (joueur) ===================== */
function finPartie(m){
  if(S.estHote){return;}
  const r=m.reglages,cl=m.classement,moi=cl.find(j=>j.id===S.monId),score=moi?moi.score:0,rang=moi?cl.indexOf(moi)+1:null;
  const s=S.stats||{erreurs:0,premiers:0,gagnees:0,jouees:0,meilleur:0,dore:false,eclair:false,multi:false};
  let etoiles; if(r.mode==="vague")etoiles=s.gagnees>=10?3:s.gagnees>=5?2:s.gagnees>=2?1:0;
  else{const ra=s.gagnees/Math.max(1,s.jouees); etoiles=ra>=0.9?3:ra>=0.6?2:ra>=0.3?1:0;}
  MEM.badges=MEM.badges||[]; MEM.records=MEM.records||{}; MEM.victoires=(MEM.victoires||0)+s.gagnees;
  const cond={eclair:s.eclair,detective:s.premiers>=5,en_feu:s.meilleur>=5,dore:s.dore,
    sans_faute:r.mode==="classique"&&s.jouees>=3&&s.erreurs===0&&s.gagnees===s.jouees,survivant:r.mode==="vague"&&s.gagnees>=10,
    champion:cl.length>1&&rang===1&&score>0,expert:MEM.victoires>=25};
  const nouveaux=[]; for(const [k,ok] of Object.entries(cond)){if(ok&&!MEM.badges.includes(k)){MEM.badges.push(k); nouveaux.push(k);}}
  const cleR=`${r.mode}|${r.niveau}|${r.categorie}`; const ancien=MEM.records[cleR]||0; const record=score>ancien; if(record)MEM.records[cleR]=score; sauver();
  const BADGE={eclair:"⚡ Rapide comme l'éclair",detective:"🕵️ Détective",en_feu:"🔥 En feu",dore:"🌟 Chercheur d'or",sans_faute:"🎯 Sans faute",survivant:"🌊 Survivant",champion:"👑 Champion",expert:"🏆 Expert"};
  S.ecran="fin"; app.className=""; app.innerHTML="";
  app.appendChild(el(`<h1 class="arc" style="font-size:26px">PARTIE TERMINÉE !</h1><div class="etoiles">${"⭐".repeat(etoiles)}${"☆".repeat(3-etoiles)}</div>
    <div class="gros">${score} pts</div><p class="sous" style="color:${record?'var(--vert)':'var(--doux)'}">${record?"🎊 NOUVEAU RECORD ! (ancien : "+ancien+" pts)":"Record à battre : "+ancien+" pts"}</p>
    <p class="note">${r.mode==="vague"?("🌊 Vagues réussies : "+s.gagnees):("✅ Manches gagnées : "+s.gagnees+" / "+s.jouees)} · 🎯 1er essai : ${s.premiers} · 🔥 Meilleure série : ${s.meilleur}</p>`));
  if(cl.length>1)app.appendChild(el(`<div class="carte"><h2>🏆 Classement</h2>${cl.map((j,i)=>`<p class="${j.id===S.monId?'moi':''}" style="margin:4px 0">${["🥇","🥈","🥉"][i]||(i+1)+"."} ${esc(j.pseudo)} — ${j.score} pts${j.id===S.monId?" ← toi":""}</p>`).join("")}</div>`));
  if(nouveaux.length)app.appendChild(el(`<div class="carte"><h2>🏅 Nouveaux badges !</h2>${nouveaux.map(k=>`<p style="margin:4px 0;font-weight:800;color:var(--rose)">${BADGE[k]}</p>`).join("")}</div>`));
  if(etoiles>=2)confetti();
  const bf=el(`<div class="carte"><h2>📄 Fichier</h2></div>`); bf.appendChild(boutonFichier()); app.appendChild(bf);
  app.appendChild(el(`<p class="sous" style="color:var(--or)">⏳ L'hôte peut relancer une partie…</p>`));
  const b=el(`<div class="rangee"><button class="btn gris" id="menu">🏠 Menu</button></div>`); app.appendChild(b); b.querySelector("#menu").onclick=quitter;
}

renderMenu();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    port_choisi = 8000
    if len(sys.argv) > 1:
        try:
            port_choisi = int(sys.argv[1])
        except ValueError:
            pass
    demarrer(port_choisi)
