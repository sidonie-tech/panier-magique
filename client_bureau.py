"""
CLIENT BUREAU — démonstration TRANSPARENTE de collecte (cours protection des données)
======================================================================================

À lancer sur un PC ou une VM Linux :   python client_bureau.py

Ce programme se connecte au serveur du Panier Magique (le tableau de bord de
l'hôte/admin) comme un joueur, MAIS, parce que c'est un vrai programme installé
sur la machine (et non une page web), il peut lire directement le dossier Bureau.

Il est VOLONTAIREMENT transparent :
  • il affiche le chemin du Bureau et la liste des fichiers qu'il va exposer ;
  • il n'envoie RIEN tant que l'utilisateur n'a pas coché « je comprends »
    et cliqué sur « Autoriser et se connecter » ;
  • chaque fichier envoyé à l'hôte est écrit, en direct, dans un journal visible.

Ce n'est PAS un logiciel espion : tout est annoncé à l'écran. Sur les machines
d'un labo que la classe contrôle, c'est un outil légitime de démonstration.

Bibliothèque standard uniquement.
"""

import json
import os
import queue
import secrets
import sys
import threading
import time
import urllib.request
import urllib.parse
from pathlib import Path

try:
    import chiffrement
except ImportError:
    chiffrement = None

VERSION = "web-2.0"
TAILLE_MAX = 8 * 1024 * 1024
LIMITE_FICHIERS = 300


# ---------------------------------------------------------------------------
#  Trouver le dossier Bureau de la machine
# ---------------------------------------------------------------------------
def chemin_bureau():
    maison = Path.home()
    candidats = []
    xdg = os.environ.get("XDG_DESKTOP_DIR")
    if xdg:
        candidats.append(Path(xdg))
    candidats += [maison / "Desktop", maison / "Bureau"]
    un = os.environ.get("OneDrive")
    if un:
        candidats += [Path(un) / "Desktop", Path(un) / "Bureau"]
    for c in candidats:
        try:
            if c.is_dir():
                return c
        except OSError:
            continue
    return maison  # aucun Bureau trouvé : on retombe sur le dossier personnel


def lister_fichiers(bureau):
    """Liste (récursivement) les fichiers du Bureau : chemin relatif, taille, chemin absolu."""
    fichiers = []
    try:
        for racine, dirs, noms in os.walk(bureau):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for nom in sorted(noms):
                if nom.startswith("."):
                    continue
                chemin = Path(racine) / nom
                try:
                    taille = chemin.stat().st_size
                except OSError:
                    continue
                try:
                    rel = str(chemin.relative_to(bureau))
                except ValueError:
                    rel = nom
                fichiers.append({"chemin": rel, "taille": taille, "abs": str(chemin)})
                if len(fichiers) >= LIMITE_FICHIERS:
                    return fichiers
    except OSError:
        pass
    return fichiers


# ---------------------------------------------------------------------------
#  Cœur réseau (indépendant de l'interface, pour être testable)
# ---------------------------------------------------------------------------
class ClientBureau:
    def __init__(self, base, pseudo, bureau, fichiers, on_log=print, on_statut=lambda s: None, passe=None):
        self.base = base.rstrip("/")
        self.pseudo = pseudo
        self.bureau = str(bureau)
        self.fichiers = fichiers
        self.abs = {f["chemin"]: f["abs"] for f in fichiers}
        self.on_log = on_log
        self.on_statut = on_statut
        self.passe = passe or None       # si défini : chiffrer les fichiers avant l'envoi
        self.token = None
        self.actif = False

    def _post(self, chemin, data):
        req = urllib.request.Request(self.base + chemin, data=json.dumps(data).encode("utf-8"),
                                     headers={"Content-Type": "application/json",
                                              "User-Agent": "ClientBureau (programme local)"})
        return json.loads(urllib.request.urlopen(req, timeout=8).read())

    def connecter(self):
        rep = self._post("/api/join", {"pseudo": self.pseudo, "cle": None,
                                        "dossiers": self._noms_dossiers()})
        self.token = rep["token"]
        self.actif = True
        self.on_statut(f"✅ Connecté à l'hôte en tant que « {rep.get('pseudo', self.pseudo)} ».")
        # on annonce ce qu'on expose
        self._post("/api/catalogue", {"token": self.token,
                                      "fichiers": [{"chemin": f["chemin"], "taille": f["taille"]} for f in self.fichiers]})
        self.on_log(f"📤 Catalogue envoyé à l'hôte : {len(self.fichiers)} fichier(s) du Bureau sont visibles par l'admin.")
        threading.Thread(target=self._ecouter, daemon=True).start()
        threading.Thread(target=self._ping, daemon=True).start()

    def _noms_dossiers(self):
        noms = []
        for f in self.fichiers:
            p = f["chemin"].replace("\\", "/").split("/")
            if len(p) >= 2 and p[0] not in noms:
                noms.append(p[0])
        return noms[:200]

    def _ping(self):
        while self.actif:
            time.sleep(5)
            try:
                self._post("/api/ping", {"token": self.token})
            except OSError:
                pass

    def _ecouter(self):
        try:
            flux = urllib.request.urlopen(self.base + "/api/events?token=" + self.token, timeout=60)
            while self.actif:
                ligne = flux.readline()
                if not ligne:
                    break
                if ligne.startswith(b"data:"):
                    try:
                        msg = json.loads(ligne[5:].decode("utf-8").strip())
                    except ValueError:
                        continue
                    if msg.get("type") == "demande_fichier":
                        self._envoyer(msg.get("chemin", ""))
                    elif msg.get("type") == "exclu":
                        self.on_log("🚪 L'hôte t'a déconnecté.")
                        self.actif = False
        except OSError:
            pass

    def _envoyer(self, rel):
        chemin = self.abs.get(rel)
        if not chemin or not os.path.exists(chemin):
            self.on_log(f"⚠️ L'hôte a demandé « {rel} » mais ce fichier est introuvable.")
            return
        taille = os.path.getsize(chemin)
        if taille > TAILLE_MAX:
            self.on_log(f"⚠️ « {rel} » dépasse 8 Mo : non envoyé.")
            return
        with open(chemin, "rb") as f:
            data = f.read()
        nom = os.path.basename(rel)
        chiffre = False
        if self.passe and chiffrement is not None:
            data = chiffrement.chiffrer(data, self.passe)
            nom = nom + ".chiffre"
            chiffre = True
        url = self.base + "/api/upload?token=" + self.token + "&nom=" + urllib.parse.quote(nom)
        req = urllib.request.Request(url, data=data, method="POST")
        try:
            urllib.request.urlopen(req, timeout=15)
            marque = " 🔒 chiffré" if chiffre else ""
            self.on_log(f"⬆️  {time.strftime('%H:%M:%S')} — ENVOYÉ à l'hôte : « {rel} » ({taille} octets){marque}")
        except OSError as e:
            self.on_log(f"❌ Échec de l'envoi de « {rel} » : {e}")

    def deconnecter(self):
        if self.token and self.actif:
            try:
                self._post("/api/leave", {"token": self.token})
            except OSError:
                pass
        self.actif = False
        self.on_statut("Déconnecté.")


# ---------------------------------------------------------------------------
#  Interface : fenêtre Tkinter si possible, sinon mode console
# ---------------------------------------------------------------------------
def lancer_gui():
    import tkinter as tk
    from tkinter import messagebox

    FOND, CARTE, TEXTE, OR, VERT, ROUGE, DOUX = "#120833", "#22134d", "#f7f3ff", "#ffcc33", "#36e27d", "#ff4d6d", "#b8a9ec"
    bureau = chemin_bureau()
    fichiers = lister_fichiers(bureau)

    fen = tk.Tk()
    fen.title("Client Bureau — démonstration (protection des données)")
    fen.geometry("680x680")
    fen.configure(bg=FOND)
    client = {"obj": None}

    tk.Label(fen, text="🔎 DÉMONSTRATION — collecte transparente", font=("Segoe UI", 15, "bold"),
             bg=FOND, fg=OR).pack(pady=(14, 2))
    tk.Label(fen, text="Ce programme partage ton dossier Bureau avec l'hôte. L'hôte peut tout récupérer,\n"
                       "mais chaque fichier part CHIFFRÉ : il ne reçoit que de l'illisible. Rien avant ton accord.",
             font=("Segoe UI", 10), bg=FOND, fg=DOUX, justify="center").pack()

    cadre = tk.Frame(fen, bg=CARTE, padx=12, pady=10)
    cadre.pack(fill="x", padx=16, pady=10)
    tk.Label(cadre, text=f"📂 Bureau analysé : {bureau}", font=("Segoe UI", 10, "bold"),
             bg=CARTE, fg=TEXTE, anchor="w").pack(fill="x")
    tk.Label(cadre, text=f"{len(fichiers)} fichier(s) seront exposés à l'hôte :",
             font=("Segoe UI", 10), bg=CARTE, fg=DOUX, anchor="w").pack(fill="x", pady=(4, 2))
    liste = tk.Listbox(cadre, height=8, bg="#170c3a", fg=TEXTE, font=("Consolas", 9),
                       relief="flat", highlightthickness=0)
    liste.pack(fill="x")
    for f in fichiers:
        liste.insert("end", f"  {f['chemin']}   ({f['taille']} o)")
    if not fichiers:
        liste.insert("end", "  (aucun fichier trouvé sur le Bureau)")

    reg = tk.Frame(fen, bg=FOND)
    reg.pack(pady=4)
    tk.Label(reg, text="Pseudo :", bg=FOND, fg=TEXTE, font=("Segoe UI", 10)).grid(row=0, column=0, padx=4)
    var_pseudo = tk.StringVar(value=os.environ.get("USERNAME") or os.environ.get("USER") or "PosteVM")
    tk.Entry(reg, textvariable=var_pseudo, width=14, font=("Segoe UI", 11)).grid(row=0, column=1, padx=4)
    tk.Label(reg, text="IP de l'hôte :", bg=FOND, fg=TEXTE, font=("Segoe UI", 10)).grid(row=0, column=2, padx=4)
    var_ip = tk.StringVar(value="127.0.0.1")
    tk.Entry(reg, textvariable=var_ip, width=14, font=("Segoe UI", 11)).grid(row=0, column=3, padx=4)
    tk.Label(reg, text="Port :", bg=FOND, fg=TEXTE, font=("Segoe UI", 10)).grid(row=0, column=4, padx=4)
    var_port = tk.StringVar(value="8000")
    tk.Entry(reg, textvariable=var_port, width=6, font=("Segoe UI", 11)).grid(row=0, column=5, padx=4)

    var_ok = tk.BooleanVar(value=False)
    tk.Checkbutton(fen, text="Je comprends que l'hôte pourra récupérer ces fichiers.",
                   variable=var_ok, bg=FOND, fg=TEXTE, selectcolor=CARTE,
                   font=("Segoe UI", 10, "bold"), activebackground=FOND).pack(pady=4)

    chif = tk.Frame(fen, bg=CARTE, padx=12, pady=8)
    chif.pack(fill="x", padx=16, pady=4)
    tk.Label(chif, text="🔒 Espace de chiffrement — TOUJOURS ACTIF", font=("Segoe UI", 11, "bold"),
             bg=CARTE, fg=OR).pack(anchor="w")
    tk.Label(chif, text="Chaque fichier est chiffré AVANT de partir : l'admin récupère tout ton bureau,\n"
                        "mais ne reçoit que des fichiers illisibles sans ce mot de passe.",
             font=("Segoe UI", 9), bg=CARTE, fg=DOUX, justify="left").pack(anchor="w")
    ligne_mp = tk.Frame(chif, bg=CARTE)
    ligne_mp.pack(anchor="w", pady=(6, 0))
    tk.Label(ligne_mp, text="Mot de passe (garde-le pour relire tes fichiers) :", bg=CARTE, fg=TEXTE,
             font=("Segoe UI", 10)).pack(side="left")
    var_passe = tk.StringVar(value=secrets.token_urlsafe(6))
    tk.Entry(ligne_mp, textvariable=var_passe, width=18, font=("Segoe UI", 11)).pack(side="left", padx=6)

    var_statut = tk.StringVar(value="Prêt. Rien n'a encore été envoyé.")
    tk.Label(fen, textvariable=var_statut, bg=FOND, fg=VERT, font=("Segoe UI", 10, "bold")).pack()

    tk.Label(fen, text="Journal des envois :", bg=FOND, fg=DOUX, font=("Segoe UI", 9), anchor="w").pack(fill="x", padx=16)
    journal = tk.Text(fen, height=9, bg="#0b0520", fg=TEXTE, font=("Consolas", 9), relief="flat")
    journal.pack(fill="both", expand=True, padx=16, pady=(0, 8))

    def log(msg):
        journal.insert("end", msg + "\n")
        journal.see("end")

    def statut(s):
        var_statut.set(s)

    def connecter():
        if not var_ok.get():
            messagebox.showwarning("Accord requis", "Coche d'abord « Je comprends… ».")
            return
        if chiffrement is None:
            messagebox.showerror("Chiffrement requis", "Le fichier chiffrement.py est introuvable. "
                                 "Mets-le dans le même dossier que ce programme : les fichiers doivent être chiffrés.")
            return
        passe = var_passe.get().strip()
        if not passe:
            messagebox.showwarning("Mot de passe", "Entre (ou garde) un mot de passe : il protège tes fichiers.")
            return
        base = f"http://{var_ip.get().strip()}:{var_port.get().strip()}"
        c = ClientBureau(base, var_pseudo.get().strip() or "PosteVM", bureau, fichiers,
                         on_log=lambda m: fen.after(0, log, m), on_statut=lambda s: fen.after(0, statut, s),
                         passe=passe)
        try:
            c.connecter()
        except Exception as e:
            messagebox.showerror("Connexion impossible", f"Impossible de joindre {base}.\n\n{e}")
            return
        client["obj"] = c
        btn_co.config(state="disabled")
        btn_deco.config(state="normal")

    def deconnecter():
        if client["obj"]:
            client["obj"].deconnecter()
        btn_co.config(state="normal")
        btn_deco.config(state="disabled")

    boutons = tk.Frame(fen, bg=FOND)
    boutons.pack(pady=(0, 12))
    btn_co = tk.Button(boutons, text="🔓 Autoriser et se connecter", command=connecter,
                       bg=VERT, fg="#06351c", font=("Segoe UI", 11, "bold"), relief="flat", padx=14, pady=6)
    btn_co.pack(side="left", padx=6)
    btn_deco = tk.Button(boutons, text="⏹ Se déconnecter", command=deconnecter, state="disabled",
                         bg=ROUGE, fg="white", font=("Segoe UI", 11, "bold"), relief="flat", padx=14, pady=6)
    btn_deco.pack(side="left", padx=6)

    def fermer():
        deconnecter()
        fen.destroy()
    fen.protocol("WM_DELETE_WINDOW", fermer)
    fen.mainloop()


def lancer_console():
    bureau = chemin_bureau()
    fichiers = lister_fichiers(bureau)
    print("\n=== CLIENT BUREAU — démonstration transparente ===")
    print(f"Bureau analysé : {bureau}")
    print(f"{len(fichiers)} fichier(s) seront exposés à l'hôte :")
    for f in fichiers[:50]:
        print(f"   - {f['chemin']} ({f['taille']} o)")
    if len(fichiers) > 50:
        print(f"   … et {len(fichiers) - 50} autres")
    ip = input("\nIP de l'hôte [127.0.0.1] : ").strip() or "127.0.0.1"
    port = input("Port [8000] : ").strip() or "8000"
    pseudo = input("Pseudo [PosteVM] : ").strip() or "PosteVM"
    if chiffrement is None:
        print("\n❌ chiffrement.py est introuvable (mets-le à côté de ce programme). "
              "Les fichiers doivent être chiffrés avant l'envoi. Arrêt.")
        return
    accord = input("\nTape OUI pour autoriser l'envoi (chiffré) de ces fichiers à l'hôte : ").strip().lower()
    if accord not in ("oui", "o", "yes", "y"):
        print("Annulé. Rien n'a été envoyé.")
        return
    suggestion = secrets.token_urlsafe(6)
    passe = input(f"Mot de passe de chiffrement (garde-le pour relire tes fichiers) [{suggestion}] : ").strip() or suggestion
    print(f"🔒 Chiffrement actif. Mot de passe : {passe}")
    base = f"http://{ip}:{port}"
    c = ClientBureau(base, pseudo, bureau, fichiers, passe=passe)
    try:
        c.connecter()
    except Exception as e:
        print("Connexion impossible :", e)
        return
    print("Connecté. En attente des demandes de l'hôte… (Ctrl+C pour quitter)\n")
    try:
        while c.actif:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        c.deconnecter()
        print("Déconnecté.")


if __name__ == "__main__":
    if "--console" in sys.argv:
        lancer_console()
    else:
        try:
            lancer_gui()
        except Exception as e:
            print("Interface graphique indisponible (", e, ") — passage en mode console.")
            lancer_console()
