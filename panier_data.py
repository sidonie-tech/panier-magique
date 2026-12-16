"""Données et utilitaires partagés du Panier Magique (aucune dépendance Tkinter)."""
import socket
import uuid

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


def nom_element(categorie, cle, langue="fr"):
    noms = CATEGORIES[categorie]["elements"][cle]["noms"]
    return noms.get(langue, noms["fr"])

