"""
chiffrement.py — chiffrement de fichiers pour Le Panier Magique (protection des données)
==========================================================================================

But pédagogique : montrer que, même si l'admin récupère un fichier, il ne peut pas
le lire sans le mot de passe. Le fichier est chiffré AVANT de quitter l'appareil.

Schéma (bibliothèque standard uniquement, donc rien à installer) :
  • clé dérivée du mot de passe par PBKDF2-HMAC-SHA256 (sel aléatoire, 100 000 itérations) ;
  • flux de chiffrement en mode compteur : bloc_i = SHA256(cle_chiffre || nonce || i), XOR avec les données ;
  • intégrité et vérification du mot de passe par HMAC-SHA256 (on chiffre puis on signe).

Format du fichier .chiffre :
  MAGIC(10) | sel(16) | nonce(8) | hmac(32) | données_chiffrées

⚠️ Note honnête pour le cours : en vrai production on utiliserait AES-GCM (via la
bibliothèque « cryptography »). Ici on compose des primitives standard et sûres
(PBKDF2, SHA-256, HMAC) pour rester 100 % portable. Le principe de protection est le même.
"""

import hashlib
import hmac
import secrets
import struct

MAGIC = b"PMCHIFFR1\n"          # 10 octets, pour reconnaître nos fichiers
ITERATIONS = 100_000
TAILLE_SEL = 16
TAILLE_NONCE = 8
TAILLE_HMAC = 32


def _deriver(passe, sel):
    cle = hashlib.pbkdf2_hmac("sha256", passe.encode("utf-8"), sel, ITERATIONS, dklen=64)
    return cle[:32], cle[32:]    # (clé de chiffrement, clé d'authentification)


def _flux_xor(data, cle_chiffre, nonce):
    """Mode compteur : on XOR les données avec SHA256(cle || nonce || compteur)."""
    sortie = bytearray(len(data))
    i = 0
    compteur = 0
    while i < len(data):
        bloc = hashlib.sha256(cle_chiffre + nonce + struct.pack(">Q", compteur)).digest()
        n = min(len(bloc), len(data) - i)
        for k in range(n):
            sortie[i + k] = data[i + k] ^ bloc[k]
        i += n
        compteur += 1
    return bytes(sortie)


def chiffrer(data, passe):
    """Chiffre des octets avec un mot de passe ; renvoie le fichier .chiffre (octets)."""
    sel = secrets.token_bytes(TAILLE_SEL)
    nonce = secrets.token_bytes(TAILLE_NONCE)
    cle_chiffre, cle_mac = _deriver(passe, sel)
    chiffre = _flux_xor(data, cle_chiffre, nonce)
    signature = hmac.new(cle_mac, sel + nonce + chiffre, hashlib.sha256).digest()
    return MAGIC + sel + nonce + signature + chiffre


def dechiffrer(blob, passe):
    """Déchiffre un fichier .chiffre. Lève ValueError si le mot de passe est faux
    ou si le fichier a été modifié."""
    if blob[:len(MAGIC)] != MAGIC:
        raise ValueError("Ce fichier n'est pas un fichier chiffré du Panier Magique.")
    o = len(MAGIC)
    sel = blob[o:o + TAILLE_SEL]
    nonce = blob[o + TAILLE_SEL:o + TAILLE_SEL + TAILLE_NONCE]
    signature = blob[o + TAILLE_SEL + TAILLE_NONCE:o + TAILLE_SEL + TAILLE_NONCE + TAILLE_HMAC]
    chiffre = blob[o + TAILLE_SEL + TAILLE_NONCE + TAILLE_HMAC:]
    cle_chiffre, cle_mac = _deriver(passe, sel)
    attendu = hmac.new(cle_mac, sel + nonce + chiffre, hashlib.sha256).digest()
    if not hmac.compare_digest(signature, attendu):
        raise ValueError("Mot de passe incorrect, ou fichier altéré.")
    return _flux_xor(chiffre, cle_chiffre, nonce)


def est_chiffre(blob):
    return blob[:len(MAGIC)] == MAGIC
