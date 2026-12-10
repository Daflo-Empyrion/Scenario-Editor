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
import re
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
# Groupe de la liste du PDA : sans lui, les contrats s'entassaient sous un
# en-tete « --- » (groupe sans nom) avec le journal et l'accueil.
GROUPE_CONTRATS = "pda_Frontier_GroupeContrats"
# Contrats de RECUPERATION de reputation (factions neutres/bleues) : une
# faction provoquee reste bleue mais tire ; ces contrats sont le seul
# retour possible quand le PDA vanille n'a que des chapitres uniques
# (Polaris, Trader, PrennFederation) ou rien du tout (ArkenianRepublic,
# Tresari, Karana, Ravagers, STRY).
GROUPE_REPUTATION = "pda_Frontier_GroupeReputation"
# Groupe « Mission Frontier » : l'accueil + le journal (l'ancien groupe sans
# nom « --- » melangeait nos chapitres avec le reste). Demande Daflo 29/11 :
# « a la place de ---(1) mettre MISSION FRONTIER ».
GROUPE_MISSION = "pda_Frontier_GroupeMission"
# Biomes declares par GS_ConflictArid (Contact Point Alpha) : la liste du
# declencheur BiomeChanged. Vecu 27/11 : sans elle le moteur crache a chaque
# evaluation ; avec elle, l'evenement repart sur les SAUVEGARDES existantes
# des que le joueur change de biome (PlayfieldEntered ne repart pas pour le
# playfield dans lequel on charge).
BIOMES_CPA = [
    "Shore", "Savanna", "SavannaEdge", "Dunes", "Dunes_1", "Sediment",
    "Sand", "SandDrift", "Marsh", "Mountains", "LowMountains",
    "LowMountains_1", "Oasis", "OasisEdge", "PoleEdge", "PoleEdge_1",
]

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
     "drop. Next step -- your first tool.",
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
     "ne peut pas recevoir le largage. Étape suivante -- ton premier outil."),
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
     "patrols, the layout of the walls. Do not attack it yet. Next step -- "
     "get close.",
     "Ouvre la carte de ton PDA : un avant-poste hostile y est marqué, et "
     "ton HUD affiche une flèche de guidage. Fais la route une fois, "
     "observe — tourelles, patrouilles, disposition des murs. Ne "
     "l'attaque pas encore. Étape suivante — t'en approcher."),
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

    # Derniere etape : plus « provisoire » depuis que l'offensive finale
    # existe (PHASE 7, tools/_frontier_endgame.py) -- elle pointe dessus.
    ("pda_Frontier_T6", "Protocol Phoenix", "Protocole Phénix"),
    ("pda_Frontier_T6_A", "Understand the goal (tick it yourself)",
     "Comprendre l'objectif (coche-le toi-même)"),
    ("pda_Frontier_T6_D",
     "You were not sent here to survive. Every credit, every kill, every "
     "outpost you break serves one goal: rebuild what the Phoenix transfer "
     "destroyed, and go home. Take back the four sectors of this system "
     "(group « Front »), and the final offensive opens in your PDA: three "
     "enemy capitals, then the Engine. One day, we will return.",
     "Tu n'es pas ici pour survivre. Chaque crédit, chaque kill, chaque "
     "avant-poste que tu brises sert un seul but : reconstruire ce que le "
     "transfert Phénix a détruit, et rentrer. Reprends les quatre secteurs "
     "de ce système (groupe « Front »), et l'offensive finale s'ouvre dans "
     "ton PDA : trois capitales ennemies, puis le Moteur. Un jour, nous "
     "rentrerons."),
    ("pda_Frontier_T6_OK", "Protocol Phoenix engaged.",
     "Protocole Phénix engagé."),
]

# 6 datalogs du journal de Vigie-1 (lore PHASE 1) : un chapitre PDA
# « Journal de Vigie-1 » active par PoiDiscovered sur la station.
# (jeton, TITRE en, TITRE fr, TEXTE en, TEXTE fr) : le titre va sur la TACHE
# (visible dans la liste) et le texte sur la Description de l'action. Le
# premier jet n'ecrivait AUCUNE de ces cles dans PDA.csv — la liste du PDA
# affichait « pda_Frontier_Log1 » au lieu du texte (vecu 28/11 en jeu).
DATALOGS = [
    ("pda_Frontier_Log1",
     "Log 1 -- countdown", "Journal 1 — compte à rebours",
     "Engineer's log, R. Okafor -- 14 March 2027. The Phoenix Transfer is "
     "ready. First test tomorrow, 06:00 UTC. If it works, distance ceases "
     "to exist.",
     "Journal de l'ingénieure R. Okafor -- 14 mars 2027. Le Transfert "
     "Phénix est prêt. Premier essai demain, 06 h 00 TU. Si cela "
     "fonctionne, la distance cessera d'exister."),
    ("pda_Frontier_Log2",
     "Log 2 -- not ours", "Journal 2 — pas les nôtres",
     "Engineer's log -- 15 March 2027, 05:58. Countdown running. Ground "
     "crew reports launches... those are not ours.",
     "Journal -- 15 mars 2027, 05 h 58. Compte à rebours engagé. "
     "L'équipe au sol signale des lancements... ce ne sont pas les "
     "nôtres."),
    ("pda_Frontier_Log3",
     "Log 3 -- the wave", "Journal 3 — l'onde",
     "Engineer's log -- 15 March 2027, 06:01. Detonations confirmed on "
     "three continents. The EMP wave is climbing. The Transfer armed "
     "itself -- nobody programmed it for that.",
     "Journal -- 15 mars 2027, 06 h 01. Détonations confirmées sur trois "
     "continents. L'onde IEM monte. Le Transfert s'est armé seul -- "
     "personne ne l'a programmé pour ça."),
    ("pda_Frontier_Log4",
     "Log 4 -- through", "Journal 4 — la traversée",
     "Engineer's log, undated. We made it through. Space and time bent. "
     "Instruments report impossible years. Millions of years.",
     "Journal, sans date. Nous avons traversé. L'espace et le temps ont "
     "plié. Les instruments donnent des années impossibles. Des millions "
     "d'années."),
    ("pda_Frontier_Log5",
     "Log 5 -- drift", "Journal 5 — dérive",
     "Engineer's log, drift. We orbit a world our charts never named. The "
     "galaxy rewrote itself. The signals we catch speak of empires "
     "history never recorded.",
     "Journal, dérive. Nous dérivons en orbite d'un monde que nos cartes "
     "ne connaissent pas. La galaxie s'est réécrite. Les signaux qu'on "
     "capte parlent d'empires que l'histoire n'a jamais nommés."),
    ("pda_Frontier_Log6",
     "Log 6 -- last flight", "Journal 6 — dernier vol",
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
    ("pda_Frontier_PhenixVideo",
     "The Phoenix Protocol", "Le Protocole Phénix"),
    ("pda_Frontier_VideoD",
     "The Phoenix Protocol transmission: the campaign dossier. Read it, it "
     "stays archived.",
     "La transmission du Protocole Phénix : le dossier de campagne. À lire, "
     "il reste archivé."),
    ("pda_Frontier_VideoT", "Dossier read (tick it)",
     "Dossier consulté (coche-le)"),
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
     "Repeatable contract.\nZirax patrols still walk the Frontier: every "
     "one that falls is a UCH world breathing easier.\n\n"
     "[b]What to do[/b]\n"
     "- Find Zirax troops: bases, patrols, drone flights -- anywhere in "
     "the Frontier.\n"
     "- Bring down 10 of them: Minigun, Shotgun, Laser, Rocket, Commander."
     "\n"
     "- Collect: 1 000 credits + 25 UCH reputation.\n"
     "- Take it again: the contract never runs out.",
     "Contrat répétable.\nLes patrouilles Zirax tiennent encore la "
     "Frontière : chacune qui tombe est un monde UCH qui respire mieux."
     "\n\n[b]Ce qu'il faut faire[/b]\n"
     "- Trouve des troupes Zirax : bases, patrouilles, vols de drones -- "
     "partout dans la Frontière.\n"
     "- Abats-en 10 : Minigun, Shotgun, Laser, Rocket, Commander.\n"
     "- Encaisse : 1 000 crédits + 25 de réputation UCH.\n"
     "- Reprends-le : le contrat ne s'épuise jamais."),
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
CIBLES = ["ZiraxMinigun", "ZiraxShotgun", "ZiraxLaser", "ZiraxRocket",
          "ZiraxCommander"]

CONTRATS = [
    {"key": CONTRAT_CHASSE_KEY,
     "check": "SubjectKilled", "names": CIBLES, "amount": 10, "ops": [],
     "rewards": (("Item", "MoneyCard", 1000), ("Reputation", "UCH", 25))},
    {"key": "pda_Frontier_ContratLivraison",
     "check": "InventoryContainsCountOfItem",
     "names": ["Player"], "types": ["SteelPlate"], "amount": 120,
     "ops": ["InventoryOp: SteelPlate#-120#0#0"], "delay": 120,
     "rewards": (("Item", "MoneyCard", 450), ("Reputation", "UCH", 10))},
    {"key": "pda_Frontier_ContratNettoyage",
     "check": "BlockDestroyed",
     "types": ["Core", "CoreNPC", "CoreNPCAdmin"], "amount": 1, "ops": [],
     "rewards": (("Item", "MoneyCard", 1600), ("Reputation", "UCH", 40))},
    {"key": "pda_Frontier_ContratBA",
     "check": "SubjectKilled",
     # CLASSES REELLEMENT SPAWNEES par une attaque de base, toutes factions
     # (FactionWarfare.ecf : les scenarios Epsilon/Xenu/Rados/... citent des
     # CATEGORIES qui resolvent toutes vers ces classes communes) :
     # drones minigun/rocket/lourds/bombardier, transports, et les soldats
     # Zirax qui en debarquent (toutes les factions utilisent les classes
     # Zirax*BaseAttack pour leurs troupes). Vecu 28/11 : l'ancienne liste
     # (DroneBatteredCannon, DroneTroopsTransport, DroneBatteredBomber)
     # ne comptait que les transports. Les anciens noms restent (sans effet
     # s'ils ne spawnnent jamais).
     "names": ["DroneBaseAttackMinigun", "DroneBaseAttackRocket",
               "DroneBaseAttackHeavyMinigun", "DroneBaseAttackHeavyRocket",
               "DroneBomberAttackBase",
               "DroneTroopsTransportBaseAttack",
               "DroneTroopsTransportBaseAttackSmall",
               "ZiraxMinigunBaseAttack", "ZiraxShotgunBaseAttack",
               "DroneTroopsTransport", "DroneTroopsTransport01",
               "DroneBatteredCannon", "DroneBatteredBomber"],
     "amount": 12, "ops": [], "delay": 180,
     # Audit 01/12 : sans attaque de base, le contrat attendait un tirage
     # aleatoire. L'activation lance la vague elle-meme (2x les kills) :
     # `AttackStructureNearPlayer` fait viser la structure du joueur, donc le
     # scenario reste une defense de base et la tache a toujours de quoi
     # compter. Classes = celles que le check accepte deja.
     "ops_start": ["SpawnDrone: 20; DroneBaseAttackMinigun; "
                   "AttackStructureNearPlayer; dummy; Zirax;false;false"],
     "rewards": (("Item", "MoneyCard", 900), ("Reputation", "UCH", 15))},
    {"key": "pda_Frontier_ContratExpedition",
     "check": "PlayfieldEntered",
     # Audit 01/12 : un simple saut dans le playfield etait le meilleur ratio
     # du jeu (500 cr + 50 rep pour 2 minutes). La tache vise maintenant un
     # POI reel du playfield : atterrir et rejoindre l'avant-poste Rados.
     "names": ["Sunrise"], "poi": ["RadosAuxT1Snow"], "amount": 1, "ops": [],
     "delay": 240,
     "rewards": (("Item", "MoneyCard", 700), ("Reputation", "UCH", 20))},
]

CONTRAT_TEXTES_EXTRA = []
CONTRAT_TEXTES_EXTRA.append(
    ("pda_Frontier_ContratLivraison_D",
     "Repeatable contract.\nThe UCH yards run on Frontier iron, and the "
     "ore is worth more in your hold than in the ground.\n\n"
     "[b]What to do[/b]\n"
     "- Mine iron ore and smelt it in a constructor: hold 30 iron ingots."
     "\n"
     "- Keep them in your inventory -- the UCH takes them when the task "
     "completes.\n"
     "- Collect: 600 credits + 15 UCH reputation.\n"
     "- Take it again: the contract never runs out.",
     "Contrat répétable.\nLes chantiers UCH tournent au fer de la "
     "Frontière, et le minerai vaut plus dans ta soute que dans le sol."
     "\n\n[b]Ce qu'il faut faire[/b]\n"
     "- Mine du minerai de fer et fonds-le au constructeur : tiens 30 "
     "lingots de fer.\n"
     "- Garde-les dans ton inventaire -- l'UCH les prélève à la "
     "validation.\n"
     "- Encaisse : 600 crédits + 15 de réputation UCH.\n"
     "- Reprends-le : le contrat ne s'épuise jamais."))
CONTRAT_TEXTES_EXTRA.append(
    ("pda_Frontier_ContratNettoyage_D",
     "Repeatable contract.\nEvery hostile core still pulsing is a supply "
     "line the UCH cannot use: kill the core and the base goes quiet."
     "\n\n[b]What to do[/b]\n"
     "- Pick any hostile base -- any faction, any planet.\n"
     "- Fight your way to the core and destroy it.\n"
     "- Collect: 1 600 credits + 40 UCH reputation.\n"
     "- Take it again: the contract never runs out.",
     "Contrat répétable.\nChaque noyau hostile encore actif est une ligne "
     "d'approvisionnement que l'UCH ne peut pas utiliser : détruis le "
     "noyau et la base se tait.\n\n[b]Ce qu'il faut faire[/b]\n"
     "- Choisis une base hostile -- n'importe quelle faction, n'importe "
     "quelle planète.\n"
     "- Ouvre-toi un chemin jusqu'au noyau et détruis-le.\n"
     "- Encaisse : 1 600 crédits + 40 de réputation UCH.\n"
     "- Reprends-le : le contrat ne s'épuise jamais."))
CONTRAT_TEXTES_EXTRA.append(
    ("pda_Frontier_ContratBA_D",
     "Repeatable contract.\nThe assault wave comes when you call it -- no "
     "need to wait for a random attack.\n\n"
     "[b]What to do[/b]\n"
     "- Own a base and stand next to it.\n"
     "- Activate the contract: the assault wave launches against your base.\n"
     "- Shoot down 5 attackers: drones, the troop transport, or the soldiers "
     "it drops.\n"
     "- Collect: 1 200 credits + 30 UCH reputation.\n"
     "- Take it again: the contract never runs out.",
     "Contrat répétable.\nLa vague d'assaut vient quand tu l'appelles -- "
     "plus besoin d'attendre une attaque aléatoire.\n\n"
     "[b]Ce qu'il faut faire[/b]\n"
     "- Possède une base et tiens-toi à côté.\n"
     "- Active le contrat : la vague d'assaut se lance contre ta base.\n"
     "- Abats 5 assaillants : drones, transport de troupes ou soldats qu'il "
     "débarque.\n"
     "- Encaisse : 1 200 crédits + 30 de réputation UCH.\n"
     "- Reprends-le : le contrat ne s'épuise jamais."))
CONTRAT_TEXTES_EXTRA.append(
    ("pda_Frontier_ContratExpedition_D",
     "Repeatable contract.\nThe UCH wants eyes on Sunrise, the "
     "neighbouring world -- and pays for the flight.\n\n"
     "[b]What to do[/b]\n"
     "- Take off and fly to Sunrise, the neighbouring planet.\n"
     "- Land and reach the Rados outpost: the task validates within 400 m.\n"
     "- Collect: 2 000 credits + 50 UCH reputation.\n"
     "- Take it again: the contract never runs out.",
     "Contrat répétable.\nL'UCH veut des yeux sur Sunrise, le monde "
     "voisin -- et paie le vol.\n\n[b]Ce qu'il faut faire[/b]\n"
     "- Décolle et rejoins Sunrise, la planète voisine.\n"
     "- Atterris et rejoins l'avant-poste Rados : la tâche se valide à 400 m.\n"
     "- Encaisse : 2 000 crédits + 50 de réputation UCH.\n"
     "- Reprends-le : le contrat ne s'épuise jamais."))
# Titres de TACHE et d'ACTION des 4 contrats (le generique « Livraison
# task » / « Livraison : objectif » du premier jet s'affichait tel quel
# dans la liste du PDA).
CONTRAT_TITRES = {
    "Livraison": (("30 iron ingots delivered", "30 lingots de fer livrés"),
                  ("Deliver 30 iron ingots", "Livrer 30 lingots de fer")),
    "Nettoyage": (("Core destroyed", "Noyau détruit"),
                  ("Destroy the core of one hostile base",
                   "Détruire le noyau d'une base hostile")),
    "BA": (("Base defended", "Base défendue"),
           ("Bring down 5 attackers (drones, transport or troops)",
            "Abattre 5 assaillants (drones, transport ou troupes)")),
    "Expedition": (("Sunrise surveyed", "Sunrise reconnue"),
                   ("Reach the planet Sunrise",
                    "Atteindre la planète Sunrise")),
}
# Nom affiche du contrat (le suffixe de cle n'est pas un nom : « BA »).
CONTRAT_NOMS = {"Livraison": ("Delivery", "Livraison"),
                "Nettoyage": ("POI Cleanup", "Nettoyage de POI"),
                "BA": ("Base Defence", "Défense de base"),
                "Expedition": ("Expedition", "Expédition")}
for spec in CONTRATS:
    # `rsplit("_", 1)` renvoyait « ContratLivraison » (le jeu affichait
    # « Contrat UCH : ContratLivraison ») : le prefixe complet est
    # enleve, comme pour les libelles des paliers.
    nom = spec["key"].replace("pda_Frontier_Contrat", "")
    if nom == "Chasse":
        continue      # textes ecrits a la main dans CONTRAT_TEXTES
    (t_en, t_fr), (a_en, a_fr) = CONTRAT_TITRES[nom]
    en_nom, fr_nom = CONTRAT_NOMS[nom]
    CONTRAT_TEXTES_EXTRA.append(
        (spec["key"], "UCH Contract: " + en_nom,
         "Contrat UCH : " + fr_nom))
    CONTRAT_TEXTES_EXTRA.append((spec["key"] + "_T", t_en, t_fr))
    CONTRAT_TEXTES_EXTRA.append((spec["key"] + "_A", a_en, a_fr))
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
    # Demande Daflo 29/11 : l'accueil s'active au passage de niveau 2,
    # APRES le journal (active a la descente du pod). Le journal-74 avait
    # montre que PlayerLevelUp re-part a chaque montee : sans gravite, un
    # chapitre deja actif ne se re-active pas.
    ("PlayerLevelUp", [], "2"),
)
PLANETE = "Contact Point Alpha"

# Cibles de l'epreuve de loyaute : les troupes Epsilon du POI repere utilisent
# les CLASSES Zirax (EGroupsConfig.ecf : EpsilonShotgunPatrol -> ZiraxShotgun,
# EpsilonMinigunPatrol -> ZiraxMinigun, etc.) — la faction vient du groupe,
# pas de la classe. Ces noms comptent donc les kills de la garnison visitee.
# PHASE 4 -- contrats a paliers de reputation UCH. Le PDA sait nativement
# conditionner un chapitre a la reputation (`Activatable`/`Visibility:
# ByReputation` + `Faction` + `ReputationLevel`, idiome RE2) : chaque famille
# garde son contrat de base, toujours prenable, et gagne trois declinaisons
# plus payees, INVISIBLES tant que le palier n'est pas atteint.
# Echelle de DefReputation.ecf : le joueur demarre a 20 000 avec l'UCH
# (Amical 18 001-24 000, Honore 24 001-30 000) -- les paliers sont donc
# au-dessus de 20 000, et VETERAN tombe sur la frontiere officielle « Honore ».
# (suffixe de cle, FR, EN, reputation UCH requise)
# Echelle officielle (DefReputation.ecf) : Hostile 0-6000, Inamical 6001-12000,
# Neutre 12001-18000, Amical 18001-24000, Honore 24001-30000. Le joueur
# DEMARRE a 20 000 avec l'UCH. Audit du 01/12 : l'histoire seule rend +9 550
# de reputation UCH (6 350 vanille + 3 200 des chapitres Frontier) — les
# anciens seuils (21 000 / 22 500 / 24 001) tombaient donc tout seuls. Les
# seuils sont remontes au-dessus de la campagne : 26 000 (mi-campagne),
# 27 500, 29 000 (fin de campagne, plafond moteur 30 000).
PALIERS = (("Allie", "Allié", "Allied", 26000),
           ("Veteran", "Vétéran", "Veteran", 27500),
           ("Champion", "Champion", "Champion", 29000))
# Points de deblocage (Type: UP) rendus par un contrat de palier. L'arbre
# techno du jeu achete ses deblocages avec ces points : c'est le pendant
# natif des « blueprints T2 par la reputation » (PHASE 4).
UP_PALIERS = (3, 5, 8)
# par famille, dans l'ordre des paliers : (montant, credits, rep. UCH[, lieu])
PALIER_VALEURS = {
    "Chasse": ((20, 2400, 50), (35, 4800, 90), (60, 10000, 150)),
    "Livraison": ((60, 1440, 30), (105, 2880, 55), (180, 6000, 90)),
    "Nettoyage": ((2, 3840, 80), (4, 7680, 145), (6, 16000, 240)),
    "BA": ((10, 2880, 60), (18, 5760, 110), (30, 12000, 180)),
    "Expedition": ((1, 4800, 100, "Nomad Moon"), (1, 9600, 180, "Mote"),
                   (1, 20000, 350, "Omicron")),
}
# BUTIN des paliers (demande Daflo 02/12 : « 23 cycles n'est pas un souci si
# cela en vaut la peine »). L'arbre complet coute 4 513 points et le leveling
# n'en donne que ~2 701 : les paliers doivent valoir le detour au-dela de l'UP.
# Un cycle complet des 15 contrats rend ~98 zascosium, 48 erestrum, 80
# neodyme, 315 pentaxid, 85 or, ~2 300 munitions T2 + 60 000 credits.
PALIER_LOT = {
    "Chasse": (
        (("ZascosiumIngot", 8), ("15mmBulletT2", 300)),
        (("ZascosiumIngot", 15), ("ErestrumIngot", 8), ("15mmBulletT2", 500)),
        (("ZascosiumIngot", 25), ("ErestrumIngot", 15), ("SathiumIngot", 20),
         ("15mmBulletT2", 800))),
    "Livraison": (
        (("PentaxidCrystal", 15), ("NeodymiumIngot", 10)),
        (("PentaxidCrystal", 30), ("NeodymiumIngot", 20), ("ErestrumIngot", 10)),
        # pentaxid : pile max 50 -> un lot de 60 = 50 + 10 (le moteur rejette
        # un Count superieur a la pile : « count too high »)
        (("PentaxidCrystal", 50), ("PentaxidCrystal", 10),
         ("NeodymiumIngot", 40), ("ErestrumIngot", 20))),
    "Nettoyage": (
        (("MechanicalComponents", 15), ("EnergyMatrix", 3), ("GoldIngot", 10)),
        (("MechanicalComponents", 30), ("EnergyMatrix", 6), ("GoldIngot", 20)),
        (("MechanicalComponents", 60), ("EnergyMatrix", 12), ("GoldIngot", 40))),
    "BA": (
        (("15mmBulletT2", 200), ("NeodymiumIngot", 10)),
        (("15mmBulletT2", 400), ("ZascosiumIngot", 10)),
        (("15mmBulletT2", 700), ("ZascosiumIngot", 20), ("SathiumIngot", 15))),
    "Expedition": (
        (("PentaxidCrystal", 30), ("GoldIngot", 15)),
        (("PentaxidCrystal", 50), ("PentaxidCrystal", 10), ("ErestrumIngot", 15)),
        (("PentaxidCrystal", 50), ("PentaxidCrystal", 50),
         ("PentaxidCrystal", 20), ("ZascosiumIngot", 20))),
}
# libelles lisibles pour les textes (le nom technique ne s'affiche jamais)
_LOT_NOM = {
    "ZascosiumIngot": ("zascosium ingots", "lingots de zascosium"),
    "ErestrumIngot": ("erestrum ingots", "lingots d'érestum"),
    "SathiumIngot": ("sathium ingots", "lingots de sathium"),
    "NeodymiumIngot": ("neodymium ingots", "lingots de néodyme"),
    "PentaxidCrystal": ("pentaxid crystals", "cristaux de pentaxid"),
    "GoldIngot": ("gold ingots", "lingots d'or"),
    "MechanicalComponents": ("mechanical components", "composants mécaniques"),
    "EnergyMatrix": ("energy matrices", "matrices d'énergie"),
    "15mmBulletT2": ("15 mm T2 rounds", "balles 15 mm T2"),
}


def _lot_txt(lot) -> tuple:
    """(EN, FR) du butin d'un palier : "8 zascosium ingots, 300 ...".
    Totaux par item : un lot peut etre decoupe en plusieurs piles (pentaxid
    50 max par pile), le texte reste le total."""
    tot = {}
    for nom, n in lot:
        tot[nom] = tot.get(nom, 0) + n
    en = ", ".join(f"{n} {_LOT_NOM[i][0]}" for i, n in tot.items())
    fr = ", ".join(f"{n} {_LOT_NOM[i][1]}" for i, n in tot.items())
    return en, fr
_PALIER_NOM = {"Chasse": ("Hunting", "Chasse"),
               "Livraison": ("Delivery", "Livraison"),
               "Nettoyage": ("POI Cleanup", "Nettoyage de POI"),
               "BA": ("Base Defence", "Défense de base"),
               "Expedition": ("Expedition", "Expédition")}
# consigne de la tache (EN, FR), {n} = montant ou lieu d'expedition
_PALIER_CONSIGNE = {
    "Chasse": ("bring down {n} hostiles -- Zirax troops and their variants",
               "abats {n} hostiles -- troupes Zirax et leurs variants"),
    "Livraison": ("hold {n} iron ingots: the UCH collects them on completion",
                  "tiens {n} lingots de fer : l'UCH les prélève à la validation"),
    "Nettoyage": ("destroy the core of {n} hostile bases -- any faction",
                  "détruis le noyau de {n} bases hostiles -- n'importe quelle faction"),
    "BA": ("bring down {n} attackers of a base attack: drones, the "
           "transport or the troops it drops",
           "abats {n} assaillants d'une attaque de base : drones, transport "
           "ou troupes qu'il débarque"),
    "Expedition": ("reach {n} and survey it for the UCH",
                   "atteins {n} et reconnais-la pour l'UCH"),
}


def contrats_paliers() -> list:
    """Spec des 15 contrats a paliers (5 familles x 3 paliers).

    Chaque palier rend en plus des POINTS DE DEBLOCAGE (`Type: UP`, idiome
    vanille) : c'est ce qui « ouvre les blueprints T2 » sans toucher a
    l'arbre techno (chaque item T2 a son `UnlockCost`, le joueur choisit).
    3 / 5 / 8 points : un contrat de palier bien paye doit rapprocher d'un
    deblocage, pas en offrir dix."""
    out = []
    for b in CONTRATS:
        # les jetons de la phase 2 sont `pda_Frontier_Contrat<Famille>` ;
        # la chasse porte le suffixe `Chasse` sur une cle... `ContratChasse`.
        famille = b["key"].replace("pda_Frontier_Contrat", "")
        for (palier, valeurs), up in zip(zip(PALIERS, PALIER_VALEURS[famille]),
                                         UP_PALIERS):
            montant, credits, rep, *lieu = valeurs
            lot = PALIER_LOT[famille][UP_PALIERS.index(up)]
            spec = {"key": b["key"] + palier[0], "check": b["check"],
                    "amount": montant, "rep": palier[3],
                    "rewards": (("Item", "MoneyCard", credits),
                                ("Reputation", "UCH", rep),
                                ("UP", up))
                               + tuple(("Item", nom, n) for nom, n in lot)}
            for cle in ("names", "types"):
                if b.get(cle):
                    spec[cle] = b[cle]
            if lieu:
                spec["names"] = lieu
            if b.get("ops"):
                spec["ops"] = [f"InventoryOp: IronIngot#-{montant}#0#0"]
            out.append(spec)
    return out


REPUTATION_CONTRATS = (
    # (faction, EN, FR, lingot, homeworld ou "", systeme)
    ("ArkenianRepublic", "the Arkenian Republic", "la République arkenienne",
     "IronIngot", "Arkenia Prime", "Arkenia"),
    ("Tresari", "the Tresari", "les Tresari",
     "CopperIngot", "Nyxia", "Epatria Prime"),
    ("Karana", "the Karana", "les Karana",
     "SiliconIngot", "Krichanda", "Rama"),
    ("Ravagers", "the Ravagers", "les Ravagers",
     "CobaltIngot", "Vanara II", "Vanara"),
    ("STRY", "STRY", "STRY", "NeodymiumIngot", "STRY Prime", "Azuldeus"),
    ("Polaris", "the Polaris", "les Polaris", "GoldIngot", "Polaris Prime",
     "Arkenia"),
    ("Trader", "the Trader Guild", "la Guilde des marchands",
     "SathiumIngot", "Aloura Rho", "Beeli Gamma"),
    ("PrennFederation", "the Prenn Federation", "la Fédération de Prenn",
     "ErestrumIngot", "Uavi", "Beeli Gamma"),
)


def contrats_reputation() -> list:
    """Un contrat par faction neutre : **1 000 lingots** de SON metal, puis
    livraison sur son homeworld (arrivee dans le playfield) — sauf STRY,
    Polaris et Trader, qui n'ont aucun monde d'accueil dans Sectors.yaml :
    la-bas, l'agent prend la cargaison sur place."""
    out = []
    for fac, _en, _fr, lingot, hw, _sys in REPUTATION_CONTRATS:
        spec = {"key": "pda_Frontier_Reputation" + fac,
                "group": GROUPE_REPUTATION,
                "check": "InventoryContainsCountOfItem",
                "names": ["Player"], "types": [lingot], "amount": 1000,
                "delay": 20,
                "ops": [] if hw else [f"InventoryOp: {lingot}#-1000#0#0"],
                "rewards": (("Item", "MoneyCard", 400),
                            ("Reputation", fac, 75))}
        if hw:
            spec["arrivee"] = hw
            spec["ops_livraison"] = [f"InventoryOp: {lingot}#-1000#0#0"]
        out.append(spec)
    return out


def textes_reputation() -> list:
    """[(cle, EN, FR)] des contrats de recuperation de reputation."""
    metal_en = {"IronIngot": "iron", "CopperIngot": "copper",
                "SiliconIngot": "silicon", "CobaltIngot": "cobalt",
                "ErestrumIngot": "erestrum", "NeodymiumIngot": "neodymium",
                "GoldIngot": "gold", "SathiumIngot": "sathium"}
    metal_fr = {"IronIngot": "fer", "CopperIngot": "cuivre",
                "SiliconIngot": "silicium", "CobaltIngot": "cobalt",
                "ErestrumIngot": "érestrum", "NeodymiumIngot": "néodyme",
                "GoldIngot": "or", "SathiumIngot": "sathium"}
    out = []
    for faction, en, fr, lingot, hw, sysname in REPUTATION_CONTRATS:
        cle = "pda_Frontier_Reputation" + faction
        me, mf = metal_en[lingot], metal_fr[lingot]
        out += [
            (cle, "Contract: %s - repair the trust" % en,
             "Contrat : %s - réparer la confiance" % fr),
            (cle + "_OK", "Contract fulfilled.", "Contrat rempli."),
        ]
        if hw:
            out += [
                (cle + "_D",
                 f"Repeatable. Deliver 1,000 {me} ingots to {en}: load them, "
                 f"then fly to {hw} (system {sysname}). Payment: 400 credits "
                 f"and 75 reputation.",
                 f"Contrat répétable. Livre 1 000 lingots de {mf} à {fr} : "
                 f"charge-les, puis rejoins {hw} (système {sysname}). "
                 f"Paiement : 400 crédits et 75 de réputation."),
                (cle + "_T", f"Load 1,000 {me} ingots",
                 f"Charger 1 000 lingots de {mf}"),
                (cle + "_A", "Loading", "Chargement"),
                (cle + "_AD",
                 f"Keep 1,000 {me} ingots in your inventory. The loaded task "
                 f"tells you where to deliver.",
                 f"Garde 1 000 lingots de {mf} dans ton inventaire. Le "
                 f"chargement complet t'indique où livrer."),
                (cle + "_OK1",
                 f"Load complete. Fly the cargo to {hw} (system {sysname}); "
                 f"delivery validates on arrival.",
                 f"Chargement complet. Porte la cargaison à {hw} (système "
                 f"{sysname}) : la livraison se valide à l'arrivée."),
                (cle + "_T2", f"Deliver to {hw}", f"Livrer à {hw}"),
                (cle + "_A2", f"Arrival at {hw}", f"Arrivée à {hw}"),
                (cle + "_AD2",
                 f"Fly to {hw} (system {sysname}) with the 1,000 ingots: they "
                 f"are taken on arrival.",
                 f"Va sur {hw} (système {sysname}) avec les 1 000 lingots : "
                 f"ils sont prélevés à l'arrivée."),
                (cle + "_OK2", "Delivery accepted. Trust grows a little.",
                 "Livraison acceptée. La confiance revient un peu."),
            ]
        else:
            out += [
                (cle + "_D",
                 f"Repeatable. Deliver 1,000 {me} ingots to {en} through their "
                 f"agent. Payment: 400 credits and 75 reputation.",
                 f"Contrat répétable. Livre 1 000 lingots de {mf} à {fr} par "
                 f"leur agent. Paiement : 400 crédits et 75 de réputation."),
                (cle + "_T", f"Deliver 1,000 {me} ingots",
                 f"Livrer 1 000 lingots de {mf}"),
                (cle + "_A", f"Deliver 1,000 {me} ingots",
                 f"Livrer 1 000 lingots de {mf}"),
                (cle + "_AD",
                 "They have no homeworld left to receive you: their agent "
                 "takes the cargo. Keep the ingots on you.",
                 "Ils n'ont plus de monde d'accueil pour te recevoir : leur "
                 "agent prend la cargaison. Garde les lingots sur toi."),
            ]
    return out


def _maj(texte: str) -> str:
    """Premiere lettre en majuscule, le reste INTACT (`str.capitalize`
    ecraserait « Zirax » en « zirax »)."""
    return texte[:1].upper() + texte[1:]


def textes_paliers() -> list:
    """[(cle, EN, FR)] des contrats a paliers."""
    out = []
    for spec in contrats_paliers():
        k = spec["key"]
        famille = next(f for f in PALIER_VALEURS
                       if k.startswith("pda_Frontier_Contrat" + f))
        suffixe = k[len("pda_Frontier_Contrat") + len(famille):]
        palier = next(p for p in PALIERS if p[0] == suffixe)
        en_nom, fr_nom = _PALIER_NOM[famille]
        cons_en, cons_fr = _PALIER_CONSIGNE[famille]
        n = spec["names"][0] if famille == "Expedition" else spec["amount"]
        cons_en, cons_fr = cons_en.format(n=n), cons_fr.format(n=n)
        cred, rep = spec["rewards"][0][2], spec["rewards"][1][2]
        seuil = f"{palier[3]:,}".replace(",", " ")
        lot = PALIER_LOT[famille][UP_PALIERS.index(
            next(r[1] for r in spec["rewards"] if r[0] == "UP"))]
        lot_en, lot_fr = _lot_txt(lot)
        out += [
            (k, f"UCH Contract: {en_nom} -- {palier[2]}",
             f"Contrat UCH : {fr_nom} — {palier[1]}"),
            (k + "_D",
             f"Tier {palier[2]}: opens at {seuil} reputation with the UCH. "
             f"Repeatable. {_maj(cons_en)}. Payment: {cred} credits + {rep} "
             f"reputation, plus the unlock points and the loot below.\n"
             f"Loot: {lot_en}.",
             f"Palier {palier[1]} : se débloque à {seuil} de réputation avec "
             f"l'UCH. Contrat répétable. {_maj(cons_fr)}. Paiement : {cred} "
             f"crédits + {rep} de réputation, plus les points de déblocage et "
             f"le butin ci-dessous.\n"
             f"Butin : {lot_fr}."),
            (k + "_T", _maj(cons_en), _maj(cons_fr)),
            (k + "_A", _maj(cons_en), _maj(cons_fr)),
            (k + "_AD",
             "Tier contract. The UCH pays on delivery.",
             "Contrat de palier. L'UCH paie à la livraison."),
            (k + "_OK", "Contract fulfilled.", "Contrat rempli."),
        ]
    return out


CONTRAT_TEXTES_EXTRA += textes_paliers()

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
    chap.children.append(e("Group", GROUPE_MISSION, k))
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
    """Chapitre « Journal de Vigie-1 » : 6 datalogs du lore de la station.
    Activation a la DESCENTE du pod (entree du playfield Contact Point
    Alpha au demarrage de partie) — demande Daflo 29/11. Sur une sauvegarde
    existante l'evenement ne repart pas : le chapitre reste activable a la
    main (Activatable Always)."""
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
    chap.children.append(e("Group", GROUPE_MISSION, k))
    chap.children.append(e("Description", "pda_Frontier_Journal_D", k))
    # Descente du pod = entree du playfield Contact Point Alpha : la liste
    # des datalogs s'ouvre pendant que le joueur tombe. (L'ancien
    # declencheur PoiDiscovered dependait du GroupName du prefab — piege
    # consigne dans limites_moteur.md.)
    act = e("ChapterActivation", "", k)
    # DECLENCHEURS ALTERNATIFS (la premiere entree qui tombe active le
    # chapitre) : l'entree du playfield couvre la descente du pod d'une
    # nouvelle partie ; BiomeChanged couvre les SAUVEGARDES existantes, ou
    # PlayfieldEntered ne repart pas pour le playfield dans lequel on charge
    # (vecu 29/11 : journal jamais ouvert sur CPA, activation manuelle
    # impossible — un chapitre a ChapterActivation verrouille son bouton
    # tant que son declencheur n'a pas tire, comportement WhenChecked du
    # moteur).
    entree = e("Check", "PlayfieldEntered", k + "  ", seq=True)
    noms = e("Names", "", k + "    ")
    noms.children.append(create_entry(None, PLANETE, k + "      ",
                                      is_sequence_item=True, eol=eol))
    entree.children.append(noms)
    entree.children.append(e("NoSkip", "'true'", k + "    "))
    entree.children.append(e("PopupActivatesChapter", "'true'", k + "    "))
    act.children.append(entree)
    biome = e("Check", "BiomeChanged", k + "  ", seq=True)
    noms_biome = e("Names", "", k + "    ")
    for biome_nom in BIOMES_CPA:
        noms_biome.children.append(create_entry(None, biome_nom, k + "      ",
                                                is_sequence_item=True,
                                                eol=eol))
    biome.children.append(noms_biome)
    biome.children.append(e("NoSkip", "'true'", k + "    "))
    biome.children.append(e("PopupActivatesChapter", "'true'", k + "    "))
    act.children.append(biome)
    chap.children.append(act)

    tasks = e("Tasks", "", k)
    for (jeton, _ten, _tfr, _en, _fr) in DATALOGS:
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


def build_contrat(existing_chapters: list, spec: dict):
    """Un contrat Frontier : 1 tache a VRAI check, rewards MoneyCard +
    reputation UCH, RepeatConditions 999 (re-prenable a l'infini).

    ACTIVATION MANUELLE (demande Daflo 29/11 : « les contrats UCH et
    Frontline Alpha, les mettre en activation manuel ») — plus de chaîne
    automatique : chaque contrat de base est `Always`/`Always`, prenable
    quand le joueur veut. Re-prenable apres DELAI minutes de jeu.
    """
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
    # `rep` = contrat a palier : invisible et non prenable tant que la
    # reputation UCH du joueur est sous le seuil (idiome RE2).
    restriction = "ByReputation" if spec.get("rep") else "Always"
    chap.children.append(e("Activatable", restriction, k))
    chap.children.append(e("Visibility", restriction, k))
    chap.children.append(e("PlayerLevel", "1", k))
    chap.children.append(e("Group", spec.get("group", GROUPE_CONTRATS), k))
    if spec.get("rep"):
        chap.children.append(e("Faction", "UCH", k))
        chap.children.append(e("ReputationLevel", str(spec["rep"]), k))
    chap.children.append(e("Description", spec["key"] + "_D", k))
    tasks = e("Tasks", "", k)
    task = e("TaskTitle", spec["key"] + "_T", t_ind, seq=True)
    actions = e("Actions", "", tc)
    act = e("ActionTitle", spec["key"] + "_A", a_ind, seq=True)
    act.children.append(e("Description", spec["key"] + "_AD", ac))
    # `poi` (expedition) : la cible est un POI reel, pas le playfield entier.
    act.children.append(e("Check", "NearPoi" if spec.get("poi")
                          else spec["check"], ac))
    if spec.get("poi"):
        act.children.append(seq_parent("Names", spec["poi"], ac))
    elif spec.get("names"):
        act.children.append(seq_parent("Names", spec["names"], ac))
    if spec.get("types"):
        act.children.append(seq_parent("Types", spec["types"], ac))
    act.children.append(e("Amount", str(spec["amount"]), ac))
    act.children.append(e("AllowManualCompletion", "true", ac))
    if spec.get("arrivee"):
        act.children.append(e("CompletedMessage", "norm;20|" + spec["key"] + "_OK1", ac))
    actions.children.append(act)
    task.children.append(actions)
    if spec.get("ops_start"):
        # Vague lancee A L'ACTIVATION (defense de base) : meme forme que les
        # ops de tache des chapitres du Front (cotees, jamais nues).
        ops = e("OnActivatePlayfieldOps", "", tc)
        for op in spec["ops_start"]:
            ops.children.append(e(None, "'" + op + "'", tc + "  ", seq=True))
        task.children.append(ops)
    if spec.get("ops"):
        ops = e("OnCompletePlayerOps", "", tc)
        for op in spec["ops"]:
            # Apostrophes OBLIGATOIRES : nue, `InventoryOp: X` se lit comme un
            # MAPPING YAML et le YamlDotNet du jeu rejette TOUT le PDA (prouve
            # 28/11 contre le jeu lui-meme (client 1.20) ; corpus : 265 cochees,
            # 0 nue). Controle : scan_pda_ops_unquoted.
            ops.children.append(e(None, "'" + op + "'", tc + "  ", seq=True))
        task.children.append(ops)
    tasks.children.append(task)
    if spec.get("arrivee"):
        task2 = e("TaskTitle", spec["key"] + "_T2", t_ind, seq=True)
        actions2 = e("Actions", "", tc)
        act2 = e("ActionTitle", spec["key"] + "_A2", a_ind, seq=True)
        act2.children.append(e("Description", spec["key"] + "_AD2", ac))
        act2.children.append(e("Check", "PlayfieldEntered", ac))
        act2.children.append(seq_parent("Names", [spec["arrivee"]], ac))
        act2.children.append(e("Amount", "1", ac))
        act2.children.append(e("CompletedMessage",
                               "norm;20|" + spec["key"] + "_OK2", ac))
        actions2.children.append(act2)
        task2.children.append(actions2)
        ops2 = e("OnCompletePlayerOps", "", tc)
        for op in spec["ops_livraison"]:
            ops2.children.append(e(None, "'" + op + "'", tc + "  ", seq=True))
        task2.children.append(ops2)
        tasks.children.append(task2)
    chap.children.append(tasks)
    rew = e("Rewards", "", k)
    for rec in spec["rewards"]:
        if rec[0] == "Item":
            item = e("Item", rec[1], k + "  ", seq=True)
            item.children.append(e("Count", str(rec[2]), k + "    "))
            rew.children.append(item)
        elif rec[0] in ("UP", "XP"):
            # Points de deblocage de l'arbre techno (idiome vanille, 3
            # usages) : pas de Faction, juste un Type et un Count. C'est le
            # pendant natif des « blueprints T2 par la reputation ».
            pts = e("Type", rec[0], k + "  ", seq=True)
            pts.children.append(e("Count", str(rec[1]), k + "    "))
            rew.children.append(pts)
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
    # DELAI avant de reprendre le MEME contrat, en minutes de jeu (modele
    # vanilla : 45). A 0, un contrat termine se re-arme aussitot et la
    # campagne devient un tapis roulant.
    repeat.children.append(e("Delay", str(spec.get("delay", 45)), k + "  "))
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


# Les deux verrues vanille toujours visibles dans le FAQ (inventaire PDA du
# 26/11 : heritees d'une version anterieure de la vanille, orphelines) :
# « Your Mission » et « Difficulty warning: Factory use ». Decision de la
# PHASE 0 reportee a la phase 1 : « les autres starts sont desactives ».
# MASQUEES, jamais supprimees : d'autres chapitres peuvent les referencer.
VERRUES = ("pda_84uGe00", "pda_Gia00Ge")


def masque_verrues(chapters: list) -> int:
    """`Visibility: Never` sur les chapitres FAQ dont le titre est une
    verrue. Renvoie le nombre de chapitres modifies (0 = deja fait)."""
    n = 0
    for c in chapters:
        if c.value not in VERRUES:
            continue
        if not any(k.key == "Category" and k.value == "FAQ"
                   for k in c.children):
            continue
        # `set` (et pas `value =`) : seule elle marque l'entree modifiee, une
        # entree non modifiee se re-rend depuis son texte d'origine.
        if c.get("Visibility") not in (None, "Never") and c.set("Visibility", "Never"):
            n += 1
    return n


# Cibles `NearPoi` de la vanille qui ne peuvent JAMAIS se declencher : aucun
# prefab, POI de playfield ni entite ne porte ce nom (verifie le 10/12 par le
# controle des references croisees, 5 occurrences). « Phalanx Emitter » : les
# prefabs BAO_TalonArPhallanxEmitter(.Story) ont pour DisplayName « Phalanx
# Extractor », deja present dans la meme liste avec BAOTalonArPhalanx.
NOMS_POI_MORTS = ("Phalanx Emitter",)


def purge_noms_poi_morts(chapters: list) -> int:
    """Retire des listes `Names` des actions `NearPoi`/`PoiDiscovered` les
    noms de NOMS_POI_MORTS. Renvoie le nombre d'entrees retirees (0 = rien)."""
    from core.yamllite.model import remove_entry

    n = 0

    def walk(nodes):
        nonlocal n
        for node in nodes:
            if getattr(node, "key", None) == "ActionTitle":
                # `get()` rend la VALEUR : pour la liste il faut le NOEUD
                names = None
                for ch in getattr(node, "children", None) or []:
                    if getattr(ch, "key", None) == "Names":
                        names = ch
                        break
                if node.get("Check") in ("NearPoi", "PoiDiscovered") and names is not None:
                    for item in list(names.children):
                        v = (getattr(item, "value", "") or "").strip().strip("'\"")
                        if v in NOMS_POI_MORTS and remove_entry(names.children, item):
                            n += 1
            walk(getattr(node, "children", None) or [])

    walk(chapters)
    return n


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
    # Un `PlayfieldEntered` qui ne nomme aucun playfield du scenario ne se
    # valide JAMAIS, sans un mot au log (meme discipline que le chapitre
    # d'accueil : SunOrbit absent du Sectors Frontier). On refuse d'ecrire.
    secteurs = Path(args.scenario) / "Sectors" / "Sectors.yaml"
    if secteurs.is_file():
        carte = secteurs.read_text("utf-8", errors="replace")
        cibles_pf = [n for spec in CONTRATS + contrats_paliers()
                     if spec["check"] == "PlayfieldEntered"
                     for n in spec.get("names") or ()]
        absents = sorted({n for n in cibles_pf
                          if f", {n}," not in carte and f"[{n}," not in carte})
        if absents:
            print("playfield(s) absent(s) de Sectors.yaml : " + ", ".join(absents))
            return 2

    root = find_chapters_root(doc)
    if root is None:
        print("Bloc 'Chapters' introuvable.")
        return 2
    chapters = [c for c in root.children if getattr(c, "key", None) == "ChapterTitle"]
    if any(c.value == CHAPTER_KEY for c in chapters):
        if not args.force:
            # Le chapitre existe : il reste l'entretien du PDA (verrues).
            masques = masque_verrues(chapters)
            purges = purge_noms_poi_morts(chapters)
            if not masques and not purges:
                print(f"{CHAPTER_KEY} deja present ({len(chapters)} chapitres) "
                      f"-- rien a faire (--force pour le remplacer).")
                return 0
            yaml_p.write_bytes(doc.render().encode("utf-8"))
            if masques:
                print(f"verrues vanille masquees : {masques} (PDA.yaml seul)")
            if purges:
                print(f"cibles POI mortes retirees : {purges} (PDA.yaml seul)")
            return 0
        jetons = tuple([CHAPTER_KEY, JOURNAL_KEY, VIDEO_KEY,
                        CONTRAT_CHASSE_KEY]
                       + [c["key"] for c in CONTRATS]
                       + [c["key"] for c in contrats_paliers()]
                       + [c["key"] for c in contrats_reputation()])
        root.children = [c for c in root.children
                         if not (getattr(c, "key", None) == "ChapterTitle"
                                 and c.value in jetons)]
        chapters = [c for c in root.children if getattr(c, "key", None) == "ChapterTitle"]
        csv_doc.rows = [r for r in csv_doc.rows
                        if not (r and r[0].startswith("pda_Frontier_"))]

    masques = masque_verrues(chapters)
    if masques:
        print(f"verrues vanille masquees : {masques}")
    purges = purge_noms_poi_morts(chapters)
    if purges:
        print(f"cibles POI mortes retirees : {purges}")

    chap = build_chapter(chapters)
    root.children.append(chap)
    journal = build_journal_chapter(chapters)
    root.children.append(journal)
    video = build_video_chapter(chapters)
    root.children.append(video)
    # Les 5 contrats de base, activation manuelle (demande Daflo 29/11).
    for spec in CONTRATS:
        root.children.append(build_contrat(chapters, spec))
    # PHASE 4 : les 15 contrats a paliers de reputation (ByReputation).
    for spec in contrats_paliers():
        root.children.append(build_contrat(chapters, spec))

    # Les 8 contrats de recuperation de reputation (factions bleues).
    for spec in contrats_reputation():
        root.children.append(build_contrat(chapters, spec))

    ajouts = 8 + len(contrats_paliers()) + len(contrats_reputation())   # accueil/journal/video + 5 + paliers + reputation
    # TOUTES les cles ecrites dans le YAML doivent exister dans le CSV, sinon
    # le jeu affiche la cle brute (vecu 28/11 : « pda_Frontier_Log1 » dans la
    # liste du PDA, et le titre du chapitre journal).
    textes = (TEXTES + VIDEO_TEXTES + CONTRAT_TEXTES + CONTRAT_TEXTES_EXTRA
              + [(JOURNAL_KEY, "Journal of Vigie-1", "Journal de Vigie-1"),
                 (GROUPE_REPUTATION, "Reputation - repair", "Réputation - réparation"),
                 (GROUPE_CONTRATS, "UCH Contracts", "Contrats UCH"),
                 (GROUPE_MISSION, "Frontier Mission", "Mission Frontier")]
              + textes_reputation()
              + [(j, ten, tfr) for (j, ten, tfr, _en, _fr) in DATALOGS]
              + [(j + "_A", ten, tfr) for (j, ten, tfr, _en, _fr) in DATALOGS]
              + [(j + "_D", en, fr) for (j, _ten, _tfr, en, fr) in DATALOGS])
    tokens = {row[0] for row in csv_doc.rows if row}
    manquants = [t for (t, _en, _fr) in textes if t not in tokens]
    idx_en = csv_doc.header.index("English")
    idx_fr = csv_doc.header.index("Français")
    for tok, en, fr in textes:
        row = next((r for r in csv_doc.rows if r and r[0] == tok), None)
        if row is None:
            row = [""] * len(csv_doc.header)
            row[0] = tok
            csv_doc.rows.append(row)
        row[idx_en] = en
        row[idx_fr] = fr

    print(f"chapitres      : {len(chapters)} -> {len(chapters) + ajouts}")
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
    assert len(chap2) == len(chapters) + ajouts,         "chapitre absent apres ecriture"
    for jeton in tuple([CHAPTER_KEY, JOURNAL_KEY, VIDEO_KEY,
                        CONTRAT_CHASSE_KEY] + [c["key"] for c in CONTRATS]
                       + [c["key"] for c in contrats_paliers()]):
        assert sum(1 for c in chap2 if c.value == jeton) == 1, "doublon"
    csv2 = parse_csv_text(csv_p.read_bytes().decode("utf-8-sig"))
    keys2 = {r[0] for r in csv2.rows if r}
    # CONTROLE CENTRAL : toute cle citee par NOS chapitres doit exister dans
    # le CSV, sinon le jeu affiche la cle brute (« pda_Frontier_Log1 » vecu
    # 28/11 en jeu). Couvre titres, descriptions, messages et les textes
    # d'actions tache par tache — le premier jet oubliait DATALOGS et le
    # titre du chapitre journal.
    absentes = set()

    def _valeurs(noeud):
        yield noeud
        for enfant in noeud.children:
            yield from _valeurs(enfant)

    for chap3 in chap2:
        if not (chap3.value or "").startswith(("pda_Frontier_", "pda_Front")):
            continue
        for entree3 in _valeurs(chap3):
            valeur = (getattr(entree3, "value", "") or "").strip()
            if not valeur.startswith("pda_Front"):
                continue
            for morceau in re.split(r"[;|]", valeur):
                morceau = morceau.strip()
                if morceau.startswith("pda_Front") and morceau not in keys2:
                    absentes.add(morceau)
    assert not absentes, f"cle(s) absente(s) de PDA.csv : {sorted(absentes)}"
    print("ecrit + relu : OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
