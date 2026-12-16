"""
dechiffrer.py — relire un fichier .chiffre du Panier Magique
=============================================================

Pour la personne qui possède le mot de passe (le joueur, ou le professeur qui
fait la démonstration). Sans le bon mot de passe, impossible de lire le fichier.

Usage graphique :   python dechiffrer.py
Usage console   :   python dechiffrer.py fichier.chiffre
"""

import os
import sys

import chiffrement


def nom_sortie(chemin):
    return chemin[:-len(".chiffre")] if chemin.endswith(".chiffre") else chemin + ".dechiffre"


def dechiffrer_fichier(chemin, passe):
    with open(chemin, "rb") as f:
        blob = f.read()
    data = chiffrement.dechiffrer(blob, passe)   # lève ValueError si mot de passe faux
    sortie = nom_sortie(chemin)
    with open(sortie, "wb") as f:
        f.write(data)
    return sortie


def lancer_console(chemin=None):
    if chemin is None:
        chemin = input("Fichier .chiffre à ouvrir : ").strip().strip('"')
    if not os.path.exists(chemin):
        print("Fichier introuvable :", chemin)
        return
    passe = input("Mot de passe : ")
    try:
        sortie = dechiffrer_fichier(chemin, passe)
        print("✅ Déchiffré avec succès :", sortie)
    except ValueError as e:
        print("❌", e)


def lancer_gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox

    FOND, CARTE, TEXTE, OR, VERT = "#120833", "#22134d", "#f7f3ff", "#ffcc33", "#36e27d"
    fen = tk.Tk()
    fen.title("Déchiffrer un fichier — Le Panier Magique")
    fen.geometry("520x300")
    fen.configure(bg=FOND)

    tk.Label(fen, text="🔑 Déchiffrer un fichier .chiffre", font=("Segoe UI", 15, "bold"),
             bg=FOND, fg=OR).pack(pady=(18, 4))
    tk.Label(fen, text="Choisis le fichier chiffré et entre le mot de passe.\nSans le bon mot de passe, le fichier reste illisible.",
             font=("Segoe UI", 10), bg=FOND, fg=TEXTE, justify="center").pack()

    var_fichier = tk.StringVar(value="")
    cadre = tk.Frame(fen, bg=FOND)
    cadre.pack(pady=10)
    tk.Entry(cadre, textvariable=var_fichier, width=34, font=("Segoe UI", 10)).pack(side="left", padx=4)

    def choisir():
        c = filedialog.askopenfilename(filetypes=[("Fichiers chiffrés", "*.chiffre"), ("Tous", "*.*")])
        if c:
            var_fichier.set(c)
    tk.Button(cadre, text="Parcourir…", command=choisir, bg=CARTE, fg=TEXTE, relief="flat").pack(side="left")

    reg = tk.Frame(fen, bg=FOND)
    reg.pack(pady=4)
    tk.Label(reg, text="Mot de passe :", bg=FOND, fg=TEXTE, font=("Segoe UI", 10)).pack(side="left", padx=4)
    var_passe = tk.StringVar(value="")
    tk.Entry(reg, textvariable=var_passe, show="•", width=22, font=("Segoe UI", 11)).pack(side="left")

    var_statut = tk.StringVar(value="")
    tk.Label(fen, textvariable=var_statut, bg=FOND, fg=VERT, font=("Segoe UI", 10, "bold"), wraplength=480).pack(pady=8)

    def dechiffrer():
        chemin = var_fichier.get().strip()
        if not os.path.exists(chemin):
            messagebox.showwarning("Fichier", "Choisis d'abord un fichier valide.")
            return
        try:
            sortie = dechiffrer_fichier(chemin, var_passe.get())
            var_statut.set("✅ Déchiffré : " + sortie)
        except ValueError as e:
            var_statut.set("❌ " + str(e))

    tk.Button(fen, text="🔓 Déchiffrer", command=dechiffrer, bg=VERT, fg="#06351c",
              font=("Segoe UI", 11, "bold"), relief="flat", padx=16, pady=6).pack(pady=6)
    fen.mainloop()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] != "--console":
        lancer_console(sys.argv[1])
    elif "--console" in sys.argv:
        lancer_console()
    else:
        try:
            lancer_gui()
        except Exception as e:
            print("Interface graphique indisponible (", e, ") — mode console.")
            lancer_console()
