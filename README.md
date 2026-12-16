# ✨ Le Panier Magique

Jeu de devinette (fruits, légumes, animaux) développé dans le cadre d'un **cours de protection des données**.
Le projet sert à montrer, de façon concrète et transparente, quelles informations une application peut
collecter sur les personnes qui s'y connectent — pour ensuite étudier comment les protéger.

> ⚠️ **Usage pédagogique uniquement.** La collecte d'adresses IP/MAC, de noms de dossiers et de fichiers se fait
> **avec l'accord explicite** de l'utilisateur, prévenu avant de se connecter. À n'utiliser que sur des machines
> et avec des personnes qui en sont informées (par exemple un labo de classe).

## Le principe du jeu

Un élément est caché dans un panier. Le joueur doit deviner lequel en cliquant sur le bon bouton.

- 3 essais par manche, **5 secondes par essai**, un indice après chaque erreur.
- 3 niveaux (Facile, Moyen, Difficile), 3 catégories (Fruits, Légumes, Animaux).
- 2 modes : Classique (nombre de manches fixe) et Vague (le temps diminue, une erreur élimine).
- Points, séries (combo ×2), panier doré (×3), piège, badges, étoiles, record, probabilité de gain affichée.

## Les composants du projet

| Fichier | Rôle |
|---|---|
| `panier_magique_web.py` | **Serveur web** : l'hôte le lance, les joueurs rejoignent via un navigateur (téléphone ou PC). Contient un **tableau de bord administrateur** (surveillance, historique, fichiers reçus). |
| `panier_data.py` | Données du jeu (éléments, indices, badges…), partagées. **Doit rester à côté** de `panier_magique_web.py`. |
| `page.html` | Code source de la page web (il est aussi intégré dans le serveur ; ce fichier sert de référence lisible). |
| `client_bureau.py` | **Client natif transparent** pour PC / VM Linux : lit le dossier Bureau de la machine et envoie à l'hôte, en affichant tout, les fichiers qu'il demande. |
| `panier_magique.py` | **Version application de bureau** (fenêtre Tkinter), multijoueur en réseau local. |

## Lancer la version web

Sur l'ordinateur qui héberge :

```bash
python panier_magique_web.py
```

Le programme affiche un lien pour l'hôte (`http://127.0.0.1:8000/?host=…`) et des liens pour les joueurs.
Les joueurs, **sur le même réseau**, ouvrent l'adresse de l'hôte dans leur navigateur. Rien à installer côté joueur.

> Au premier lancement, **autoriser Python dans le pare-feu** (réseaux privés), sinon personne ne peut se connecter.

## Fonctionnalités côté administrateur (hôte)

- Nombre de joueurs connectés, en direct.
- Tableau par joueur : pseudo, **IP**, **adresse MAC** (via la table ARP, sur le réseau local), appareil,
  **date et heure de connexion**, **durée**, **état** (en ligne / déconnecté).
- **Fichiers reçus** (téléchargeables) et, si un joueur a partagé un dossier, possibilité de **récupérer** ses fichiers.
- **Historique des parties**, gagnants fréquents, **probabilité de gain** par joueur.

## Côté joueur : sécurité et consentement

Avant de se connecter, le joueur dispose d'un espace **« 🔒 Ma sécurité »** qui explique précisément ce que
l'hôte peut voir, ce que personne ne peut faire, et ce qu'il contrôle. Il doit confirmer avoir compris, puis
accepter, avant de rejoindre. Le partage d'un dossier et l'envoi d'un fichier sont toujours des gestes volontaires.

## Réseau : machines virtuelles (VirtualBox)

- **NAT (par défaut)** : depuis la VM, l'hôte est joignable à l'adresse spéciale **`http://10.0.2.2:8000`**.
- **Accès par pont (bridged)** : la VM reçoit une adresse sur le vrai réseau et utilise la même adresse que les téléphones.

## Remarques techniques

- Python 3, **bibliothèque standard uniquement** (aucune dépendance à installer).
- Le partage de dossier via navigateur fonctionne sur Chrome / Edge / Android ; très limité sur iPhone (Safari).
- Les fichiers reçus sont rangés dans un dossier `fichiers_recus/` (ignoré par Git).
