# -*- coding: utf-8 -*-
"""Injecte le chapitre PDA d'accueil Frontier dans Extras/PDA/PDA.yaml +
PDA.csv (PHASE 1 du plan de retention).

Pourquoi un outil et pas la GUI : `core.pda_mission.create_chapter` ne sait
produire que SubjectKilled / BlockDestroyed / ItemsPickedUp, force
`Visibility: Always` et ne gere ni StartMessage ni chapitre sans objectif.
On construit donc l'arbre avec les memes primitives (`create_entry`) en
calquant l'indentation et l'EOL sur un chapitre existant.

Securite : le round-trip PDA.yaml et PDA.csv par nos parseurs est
BYTE-IDENTIQUE (verifie sur les 38 434 lignes / 6 790 cles) -- seul le bloc
ajoute apparait dans le diff.

Idempotent : si `pda_Frontier_Wakeup` existe deja, rien n'est ecrit.

Usage :
    python tools/_frontier_pda.py                 # apercu (dry-run)
    python tools/_frontier_pda.py --apply         # ecrit dev + verifie
    python tools/_frontier_pda.py --apply --scenario <chemin>
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.csv_handler import parse_csv_text, render_csv
from core.yamllite.model import create_entry
from core.yamllite.parser import parse_yaml_text

CHAPTER_KEY = "pda_Frontier_Wakeup"
JOURNAL_KEY = "pda_Frontier_VigieJournal"
VIDEO_KEY = "pda_Frontier_PhenixVideo"
CONTRAT_CHASSE_KEY = "pda_Frontier_ContratChasse"

# (cle, EN, FR) -- la colonne FR est obligatoire : PDA.csv est a 100 % traduit.
TEXTES = [
    ("pda_Frontier_Wakeup", "Welcome to Frontier",
     "Bienvenue sur Frontier"),
    ("pda_Frontier_Wakeup_D",
     "Station Vigie-1 is gone. You woke up on a hostile world, centuries "
     "after the Phoenix Transfer fired. The galaxy you left is at war -- "
     "and nobody is coming to look for you. This is your mission log: it "
     "tells you what to do now, and what it is all for.",
     "La station Vigie-1 n'est plus. Tu t'es réveillé sur un monde hostile, "
     "des siècles après le déclenchement du Transfert Phénix. La galaxie "
     "que tu as quittée est en guerre — et personne ne viendra te "
     "chercher. Voici ton journal de mission : il te dit quoi faire "
     "maintenant, et à quoi tout cela sert."),
    ("pda_Frontier_Start",
     "Briefing: open the PDA, read each step, then head out.",
     "Briefing : ouvre le PDA, lis chaque étape, puis sors."),
    ("pda_Frontier_Done",
     "Protocol Phoenix: standby. One day, we will return.",
     "Protocole Phénix : en attente. Un jour, nous rentrerons."),

    ("pda_Frontier_T1", "Wake up", "Le réveil"),
    ("pda_Frontier_T1_A",
     "Read the briefing, receive your kit ON FOOT (tick it yourself)",
     "Lire le briefing, recevoir ton paquetage À PIED (coche-le toi-même)"),
    ("pda_Frontier_T1_D",
     "You have no shelter, no faction, no orders. Before anything else: "
     "breathe, drink, eat what you can find. Tick this step and the UCH "
     "drops your kit on your position: an experimental 30mm rifle with 100 "
     "rounds, sniper and pistol rounds, rations, bandages. READ THIS: the "
     "rifle is a unique prototype, its rounds cannot be reproduced -- the "
     "technology died with the Phoenix. Four rounds bring down a turret; "
     "once the last round is gone, the rifle is scrap. WARNING: receive "
     "your kit ON FOOT. Do not board any vehicle before you see the rifle "
     "in your inventory -- a vehicle without a cargo bay cannot take the "
     "drop. Next step -- mount up ONLY after the rifle is in your hands, "
     "then follow the guide to a hostile outpost.",
     "Tu n'as ni abri, ni faction, ni ordre. Avant tout le reste : "
     "respire, bois, mange ce que tu trouves. Coche cette étape et l'UCH "
     "largue ton paquetage sur ta position : un fusil de précision 30 mm "
     "expérimental avec 100 cartouches, des balles de sniper et de "
     "pistolet, des rations, des bandages. À LIRE : ce fusil est un "
     "prototype unique, ses cartouches ne peuvent pas être reproduites -- "
     "la technologie est morte avec Phénix. Quatre balles tombent une "
     "tourelle ; une fois la dernière partie, l'arme est ferraille. "
     "ATTENTION : reçois ton paquetage À PIED. Ne monte sur aucun véhicule "
     "avant de voir le fusil dans ton inventaire -- un véhicule sans soute "
     "ne peut pas recevoir le largage. Étape suivante -- monte sur ton "
     "véhicule SEULEMENT une fois le fusil en main, puis suis le guide "
     "vers un avant-poste hostile."),
    ("pda_Frontier_T1_OK", "Briefing read.", "Briefing lu."),

    ("pda_Frontier_T7", "Your first tool", "Ton premier outil"),
    ("pda_Frontier_T7_A", "Craft or find a Survival Tool",
     "Fabriquer ou trouver un outil de survie"),
    ("pda_Frontier_T7_D",
     "The wreck near your landing site holds a survival tool -- or craft "
     "one at any constructor. It mines, it scans, it cuts: everything you "
     "do on this planet runs through it. Next step -- sweep the ground "
     "with it and find iron.",
     "L'épave près de ton point de chute contient un outil de survie -- ou "
     "fabrique-en à n'importe quel constructeur. Il mine, il scanne, il "
     "coupe : tout ce que tu feras sur cette planète passe par lui. Étape "
     "suivante -- balaye le sol avec et trouve du fer."),
    ("pda_Frontier_T7_OK", "Survival tool acquired.",
     "Outil de survie acquis."),


    ("pda_Frontier_T9", "Hands in the rock", "Les mains dans la roche"),
    ("pda_Frontier_T9_A", "Collect 50 units of iron ore",
     "Collecter 50 unités de minerai de fer"),
    ("pda_Frontier_T9_D",
     "Mine or pick up the iron rocks found by your scan: collected rock "
     "or drilled ore, both count. Fifty units: enough for your first "
     "batch of plates. Next step -- armor.",
     "Mine ou ramasse les roches de fer repérées au scan : roche ramassée "
     "ou minerai extrait, les deux comptent. Cinquante unités : de quoi "
     "tailler tes premières plaques. Étape suivante -- l'armure."),
    ("pda_Frontier_T9_OK", "Iron collected.", "Fer collecté."),

    ("pda_Frontier_T10", "The soldier's skin", "La peau du soldat"),
    ("pda_Frontier_T10_A", "Equip the Frontier Light armor",
     "Équiper l'armure Frontier Light"),
    ("pda_Frontier_T10_D",
     "The Frontier Light armor in your kit: wear it from your inventory. "
     "It will not stop a turret round -- it stops what comes after. Next "
     "step -- the hostile outpost your PDA marked.",
     "L'armure Frontier Light est dans ton kit : équipe-la depuis ton "
     "inventaire. Elle n'arrêtera pas un tir de tourelle -- elle arrête ce "
     "qui vient après. Étape suivante -- l'avant-poste hostile que ton PDA "
     "a marqué."),
    ("pda_Frontier_T10_OK", "Armor equipped.", "Armure équipée."),

    ("pda_Frontier_T2", "Spot a hostile base", "Repérer une base hostile"),
    ("pda_Frontier_T2_A", "Follow the PDA guide",
     "Suivre le guide du PDA"),
    ("pda_Frontier_T2_D",
     "Open your PDA map: a hostile outpost is marked, and your HUD will "
     "carry a guide arrow to it. Walk the route once, observe -- turrets, "
     "patrols, the layout of the walls. Do not attack it yet: you have "
     "nothing to break armour with. Next step -- get close enough for the "
     "supply drop.",
     "Ouvre la carte de ton PDA : un avant-poste hostile y est marqué, et "
     "ton HUD affiche une flèche de guidage. Fais la route une fois, "
     "observe — tourelles, patrouilles, disposition des murs. Ne "
     "l'attaque pas encore : tu n'as rien pour percer du blindage. Étape "
     "suivante — approche assez pour le largage."),
    ("pda_Frontier_T2_OK", "Hostile outpost located.",
     "Avant-poste hostile localisé."),

    ("pda_Frontier_T3", "Get close", "S'en approcher"),
    ("pda_Frontier_T3_A", "Reach the outpost (auto-completes at 400 m)",
     "Atteindre l'avant-poste (se valide à 400 m)"),
    ("pda_Frontier_T3_D",
     "Get within 300 m and observe: turrets, patrols, the layout of the "
     "walls. You carry the experimental rifle -- four rounds per turret, "
     "and it outranges them. This scouting run is also your rehearsal: "
     "next step, you prove your loyalty here.",
     "Approche à moins de 300 m et observe : tourelles, patrouilles, "
     "disposition des murs. Tu portes le fusil expérimental -- quatre "
     "balles par tourelle, et il porte plus loin qu'elles. Cette "
     "reconnaissance est aussi ta répétition : à l'étape suivante, tu "
     "prouveras ta loyauté ici."),
    ("pda_Frontier_T3_OK", "Outpost reached.", "Avant-poste atteint."),

    ("pda_Frontier_T4", "Your allegiance", "Ton allégeance"),
    ("pda_Frontier_T4_A", "Swear allegiance to the UCH (tick it yourself)",
     "Prêter allégeance à l'UCH (coche-le toi-même)"),
    ("pda_Frontier_T4_D",
     "You do not get to choose. The only chain of command still answering "
     "is the UCH -- from now on you are one of theirs. Zirax, Xenu and the "
     "rest will never take you in; their outposts are your targets. What "
     "they want in exchange is proof. Next step -- give it to them.",
     "Tu ne choisis pas. La seule chaîne de commandement qui répond encore "
     "est l'UCH — à partir de maintenant tu es des leurs. Zirax, Xenu et "
     "les autres ne t'accepteront jamais ; leurs avant-postes sont tes "
     "cibles. Ce qu'ils veulent en échange, c'est une preuve. Étape "
     "suivante — donne-la leur."),
    ("pda_Frontier_T4_OK", "You are UCH now.", "Tu es de l'UCH désormais."),

    ("pda_Frontier_T5", "Trial of loyalty", "Épreuve de loyauté"),
    ("pda_Frontier_T5_A",
     "Prove you are not an infiltrator: 5 kills OR destroy the core",
     "Prouver que tu n'es pas un infiltrateur : 5 kills OU détruire le noyau"),
    ("pda_Frontier_T5_D",
     "A stranger who swears an oath is a suspect until he bleeds for it. "
     "The UCH accepts either: put down five hostiles, or blow the core of "
     "the outpost. If you destroy the core, tick this step yourself. What "
     "comes after -- the reason all of this matters -- is on the next "
     "page.",
     "Un inconnu qui jure est un suspect tant qu'il n'a pas saigné pour "
     "la cause. L'UCH accepte les deux formes : abats cinq hostiles, ou "
     "fais sauter le noyau de l'avant-poste. Si tu détruis le noyau, coche "
     "cette étape toi-même. Ce qui vient après — la raison de tout cela — "
     "est à la page suivante."),
    ("pda_Frontier_T5_OK", "The UCH vouches for you.",
     "L'UCH répond de toi."),

    ("pda_Frontier_T6", "Protocol Phoenix", "Protocole Phénix"),
    ("pda_Frontier_T6_A", "Understand the goal (provisional: tick it yourself)",
     "Comprendre l'objectif (provisoire : coche-le toi-même)"),
    ("pda_Frontier_T6_D",
     "You were not sent here to survive. Every credit, every kill, every "
     "outpost you break serves one goal: rebuild what the Phoenix "
     "transfer destroyed, and go home. One day, we will return.",
     "Tu n'es pas ici pour survivre. Chaque crédit, chaque kill, chaque "
     "avant-poste que tu brises sert un seul but : reconstruire ce que le "
     "transfert Phénix a détruit, et rentrer. Un jour, nous rentrerons."),
    ("pda_Frontier_T6_OK", "Protocol Phoenix engaged.",
     "Protocole Phénix engagé."),
]

# 6 datalogs du journal de Vigie-1 (lore PHASE 1) : un chapitre PDA
# « Journal de Vigie-1 » active par PoiDiscovered sur la station.
DATALOGS = [
    ("pda_Frontier_Log1",
     "Engineer's log, R. Okafor -- 14 March 2027. The Phoenix Transfer is "
     "ready. First test tomorrow, 06:00 UTC. If it works, distance ceases "
     "to exist.",
     "Journal de l'ingénieure R. Okafor -- 14 mars 2027. Le Transfert "
     "Phénix est prêt. Premier essai demain, 06 h 00 TU. Si cela "
     "fonctionne, la distance cessera d'exister."),
    ("pda_Frontier_Log2",
     "Engineer's log -- 15 March 2027, 05:58. Countdown running. Ground "
     "crew reports launches... those are not ours.",
     "Journal -- 15 mars 2027, 05 h 58. Compte à rebours engagé. "
     "L'équipe au sol signale des lancements... ce ne sont pas les "
     "nôtres."),
    ("pda_Frontier_Log3",
     "Engineer's log -- 15 March 2027, 06:01. Detonations confirmed on "
     "three continents. The EMP wave is climbing. The Transfer armed "
     "itself -- nobody programmed it for that.",
     "Journal -- 15 mars 2027, 06 h 01. Détonations confirmées sur trois "
     "continents. L'onde IEM monte. Le Transfert s'est armé seul -- "
     "personne ne l'a programmé pour ça."),
    ("pda_Frontier_Log4",
     "Engineer's log, undated. We made it through. Space and time bent. "
     "Instruments report impossible years. Millions of years.",
     "Journal, sans date. Nous avons traversé. L'espace et le temps ont "
     "plié. Les instruments donnent des années impossibles. Des millions "
     "d'années."),
    ("pda_Frontier_Log5",
     "Engineer's log, drift. We orbit a world our charts never named. The "
     "galaxy rewrote itself. The signals we catch speak of empires "
     "history never recorded.",
     "Journal, dérive. Nous dérivons en orbite d'un monde que nos cartes "
     "ne connaissent pas. La galaxie s'est réécrite. Les signaux qu'on "
     "capte parlent d'empires que l'histoire n'a jamais nommés."),
    ("pda_Frontier_Log6",
     "Engineer's log, last flight. We are going down to the surface. If "
     "anyone reads this: the Earth still burns, down there. Phoenix "
     "Protocol: standby. One day, we will return.",
     "Journal, dernier vol. Nous partons vers la surface. Si quelqu'un "
     "lit ceci : la Terre brûle toujours, en bas. Protocole Phénix : en "
     "attente. Un jour, nous rentrerons."),
]

# Chapitre video : Tutorial + AutoActivateOnGameStart (activation one-shot
# par le moteur au demarrage de partie — ne rejoue JAMAIS, contrairement a
# un ChapterActivation PlayerLevelUp qui re-part a chaque montee de niveau,
# vecu 27/11 : la video se relanca a chaque level). Le chapitre se complete
# par la coche « Transmission recue ».
VIDEO_TEXTES = [
    ("pda_Frontier_VideoD",
     "The Phoenix Protocol transmission. Watched once, archived forever.",
     "La transmission du Protocole Phénix. Vue une fois, archivée pour "
     "toujours."),
    ("pda_Frontier_VideoT", "Transmission viewed (tick it)",
     "Transmission visionnée (coche-la)"),
    ("pda_Frontier_Journal_D",
     "Recovery log of station Vigie-1, found drifting in orbit.",
     "Journal de la station Vigie-1, trouvé en orbite dérivante."),
]

# Contrat Frontier de chasse (PHASE 2) : re-prenable a l'infini
# (RepeatConditions NumRepeats 999, modele du chapitre vanilla
# pda_qmiiUi4). Credits = MoneyCard (Credits: 1 par carte, 250 = 250
# credits — pattern vanilla Rewards).
CONTRAT_TEXTES = [
    ("pda_Frontier_ContratChasse",
     "UCH Contract: Hunting",
     "Contrat UCH : Chasse"),
    ("pda_Frontier_ContratChasse_D",
     "Repeatable contract. Bring down 10 hostiles -- Zirax troops and "
     "their variants. Payment: 250 credits and 25 reputation with the "
     "UCH, every time. Take it, clear it, take it again.",
     "Contrat répétable. Abats 10 hostiles -- troupes Zirax et leurs "
     "variants. Paiement : 250 crédits et 25 de réputation UCH, à chaque "
     "fois. Prends-le, remplis-le, reprends-le."),
    ("pda_Frontier_ContratChasse_T", "10 hostiles down",
     "10 hostiles abattus"),
    ("pda_Frontier_ContratChasse_A", "Bring down 10 hostiles",
     "Abattre 10 hostiles"),
    ("pda_Frontier_ContratChasse_AD",
     "Zirax troops, their variants, their drones: everything hostile "
     "counts. The UCH pays on delivery.",
     "Troupes Zirax, leurs variants, leurs drones : tout ce qui est "
     "hostile compte. L'UCH paie à la livraison."),
    ("pda_Frontier_ContratChasse_OK", "Contract fulfilled.",
     "Contrat rempli."),
]

# PHASE 2 : les 4 autres familles de contrats. Un contrat = 1 tache a VRAI
# check + rewards MoneyCard (1 carte = 1 credit) + reputation UCH.
# - Livraison : InventoryContainsCountOfItem (posseder) puis
#   OnCompletePlayerOps InventoryOp NEGATIF preleve les items livres
#   (le corpus ne montre l'InventoryOp qu'en negatif : forme retrait OK).
# - Nettoyage POI : BlockDestroyed Types Core/CoreNPC/CoreNPCAdmin (corpus
#   ligne 1732).
# - Survie d'attaque BA : les classes de drones des vagues FactionWarfare
#   (corpus SubjectKilled : DroneBatteredCannon, DroneTroopsTransport...).
# - Expedition : PlayfieldEntered Sunrise (la planete voisine du systeme
#   Alpha ; pas de bloc drapeau dans BlocksConfig, le voyage tient lieu de
#   drapeau).
CONTRATS = [
    {"key": "pda_Frontier_ContratLivraison",
     "check": "InventoryContainsCountOfItem",
     "names": ["Player"], "types": ["IronIngot"], "amount": 30,
     "ops": ["InventoryOp: IronIngot#-30#0#0"],
     "rewards": (("Item", "MoneyCard", 150), ("Reputation", "UCH", 15))},
    {"key": "pda_Frontier_ContratNettoyage",
     "check": "BlockDestroyed",
     "types": ["Core", "CoreNPC", "CoreNPCAdmin"], "amount": 1, "ops": [],
     "rewards": (("Item", "MoneyCard", 400), ("Reputation", "UCH", 40))},
    {"key": "pda_Frontier_ContratBA",
     "check": "SubjectKilled",
     "names": ["DroneBatteredCannon", "DroneTroopsTransport",
               "DroneTroopsTransport01", "DroneBatteredBomber"],
     "amount": 5, "ops": [],
     "rewards": (("Item", "MoneyCard", 300), ("Reputation", "UCH", 30))},
    {"key": "pda_Frontier_ContratExpedition",
     "check": "PlayfieldEntered",
     "names": ["Sunrise"], "amount": 1, "ops": [],
     "rewards": (("Item", "MoneyCard", 500), ("Reputation", "UCH", 50))},
]

CONTRAT_TEXTES_EXTRA = []
for spec in CONTRATS:
    nom = spec["key"].rsplit("_", 1)[1]
    CONTRAT_TEXTES_EXTRA.append(
        (spec["key"],
         "UCH Contract: " + nom,
         "Contrat UCH : " + nom))
CONTRAT_TEXTES_EXTRA.append(
    ("pda_Frontier_ContratLivraison_D",
     "Repeatable contract. Hold 30 iron ingots in your inventory: the UCH "
     "collects them on completion and pays 150 credits + 15 reputation.",
     "Contrat répétable. Tiens 30 lingots de fer dans ton inventaire : "
     "l'UCH les prélève à la complétion et paie 150 crédits + 15 de "
     "réputation."))
CONTRAT_TEXTES_EXTRA.append(
    ("pda_Frontier_ContratNettoyage_D",
     "Repeatable contract. Destroy the core of one hostile base -- any "
     "faction, any planet. Payment: 400 credits + 40 reputation.",
     "Contrat répétable. Détruis le noyau d'une base hostile -- n'importe "
     "quelle faction, n'importe quelle planète. Paiement : 400 crédits + "
     "40 de réputation."))
CONTRAT_TEXTES_EXTRA.append(
    ("pda_Frontier_ContratBA_D",
     "Repeatable contract. Your base gets attacked -- defend it. Bring "
     "down 5 attackers. Payment: 300 credits + 30 reputation.",
     "Contrat répétable. Ta base est attaquée -- défends-la. Abats 5 "
     "attaquants. Paiement : 300 crédits + 30 de réputation."))
CONTRAT_TEXTES_EXTRA.append(
    ("pda_Frontier_ContratExpedition_D",
     "Repeatable contract. Reach the neighbouring planet Sunrise -- "
     "survey it for the UCH. Payment: 500 credits + 50 reputation.",
     "Contrat répétable. Atteins la planète voisine Sunrise -- "
     "reconnais-la pour l'UCH. Paiement : 500 crédits + 50 de réputation."))
for spec in CONTRATS:
    nom = spec["key"].rsplit("_", 1)[1]
    CONTRAT_TEXTES_EXTRA.append(
        (spec["key"] + "_T", nom + " task", nom + " : objectif"))
    CONTRAT_TEXTES_EXTRA.append(
        (spec["key"] + "_A", nom + " objective", nom + " : objectif"))
CONTRAT_TEXTES_EXTRA.append(
    ("pda_Frontier_ContratLivraison_AD",
     "Have 30 iron ingots in your inventory.",
     "Avoir 30 lingots de fer dans ton inventaire."))
CONTRAT_TEXTES_EXTRA.append(
    ("pda_Frontier_ContratNettoyage_AD",
     "Destroy the core of one hostile base.",
     "Détruire le noyau d'une base hostile."))
CONTRAT_TEXTES_EXTRA.append(
    ("pda_Frontier_ContratBA_AD",
     "Bring down 5 attackers of your base.",
     "Abattre 5 attaquants de ta base."))
CONTRAT_TEXTES_EXTRA.append(
    ("pda_Frontier_ContratExpedition_AD",
     "Reach the neighbouring planet Sunrise.",
     "Atteindre la planète voisine Sunrise."))
for spec in CONTRATS:
    CONTRAT_TEXTES_EXTRA.append(
        (spec["key"] + "_OK", "Contract fulfilled.", "Contrat rempli."))

# (titre, action_titre, action_desc, action_ok, check, names, amount, extra,
#  recompenses (tuple de tuples))
# PAS de `Description` au niveau TACHE : TaskData n'a pas cette propriete et
# YamlDotNet rejette ALORS TOUT LE PDA (« Property 'Description' not found on
# type 'Eleon.Pda.TaskData' », vecu 26/11 au 1er lancement). Le texte vit dans
# la Description de l'ACTION et dans la Description du CHAPITRE.
#
# `extra` : les deux champs de portee des checks de proximite. SANS EUX le
# check ne se declenche pas quand on arrive (vecu 26/11 en jeu : le joueur est
# aller a la base, rien). `GuidingDistance` = distance a laquelle le guide du
# PDA s'affiche (-1 = desactive) : c'est ce qui dit AU JOUEUR quelle base
# viser, un GroupName etant invisible pour lui.
#
# `rewards` : (type, faction, montant) ou (). L'allegeance est IMPOSEE
# (decision Daflo 26/11) : le joueur ne choisit pas sa faction, sinon il
# pourrait prendre Zirax/Xenu, quasi jamais en reputation positive, et les
# missions vanille deviendraient injouables. L'UCH est la faction qui porte la
# campagne que le joueur rencontre en premier (Operation Phoenix / hub Omicron
# — meme recompense que la vanille : 150).
GUIDE = (("GuidingDistance", "15000"), ("TriggerDistance", "500"))
# 400 m : a 100 m les tourelles du POI one-shot le joueur avant qu'il ait
# valide l'etape (vecu 26/11 en jeu).
PRES = (("GuidingDistance", "-1"), ("TriggerDistance", "400"))

# Activation automatique. `AutoActivateOnGameStart` ne marche QU'EN Tutorial :
# en SoloMission il faut un `ChapterActivation`. Trois declencheurs, le
# premier qui tombe active le chapitre (les entrees d'un ChapterActivation
# sont des alternatives) :
#   - PlayfieldEntered : arrivee dans le playfield de depart (warp, retour) ;
#   - PlayfieldTypeEntered:Planet : toute arrivee sur une planete, y compris
#     celle du gamestart selon le moteur ;
#   - PlayerLevelUp:2 : filet de securite — en nouvelle partie le joueur est
#     DEJA dans le playfield (aucun « entered »), et le premier passage de
#     niveau arrive dans les premieres minutes.
# `Activatable: Always` reste en place : l'activation manuelle reste possible
# si aucun declencheur ne part.
ACTIVATION = (
    ("PlayfieldEntered", ["Contact Point Alpha"]),
    ("PlayfieldTypeEntered", ["Planet"]),
    ("PlayerLevelUp", [], "2"),
    # 4e declencheur : changement de biome = le joueur bouge sur la planete.
    # Necessaire parce que l'etat PDA est SAUVEGARDE dans la partie : sur une
    # sauvegarde existante aucun des evenements ci-dessus ne repart (pas de
    # « entered », pas de passage de niveau). Vecu 27/11.
    # `BiomeChanged` EXIGE des noms : sans eux le moteur crache a chaque
    # evaluation « Needs 'Names' with at least one biome name »
    # (CAA_BiomeChanged_T:-_N:-). Liste = biomes declares par
    # GS_ConflictArid (playfield_dynamic.yaml).
    ("BiomeChanged", [
        "Shore", "Savanna", "SavannaEdge", "Dunes", "Dunes_1", "Sediment",
        "Sand", "SandDrift", "Marsh", "Mountains", "LowMountains",
        "LowMountains_1", "Oasis", "OasisEdge", "PoleEdge", "PoleEdge_1",
    ]),
)
PLANETE = "Contact Point Alpha"

# Cibles de l'epreuve de loyaute : les troupes Epsilon du POI repere utilisent
# les CLASSES Zirax (EGroupsConfig.ecf : EpsilonShotgunPatrol -> ZiraxShotgun,
# EpsilonMinigunPatrol -> ZiraxMinigun, etc.) — la faction vient du groupe,
# pas de la classe. Ces noms comptent donc les kills de la garnison visitee.
CIBLES = ["ZiraxMinigun", "ZiraxShotgun", "ZiraxLaser", "ZiraxRocket",
          "ZiraxCommander"]

TACHES = [
    # Dotation des T1 : le joueur coche l'etape AU SPAWN, forcement A PIED.
    # Vecu 2x le 27/11 : remise monté sur hoverbike = CloseMemory tente le
    # vehicule, le bike n'a aucune soute (exclu des recepteurs, compteur -1),
    # fallback moteur = drop AU SOL sous le bike, intouchable puis despawn.
    # A pied = inventaire direct (teste OK). Si la coche ne remet rien, la
    # regle « WaitAction ne remet pas » (56) est a reecrire : elle etait
    # peut-etre contaminee par ce meme bug bike.
    ("pda_Frontier_T1", "pda_Frontier_T1_A",
     "pda_Frontier_T1_D", "pda_Frontier_T1_OK", "WaitAction", [], 1, (),
     # Arme EXPERIMENTALE a munition limitee (tools/_phenix_weapon.py) :
     # sniper calque du Sniper2 T2, Damage 20000, non craftable. Noms
     # verifies par la localisation : 12.7mmBullet = « Balle fusil sniper »,
     # 50Caliber = « Balle pistolet », EmergencyRations = « Rations d'urgence ».
     (("Item", "ExperimentalSniper", 1),
      ("Item", "Experimental30mmRound", 100),
      ("Item", "FrontierCombatArmorLight", 1),
      ("Item", "12.7mmBullet", 100),
      ("Item", "50Caliber", 100),
      ("Item", "EmergencyRations", 10),
      ("Item", "Bandages", 10))),
    # Etapes d'enseignement (PHASE 1 point 4 du plan) : outil, scan,
    # recolte, armure. Chacune a un VRAI check (ItemsCrafted,
    # ResourceDiscovered, ItemsPickedUp, ArmorEquipped) + coche manuelle de
    # secours. ArmorEquipped : 0 usage dans le corpus, mais documente au
    # guide officiel et presente au schema -- a surveiller en jeu.
    # ItemsCrafted : Names = les MACHINES de craft (ConstructorT1V2,
    # FoodProcessorV2...), Types = l'item fabrique. Vecu 27/11 : Names avec
    # un nom d'item = « Cannot create 'ItemsCrafted' event » + NRE au craft
    # (Pda.ActionState.IsRequiredType).
    ("pda_Frontier_T7", "pda_Frontier_T7_A",
     "pda_Frontier_T7_D", "pda_Frontier_T7_OK", "ItemsCrafted",
     [], 1, (("Types", ["SurvivalTool"]),), ()),
    ("pda_Frontier_T9", "pda_Frontier_T9_A",
     "pda_Frontier_T9_D", "pda_Frontier_T9_OK", "ItemsPickedUp",
     [], 50, (("Types", ["IronOre", "IronResource"]),), ()),
    ("pda_Frontier_T10", "pda_Frontier_T10_A",
     "pda_Frontier_T10_D", "pda_Frontier_T10_OK", "ArmorEquipped",
     [], 1, (("Types", ["FrontierCombatArmorLight"]),), ()),
    ("pda_Frontier_T2", "pda_Frontier_T2_A",
     "pda_Frontier_T2_D", "pda_Frontier_T2_OK", "NearPoi",
     ["EpsilonAuxT1"], 1, GUIDE, ()),
    ("pda_Frontier_T3", "pda_Frontier_T3_A",
     "pda_Frontier_T3_D", "pda_Frontier_T3_OK", "NearPoi",
     ["EpsilonAuxT1"], 1, PRES, ()),
    ("pda_Frontier_T4", "pda_Frontier_T4_A",
     "pda_Frontier_T4_D", "pda_Frontier_T4_OK", "WaitAction", [], 1, (),
     (("Reputation", "UCH", 150),)),
    # Epreuve de loyaute : 5 kills. AllowManualCompletion reste a true — sans
    # cela, une classe absente de la garnison bloquerait le chapitre.
    ("pda_Frontier_T5", "pda_Frontier_T5_A",
     "pda_Frontier_T5_D", "pda_Frontier_T5_OK", "SubjectKilled", CIBLES, 5,
     (), ()),
    ("pda_Frontier_T6", "pda_Frontier_T6_A",
     "pda_Frontier_T6_D", "pda_Frontier_T6_OK", "WaitAction", [], 1, (), ()),
]


def build_chapter(existing_chapters: list):
    """Construit le YamlEntry du chapitre, indentation/EOL calques sur le
    premier chapitre reel du fichier."""
    ci = existing_chapters[0].indent if existing_chapters else "  "
    eol = existing_chapters[0].eol if existing_chapters else "\r\n"
    k = ci + "  "          # 4 : cles du chapitre
    t_ind = k + "  "       # 6 : "- TaskTitle"
    tc = t_ind + "  "      # 8 : cles de task / "Actions"
    a_ind = tc + "  "      # 10 : "- ActionTitle"
    ac = a_ind + "  "      # 12 : cles d'action

    def e(key, value, indent, seq=False):
        return create_entry(key, value, indent=indent, is_sequence_item=seq, eol=eol)

    def seq_parent(key, values, indent):
        node = e(key, "", indent)
        for v in values:
            node.children.append(e(None, v, indent + "  ", seq=True))
        return node

    chap = e("ChapterTitle", CHAPTER_KEY, ci, seq=True)
    # Category SoloMission : c'est un chapitre de mission, pas un tuto.
    # `AutoActivateOnGameStart` n'est honore par le moteur que sur un chapitre
    # Tutorial (6/6 des usages vanille ; pose sur un SoloMission il est accepte
    # au chargement mais n'active rien, vecu 26/11) : l'activation automatique
    # passe donc par `ChapterActivation` (voir ACTIVATION plus haut).
    chap.children.append(e("Category", "SoloMission", k))
    chap.children.append(e("NoSkip", "true", k))
    chap.children.append(e("Activatable", "Always", k))
    chap.children.append(e("Visibility", "Always", k))
    chap.children.append(e("PlayerLevel", "1", k))
    chap.children.append(e("Description", "pda_Frontier_Wakeup_D", k))

    # ATTENTION structure : `ChapterActivation` DOIT etre une sequence
    # (« - Check: » a l'indentation 6) — en mapping, YamlDotNet jette tout
    # le PDA.
    act = e("ChapterActivation", "", k)
    act_ind = k + "  "      # 6 : "- Check"
    act_ch = k + "    "     # 8 : cles de l'entree d'activation
    for declencheur in ACTIVATION:
        entree = e("Check", declencheur[0], act_ind, seq=True)
        if declencheur[1]:
            entree.children.append(seq_parent("Names", declencheur[1], act_ch))
        if len(declencheur) > 2:
            entree.children.append(e("Value", declencheur[2], act_ch))
        # Vanille : ces deux cles sont ecrites 'true' ENTRE APOSTROPHES dans
        # les ChapterActivation (chaine attendue par le deserialiseur) —
        # un `true` nu y est lu comme un booleen.
        entree.children.append(e("NoSkip", "'true'", act_ch))
        entree.children.append(e("PopupActivatesChapter", "'true'", act_ch))
        act.children.append(entree)
    chap.children.append(act)

    tasks = e("Tasks", "", k)
    for (titre, a_titre, a_desc, a_ok, check, names, amount, extra,
         recompenses) in TACHES:
        task = e("TaskTitle", titre, t_ind, seq=True)
        actions = e("Actions", "", tc)
        act = e("ActionTitle", a_titre, a_ind, seq=True)
        act.children.append(e("Description", a_desc, ac))
        act.children.append(e("Check", check, ac))
        if names:
            act.children.append(seq_parent("Names", names, ac))
        for (cle, valeur) in extra:
            # une liste = sequence YAML (Types:/Names: attendus en liste par
            # YamlDotNet ; un scalaire `Types: Iron` risque de rejeter le
            # PDA, comme ChapterActivation en mapping)
            if isinstance(valeur, list):
                act.children.append(seq_parent(cle, valeur, ac))
            else:
                act.children.append(e(cle, valeur, ac))
        act.children.append(e("Amount", str(amount), ac))
        act.children.append(e("AllowManualCompletion", "true", ac))
        act.children.append(e("CompletedMessage", "norm;20|" + a_ok, ac))
        actions.children.append(act)
        task.children.append(actions)
        if recompenses:
            rew = e("Rewards", "", tc)
            for rec in recompenses:
                if rec[0] == "Item":
                    item = e("Item", rec[1], tc + "  ", seq=True)
                else:
                    item = e("Type", rec[0], tc + "  ", seq=True)
                    item.children.append(
                        seq_parent("Faction", [rec[1]], tc + "    "))
                item.children.append(e("Count", str(rec[2]), tc + "    "))
                rew.children.append(item)
            task.children.append(rew)
        tasks.children.append(task)
    chap.children.append(tasks)

    # PAS de StartMessage : la cinematique est dans le chapitre Tutorial
    # separe (pda_Frontier_PhenixVideo) ; un dlg ici rejouerait la video a
    # chaque re-déclenchement du ChapterActivation (PlayerLevelUp, vecu).
    chap.children.append(e("CompletedMessage", "norm;60|pda_Frontier_Done", k))
    return chap


def build_journal_chapter(existing_chapters: list):
    """Chapitre « Journal de Vigie-1 » : 6 datalogs, active par
    PoiDiscovered sur la station (le joueur la trouve en volant)."""
    ci = existing_chapters[0].indent if existing_chapters else "  "
    eol = existing_chapters[0].eol if existing_chapters else "\r\n"
    k = ci + "  "
    t_ind = k + "  "
    tc = t_ind + "  "
    a_ind = tc + "  "
    ac = a_ind + "  "

    def e(key, value, indent, seq=False):
        return create_entry(key, value, indent=indent, is_sequence_item=seq,
                            eol=eol)

    chap = e("ChapterTitle", JOURNAL_KEY, ci, seq=True)
    chap.children.append(e("Category", "SoloMission", k))
    chap.children.append(e("NoSkip", "false", k))
    chap.children.append(e("Activatable", "Always", k))
    chap.children.append(e("Visibility", "Always", k))
    chap.children.append(e("PlayerLevel", "1", k))
    chap.children.append(e("Description", "pda_Frontier_Journal_D", k))
    act = e("ChapterActivation", "", k)
    entree = e("Check", "PoiDiscovered", k + "  ", seq=True)
    # PoiDiscovered exige Names: (scan_pda_activations) : sequence parente
    noms = e("Names", "", k + "    ")
    noms.children.append(create_entry(None, "Vigie-1", k + "      ",
                                      is_sequence_item=True, eol=eol))
    entree.children.append(noms)
    entree.children.append(e("NoSkip", "'true'", k + "    "))
    entree.children.append(e("PopupActivatesChapter", "'true'", k + "    "))
    act.children.append(entree)
    chap.children.append(act)

    tasks = e("Tasks", "", k)
    for (jeton, _en, _fr) in DATALOGS:
        task = e("TaskTitle", jeton, t_ind, seq=True)
        actions = e("Actions", "", tc)
        act = e("ActionTitle", jeton + "_A", a_ind, seq=True)
        act.children.append(e("Description", jeton + "_D", ac))
        act.children.append(e("Check", "WaitAction", ac))
        act.children.append(e("Amount", "1", ac))
        act.children.append(e("AllowManualCompletion", "true", ac))
        actions.children.append(act)
        task.children.append(actions)
        tasks.children.append(task)
    chap.children.append(tasks)
    chap.children.append(e("CompletedMessage", "", k))
    return chap


def build_video_chapter(existing_chapters: list):
    """Chapitre Tutorial : AutoActivateOnGameStart one-shot, la video se
    lance au premier spawn ; la coche complete le chapitre."""
    ci = existing_chapters[0].indent if existing_chapters else "  "
    eol = existing_chapters[0].eol if existing_chapters else "\r\n"
    k = ci + "  "
    t_ind = k + "  "
    tc = t_ind + "  "
    a_ind = tc + "  "
    ac = a_ind + "  "

    def e(key, value, indent, seq=False):
        return create_entry(key, value, indent=indent, is_sequence_item=seq,
                            eol=eol)

    def seq_parent(key, values, indent):
        node = e(key, "", indent)
        for v in values:
            node.children.append(e(None, v, indent + "  ", seq=True))
        return node

    chap = e("ChapterTitle", VIDEO_KEY, ci, seq=True)
    chap.children.append(e("Category", "Tutorial", k))
    chap.children.append(e("NoSkip", "true", k))
    chap.children.append(e("Activatable", "Always", k))
    chap.children.append(e("Visibility", "Always", k))
    chap.children.append(e("PlayerLevel", "1", k))
    # VisibleOnStartPlayfields + AutoActivateOnGameStart : le chemin moteur
    # d'activation au gamestart (JoinStore chemin 1). SANS restriction,
    # seuls les chapitres sans restriction sont candidats et le moteur
    # n'active QUE LE PREMIER du fichier (vanilla pda_SOaG000 « gagne »,
    # notre chapitre jamais active — vecu 27/11).
    chap.children.append(seq_parent("VisibleOnStartPlayfields",
                                    ["Contact Point Alpha"], k))
    chap.children.append(e("AutoActivateOnGameStart", "true", k))
    chap.children.append(e("StartMessage",
                           "dlg;Phenix_Intro_Video;Phenix_Intro_Video;0|", k))
    chap.children.append(e("Description", "pda_Frontier_VideoD", k))
    tasks = e("Tasks", "", k)
    task = e("TaskTitle", "pda_Frontier_VideoT", t_ind, seq=True)
    actions = e("Actions", "", tc)
    act = e("ActionTitle", "pda_Frontier_VideoT", a_ind, seq=True)
    act.children.append(e("Description", "pda_Frontier_VideoD", ac))
    act.children.append(e("Check", "WaitAction", ac))
    act.children.append(e("Amount", "1", ac))
    act.children.append(e("AllowManualCompletion", "true", ac))
    actions.children.append(act)
    task.children.append(actions)
    tasks.children.append(task)
    chap.children.append(tasks)
    return chap


def build_contrat_chasse(existing_chapters: list):
    """Contrat UCH de chasse : re-prenable a l'infini (NumRepeats 999,
    modele vanilla pda_qmiiUi4). Refusable : Activatable Always, le joueur
    l'active quand il veut depuis le PDA."""
    ci = existing_chapters[0].indent if existing_chapters else "  "
    eol = existing_chapters[0].eol if existing_chapters else "\r\n"
    k = ci + "  "
    t_ind = k + "  "
    tc = t_ind + "  "
    a_ind = tc + "  "
    ac = a_ind + "  "

    def e(key, value, indent, seq=False):
        return create_entry(key, value, indent=indent, is_sequence_item=seq,
                            eol=eol)

    def seq_parent(key, values, indent):
        node = e(key, "", indent)
        for v in values:
            node.children.append(e(None, v, indent + "  ", seq=True))
        return node

    chap = e("ChapterTitle", CONTRAT_CHASSE_KEY, ci, seq=True)
    chap.children.append(e("Category", "SoloMission", k))
    chap.children.append(e("NoSkip", "false", k))
    # Always/Always : le contrat doit etre VISIBLE et prenable la premiere
    # fois (WhileCompleted le cacherait avant sa premiere complétion) ;
    # RepeatConditions le remet ensuite en activable a l'infini.
    chap.children.append(e("Activatable", "Always", k))
    chap.children.append(e("Visibility", "Always", k))
    chap.children.append(e("PlayerLevel", "1", k))
    chap.children.append(e("Description", "pda_Frontier_ContratChasse_D", k))
    tasks = e("Tasks", "", k)
    task = e("TaskTitle", "pda_Frontier_ContratChasse_T", t_ind, seq=True)
    actions = e("Actions", "", tc)
    act = e("ActionTitle", "pda_Frontier_ContratChasse_A", a_ind, seq=True)
    act.children.append(e("Description", "pda_Frontier_ContratChasse_AD", ac))
    act.children.append(e("Check", "SubjectKilled", ac))
    act.children.append(seq_parent("Names", CIBLES, ac))
    act.children.append(e("Amount", "10", ac))
    act.children.append(e("AllowManualCompletion", "true", ac))
    actions.children.append(act)
    task.children.append(actions)
    tasks.children.append(task)
    chap.children.append(tasks)
    rew = e("Rewards", "", k)
    item = e("Item", "MoneyCard", k + "  ", seq=True)
    item.children.append(e("Count", "250", k + "    "))
    rew.children.append(item)
    rep = e("Type", "Reputation", k + "  ", seq=True)
    rep.children.append(e("Faction", "", k + "    "))
    rep.children[0].children.append(create_entry(
        None, "UCH", k + "      ", is_sequence_item=True, eol=eol))
    rep.children.append(e("Count", "25", k + "    "))
    rew.children.append(rep)
    chap.children.append(rew)
    repeat = e("RepeatConditions", "", k)
    repeat.children.append(e("NumRepeats", "999", k + "  "))
    repeat.children.append(e("Delay", "0", k + "  "))
    repeat.children.append(e("DelayAdd", "0", k + "  "))
    repeat.children.append(e("NoReminder", "'true'", k + "  "))
    chap.children.append(repeat)
    chap.children.append(e("CompletedMessage",
                           "norm;20|pda_Frontier_ContratChasse_OK", k))
    return chap


def build_contrat(existing_chapters: list, spec: dict, texte_t: str,
                  texte_a: str, texte_ad: str):
    """Un contrat Frontier : 1 tache a VRAI check, rewards MoneyCard +
    reputation UCH, RepeatConditions 999 (re-prenable a l'infini)."""
    ci = existing_chapters[0].indent if existing_chapters else "  "
    eol = existing_chapters[0].eol if existing_chapters else "\r\n"
    k = ci + "  "
    t_ind = k + "  "
    tc = t_ind + "  "
    a_ind = tc + "  "
    ac = a_ind + "  "

    def e(key, value, indent, seq=False):
        return create_entry(key, value, indent=indent, is_sequence_item=seq,
                            eol=eol)

    def seq_parent(key, values, indent):
        node = e(key, "", indent)
        for v in values:
            node.children.append(e(None, v, indent + "  ", seq=True))
        return node

    chap = e("ChapterTitle", spec["key"], ci, seq=True)
    chap.children.append(e("Category", "SoloMission", k))
    chap.children.append(e("NoSkip", "false", k))
    chap.children.append(e("Activatable", "Always", k))
    chap.children.append(e("Visibility", "Always", k))
    chap.children.append(e("PlayerLevel", "1", k))
    chap.children.append(e("Description", spec["key"] + "_D", k))
    tasks = e("Tasks", "", k)
    task = e("TaskTitle", spec["key"] + "_T", t_ind, seq=True)
    actions = e("Actions", "", tc)
    act = e("ActionTitle", spec["key"] + "_A", a_ind, seq=True)
    act.children.append(e("Description", spec["key"] + "_AD", ac))
    act.children.append(e("Check", spec["check"], ac))
    if spec.get("names"):
        act.children.append(seq_parent("Names", spec["names"], ac))
    if spec.get("types"):
        act.children.append(seq_parent("Types", spec["types"], ac))
    act.children.append(e("Amount", str(spec["amount"]), ac))
    act.children.append(e("AllowManualCompletion", "true", ac))
    actions.children.append(act)
    task.children.append(actions)
    if spec.get("ops"):
        ops = e("OnCompletePlayerOps", "", tc)
        for op in spec["ops"]:
            ops.children.append(e(None, op, tc + "  ", seq=True))
        task.children.append(ops)
    tasks.children.append(task)
    chap.children.append(tasks)
    rew = e("Rewards", "", k)
    for rec in spec["rewards"]:
        if rec[0] == "Item":
            item = e("Item", rec[1], k + "  ", seq=True)
            item.children.append(e("Count", str(rec[2]), k + "    "))
            rew.children.append(item)
        else:
            rep = e("Type", rec[0], k + "  ", seq=True)
            fac = e("Faction", "", k + "    ")
            fac.children.append(create_entry(None, rec[1], k + "      ",
                                             is_sequence_item=True, eol=eol))
            rep.children.append(fac)
            rep.children.append(e("Count", str(rec[2]), k + "    "))
            rew.children.append(rep)
    chap.children.append(rew)
    repeat = e("RepeatConditions", "", k)
    repeat.children.append(e("NumRepeats", "999", k + "  "))
    repeat.children.append(e("Delay", "0", k + "  "))
    repeat.children.append(e("DelayAdd", "0", k + "  "))
    repeat.children.append(e("NoReminder", "'true'", k + "  "))
    chap.children.append(repeat)
    chap.children.append(e("CompletedMessage", "norm;20|" + spec["key"]
                           + "_OK", k))
    return chap


def find_chapters_root(doc):
    for node in doc.nodes:
        if getattr(node, "key", None) == "Chapters":
            return node
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default=r"C:/Dev/Frontier-FR")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--force", action="store_true",
                    help="remplace le chapitre Frontier existant (iteration)")
    args = ap.parse_args()

    pda = Path(args.scenario) / "Extras" / "PDA"
    yaml_p, csv_p = pda / "PDA.yaml", pda / "PDA.csv"
    if not yaml_p.is_file():
        print(f"PDA.yaml introuvable : {yaml_p}")
        return 2

    yraw = yaml_p.read_bytes().decode("utf-8")
    craw = csv_p.read_bytes().decode("utf-8-sig")
    doc = parse_yaml_text(yraw)
    csv_doc = parse_csv_text(craw)

    # Un nom d'objet faux dans un `Rewards:` ne casse rien : le jeu ne donne
    # simplement rien. On refuse donc d'ecrire si l'objet n'existe pas.
    items_cfg = (Path(args.scenario) / "Content" / "Configuration"
                 / "ItemsConfig.ecf")
    if items_cfg.is_file():
        connu = items_cfg.read_text("utf-8", errors="replace")
        for tache in TACHES:
            for rec in tache[8]:
                if rec[0] == "Item" and f"Name: {rec[1]}" not in connu:
                    print(f"objet inconnu de ItemsConfig.ecf : {rec[1]}")
                    return 2

    root = find_chapters_root(doc)
    if root is None:
        print("Bloc 'Chapters' introuvable.")
        return 2
    chapters = [c for c in root.children if getattr(c, "key", None) == "ChapterTitle"]
    if any(c.value == CHAPTER_KEY for c in chapters):
        if not args.force:
            print(f"{CHAPTER_KEY} deja present ({len(chapters)} chapitres) "
                  f"-- rien a faire (--force pour le remplacer).")
            return 0
        jetons = tuple([CHAPTER_KEY, JOURNAL_KEY, VIDEO_KEY,
                        CONTRAT_CHASSE_KEY]
                       + [c["key"] for c in CONTRATS])
        root.children = [c for c in root.children
                         if not (getattr(c, "key", None) == "ChapterTitle"
                                 and c.value in jetons)]
        chapters = [c for c in root.children if getattr(c, "key", None) == "ChapterTitle"]
        csv_doc.rows = [r for r in csv_doc.rows
                        if not (r and r[0].startswith("pda_Frontier_"))]

    chap = build_chapter(chapters)
    root.children.append(chap)
    journal = build_journal_chapter(chapters)
    root.children.append(journal)
    video = build_video_chapter(chapters)
    root.children.append(video)
    contrat = build_contrat_chasse(chapters)
    root.children.append(contrat)
    sup = {c[0]: (c[1], c[2]) for c in CONTRAT_TEXTES_EXTRA}
    for spec in CONTRATS:
        contrat2 = build_contrat(
            chapters, spec, sup[spec["key"] + "_T"][0],
            sup[spec["key"] + "_A"][0], sup[spec["key"] + "_AD"][0])
        root.children.append(contrat2)

    tokens = {row[0] for row in csv_doc.rows if row}
    manquants = [t for (t, _en, _fr) in TEXTES + VIDEO_TEXTES
                 + CONTRAT_TEXTES + CONTRAT_TEXTES_EXTRA
                 if t not in tokens]
    idx_en = csv_doc.header.index("English")
    idx_fr = csv_doc.header.index("Français")
    for tok, en, fr in TEXTES + VIDEO_TEXTES + CONTRAT_TEXTES \
            + CONTRAT_TEXTES_EXTRA:
        row = next((r for r in csv_doc.rows if r and r[0] == tok), None)
        if row is None:
            row = [""] * len(csv_doc.header)
            row[0] = tok
            csv_doc.rows.append(row)
        row[idx_en] = en
        row[idx_fr] = fr

    print(f"chapitres      : {len(chapters)} -> {len(chapters) + 3}")
    print(f"cles CSV       : {len(manquants)} nouvelles ({len(tokens)} -> "
          f"{len(csv_doc.rows)})")
    print(f"taches         : {len(TACHES)}")

    if not args.apply:
        print("\n-- apercu du bloc (dry-run, rien ecrit) --")
        print("\n".join(chap.render().splitlines()[:24]))
        return 0

    yaml_p.write_bytes(doc.render().encode("utf-8"))
    csv_p.write_bytes(render_csv(csv_doc).encode("utf-8"))

    # Auto-controle : relire ce qui vient d'etre ecrit.
    doc2 = parse_yaml_text(yaml_p.read_bytes().decode("utf-8"))
    chap2 = [c for c in find_chapters_root(doc2).children
             if getattr(c, "key", None) == "ChapterTitle"]
    assert len(chap2) == len(chapters) + 8,         "chapitre absent apres ecriture"
    for jeton in tuple([CHAPTER_KEY, JOURNAL_KEY, VIDEO_KEY,
                        CONTRAT_CHASSE_KEY] + [c["key"] for c in CONTRATS]):
        assert sum(1 for c in chap2 if c.value == jeton) == 1, "doublon"
    csv2 = parse_csv_text(csv_p.read_bytes().decode("utf-8-sig"))
    keys2 = {r[0] for r in csv2.rows if r}
    assert all(t in keys2 for (t, _e, _f) in TEXTES), "cle CSV manquante"
    print("ecrit + relu : OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
