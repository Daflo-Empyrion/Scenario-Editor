"""APPS de console : arbres de dialogues utilitaires generes (LCD
inventaire, tri de coffres) + bloc « Console d'atelier ». Meme mecanique
de fusion que console_traders : APPS_MARKER delimite la section
regeneree, placee AVANT le MARKER des traders pour que leur regen
(coupe a son propre marqueur) la preserve.

Conventions de nommage, dans la structure du joueur :
- AFFICHAGE : ecran LCD recevant le contenu de SONDE (option RAFRAICHIR) ;
- SONDE     : container dont on affiche le contenu ;
- TRI       : container source du tri ; cibles TRI_<Categorie> (TRI_Food).

Pieges moteur geres ici :
- AddItems RETOURNE LE RESTANT (0 = tout est entre), jamais l'ajoute ->
  Frontier_Deposer mesure le reel par difference de stock (preuve :
  PrintProcess du moteur + ConveyorHelpers officiel, vecu 17/11) ;
- creation de pile par SetContent : chaque ItemStack porte son slotIdx,
  un nouveau stack sans slot libre ecraserait le slot 0 -> Frontier_Deposer
  prend max(slotIdx)+1 (pattern UniqueSlots du code officiel) ;
- ids runtime des items du scenario : +8192 (voir fiche cerveau) -> lookup
  double sur chaque dictionnaire ;
- le pre-processeur dialogue transforme les apostrophes en guillemets :
  AUCUNE apostrophe francaise dans les chaines C# des fonctions.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

try:
    from core.console_traders import ITEM_NAME
    from core.console_traders import MARKER as TRADERS_MARKER
    from core.console_traders import _csv_row, _read, _write
except ImportError:      # package autonome (dist/console_atelier)
    from console_traders import ITEM_NAME
    from console_traders import MARKER as TRADERS_MARKER
    from console_traders import _csv_row, _read, _write

APPS_MARKER = '# ===== Console APPS Frontier-FR (16/11) ====='
LCD_PREFIX, SONDE_NAME, TRI_NAME = 'AFFICHAGE', 'SONDE', 'TRI'
APPS_CONSOLE_ID = 207
APPS_CONSOLE_NAME = 'Frontier_Console_Atelier'
# DEUX blocs pour le MEME arbre (DialogueState identique) : une console
# principale + une variante compacte a poser pres des containers (tri /
# rafraichissement d'ecran sans traverser la base). Un seul arbre =
# memoire et reglages partages, aucune duplication de logique.
# (nom, chemin de modele complet, icone d'inventaire, id prefere, recette,
#  taille en blocs). La console principale utilise le modele custom du
# bundle `modelsFrontier` (2x2x1) ; le modele vanilla models2 reste intact
# pour ne rien casser lors des mises a jour du jeu. L'icone est le nom d'un
# asset du bundle itemicons (CustomIcon).
CONSOLES = (
    (APPS_CONSOLE_NAME,
     '@modelsFrontier/ConsoleAtelierFrontierPrefab', 'Frontier_Console_Atelier',
     207, 'Electronics: 5\n    PlasticMaterial: 10', '2,1,1'),
    ('Frontier_Console_Atelier_Petite',
     '@modelsFrontier/ConsoleAtelierPetitePrefab',
     'Frontier_Console_Atelier_Petite',
     208, 'Electronics: 3\n    PlasticMaterial: 6', '1,1,1'),
)
LCD_PAGE_LINES = 12             # lignes par page de scroll
LCD_SCROLL_S = 5                # secondes entre deux pages (CallLater)
APPRO_AUTO_S = 300              # periode de l'appro auto (5 min)
AIDE_FILE = 'Console_Aide.html'  # dans <scenario>/SharedData (%SHARED_DATA%)
# Demontage des structures (mode blocs / mode ressources) :
# - conteneurs de sortie : DECON, DECON_1, DECON_A... remplis dans l'ordre
#   alphabetique (meme convention que TRI) ;
# - cible : noyau joueur renomme EXACTEMENT DEMANTELER, a moins de 200 m ;
# - garde-fou : la boite MinPos..MaxPos est scannee case par case, on refuse
#   au-dela de 2 M de cases (sinon le client fige plusieurs secondes).
DECON_PREFIX = 'DECON'
DECON_MARK = 'DEMANTELER'
DECON_RANGE = 200
DECON_MAX_CELLS = 2_000_000
# Ecran DEDIE a la progression du demontage. Ne pas utiliser le prefixe
# AFFICHAGE : ces ecrans sont ceux du tri (AFFICHAGE_<coffre>) et la console
# les rafraichit deja ; ECRAN_DECON n'est ecrit QUE par le demontage.
DECON_LCD = 'ECRAN_DECON'
# Outils rapides : un ecran par fonction, pour ne jamais ecraser les autres.
STATS_LCD = 'ECRAN_STATS'
RADAR_LCD = 'ECRAN_RADAR'
LOG_LCD = 'ECRAN_LOG'
TRSRAP_LCD = 'ECRAN_TRANSFERT'   # transfert rapide TR_* (liste + rapport)
TRASH_NAME = 'TRASH'            # conteneur a vider (TRASH ou TRASH_*)
POWER_PREFIX = 'POWER_'         # devices que les presets activent/desactivent
RADAR_AUTO_S = 10               # rafraichissement du radar auto (secondes)
# libelles des blocs (sans ces cles le jeu affiche le nom technique) ;
# la console commerce purge SES cles a chaque regen, d'ou une purge ici
# limitee aux notres (sinon l'ordre de regen efface l'un ou l'autre)
LOCS_ATELIER = (
    ('Frontier_Console_Atelier', 'Frontier Workshop Console',
     "Console d'atelier Frontier"),
    ('bkiFrontier_Console_Atelier',
     'Workshop console: show containers on LCD screens (AFFICHAGE + SONDE), '
     'sort containers (TRI), feed constructors (APPRO), dismantle a marked '
     'structure into DECON containers, quick tools (transfer, stats, radar, '
     'lights, trash).',
     "Console d'atelier : affichez vos coffres sur des écrans LCD "
     "(AFFICHAGE + SONDE), triez vos coffres (TRI), approvisionnez les "
     "fabricateurs (APPRO), démontez une structure marquée dans des "
     "coffres DECON, outils rapides (transfert, stats, radar, lumières, "
     "vidage)."),
    ('Frontier_Console_Atelier_Petite', 'Compact Workshop Console',
     "Console d'atelier compacte"),
    ('bkiFrontier_Console_Atelier_Petite',
     'Compact workshop console. Same dialogue tree as the main console: '
     'shared memory and settings.',
     "Console d'atelier compacte. Même arbre de dialogue que la console "
     "principale : mémoire et réglages partagés."),
)
# DE/RU des memes cles (la regle d'or : une cle Localization.csv = 4 langues)
LOCS_DE_RU = {
    'Frontier_Console_Atelier':
        ('Frontier-Werkstatt-Konsole', 'Консоль мастерской Frontier'),
    'bkiFrontier_Console_Atelier':
        ('Werkstatt-Konsole : zeigen Sie Ihre Truhen auf LCD-Bildschirmen '
         '(AFFICHAGE + SONDE), sortieren Sie Ihre Truhen (TRI), versorgen '
         'Sie die Fabrikatoren (APPRO), zerlegen Sie eine markierte '
         'Struktur in DECON-Truhen, Schnellwerkzeuge (Transfer, Stats, '
         'Radar, Lichter, Leeren).',
         'Консоль мастерской : выводите свои сундуки на LCD-экраны '
         '(AFFICHAGE + SONDE), сортируйте сундуки (TRI), снабжайте '
         'фабрикаторы (APPRO), разбирайте отмеченную структуру в сундуки '
         'DECON, быстрые инструменты (перенос, статистика, радар, свет, '
         'очистка).'),
    'Frontier_Console_Atelier_Petite':
        ('Kompakte Werkstatt-Konsole', 'Компактная консоль мастерской'),
    'bkiFrontier_Console_Atelier_Petite':
        ('Kompakte Werkstatt-Konsole. Gleicher Dialogbaum wie die '
         'Hauptkonsole : gemeinsames Gedächtnis und Einstellungen.',
         'Компактная консоль мастерской. То же дерево диалога, что и у '
         'главной консоли : общая память и настройки.'),
}
# description de chaque sous-categorie, pour la fenetre d'aide HTML
CATS_AIDE = {
    'Minerais': 'Minerais et ressources brutes (IronOre, CobaltOre, WoodLogs, '
                'IceBlocks, CrushedStone…)',
    'Lingots': 'Matières raffinées : lingots, barres, poudres (IronIngot, '
               'PlatinBar, MagnesiumPowder…)',
    'Composants': 'Composants fabriqués : plaques, moteurs, électronique, kits',
    'Plantes': 'Récoltes et plantes (Fruit, Grain, Spice, champignons…)',
    'Nourriture': 'Nourriture et rations',
    'Medical': 'Soins, medikits, boosts d\'armure',
    'ArmesJoueur': 'Armes portées par le joueur (fusils, pistolets, laser, '
                   'mêlée) — le tier T2/Épique suit l\'objet',
    'Munitions': 'Munitions et obus (5.8mmBullet, ShotgunShells, obus de '
                 'tourelles)',
    'Deco': 'Blocs décoratifs',
    'ArmesCV': 'Armes de vaisseau et tourelles (blocs)',
    'Devices': 'Appareils et blocs fonctionnels (générateurs, propulseurs, '
               'portes, containers posés…)',
    'Blocs': 'Blocs de construction',
    'Farming': 'Agriculture (plants, cultures)',
    'Marchandises': 'Marchandises commerciales et objets de valeur',
    'Divers': 'Reste du catalogue (véhicules, clés, rapports, objets de '
              'quête…)',
}
# sous-categories de tri (index = code stocke dans le dict C#, d'ou des
# codes entiers : la ligne ECF mono-ligne reste ~1/2 de la version chaines)
CATS = ('Minerais', 'Lingots', 'Composants', 'Plantes', 'Nourriture',
        'Medical', 'ArmesJoueur', 'Munitions', 'Deco', 'ArmesCV', 'Devices',
        'Blocs', 'Farming', 'Marchandises', 'Divers')
# templates de base (Ref: XxxTemplate) -> sous-categorie
TEMPLATE_CATS = {'FoodTemplate': 'Nourriture',
                 'MeleeTemplate': 'ArmesJoueur',
                 'ArmorBoostTemplate': 'Medical',
                 'TradingGoodsTemplate': 'Marchandises',
                 'KeysTemplate': 'Divers',
                 'ReportsTemplate': 'Divers'}
# noms de composants qui sont des MATIERES RAFFINEES (lingots et derives)
REFINED_SUFFIX = ('Ingot', 'Bar', 'Ounce', 'Rods', 'Powder', 'Dust',
                  'Crystal', 'Planks', 'Fibre', 'Cement')
# munitions : nom explicite (charge, obus, projectile, roquette non lanceur)
MUNITION_NOM = ('Charge', 'Bolt', 'Grenade', 'Bullet', 'Shells', 'Ammo',
                'Missile', 'Torpedo', 'antitank', 'Explosive')
# consommables a HoldType 0 qui ne sont PAS des munitions (oxygene, outils)
NON_MUNITION = ('Oxygen', 'Respirator', 'Extinguisher', 'Explosives',
                'Constructor', 'Unit', 'Bay', 'Launcher', 'WeaponTag')
# consommables empilables a HoldType 0 qui sont des COMPOSANTS, pas des
# projectiles (cellules d'energie, carburants)
CONSO_COMPOSANT = ('Fuel', 'EnergyCell', 'Battery', 'Cell')

BLOCK = """{{ +Block Id: {bid}, Name: {name}
  CustomIcon: {icone}
  Class: NPCDialogue
  DialogueState: Frontier_AppAtelier
  NPCModelRotation: false
  Group: cpgCrewStationHuman
  Material: metallight
  Shape: ModelEntity
  Model: {model}
  DropMeshfile: Entities/Misc/DropContainerNewPrefab
  Place: Free
  Info: bki{name}, display: true
  Category: Devices
  AllowPlacingAt: "Base,MS", display: true
  SizeInBlocks: "{size}", display: true
  EnergyIn: 1, type: int, display: true, formatter: Watt
  BlockColor: "220,220,220"
  ShowBlockName: true
  StackSize: 10
}}"""

TEMPLATE = """{{ +Template Name: {name}
  CraftTime: 15
  Target: "SurvC,SmallC,HoverC,BaseC,LargeC,AdvC"
  {{ Child Inputs
    {inputs}
  }}
}}"""


def _aide_html(idf_par_cat: dict, lang: str = "FR") -> str:
    """Fenetre d'aide (panneau HtmlContent du jeu) : TOUTES les possibilites
    du tri et de l'appro, les pieges de nommage, et la liste exacte des
    containers avec le nombre d'items de chaque sous-categorie. Autonome
    (CSS inline, aucun asset externe).

    `lang` : FR (source) ou un code de `core.aide_i18n` ; un bloc sans
    traduction reste en francais, la page n'est jamais cassee."""
    lignes = '\n'.join(
        f'<tr><td class="n"><code>{TRI_NAME}_{c}</code></td>'
        f'<td>{CATS_AIDE.get(c, "")}</td>'
        f'<td class="c">{idf_par_cat.get(c, 0)}</td></tr>' for c in CATS)
    page = f"""<!DOCTYPE html>
<html lang="{lang.lower()}"><head><meta charset="utf-8"><title>Console d'atelier</title>
<style>
 body {{ font-family: Segoe UI, Arial, sans-serif; background:#12181d;
        color:#dde6ee; margin:0; padding:18px 22px; font-size:14px; }}
 .langues {{ text-align:right; margin:0 0 14px; }}
 .langues a, .langues b {{ display:inline-block; padding:3px 12px;
        margin-left:6px; border-radius:4px; font-size:13px;
        text-decoration:none; color:#8fd0ff;
        background:linear-gradient(#2e3d4a,#1b242c);
        border:1px solid #3a4a58;
        box-shadow:0 2px 0 #0e161e, inset 0 1px 0 #405362; }}
 .langues a:hover {{ background:linear-gradient(#38495a,#202c38); }}
 .langues a:active {{ transform:translateY(1px);
        box-shadow:0 1px 0 #0e161e; }}
 .langues b {{ background:#141d26; border-color:#2c3945; color:#ffd479;
        box-shadow:none; }}
 h1 {{ font-size:20px; color:#8fd0ff; margin:0 0 4px; }}
 h2 {{ font-size:15px; color:#ffd479; margin:18px 0 6px;
       border-bottom:1px solid #2b3a46; padding-bottom:3px; }}
 code {{ background:#1b242c; color:#9fe6a0; padding:1px 5px;
         border-radius:3px; font-family:Consolas,monospace; }}
 table {{ border-collapse:collapse; width:100%; margin-top:6px; }}
 th,td {{ text-align:left; padding:4px 8px; border-bottom:1px solid #23303a; }}
 th {{ color:#8fd0ff; }}
 td.c {{ text-align:right; color:#8fd0ff; }}
 td.n {{ width:210px; }}
 .note {{ background:#1b242c; border-left:3px solid #ffd479;
          padding:8px 12px; margin:8px 0; }}
 .warn {{ background:#2a1412; border-left:3px solid #ff8c66;
          padding:8px 12px; margin:8px 0; }}
 .warn b {{ color:#ffb3a0; }}
 ol,ul {{ margin:6px 0 6px 18px; padding:0; }} li {{ margin:4px 0; }}
 .ex {{ color:#9fe6a0; }}
</style></head><body>
<h1>Console d'atelier Frontier</h1>
<p>Cinq outils en une console, dans <b>la base où elle se trouve</b> :
<a href="#lcd">affichage sur écrans</a>, <a href="#tri">tri de coffres</a>,
<a href="#appro">approvisionnement des fabricateurs</a>,
<a href="#decon">démontage d'une structure</a>,
<a href="#outils">outils rapides (transfert, stats, radar, ambiance, vidage)</a>.
Tout se lie par le <b>NOM des blocs</b> (renommez un bloc depuis sa fenêtre
de contrôle, F).</p>

<h2>Installer la console</h2>
<table>
<tr><th>Modèle</th><th>Recette</th><th>Remarque</th></tr>
<tr><td>Console d'atelier</td><td>5 électroniques + 10 plastique</td>
    <td>table d'ordinateur</td></tr>
<tr><td>Console compacte</td><td>3 électroniques + 6 plastique</td>
    <td>sur pied, à poser près des coffres</td></tr>
</table>
<div class="note">Les deux modèles sont <b>strictement équivalents</b> :
même arbre, mêmes réglages, même apprentissage. Posez-en plusieurs si
vous voulez trier sans traverser la base — elles partagent tout.</div>

<h2>Noms réservés (à connaître avant de poser)</h2>
<p>Chaque fonction a ses noms : un bloc mal nommé est ignoré, et un écran
d'une autre fonction ne doit pas recevoir ses messages.</p>
<table>
<tr><th>Fonction</th><th>Bloc / écran</th><th>Nom exact</th><th>Rôle</th></tr>
<tr><td>Tri / coffres</td><td>écrans LCD</td>
    <td><code>{LCD_PREFIX}</code>,
        <code>{LCD_PREFIX}_&lt;Coffre&gt;</code></td>
    <td>contenu des coffres</td></tr>
<tr><td>Tri / coffres</td><td>coffre</td><td><code>{SONDE_NAME}</code></td>
    <td>coffre affiché par défaut</td></tr>
<tr><td>Tri</td><td>coffre source</td><td><code>{TRI_NAME}</code></td>
    <td>coffre à trier</td></tr>
<tr><td>Tri</td><td>coffres cibles</td>
    <td><code>{TRI_NAME}_&lt;Catégorie&gt;</code>,
        <code>{TRI_NAME}_&lt;Libre&gt;</code></td>
    <td>destinations du tri</td></tr>
<tr><td>Appro</td><td>coffres cibles</td>
    <td><code>APPRO</code>, <code>APPRO_&lt;Item&gt;[_qty]</code>,
        <code>APPRO_&lt;Nom&gt;</code></td>
    <td>maintenus à niveau</td></tr>
<tr><td>Démontage</td><td>coffres de sortie</td>
    <td><code>{DECON_PREFIX}</code>,
        <code>{DECON_PREFIX}_&lt;suffixe&gt;</code></td>
    <td>butin du démontage</td></tr>
<tr><td>Démontage</td><td>écrans LCD</td>
    <td><code>{DECON_LCD}</code>,
        <code>{DECON_LCD}_&lt;suffixe&gt;</code></td>
    <td>progression / résultat</td></tr>
<tr><td>Démontage</td><td>noyau de la cible</td>
    <td><code>{DECON_MARK}</code></td>
    <td>marqueur de la cible</td></tr>
<tr><td>Outils</td><td>écrans LCD</td>
    <td><code>{STATS_LCD}</code>, <code>{RADAR_LCD}</code>,
        <code>{LOG_LCD}</code></td>
    <td>stats / radar / journal des outils</td></tr>
<tr><td>Outils</td><td>écran LCD / coffres</td>
    <td><code>{TRSRAP_LCD}[_&lt;n&gt;]</code>,
        <code>TR_&lt;suffixe&gt;</code></td>
    <td>rapport du transfert rapide / coffres transférés</td></tr>
<tr><td>Outils</td><td>coffres à vider</td>
    <td><code>{TRASH_NAME}</code>, <code>{TRASH_NAME}_&lt;suffixe&gt;</code></td>
    <td>vidage (TRASH)</td></tr>
<tr><td>Outils</td><td>devices</td>
    <td><code>{POWER_PREFIX}*</code></td>
    <td>activés/désactivés par les presets</td></tr>
</table>
<div class="warn"><b>Ne mélangez pas les préfixes</b> : un écran
<code>{LCD_PREFIX}…</code> est rafraîchi par le tri ; seul
<code>{DECON_LCD}…</code> reçoit le démontage. Un coffre
<code>{DECON_PREFIX}…</code> n'est jamais lu par le tri ou l'appro, et un
coffre <code>{TRI_NAME}…</code> ou <code>APPRO…</code> n'est jamais touché
par le démontage.</div>

<h2 id="lcd">1. Afficher le contenu d'un coffre sur un écran</h2>
<ol>
 <li>Posez des <b>écrans LCD</b> et renommez-les :
  <ul>
   <li><code>{LCD_PREFIX}</code> — affiche le <b>dernier coffre sondé</b>
    (par défaut <code>{SONDE_NAME}</code>) ;</li>
   <li><code>{LCD_PREFIX}_&lt;NomCoffre&gt;</code> — écran <b>lié</b> à un
    coffre précis (ex. <code>{LCD_PREFIX}_CaisseFer</code> affiche le coffre
    <code>CaisseFer</code>).</li>
  </ul></li>
 <li>Autant d'écrans que vous voulez, <b>tous en même temps</b> : chacun
  suit son coffre.</li>
 <li><b>RAFRAÎCHIR / relancer l'écran</b> démarre le défilement : une page
  toutes les {LCD_SCROLL_S} s, {LCD_PAGE_LINES} lignes par page, boucle sans
  fin.</li>
 <li><b>SONDER un container (par nom)</b> : tapez un nom de coffre, les
  écrans génériques <code>{LCD_PREFIX}</code> l'affichent.</li>
</ol>
<h3>Tous les écrans en une fois</h3>
<ul>
 <li>Menu principal → <b>RAFRAÎCHIR TOUS les écrans</b> : refait d'un coup
  le défilement du tri <b>et</b> les écrans d'outils
  (<code>{TRSRAP_LCD}</code> liste des structures,
  <code>{STATS_LCD}</code>, <code>{RADAR_LCD}</code>) avec les valeurs à
  jour. Pas de navigation menu par menu.</li>
 <li>Menu principal → <b>AUTO écrans (10 s)</b> : refait les écrans
  d'outils <b>toutes les 10 s</b>, même console fermée (même mécanique que
  le radar AUTO) — approchez-vous, ils sont à jour. <b>STOP AUTO
  écrans</b> arrête la boucle.</li>
 <li><b>L'AUTO ne vit que dans le secteur.</b> La boucle s'arrête
  d'elle-même quand vous quittez la zone (playfield déchargé : warp,
  autre planète/base, redémarrage du jeu). <b>De retour à la console,
  re-cliquez AUTO écrans (10 s)</b> pour la relancer — le second clic
  pendant qu'elle tourne est sans effet (pas de double boucle).</li>
</ul>
<div class="note">Les écrans <code>{LOG_LCD}</code> et
<code>{DECON_LCD}</code> ne sont pas « rafraîchis » : ils affichent le
rapport de la <b>dernière action</b> (pas de contenu recalculable). Un
capteur volumétrique ne peut pas déclencher un rafraîchissement : l'API
mod du jeu n'expose aucun capteur — l'<b>AUTO écrans</b> est l'équivalent
sans matériel.</div>
<div class="note">Les noms d'items sont ceux du jeu, dans <b>votre
langue</b>. Un item sans traduction garde son nom interne ; un item
totalement inconnu affiche son identifiant.</div>
<div class="note">Ces écrans <code>{LCD_PREFIX}…</code> sont réservés au tri
et au contenu des coffres : le démontage n'y écrit pas, il utilise
<code>{DECON_LCD}</code>.</div>

<h2 id="tri">2. Trier un coffre</h2>
<ol>
 <li>Nommez le coffre source <b><code>{TRI_NAME}</code></b>.</li>
 <li>Nommez les coffres de destination <code>{TRI_NAME}_&lt;quelque
  chose&gt;</code>. Le tableau plus bas propose les sous-catégories
  automatiques, mais <b>n'importe quel nom</b> fonctionne :
  <code>{TRI_NAME}_Armures_A</code>, <code>STOCK_Carburant</code>…</li>
 <li>Console → <b>TRIER le coffre {TRI_NAME}</b>.</li>
</ol>
<p>Trois niveaux de classement, dans cet ordre :</p>
<ol>
 <li><b>Ce que vous avez appris</b> (option APPRENDRE) — prioritaire ;</li>
 <li><b>La sous-catégorie automatique</b> (15 catégories, tableau plus bas) ;</li>
 <li>Sinon l'item <b>reste dans <code>{TRI_NAME}</code></b>.</li>
</ol>

<h3>Apprendre vos rangements</h3>
<ol>
 <li>Rangez à la main un objet mal classé dans <b>le coffre de votre
  choix</b> (nom libre accepté).</li>
 <li>Console → <b>APPRENDRE mes rangements</b>.</li>
 <li>Désormais cet objet va <b>toujours</b> dans ce coffre, en priorité sur
  le classement automatique. <b>OUBLIER la mémoire</b> remet tout en
  automatique.</li>
</ol>
<div class="note">APPRENDRE ne mémorise que les <b>écarts</b> : ce que le
classement automatique fait déjà correctement n'est pas enregistré, ce qui
garde la mémoire courte et lisible. L'apprentissage est <b>partagé</b> par
toutes les consoles d'atelier.</div>

<h3>Plusieurs coffres par catégorie (débordement)</h3>
<p><code>{TRI_NAME}_Lingots</code>, <code>{TRI_NAME}_Lingots_A</code>,
<code>{TRI_NAME}_Lingots_2</code>… peuvent coexister : ils sont remplis
<b>dans l'ordre alphabétique</b>, le contenu déborde sur le suivant quand
un coffre est plein.</p>
<div class="note">Les coffres <code>{TRI_NAME}…</code> sont lus par le tri
et l'appro ; ne les nommez jamais <code>{DECON_PREFIX}…</code> et ne les
utilisez pas comme coffres de démontage.</div>

<h3>Changer de préfixe</h3>
<p>Option <b>CHANGER le préfixe de tri</b> : tout le système bascule
(<code>STOCK_Coffre</code> au lieu de <code>TRI_Coffre</code>). Le préfixe
est conservé avec la partie.</p>

<div class="warn"><b>Jamais triés</b> : les <b>licences</b> de commerçant
(objets uniques, elles restent dans <code>{TRI_NAME}</code>), les blocs de
terrain (pierre, herbe, sable — ils n'entrent pas dans un coffre) et tout
item inconnu du catalogue.</div>

<h2 id="appro">3. Approvisionner les fabricateurs</h2>
<p>La console maintient des coffres à niveau, en puisant dans vos coffres
de tri (<code>{TRI_NAME}_&lt;Catégorie&gt;</code>). <b>Triez d'abord</b> :
l'approvisionnement lit là où le tri a rangé.</p>

<h3>a) Un coffre = un seul item</h3>
<ol>
 <li>Nommez un container <code>APPRO_&lt;Item&gt;</code> (ex.
  <code>APPRO_CopperIngot</code>) : il sera maintenu à <b>1000 unités</b>.</li>
 <li>Pour un autre niveau, suffixez la quantité :
  <code>APPRO_CopperIngot_500</code>, <code>APPRO_IronIngot_4000</code>.</li>
 <li>Le nom de l'item est son <b>nom interne exact</b> (celui affiché sur
  l'écran LCD, sans traduction) : <code>5.8mmBullet</code>,
  <code>CopperIngot</code>, <code>SteelPlate</code>…</li>
</ol>

<h3>b) Un coffre = plusieurs ingrédients (recette complète)</h3>
<ol>
 <li>Remplissez un container à la main avec <b>tout</b> ce qu'il faut à
  votre fabricateur, aux quantités voulues (ex. <code>IronIngot ×500</code>,
  <code>TitanIngot ×200</code>, <code>Electronics ×100</code>).</li>
 <li>Nommez-le <b><code>APPRO</code></b> — ou <code>APPRO_A</code>,
  <code>APPRO_Fonderie</code>… si vous en avez plusieurs.</li>
 <li>Console → <b>MÉMORISER UN coffre APPRO (par nom)</b> → tapez son nom.</li>
 <li>Ensuite <b>APPROVISIONNER</b> recharge chaque ingrédient à son niveau.</li>
</ol>
<div class="note"><b>Plusieurs fabricateurs (un craft chacun)</b> : un
coffre par fabricateur, puis <b>MÉMORISER TOUS les coffres APPRO</b> — en
un clic, chaque coffre enregistre sa propre cible. Ensuite
<b>APPROVISIONNER</b> les réalimente tous ensemble.
<br>Un coffre <b>vide</b> est ignoré par cette option : il est en cours de
craft, sa cible est conservée.</div>
<p>Pour changer une quantité : ajustez le coffre à la main, puis
re-mémorisez.</p>

<h3>Automatiser</h3>
<p>Dans le menu <b>APPROVISIONNER les coffres de craft</b>, deux options :
<b>DÉMARRER l'auto</b> (l'appro tourne toutes les 5 minutes de session, en
fond) et <b>ARRÊTER l'auto</b>. Pratique avec un fabricateur qui produit en
continu.</p>
<div class="note">L'auto s'arrête au chargement suivant : relance-la en
ouvrant la console une fois après chaque reprise de partie. Le journal du
jeu trace <code>APP-APPRO: auto demarre</code>, puis un
<code>tick auto</code> toutes les 5 minutes avec le nombre d'items
déplacés.</div>
<div class="note">Le <b>fabricateur</b> déclare lui-même le coffre qu'il
utilise (panneau de contrôle) : posez le coffre <code>APPRO…</code> contre
lui et déclarez-le. La console ne se mêle pas de ce câblage, elle maintient
le contenu.</div>
<div class="note">Les coffres <code>APPRO…</code> sont maintenus par l'appro ;
ils ne sont jamais lus par le tri ni touchés par le démontage. Les sources
restent les <code>{TRI_NAME}_&lt;Catégorie&gt;</code>.</div>

<h2 id="decon">4. Démonter une structure</h2>
<p>La console démonte une structure <b>entière</b> — POI capturé, base,
épave — et verse le butin dans vos coffres <code>{DECON_PREFIX}</code>.
Deux modes, tous deux à <b>100 %</b> :</p>
<ul>
 <li><b>BLOCS</b> : chaque bloc est rendu tel quel (1 bloc = 1 item) ;</li>
 <li><b>RESSOURCES</b> : chaque bloc est converti en sa recette de
  fabrication complète (100 %) ; un bloc sans recette est rendu en bloc.</li>
</ul>
<ol>
 <li><b>Détruire le noyau NPC</b> de la structure : tant qu'un noyau NPC est
  présent, le multi-outil ne récupère rien. Posez ensuite un <b>noyau
  joueur</b> et renommez-le <b>exactement</b>
  <code>{DECON_MARK}</code> (fenêtre de contrôle du noyau, F).</li>
 <li>Sur la <b>même structure que la console</b> (CV/base), posez les coffres
  de sortie : <code>{DECON_PREFIX}</code>, puis
  <code>{DECON_PREFIX}_1</code>, <code>{DECON_PREFIX}_A</code>… autant que
  voulu. Ils sont remplis <b>dans l'ordre alphabétique</b>, le contenu
  déborde sur le suivant quand un coffre est plein.</li>
 <li>Approchez la structure à <b>moins de {DECON_RANGE} m</b>, ouvrez la
  console → <b>DÉMONTER une structure</b> → choisissez le mode.</li>
</ol>
<div class="note">Le démontage s'étale sur <b>~10 secondes</b> : les blocs
disparaissent progressivement, et la progression s'affiche sur les écrans
<code>{DECON_LCD}</code>. Le résultat final s'écrit à la fin.</div>
<div class="note"><b>Écran dédié</b> : nommez un LCD <code>{DECON_LCD}</code>
(ou <code>{DECON_LCD}_1</code>, <code>{DECON_LCD}_2</code>… pour en avoir
plusieurs). Seuls ces écrans reçoivent la progression et le résultat du
démontage ; les écrans <code>{LCD_PREFIX}*</code> restent ceux du tri et ne
sont <b>jamais</b> touchés par le démontage. De même, les coffres
<code>{DECON_PREFIX}*</code> ne sont jamais lus par le tri ou l'appro.</div>
<div class="note">Le <b>noyau de la cible est laissé en place</b> (le retirer
fait s'effondrer la structure) : retirez-le à la main quand tout le reste est
démonté. Le résultat s'affiche sur les écrans <code>{DECON_LCD}</code> et
dans le journal (<code>APP-DECON</code>).</div>
<div class="warn"><b>Coffres pleins</b> : le démontage s'arrête, les blocs
restants sont intacts. Ajoutez un <code>{DECON_PREFIX}_…</code> et relancez.
Un noyau <b>admin/PNJ</b> est refusé (il faut un noyau joueur) ; les
structures dont la boîte dépasse <b>2 000 000 de cases</b> sont refusées
(scan trop long) ; les blocs de terrain (id ≤ 255) ne sont jamais touchés.
Le démontage est prévu pour le <b>solo/hôte</b> : en client multi, les
écritures de blocs ne sont pas garanties.</div>
<div class="note">Noms <b>uniques</b> : deux coffres du même nom, la console
n'en voit qu'un (même règle que le tri).</div>

<h2 id="outils">5. Outils rapides</h2>
<p>Menu <b>OUTILS RAPIDES</b> : transfert, stats, radar, ambiance et vidage.
Chaque outil écrit sur <b>son</b> écran ; les <code>{LCD_PREFIX}*</code> du
tri ne sont jamais touchés.</p>

<h3>Transfert de container</h3>
<ol>
 <li>Console → <b>OUTILS RAPIDES</b> → <b>TRANSFÉRER un container</b>.</li>
 <li><code>SOURCE&gt;DEST</code> : deux coffres <b>de la structure de la
  console</b>.</li>
 <li><code>SOURCE&gt;@VAISSEAU:DEST</code> : la destination est un coffre
  du <b>vaisseau nommé</b> (son nom dans le menu P — amarré ou chargé
  autour, ex. <code>TR_1&gt;@MonCV:TR_1</code>).</li>
 <li><b>Noms identiques sur deux structures : aucun problème.</b> La
  console cherche la SOURCE <b>dans sa propre structure</b> et la
  DESTINATION <b>dans la structure désignée</b> : un coffre
  <code>TR_1</code> sur la base et un <code>TR_1</code> sur le CV
  coexistent et se transfèrent l'un vers l'autre. Seul un
  <b>doublon dans la même structure</b> est ambigu (un seul vu — règle
  d'or n°1).</li>
 <li>Le résultat s'écrit sur <code>{LOG_LCD}</code> et dans le journal
  (<code>APP-TOOLS</code>).</li>
 <li><b>REFAIRE le dernier transfert</b> rejoue la dernière saisie validée
  (ex. <code>TR_1&gt;@MonCV:TR_1</code>) sans la retaper — mémorisée
  <b>avec la partie</b>, elle survit à un arrêt/relancement du jeu. Le
  journal rappelle quelle saisie est rejouée.</li>
</ol>
<div class="note">Pour vider TOUS les coffres <code>TR_*</code> d'une
structure vers une autre <b>par numéros</b> (sans taper de noms), utilisez
<b>TRANSFERT RAPIDE TR_*</b> ci-dessous.</div>
<div class="note">Le transfert mesure le stock avant/après : un coffre plein
ne perd rien, et aucun item n'est dupliqué. Il déplace les piles telles
quelles, sans tri par catégorie (pour cela, utilisez TRI).</div>

<h3>Transfert rapide TR_*</h3>
<ol>
 <li>Console → <b>OUTILS RAPIDES</b> → <b>TRANSFERT RAPIDE TR_*</b> :
  le clic affiche un <b>menu</b> et la liste <b>numérotée</b> des
  structures <b>chargées</b> autour (10 km) qui possèdent des coffres
  <code>TR_…</code>, avec leur nombre de piles, sur
  <code>{TRSRAP_LCD}</code>. La console est marquée « (console) » ; la
  liste est réécrite <b>à chaque action</b> (les compteurs ne sont jamais
  périmés).</li>
 <li>Menu → <b>VALIDER un transfert (1-3)</b> : tapez le <b>numéro</b> de
  la structure à <b>vider</b>, un <b>tiret</b> <code>-</code>, le
  <b>numéro</b> de la structure à <b>remplir</b> — ex.
  <code>1-3</code> (préférable : une seule touche ; le format
  <code>1&gt;3</code> est accepté aussi). Les numéros sont <b>ceux de la
  liste affichée</b> (du plus proche au plus loin).</li>
 <li><b>VALIDER</b> : tous les coffres <code>TR_*</code> de la source sont
  vidés vers tous ceux de la destination, puis le <b>menu revient</b>
  avec la liste <b>à jour</b> et le <b>rapport</b> du transfert (lignes
  déplacées, TOTAL items/piles, avertissement « DESTINATION PLEINE »).
  Enchaînez d'autres transferts en re-validant sans quitter le menu.</li>
 <li>La liste affiche <b>Dernier : 1-3 (REFAIRE)</b> — l'option
  <b>REFAIRE le dernier transfert</b> rejoue cette saisie sans la
  retaper. Elle est mémorisée <b>avec la partie</b> : elle survit à un
  arrêt/relancement du jeu (mieux : rejouez après un déchargement de
  secteur seulement si les structures sont rechargées, sinon « numero
  hors liste »).</li>
 <li><b>RAFRAICHIR</b> : réécrit la liste avec les compteurs à jour et
  <b>efface le rapport</b> (l'entrée mémorisée est conservée).</li>
</ol>
<div class="note">Les vaisseaux <b>amarrés</b> (hoverbike, HV posé) sont
reconnus directement. La liste affiche au plus <b>15 structures</b> ; au-delà,
les numéros suivants restent utilisables (le total est indiqué). Une
structure <b>hors secteur</b> ou déchargée n'apparaît pas : rapprochez-vous
et RAFRAICHIR. Le transfert s'arrête dès que la destination est
<b>pleine</b>, sans rien perdre ni dupliquer ; relancez-le vers une autre
destination pour le reste.</div>
<div class="note">Si une structure n'a pas d'écran
<code>{TRSRAP_LCD}</code>, les messages d'erreur passent dans le journal
(<code>APP-TOOLS</code>). Pour un transfert container par container (noms
libres, structures distantes par ID), utilisez plutôt
<b>TRANSFERER un container</b> ci-dessus.</div>

<h3>Stats du vaisseau</h3>
<p>Console → <b>OUTILS RAPIDES</b> → <b>STATS du vaisseau</b> : nom, type,
blocs, devices, masse, carburant, O₂, pentaxid, bouclier, <b>détruits</b>,
puissance (prod/conso), pilote, passagers et vaisseaux amarrés. Le rapport
s'affiche sur <code>{STATS_LCD}</code>. Relancez l'option pour
rafraîchir.</p>
<div class="note"><b>Puissance</b> = <code>prod / conso</code> en kW :
<code>prod</code> = capacité totale des générateurs posés (petit générateur
2 500, grand générateur 25 000, générateur T2 180 000, SV 1 500, panneau
solaire variable), <code>conso</code> = somme des appareils actuellement
allumés (constructeurs, frigo, tourelles, lumières…). Si
<code>conso</code> dépasse <code>prod</code>, la structure s'éteint.</div>
<div class="note"><b>Détruits</b> = fraction de blocs <b>détruits</b>
(0-100 %). Un bloc seulement <b>abîmé</b> (points de vie entamés) ne fait
pas bouger la valeur — l'API du jeu n'expose pas les points de vie par
bloc, il est donc impossible d'afficher « blocs touchés ». Le % monte
quand des blocs sont détruits.</div>

<h3>Radar</h3>
<ol>
 <li>Posez un ou plusieurs LCD <code>{RADAR_LCD}</code>,
  <code>{RADAR_LCD}_1</code>, <code>{RADAR_LCD}_2</code>… — chaque écran
  est une <b>page</b> : l'écran 1 liste les entités les plus proches, les
  suivantes prennent la suite (en-tête <code>[2/4]</code>…). Jusqu'à
  <b>80 entités</b> réparties sur tous les écrans posés ; un seul écran
  se comporte comme avant. Les écrans en trop affichent « - ».</li>
 <li>Console → <b>OUTILS RAPIDES</b> → <b>RADAR</b> ; tapez le rayon
  (100 à 50 000 m, défaut 5000).</li>
 <li><b>SCANNER</b> : une passe. <b>AUTO (10 s)</b> : rafraîchit tout seul ;
  <b>STOP AUTO</b> arrête.</li>
</ol>
<div class="note">Le radar ne voit que les entités <b>chargées</b> autour de
la structure, affiche 30 lignes max et ignore astéroïdes, joueurs, animaux,
items et conteneurs au sol. L'auto s'arrête au rechargement de la partie ou
à la fermeture du jeu.</div>

<h3>Ambiance : lumières et devices</h3>
<ul>
 <li><b>Lumières</b> : toutes les lampes de la structure — blanches, rouges,
  vertes, clignotant rouge, stop clignotement, tout éteindre, tout allumer.</li>
 <li><b>Devices</b> : seuls ceux dont le nom commence par
  <code>{POWER_PREFIX}</code> sont activés/désactivés. Nommez explicitement
  <code>{POWER_PREFIX}Porte</code>, <code>{POWER_PREFIX}Lampe</code>… ;
  aucun autre device n'est touché.</li>
</ul>
<div class="warn">Ne nommez pas le noyau, un générateur ou un device
critique <code>{POWER_PREFIX}…</code> : le preset les éteindrait.</div>

<h3>Vidage TRASH</h3>
<p>Console → <b>OUTILS RAPIDES</b> → <b>VIDER les containers TRASH</b> :
vide <code>{TRASH_NAME}</code> et <code>{TRASH_NAME}_…</code>. L'opération
est <b>irréversible</b> ; le nombre de piles et d'items supprimés s'écrit
sur <code>{LOG_LCD}</code>.</p>

<h2>Règles d'or (à lire une fois)</h2>
<div class="warn">
<b>1. Des noms UNIQUES.</b> Empyrion autorise deux coffres portant le
<b>même</b> nom — mais la console n'en voit qu'<b>un seul</b> : le tri et
l'appro tomberont toujours sur le même, l'autre sera ignoré sans message.
C'est la première cause de « ça ne marche pas ». Vérifiez aussi qu'un nom
n'existe pas déjà dans un autre groupe de blocs de la base.
</div>
<ul>
 <li><b>Un préfixe = une fonction</b> : <code>{LCD_PREFIX}</code>,
  <code>{SONDE_NAME}</code>, <code>{TRI_NAME}</code>, <code>APPRO</code>,
  <code>TR_</code>, <code>{DECON_PREFIX}</code>, <code>{DECON_LCD}</code>,
  <code>{STATS_LCD}</code>, <code>{RADAR_LCD}</code>,
  <code>{LOG_LCD}</code>, <code>{TRSRAP_LCD}</code>,
  <code>{TRASH_NAME}</code>, <code>{POWER_PREFIX}*</code>. Ne réutilisez
  jamais le nom d'une autre fonction.</li>
</ul>
<ul>
 <li><b>Casse et orthographe exactes</b> : <code>{TRI_NAME}_Lingots</code>
  fonctionne, <code>{TRI_NAME}_lingots</code> non.</li>
 <li><b>Renommer un coffre</b> après apprentissage : la mémoire garde
  l'ancien nom, le coffre renommé n'est plus reconnu — re-mémorisez / ré
  apprenez.</li>
 <li><b>TRIER avant APPROVISIONNER</b> : l'appro puise dans les coffres de
  sous-catégorie, pas directement dans <code>{TRI_NAME}</code>.</li>
 <li>Rien n'est perdu : un item sans destination reste dans
  <code>{TRI_NAME}</code> ; le journal du jeu trace <code>APP-LCD</code>,
  <code>APP-TRI</code>, <code>APP-APPRO</code> et <code>APP-APPRIS</code>.</li>
 <li>Les réglages (préfixe, apprentissage, cibles d'appro, dernières
  saisies des transferts) sont <b>conservés avec la partie</b>.</li>
</ul>

<h2>Tableau des sous-catégories automatiques</h2>
<table><tr><th>Coffre à créer</th><th>Contenu classé</th><th>Items</th></tr>
{lignes}
</table>
<p>Créez seulement ceux qui vous servent. Un coffre au nom libre
(<code>{TRI_NAME}_Armures_A</code>) est parfaitement valide : il ne
recevra rien automatiquement, mais APPRENDRE le remplira.</p>
</body></html>"""

    from core import aide_i18n
    from core import dialogues_i18n

    def bouton(lg: str) -> str:
        # langue courante = pastille (b) ; le FR pointe vers la page de base
        if lg == lang:
            return f'<b>{aide_i18n.NOMS[lg]}</b>'
        cible = "Console_Aide.html" if lg == "FR" else \
            f"Console_Aide_{lg}.html"
        return f'<a href="{cible}">{aide_i18n.NOMS[lg]}</a>'

    barre = " \u00b7 ".join(bouton(lg)
                            for lg in ("FR",) + tuple(aide_i18n.dispo()))
    insert = '<body>\n<div class="langues">' + barre + "</div>"
    page = page.replace("<body>", insert, 1)
    return dialogues_i18n.traduire_labels(
        aide_i18n.traduire_page(page, lang), lang)


def _merge_blocks(blocks_text: str) -> tuple:
    out, added = blocks_text, 0
    used = set(int(x) for x in
               re.findall(r'^\{ \+?Block Id: (\d+),', out, re.M))
    # unicite par NOM : un bloc deja present (et donc deja pose en jeu)
    # n'est jamais reecrit — couleurs et reglages du joueur preserves
    for nom, model, icone, pref, _recette, size in CONSOLES:
        if f'Name: {nom}' in out:
            continue
        bid = pref if pref not in used else \
            next(i for i in range(136, 2048) if i not in used)
        used.add(bid)
        out = out.rstrip('\n') + '\n\n' + \
            BLOCK.format(bid=bid, name=nom, model=model, icone=icone,
                         size=size) + '\n'
        added += 1
    return out, added


def _merge_templates(templates_text: str) -> tuple:
    out, added = templates_text, 0
    for nom, _model, _icone, _pref, recette, _size in CONSOLES:
        if f'+Template Name: {nom}' in out:
            continue
        out = out.rstrip('\n') + '\n\n' + \
            TEMPLATE.format(name=nom, inputs=recette) + '\n'
        added += 1
    return out, added


# ---------------------------------------------------------------------------
# Tables du demontage de structure (console Atelier, modes blocs/ressources)
# ---------------------------------------------------------------------------
_BLOCK_HEAD = re.compile(
    r'\{\s*\+?Block Id:\s*(\d+),\s*Name:\s*([^,\s#]+)'
    r'(?:,\s*Ref:\s*([^,\s#]+))?')
_ITEM_HEAD = re.compile(r'\{\s*\+?Item Id:\s*(\d+),\s*Name:\s*([^,\s#]+)')
_TPL_HEAD = re.compile(r'\{\s*\+?Template Name:\s*([^,\s#]+)')


def _ecf_spans(text: str):
    """Corps des blocs de PREMIER niveau, commentaires et chaines neutralises
    pour le comptage des accolades (un # ou un { dans un texte libre ne doit
    pas decaler la profondeur). Rend le texte ORIGINAL du bloc, commentaires
    compris : les regex de proprietes les ignorent ligne par ligne."""
    texte = text.replace('\r\n', '\n')
    masque = list(texte)
    i, n, inq = 0, len(texte), False
    while i < n:
        c = texte[i]
        if inq:
            if c == '"':
                inq = False
            elif c != '\n':
                masque[i] = ' '
        elif c == '#':
            while i < n and texte[i] != '\n':
                masque[i] = ' '
                i += 1
            continue
        elif c == '"':
            inq = True
            masque[i] = ' '
        i += 1
    prof, debut = 0, None
    for i, c in enumerate(masque):
        if c == '{':
            if prof == 0:
                debut = i
            prof += 1
        elif c == '}':
            prof -= 1
            if prof == 0 and debut is not None:
                yield texte[debut:i + 1]
                debut = None


def _prop(body: str, key: str):
    m = re.search(r'^\s*' + re.escape(key) + r':\s*([^,\s#]+)', body, re.M)
    return m.group(1) if m else None


def _inputs(body: str) -> list:
    """[(nom, quantite)] du bloc `{ Child Inputs ... }` d'un template."""
    m = re.search(r'\{\s*Child\s+Inputs(.*?)\}', body, re.S)
    if not m:
        return []
    out = []
    for line in m.group(1).splitlines():
        mm = re.match(r'\s*([A-Za-z_]\w*)\s*:\s*([0-9.]+)', line)
        if mm:
            out.append((mm.group(1), float(mm.group(2))))
    return out


def _chaine(nom: str, blocks: dict):
    """Nom, puis ses Ref successifs (garde anti-boucle)."""
    vus = set()
    while nom and nom not in vus:
        vus.add(nom)
        yield nom
        b = blocks.get(nom)
        nom = b['ref'] if b else None


def _flag_chaine(nom: str, blocks: dict, cle: str):
    """Premiere valeur de `cle` sur le bloc ou ses Ref (heritage BlocksConfig)."""
    for n in _chaine(nom, blocks):
        b = blocks.get(n)
        if b:
            v = _prop(b['body'], cle)
            if v is not None:
                return v
    return None


def _template_pour(nom: str, blocks: dict, templates: dict):
    """Template du bloc : son nom exact, sinon TemplateRoot, sinon un Ref.
    Les variantes (Ref: Hull, TemplateRoot: X) n'ont pas de template a leur
    propre nom : sans cette resolution elles rendraient le bloc au lieu de la
    recette."""
    for n in _chaine(nom, blocks):
        if n in templates:
            return n, templates[n]
        b = blocks.get(n)
        if b:
            tr = _prop(b['body'], 'TemplateRoot')
            if tr in templates:
                return tr, templates[tr]
    return None, None


def _id_runtime(nom: str, items: dict, blocks: dict):
    """Id a passer a AddItems : un ITEM est +8192 (remap runtime du scenario,
    fiche cerveau items-scenario-ids-runtime-plus-8192), un BLOC garde son id.
    None = nom inconnu (input non resolu : on le laisse hors table)."""
    if nom in items:
        return items[nom] + 8192
    if nom in blocks:
        return blocks[nom]['id']
    return None


def _ids_cs(ids) -> str:
    """',558,560,' : IndexOf(',id,') sans faux positif sur les prefixes."""
    return ',' + ','.join(str(i) for i in sorted(ids)) + ',' if ids else ','


def _decon_tables(items_text: str, blocks_text: str,
                  templates_text: str) -> dict:
    """Tables compactes du demontage, calculees a la generation.

    - mode BLOCS : par bloc, l'item rendu = `PickupTarget` s'il existe (le
      multi-outil du jeu rend cet item), sinon le bloc lui-meme ;
    - mode RESSOURCES : recette COMPLETE du template (100 %), quantite par
      bloc = input / OutputCount ; un bloc sans template rend le bloc ;
    - noyaux (`Class: Core`, herite par Ref) et blocs indestructibles
      exclus : les retirer ferait s'effondrer la structure ou rendrait des
      objets sans rien enlever ;
    - terrain (id <= 255) exclu cote C#, pas dans les tables.

    Compression : recettes uniques indexees (R), bloc -> index de recette
    (B), cible PickupTarget (P). ~19 Ko pour Frontier-FR, largement sous la
    limite de ligne ECF constatee (~49 Ko)."""
    items = {}
    for body in _ecf_spans(items_text):
        m = _ITEM_HEAD.match(body)
        if m:
            items[m.group(2)] = int(m.group(1))
    blocks = {}
    for body in _ecf_spans(blocks_text):
        m = _BLOCK_HEAD.match(body)
        if m:
            blocks[m.group(2)] = {'id': int(m.group(1)), 'ref': m.group(3),
                                  'body': body}
    templates = {}
    for body in _ecf_spans(templates_text):
        m = _TPL_HEAD.match(body)
        if m:
            templates[m.group(1)] = body

    cores, inertes = set(), set()
    recipes, pickups = {}, {}
    for nom, b in blocks.items():
        bid = b['id']
        if (_flag_chaine(nom, blocks, 'Class') or '') == 'Core':
            cores.add(bid)
            continue
        if (_flag_chaine(nom, blocks, 'IsDestructible') or '').lower() == \
                'false':
            inertes.add(bid)
            continue
        if bid <= 255:
            continue                    # terrain : jamais dans une structure
        _tnom, tpl = _template_pour(nom, blocks, templates)
        if tpl:
            try:
                oc = max(1, int(float(_prop(tpl, 'OutputCount') or 1)))
            except ValueError:
                oc = 1
            tot = {}
            for iname, q in _inputs(tpl):
                rid = _id_runtime(iname, items, blocks)
                if rid is None:
                    continue
                tot[rid] = tot.get(rid, 0) + max(1, math.ceil(q / oc))
            if tot:
                recipes[bid] = tuple(sorted(tot.items()))
        cible = _flag_chaine(nom, blocks, 'PickupTarget')
        if cible:
            rid = _id_runtime(cible, items, blocks)
            if rid is not None:
                pickups[bid] = rid

    uniq, rmap = {}, {}
    for bid in sorted(recipes):
        pairs = recipes[bid]
        if pairs not in uniq:
            uniq[pairs] = len(uniq)
        rmap[bid] = uniq[pairs]
    table_r = ';'.join(
        f"{idx}=" + ','.join(f"{i}:{q}" for i, q in pairs)
        for pairs, idx in sorted(uniq.items(), key=lambda kv: kv[1]))
    table_b = ','.join(f"{bid}={ri}" for bid, ri in sorted(rmap.items()))
    table_p = ','.join(f"{bid}={ri}" for bid, ri in sorted(pickups.items()))
    skip = set(cores) | inertes
    return {
        'recipes': recipes, 'pickups': pickups,
        'cores': sorted(cores), 'skip': sorted(skip),
        'table_b': table_b, 'table_r': table_r, 'table_p': table_p,
        'cores_cs': _ids_cs(cores), 'skip_cs': _ids_cs(skip),
        'n_blocks': len(blocks), 'n_recettes': len(recipes),
        'n_pickups': len(pickups), 'n_recettes_uniques': len(uniq),
    }


def _sous_cat_item(nom: str, ref: str, cat: str, body: str = ''):
    """Sous-categorie de tri d'un item (None : pas trie).

    Distinction reelle des configs : Ref: OreTemplate = minerais ;
    ComponentsTemplate = matieres raffinees (suffixe de nom) ou composants ;
    Category = armes joueur / nourriture / medical / plantes. Le Ref est
    teste AVANT la Category : les minerais et les lingots n'ont pas de
    champ Category (vecu 16/11 : ils sortaient a 0)."""
    if ref == 'OreTemplate':
        return 'Minerais'
    # munitions : pas de Category, refilees par Ref:50Caliber ou par nom
    # (les obus de tourelle sont des ...UpgradeAmmo ; "Shells" au pluriel
    # pour ne pas happer MeleeShell, Ref: MeleeTemplate). 50Caliber est la
    # munition de reference et beaucoup d'objets l'ont en Ref sans etre des
    # projectiles (BioFuel : Ref 50Caliber ET Category Components) -> la
    # regle ne s'applique qu'hors Category explicite.
    if cat not in ('Components', 'Food', 'Medical', 'Ingredients') and \
            (ref == '50Caliber' or nom.endswith('Ammo')
             or nom.endswith('Shells') or 'Bullet' in nom):
        return 'Munitions'
    # projectiles qui portent Category: Weapons sans etre des armes :
    # SlowRocket / FastRocketHoming / FlakRocketMS... mais NI les lanceurs
    # (RocketLauncher*) NI les armes de tourelle (TurretMSRocketWeapon)
    if ('Rocket' in nom and 'Launcher' not in nom and 'Weapon' not in nom) \
            or any(k in nom for k in ('Missile', 'Torpedo', 'Grenade',
                                      'PlasmaCharge')):
        return 'Munitions'
    if ref == 'ComponentsTemplate':
        return 'Lingots' if nom.endswith(REFINED_SUFFIX) else 'Composants'
    # la Category EXPLICITE prime sur le template : les medikits et bandages
    # portent Ref: FoodTemplate MAIS Category: Medical (vecu 17/11 : ils
    # partaient en Nourriture, puis l'apprentissage figeait l'erreur)
    if cat == 'Medical':
        return 'Medical'
    if cat == 'Food':
        return 'Nourriture'
    if cat == 'Ingredients':
        return 'Plantes'
    if cat == 'BuildingBlocks':
        return 'Blocs'
    if ref in TEMPLATE_CATS:
        return TEMPLATE_CATS[ref]
    if cat == 'Weapons':
        # dans Category: Weapons cohabitent armes ET munitions. Deux
        # criteres exhaustifs (scannes sur les 217 items du scenario) :
        #  - nom explicite de projectile (Charge, Bolt, Grenade, Rocket
        #    sans Launcher...) ;
        #  - consommable EMPILABLE : HoldType 0 et StackSize > 1.
        # Les armes de vaisseau finissent par Weapon (StackSize 250-500).
        if nom in ('Explosives',) or 'Armor' in nom:
            return 'Divers'          # armures : Category Weapons chez le
                                     # jeu, mais ce ne sont pas des armes
        if any(k in nom for k in CONSO_COMPOSANT):
            return 'Composants'      # cellules / carburants, pas projectiles
        # un nom contenant Weapon est une ARME (tourelles, armes de
        # vaisseau, drones) — y compris TurretMSRocketWeapon ou
        # TurretEnemyLaserWeaponBlack ou `Weapon` n'est pas en fin de nom
        if 'Weapon' in nom:
            return 'ArmesJoueur'
        if any(k in nom for k in MUNITION_NOM) or \
                ('Rocket' in nom and 'Launcher' not in nom):
            if not any(k in nom for k in NON_MUNITION):
                return 'Munitions'
        ht = re.search(r'^  HoldType: (\d+)', body, re.M)
        ss = re.search(r'^  StackSize: (\d+)', body, re.M)
        if ht and ht.group(1) == '0' and ss and int(ss.group(1)) > 1:
            if any(k in nom for k in NON_MUNITION):
                return 'Divers'
            return 'Munitions'
        # le tier (T1/T2/Epic) est un item distinct (id distinct) : il suit
        # l'id. Seul le `meta` de pile est perdu par AddItems — dans
        # Frontier-FR seul `Token` s'en sert, et il n'est pas route.
        return 'ArmesJoueur'
    if cat == 'Food':
        return 'Nourriture'
    if cat == 'Medical':
        return 'Medical'
    if cat == 'Ingredients':
        return 'Plantes'
    if cat == 'BuildingBlocks':
        return 'Blocs'
    if ref in TEMPLATE_CATS:
        return TEMPLATE_CATS[ref]
    if nom.startswith('Melee'):
        return 'ArmesJoueur'          # arme de melee de base (ni Ref ni Cat)
    if cat:
        return 'Divers'               # catalogué (vehicules, armures...) mais
    return None                       # sans regle dediee


def _catalogue(items_text: str, blocks_text: str, traders_text: str) -> dict:
    """id -> '<code>|<NomInterne>' : index de sous-categorie dans CATS et
    cle de localisation (le nom interne EST la cle de Localization.csv).
    Combine en un seul dictionnaire : 1 093 entrees en 28,6 Ko, contre
    43,4 Ko en deux dictionnaires separes.

    Items : Ref/Category des configs. Blocs : Category du BlocksConfig
    (Deco/ArmesCV/Devices/Blocs/Farming) ; nos blocs Frontier_ et ceux
    cites par les traders restent routes en Blocs."""
    # DEUX tables de routes : un item et un bloc peuvent porter le meme
    # numero d'id et avoir des categories differentes (669 collisions dans
    # Frontier-FR). Les cles du dictionnaire runtime sont distinctes :
    # item = id config (pile remappee +8192), bloc = 100000 + id config.
    routes_item: dict = {}
    routes_bloc: dict = {}
    trades = set(re.findall(r'Item\d+: "(\w+)', traders_text))
    decl = []            # (id, nom, ref, categorie, corps de l'item)
    for m in re.finditer(r'\{ \+?Item Id: (\d+), Name: ' + ITEM_NAME
                         + r'(?:, Ref: (\w+))?[^\n]*\n(.*?\n)(?=\{ |\Z)',
                         items_text, re.S):
        if m.group(2).startswith('Frontier_Licence_'):
            continue                  # licences : jamais triees (objet unique)
        cm = re.search(r'^  Category: (\w+)', m.group(4), re.M)
        decl.append((int(m.group(1)), m.group(2), m.group(3),
                     cm.group(1) if cm else '', m.group(4)))
    # passe 1 : regles directes ; passe 2 : heritage par Ref (PistolT2 et
    # PistolEpic n'ont AUCUNE Category, seul le Ref les relie a leur base)
    decide = {}
    for iid, nom, ref, cat, body in decl:
        sc = _sous_cat_item(nom, ref, cat, body)
        if sc:
            decide[iid] = sc
    par_nom = {nom: iid for iid, nom, _r, _c, _b in decl}
    for _ in range(3):               # chaines de variantes : T2 -> base -> ...
        avant = len(decide)
        for iid, nom, ref, _c, _b in decl:
            if iid in decide or not ref:
                continue
            base = par_nom.get(ref)
            if base is not None and base in decide:
                decide[iid] = decide[base]
        if len(decide) == avant:
            break
    for iid, sc in decide.items():
        routes_item[iid] = CATS.index(sc)
    map_bloc = {'Deco': 'Deco', 'Weapons': 'ArmesCV', 'Devices': 'Devices',
                'BuildingBlocks': 'Blocs', 'Farming': 'Farming'}
    ids_blocs_routes: set = set()
    blocs_decl = []              # (id, nom, ref, categorie, masse)
    for m in re.finditer(r'\{ \+?Block Id: (\d+), Name: ' + ITEM_NAME
                         + r'(?:, Ref: (\w+))?[^\n]*\n(.*?\n)(?=\{ |\Z)',
                         blocks_text, re.S):
        bid, nom, ref = int(m.group(1)), m.group(2), m.group(3)
        body = m.group(4)
        cm = re.search(r'^  Category: (\w+)', body, re.M)
        sc = map_bloc.get(cm.group(1)) if cm else None
        if not sc:
            # repli par Class : blocs FONCTIONNELS non catalogues (containers,
            # sieges, interrupteurs poses par les POI) et plantes cultivables
            cls = re.search(r'^  Class: (\w+)', body, re.M)
            if cls:
                sc = 'Farming' if cls.group(1) in ('PlantGrowing',
                                                   'CropsGrown') else 'Devices'
        if not sc and (nom.startswith('Frontier_') or nom in trades):
            sc = 'Blocs'
        # `Mass:` distingue un bloc INVENTORIABLE (siege, tourelle
        # retractable, reservoir, bloc plein) du terrain (Stone, Grass,
        # Rock n'en ont pas)
        masse = bool(re.search(r'^  Mass:', body, re.M))
        # bloc de construction PLEIN (HullFullSmall, WoodFull, ConcreteFull,
        # PlasticFull...) : ni Category ni Class ni Ref, mais une Mass —
        # c'est un bloc, pas du terrain
        if not sc and masse:
            sc = 'Blocs'
        # (suite) seul un bloc a masse herite par Ref
        blocs_decl.append((bid, nom, ref, sc, masse))
    # les blocs heritent aussi par Ref (PassengerSeatSS_Slope porte
    # `Ref: PassengerSeatSS_Cube` sans Category ni Class, vecu 17/11 :
    # les sieges passagers tombaient dans la categorie de l'item homonyme)
    par_nom_b = {nom: bid for bid, nom, _r, _c, _m in blocs_decl}
    decide_b = {bid: sc for bid, _n, _r, sc, _m in blocs_decl if sc}
    for _ in range(3):
        avant_b = len(decide_b)
        for bid, _n, ref, _c, masse in blocs_decl:
            if bid in decide_b or not ref or not masse:
                continue
            base = par_nom_b.get(ref)
            if base is not None and base in decide_b:
                decide_b[bid] = decide_b[base]
        if len(decide_b) == avant_b:
            break
    for bid, sc in decide_b.items():
        routes_bloc[bid] = CATS.index(sc)
        ids_blocs_routes.add(bid)
    # un seul dictionnaire au runtime : cle -> "<code>|<NomInterne>". Le nom
    # sert a Loc() (cle de localisation = nom interne de l'item) ; combine,
    # il coute 28,6 Ko au lieu de 43,4 Ko en deux dictionnaires.
    noms_blocs = {}
    for m in re.finditer(r'\{ \+?Block Id: (\d+), Name: ' + ITEM_NAME,
                         blocks_text):
        noms_blocs[int(m.group(1))] = m.group(2)
    noms_libres = dict(noms_blocs)
    noms_libres.update({iid: nom for iid, nom, _r, _c, _b in decl})
    # ESPACES DE CLES SEPARES : un item et un bloc portent souvent le meme
    # numero (669 collisions dans Frontier-FR : le bloc PassengerSeatMS
    # id 266 heritait de la categorie de l'ITEM id 266, un minerai). Au
    # runtime les items sont remappes +8192 et les blocs gardent leur id,
    # donc : cle item = id config, cle bloc = 100000 + id config.
    info: dict = {}
    for iid, code in routes_item.items():
        if iid in noms_libres:
            info[iid] = f'{code}|{noms_libres[iid]}'
    for bid, code in routes_bloc.items():
        # blocs : CODE SEUL. ~860 blocs, leur nom couterait 14 Ko de plus
        # dans une ligne Functions deja limitee : le tri reste exact, et
        # l'affichage retombe sur l'id (les items, eux, gardent leur nom)
        info[100000 + bid] = str(code)
    # les ITEMS non triables gardent un nom (code -1) : un container peut en
    # contenir, et l'ecran ne doit pas afficher un id nu. Les BLOCS non
    # routes (terrain) restent hors dictionnaire : ils ne sont jamais dans
    # un coffre et pousseraient 1 000 entrees de plus. Les licences, exclues
    # du tri, sont nommees en forme courte (Licence_Xxx) : leur cle de
    # localisation coute 1,1 Ko de plus pour un affichage identique en FR.
    for m in re.finditer(r'\{ \+?Item Id: (\d+), Name: ' + ITEM_NAME,
                         items_text):
        iid, nom = int(m.group(1)), m.group(2)
        if iid not in info:
            info[iid] = '-1|' + nom.replace('Frontier_Licence_', 'Licence_')
    return info


def _dict_info(d: dict) -> str:
    """Entrees compactes "{1234,'5|Nom'}" : sans les espaces de la forme
    litterale, 4 caracteres par entree, ~4,6 Ko sur 1 154 entrees."""
    return ','.join(f"{{{i},'{v}'}}" for i, v in sorted(d.items()))


def _vars_memoire() -> str:
    """Declaration de la memoire d'apprentissage, LUE depuis la base.

    `param1: dbplayer_string` est le SEUL mecanisme qui recharge une
    valeur existante dans une propriete C# (a l'entree du state) : les
    API Add/SetGlobalVar ne permettent pas de lire (elles renvoient la
    valeur ajoutee/ecrite, jamais le contenu — vecu 17/11).

    UNE SEULE variable (format ",id=NomCoffre,id=NomCoffre,") : la
    destination apprise est le NOM du coffre, pas une sous-categorie.
    Les 15 categories figees ne couvrent pas les coffres libres du
    joueur (TRI_Armures_A, TRI_Carburant_A...) : l'apprentissage les
    ignorait (vecu 17/11). UN SEUL etat la declare : le compilateur
    fusionne les Variable_N de tous les etats d'un arbre, une 2e
    declaration = CS0102 « already contains a definition » -> classe
    morte, console VIDE (vecu 17/11 soir)."""
    return ('  Variable_1: "Frontier_Dest", param1: dbplayer_string\n'
            # memoire du coffre APPRO multi-items : "|Nom=id:qty,id:qty|"
            '  Variable_2: "Frontier_Appr", param1: dbplayer_string\n'
            # dernieres entrees des transferts (REFAIRE, conserve avec la
            # partie) : Frontier_TrsDer = "1-3", Frontier_TransDer =
            # "TR_1>@MonCV:TR_1"
            '  Variable_3: "Frontier_TrsDer", param1: dbplayer_string\n'
            '  Variable_4: "Frontier_TransDer", param1: dbplayer_string\n'
            # prime des archives (quete des 22 artefacts) : 0 = a verser,
            # 1 = versee. Une seule declaration dans tout l'arbre.
            '  Variable_5: "Frontier_Prime", param1: dbplayer_int\n')


def _fonc_memoire() -> str:
    """Lecteur de la memoire d'apprentissage.

    POURQUOI PAS AddToGlobalVar : `API_AddToGlobalVar_Int` retourne
    `_val` (la valeur AJOUTEE), pas la valeur stockee — on lit toujours
    0. Seules les variables declarees en `Variable_N: ...,
    param1: dbplayer_string` sont reellement LUES depuis la base.

    Format : ",id=NomCoffre,id=NomCoffre," -> un item mémorisé va dans
    CE coffre, en priorite sur le classement automatique."""
    return (
        # trace horodatee des actions de la console : permet de correler un
        # bruit moteur (SetLabel...) avec CE QUE le joueur vient de faire.
        # Prefixe unique pour un grep : APP-TRACE
        "void Frontier_Trace(string q) {<nl>"
        "  UnityEngine.Debug.Log('APP-TRACE: ' + q);<nl>"
        "}<nl>"
        # ecriture LCD ISOLEE par prefixe : chaque outil a son ecran dedie
        # (ECRAN_DECON, ECRAN_STATS, ECRAN_RADAR, ECRAN_LOG) ; un ecran
        # AFFICHAGE* n'est jamais touche.
        "void Frontier_EcrireEcran(IStructure st, string prefix, string s) {<nl>"
        "  if (st == null) { return; }<nl>"
        "  string[] noms = st.GetAllCustomDeviceNames();<nl>"
        "  if (noms == null) { return; }<nl>"
        "  Array.Sort(noms);<nl>"
        "  foreach (string n in noms) {<nl>"
        "    if (n == null) { continue; }<nl>"
        "    if (n != prefix && !n.StartsWith(prefix + '_')) { continue; }<nl>"
        "    ILcd l = st.GetDevice<ILcd>(n);<nl>"
        "    if (l != null) { l.SetText(s); }<nl>"
        "  }<nl>"
        "}<nl>"
        "string Frontier_Destin(int id) {<nl>"
        "  if (Frontier_Dest == null) { return null; }<nl>"
        "  string cle = ',' + id.ToString() + '=';<nl>"
        "  int p = Frontier_Dest.IndexOf(cle);<nl>"
        "  if (p < 0) { return null; }<nl>"
        "  int d = p + cle.Length;<nl>"
        "  int f = Frontier_Dest.IndexOf(',', d);<nl>"
        "  if (f < 0) { return null; }<nl>"
        "  return Frontier_Dest.Substring(d, f - d);<nl>"
        "}<nl>"
        # ---- coffre APPRO multi-items : "|Nom=id:qty,id:qty|"
        # De() rend la liste memorisee d'un coffre (null si inconnu),
        # Maj() la remplace, Snap() photographie le contenu d'un coffre.
        "string Frontier_ApprDe(string nom) {<nl>"
        "  if (Frontier_Appr == null) { return null; }<nl>"
        "  string cle = '|' + nom + '=';<nl>"
        "  int p = Frontier_Appr.IndexOf(cle);<nl>"
        "  if (p < 0) { return null; }<nl>"
        "  int d = p + cle.Length;<nl>"
        "  int f = Frontier_Appr.IndexOf('|', d);<nl>"
        "  if (f < 0) { return null; }<nl>"
        "  return Frontier_Appr.Substring(d, f - d);<nl>"
        "}<nl>"
        "string Frontier_ApprMaj(string nom, string liste) {<nl>"
        "  string mem = Frontier_Appr;<nl>"
        "  if (mem == null) { mem = '|'; }<nl>"
        "  string cle = '|' + nom + '=';<nl>"
        "  int p = mem.IndexOf(cle);<nl>"
        "  if (p < 0) { return mem + nom + '=' + liste + '|'; }<nl>"
        "  int d = p + cle.Length;<nl>"
        "  int f = mem.IndexOf('|', d);<nl>"
        "  if (f < 0) { f = mem.Length; }<nl>"
        "  return mem.Substring(0, d) + liste + mem.Substring(f);<nl>"
        "}<nl>"
        "string Frontier_ApprSnap(IContainer c) {<nl>"
        "  string s = '';<nl>"
        "  foreach (var st in c.GetContent()) {<nl>"
        "    if (st.count <= 0) { continue; }<nl>"
        "    s = s + Frontier_Cle(st.id) + ':' + st.count + ',';<nl>"
        "  }<nl>"
        "  return s;<nl>"
        "}"
    )


def _fonc_apprendre() -> str:
    """Memorise la destination de CHAQUE pile rangee a la main, par NOM
    de coffre : tout container `<prefix>_...` est reconnu, y compris
    ceux hors des 15 sous-categories (TRI_Armures_A...). Ne memorise que
    les ECARTS : ce que le classement automatique enverrait deja dans CE
    coffre n'a pas besoin d'etre grave."""
    return (
        "void Frontier_Apprendre() {<nl>"
        "  string pref = AddToGlobalVar('Frontier_Tri_Pref', '');<nl>"
        "  if (pref == null || pref == '') { pref = 'TRI'; }<nl>"
        "  string dest = ',';<nl>"
        "  string[] noms = LocalStructure.GetAllCustomDeviceNames();<nl>"
        "  Array.Sort(noms);<nl>"
        "  int n = 0;<nl>"
        "  foreach (string nd in noms) {<nl>"
        "    if (!nd.StartsWith(pref + '_')) { continue; }<nl>"
        "    var c = LocalStructure.GetDevice<IContainer>(nd);<nl>"
        "    if (c == null) { continue; }<nl>"
        "    foreach (var st in c.GetContent()) {<nl>"
        "      string v0;<nl>"
        "      int auto0 = -1;<nl>"
        "      if (Frontier_Valeur(st.id, out v0)) { auto0 = "
        "Frontier_Code(v0); }<nl>"
        # le classement auto enverrait deja cet item dans CE coffre
        "      if (auto0 >= 0 && nd.StartsWith(pref + '_' + "
        "CATS[auto0])) { continue; }<nl>"
        "      string k0 = ',' + st.id.ToString() + '=';<nl>"
        "      if (dest.IndexOf(k0) >= 0) { continue; }<nl>"
        "      dest = dest + st.id + '=' + nd + ',';<nl>"
        "      n = n + 1;<nl>"
        "    }<nl>"
        "  }<nl>"
        "  Frontier_Dest = dest;<nl>"
        "  SetGlobalVar('Frontier_Dest', dest);<nl>"
        "  UnityEngine.Debug.Log('APP-APPRIS: ' + n + ' ECARTS memorises "
        "(le reste suit le classement automatique)');<nl>"
        "}<nl>"
        "void Frontier_Oublier() {<nl>"
        "  Frontier_Dest = ',';<nl>"
        "  SetGlobalVar('Frontier_Dest', ',');<nl>"
        "  Frontier_Trace('oublier');<nl>"
        "  UnityEngine.Debug.Log('APP-APPRIS: memoire effacee');<nl>"
        "}"
    )


def _fonc_decon(t: dict) -> str:
    """C# du noeud de demontage. Mecanique reprise d'EmpyrionScripting
    (ASTIC) mais SANS mod : les Functions de dialogue ont acces a
    ModManager.ModApi.ClientPlayfield (prouve par les dialogues RE2-FR).
    - cible : noyau renomme DEMANTELER, CoreType.Player, < 200 m, la plus
      proche ; le noyau est EXCLU du scan (le retirer effondre la structure) ;
    - scan : boite MinPos..MaxPos, Y + 128 (offset moteur constate), terrain
      (id <= 255) et noyaux sautes, positions stockees par type ;
    - depot : Frontier_Deposer mesure le stock (AddItems renvoie 0) ; les
      conteneurs DECON* sont remplis dans l'ordre alphabetique ;
    - ressources : recette complete 100 %, quantite * nombre de blocs ; si le
      dernier lot ne rentre pas, on remet (Frontier_Retirer) l'excedent et on
      retire seulement les blocs couverts -> pas de duplication.
    Tout est C# 5 (le test compile avec csc) : pas de `out var`, ni `?.`."""
    dk = DECON_MARK
    L = [
        "static string Frontier_DeconB = '" + t['table_b'] + "';",
        "static string Frontier_DeconR = '" + t['table_r'] + "';",
        "static string Frontier_DeconP = '" + t['table_p'] + "';",
        "static string Frontier_DeconCores = '" + t['cores_cs'] + "';",
        "static string Frontier_DeconSkipS = '" + t['skip_cs'] + "';",
        "static Dictionary<int, int> Frontier_DeconBI = null;",
        "static Dictionary<int, string> Frontier_DeconRI = null;",
        "static Dictionary<int, int> Frontier_DeconPI = null;",
        # etat de l'animation : le demontage s'etalait sur ~10 s via CallLater
        # (le dialogue se ferme, la coroutine continue ; Frontier_DeconMaison
        # garde la structure qui porte la console et les coffres).
        "static IStructure Frontier_DeconSt = null;",
        "static IStructure Frontier_DeconMaison = null;",
        "static List<IContainer> Frontier_DeconCS = null;",
        "static List<VectorInt3> Frontier_DeconPos = null;",
        "static List<int> Frontier_DeconTypes = null;",
        "static int Frontier_DeconCur = 0;",
        "static int Frontier_DeconStep = 1;",
        "static int Frontier_DeconTotal = 0;",
        "static int Frontier_DeconRetires = 0;",
        "static int Frontier_DeconLaisses = 0;",
        "static int Frontier_DeconMode = 0;",
        "static float Frontier_DeconDelay = 0.2f;",
        "static bool Frontier_DeconPlein = false;",
        "static bool Frontier_DeconEnCours = false;",
        "bool Frontier_DeconEstCore(int t) {",
        "  if (Frontier_DeconCores.Length <= 1) { return false; }",
        "  return Frontier_DeconCores.IndexOf(',' + t.ToString() + ',') >= 0;",
        "}",
        "bool Frontier_DeconEstSkip(int t) {",
        "  if (t <= 255) { return true; }",
        "  if (Frontier_DeconSkipS.Length <= 1) { return false; }",
        "  return Frontier_DeconSkipS.IndexOf(',' + t.ToString() + ',') >= 0;",
        "}",
        "void Frontier_DeconInit() {",
        "  if (Frontier_DeconBI != null) { return; }",
        "  Frontier_DeconBI = new Dictionary<int, int>();",
        "  Frontier_DeconRI = new Dictionary<int, string>();",
        "  Frontier_DeconPI = new Dictionary<int, int>();",
        # pas de Split(char) : le preprocesseur transforme TOUTE apostrophe
        # en guillemet, donc les litteraux char n'existent pas en dialogue
        # (fiche functions-dialogue-regles-compiler).
        "  int p = 0;",
        "  while (p < Frontier_DeconB.Length) {",
        "    int f = Frontier_DeconB.IndexOf(',', p);",
        "    if (f < 0) { f = Frontier_DeconB.Length; }",
        "    string e = Frontier_DeconB.Substring(p, f - p);",
        "    p = f + 1;",
        "    if (e == '') { continue; }",
        "    int q = e.IndexOf('=');",
        "    if (q <= 0) { continue; }",
        "    Frontier_DeconBI[int.Parse(e.Substring(0, q))] = int.Parse(e.Substring(q + 1));",
        "  }",
        "  p = 0;",
        "  while (p < Frontier_DeconR.Length) {",
        "    int f2 = Frontier_DeconR.IndexOf(';', p);",
        "    if (f2 < 0) { f2 = Frontier_DeconR.Length; }",
        "    string e2 = Frontier_DeconR.Substring(p, f2 - p);",
        "    p = f2 + 1;",
        "    if (e2 == '') { continue; }",
        "    int q2 = e2.IndexOf('=');",
        "    if (q2 <= 0) { continue; }",
        "    Frontier_DeconRI[int.Parse(e2.Substring(0, q2))] = e2.Substring(q2 + 1);",
        "  }",
        "  p = 0;",
        "  while (p < Frontier_DeconP.Length) {",
        "    int f3 = Frontier_DeconP.IndexOf(',', p);",
        "    if (f3 < 0) { f3 = Frontier_DeconP.Length; }",
        "    string e3 = Frontier_DeconP.Substring(p, f3 - p);",
        "    p = f3 + 1;",
        "    if (e3 == '') { continue; }",
        "    int q3 = e3.IndexOf('=');",
        "    if (q3 <= 0) { continue; }",
        "    Frontier_DeconPI[int.Parse(e3.Substring(0, q3))] = int.Parse(e3.Substring(q3 + 1));",
        "  }",
        "}",
        "string Frontier_DeconRecette(int t) {",
        "  int ri;",
        "  if (!Frontier_DeconBI.TryGetValue(t, out ri)) { return null; }",
        "  string s;",
        "  if (!Frontier_DeconRI.TryGetValue(ri, out s)) { return null; }",
        "  return s;",
        "}",
        "int Frontier_DeconPickup(int t) {",
        "  int p;",
        "  if (Frontier_DeconPI.TryGetValue(t, out p)) { return p; }",
        "  return t;",
        "}",
        "IStructure Frontier_DeconCible(out string msg) {",
        "  msg = '';",
        "  if (Application.LocalPlayer == null) { msg = 'Joueur local introuvable'; return null; }",
        "  Vector3 moi = Application.LocalPlayer.Position;",
        "  IStructure best = null;",
        "  float bestD = 999999f;",
        "  int n = 0;",
        "  foreach (var kv in ModManager.ModApi.ClientPlayfield.Entities) {",
        "    IEntity e = kv.Value;",
        "    if (e == null) { continue; }",
        "    IStructure st = e.Structure;",
        "    if (st == null) { continue; }",
        "    if (LocalStructure != null && st.Id == LocalStructure.Id) { continue; }",
        "    List<VectorInt3> cps = st.GetDevicePositions('" + dk + "');",
        "    if (cps == null || cps.Count == 0) { continue; }",
        "    IBlock cb = st.GetBlock(cps[0]);",
        "    if (cb == null) { continue; }",
        "    int ct; int csh; int cro; bool cac;",
        "    cb.Get(out ct, out csh, out cro, out cac);",
        "    if (!Frontier_DeconEstCore(ct)) { continue; }",
        "    if (st.CoreType != CoreType.Player) { continue; }",
        # distance au NOYAU, pas a l'origine de l'entite : un gros POI a une
        # origine loin du joueur alors que le noyau est devant lui. Distance
        # HORIZONTALE : le repere de structure a un offset Y moteur (+128)
        # qui gonflerait la distance verticale.
        "    Vector3 pmonde = st.StructToGlobalPos(cps[0]);",
        "    double dx = pmonde.x - moi.x;",
        "    double dz = pmonde.z - moi.z;",
        "    float d = (float)Math.Sqrt(dx * dx + dz * dz);",
        "    if (d > " + str(DECON_RANGE) + "f) { continue; }",
        "    n = n + 1;",
        "    if (d < bestD) { bestD = d; best = st; }",
        "  }",
        "  if (best == null) { msg = 'Aucune structure " + dk + " a moins de "
        + str(DECON_RANGE) + " m avec noyau joueur'; return null; }",
        "  if (n > 1) { UnityEngine.Debug.Log('APP-DECON: ' + n + ' structures marquees, la plus proche choisie'); }",
        "  return best;",
        "}",
        "List<IContainer> Frontier_DeconCoffres() {",
        "  List<IContainer> l = new List<IContainer>();",
        "  if (LocalStructure == null) { return l; }",
        "  string[] noms = LocalStructure.GetAllCustomDeviceNames();",
        "  if (noms == null) { return l; }",
        "  Array.Sort(noms);",
        "  foreach (string n in noms) {",
        "    if (n == null) { continue; }",
        "    if (n != '" + DECON_PREFIX + "' && !n.StartsWith('"
        + DECON_PREFIX + "_')) { continue; }",
        "    IContainer c = LocalStructure.GetDevice<IContainer>(n);",
        "    if (c != null) { l.Add(c); }",
        "  }",
        "  return l;",
        "}",
        "int Frontier_DeconVerser(List<IContainer> cs, int id, int qty) {",
        "  int total = 0;",
        "  foreach (IContainer c in cs) {",
        "    if (qty <= 0) { break; }",
        "    int mv = Frontier_Deposer(c, id, qty);",
        "    if (mv > 0) { total = total + mv; qty = qty - mv; }",
        "  }",
        "  return total;",
        "}",
        "int Frontier_DeconReprendre(List<IContainer> cs, int id, int qty) {",
        "  int total = 0;",
        "  foreach (IContainer c in cs) {",
        "    if (qty <= 0) { break; }",
        "    int mv = Frontier_Retirer(c, id, qty);",
        "    if (mv > 0) { total = total + mv; qty = qty - mv; }",
        "  }",
        "  return total;",
        "}",
        "bool Frontier_DeconScanner(IStructure st, out Dictionary<int, List<VectorInt3>> map, out int total, out string msg) {",
        "  map = new Dictionary<int, List<VectorInt3>>();",
        "  total = 0;",
        "  msg = '';",
        "  if (st == null) { msg = 'structure introuvable'; return false; }",
        "  VectorInt3 mn = st.MinPos;",
        "  VectorInt3 mx = st.MaxPos;",
        "  int y0 = mn.y + 128;",
        "  int y1 = mx.y + 128;",
        "  long vol = ((long)(mx.x - mn.x + 1)) * ((long)(y1 - y0 + 1)) * ((long)(mx.z - mn.z + 1));",
        "  if (vol <= 0) { msg = 'boite invalide'; return false; }",
        "  if (vol > " + str(DECON_MAX_CELLS) + "L) { msg = 'structure trop grande (' + vol + ' cases)'; return false; }",
        "  for (int y = y1; y >= y0; y--) {",
        "    for (int x = mn.x; x <= mx.x; x++) {",
        "      for (int z = mn.z; z <= mx.z; z++) {",
        "        IBlock b = st.GetBlock(x, y, z);",
        "        if (b == null) { continue; }",
        "        int t; int sh; int ro; bool ac;",
        "        b.Get(out t, out sh, out ro, out ac);",
        "        if (Frontier_DeconEstSkip(t)) { continue; }",
        "        List<VectorInt3> l;",
        "        if (!map.TryGetValue(t, out l)) { l = new List<VectorInt3>(); map[t] = l; }",
        "        l.Add(new VectorInt3(x, y, z));",
        "        total = total + 1;",
        "      }",
        "    }",
        "  }",
        "  msg = total + ' blocs a traiter';",
        "  return true;",
        "}",
        "int Frontier_DeconRetirer(IStructure st, List<VectorInt3> l, int deb, int fin) {",
        "  int done = 0;",
        "  if (l == null) { return 0; }",
        "  if (fin > l.Count) { fin = l.Count; }",
        "  for (int i = deb; i < fin; i++) {",
        "    IBlock b = st.GetBlock(l[i]);",
        "    if (b == null) { continue; }",
        "    if (b.ParentBlock != null) { b.ParentBlock.Set(0); } else { b.Set(0); }",
        "    done = done + 1;",
        "  }",
        "  return done;",
        "}",
        "void Frontier_DeconAfficherEcran(string s) {",
        "  Frontier_EcrireEcran(Frontier_DeconMaison, '" + DECON_LCD + "', s);",
        "}",
        "void Frontier_DeconAfficher(string s) {",
        "  UnityEngine.Debug.Log('APP-DECON: ' + s);",
        "  Frontier_DeconAfficherEcran(s);",
        "}",
        "void Frontier_DeconLancer(int mode) {",
        "  if (Frontier_DeconEnCours) { Frontier_DeconAfficher('Demontage deja en cours'); return; }",
        "  Frontier_Trace(mode == 0 ? 'decon blocs' : 'decon ressources');",
        "  string msg;",
        "  IStructure st = Frontier_DeconCible(out msg);",
        "  if (st == null) { Frontier_DeconAfficher(msg); return; }",
        "  List<IContainer> cs = Frontier_DeconCoffres();",
        "  if (cs.Count == 0) { Frontier_DeconAfficher('Aucun coffre "
        + DECON_PREFIX + " sur cette structure'); return; }",
        "  Dictionary<int, List<VectorInt3>> map;",
        "  int total;",
        "  bool ok = Frontier_DeconScanner(st, out map, out total, out msg);",
        "  if (!ok) { Frontier_DeconAfficher('Scan: ' + msg); return; }",
        "  Frontier_DeconInit();",
        "  Frontier_DeconSt = st;",
        "  Frontier_DeconMaison = LocalStructure;",
        "  Frontier_DeconCS = cs;",
        "  Frontier_DeconPos = new List<VectorInt3>();",
        "  Frontier_DeconTypes = new List<int>();",
        "  foreach (KeyValuePair<int, List<VectorInt3>> kv in map) {",
        "    int t = kv.Key;",
        "    foreach (VectorInt3 p in kv.Value) {",
        "      Frontier_DeconPos.Add(p);",
        "      Frontier_DeconTypes.Add(t);",
        "    }",
        "  }",
        "  Frontier_DeconCur = 0;",
        "  Frontier_DeconTotal = Frontier_DeconPos.Count;",
        "  Frontier_DeconRetires = 0;",
        "  Frontier_DeconLaisses = Frontier_DeconTotal;",
        "  Frontier_DeconMode = mode;",
        "  Frontier_DeconPlein = false;",
        "  Frontier_DeconEnCours = true;",
        # 100 tranches ~ 10 s : le pas est calcule pour que la structure se
        # vide progressivement, meme sur un petit chantier. CallLater est
        # deja utilise hors etat par l'auto-appro et le scroll LCD.
        "  Frontier_DeconStep = (Frontier_DeconTotal + 99) / 100;",
        "  if (Frontier_DeconStep < 1) { Frontier_DeconStep = 1; }",
        "  int tranches = (Frontier_DeconTotal + Frontier_DeconStep - 1) / Frontier_DeconStep;",
        "  if (tranches < 1) { tranches = 1; }",
        "  Frontier_DeconDelay = 10.0f / tranches;",
        "  if (Frontier_DeconDelay < 0.05f) { Frontier_DeconDelay = 0.05f; }",
        "  Frontier_DeconTick();",
        "}",
        "void Frontier_DeconTick() {",
        "  if (!Frontier_DeconEnCours) { return; }",
        "  if (Frontier_DeconSt == null) { Frontier_DeconEnCours = false; return; }",
        "  int fin = Frontier_DeconCur + Frontier_DeconStep;",
        "  if (fin > Frontier_DeconTotal) { fin = Frontier_DeconTotal; }",
        "  int i = Frontier_DeconCur;",
        "  while (i < fin) {",
        "    int t = Frontier_DeconTypes[i];",
        "    int j = i + 1;",
        "    while (j < fin && Frontier_DeconTypes[j] == t) { j = j + 1; }",
        "    int n = j - i;",
        "    if (Frontier_DeconMode == 0) {",
        "      int pid = Frontier_DeconPickup(t);",
        "      int got = Frontier_DeconVerser(Frontier_DeconCS, pid, n);",
        "      int rm = Frontier_DeconRetirer(Frontier_DeconSt, Frontier_DeconPos, i, i + got);",
        "      Frontier_DeconRetires = Frontier_DeconRetires + rm;",
        "      Frontier_DeconLaisses = Frontier_DeconLaisses - rm;",
        "      if (got < n) { Frontier_DeconPlein = true; fin = Frontier_DeconTotal; break; }",
        "    } else {",
        "      string rec = Frontier_DeconRecette(t);",
        "      if (rec == null) {",
        "        int pid2 = Frontier_DeconPickup(t);",
        "        int got2 = Frontier_DeconVerser(Frontier_DeconCS, pid2, n);",
        "        int rm2 = Frontier_DeconRetirer(Frontier_DeconSt, Frontier_DeconPos, i, i + got2);",
        "        Frontier_DeconRetires = Frontier_DeconRetires + rm2;",
        "        Frontier_DeconLaisses = Frontier_DeconLaisses - rm2;",
        "        if (got2 < n) { Frontier_DeconPlein = true; fin = Frontier_DeconTotal; break; }",
        "      } else {",
        "        int k = n;",
        "        bool any = false;",
        "        List<int> ids = new List<int>();",
        "        List<int> qs = new List<int>();",
        "        int p = 0;",
        "        while (p < rec.Length) {",
        "          int f = rec.IndexOf(',', p);",
        "          if (f < 0) { f = rec.Length; }",
        "          string paire = rec.Substring(p, f - p);",
        "          p = f + 1;",
        "          int c2 = paire.IndexOf(':');",
        "          if (c2 <= 0) { continue; }",
        "          int id = int.Parse(paire.Substring(0, c2));",
        "          int q = int.Parse(paire.Substring(c2 + 1));",
        "          if (q <= 0) { continue; }",
        "          int need = q * n;",
        "          int got = Frontier_DeconVerser(Frontier_DeconCS, id, need);",
        "          if (got > 0) { any = true; }",
        "          ids.Add(id);",
        "          qs.Add(q);",
        "          int ki = got / q;",
        "          if (ki < k) { k = ki; }",
        "        }",
        "        if (k < 0) { k = 0; }",
        "        if (k > n) { k = n; }",
        "        if (k < n) {",
        "          for (int x = 0; x < ids.Count; x++) {",
        "            int extra = qs[x] * (n - k);",
        "            if (extra > 0) { Frontier_DeconReprendre(Frontier_DeconCS, ids[x], extra); }",
        "          }",
        "        }",
        "        if (k <= 0) {",
        "          if (any) { Frontier_DeconAfficher('Coffres " + DECON_PREFIX
        + " pleins (rollback)'); }",
        "          Frontier_DeconPlein = true;",
        "          fin = Frontier_DeconTotal;",
        "          break;",
        "        }",
        "        int rm3 = Frontier_DeconRetirer(Frontier_DeconSt, Frontier_DeconPos, i, i + k);",
        "        Frontier_DeconRetires = Frontier_DeconRetires + rm3;",
        "        Frontier_DeconLaisses = Frontier_DeconLaisses - rm3;",
        "        if (k < n) { Frontier_DeconPlein = true; fin = Frontier_DeconTotal; break; }",
        "      }",
        "    }",
        "    i = j;",
        "  }",
        "  Frontier_DeconCur = fin;",
        "  if (Frontier_DeconCur < Frontier_DeconTotal && !Frontier_DeconPlein) {",
        "    Frontier_DeconAfficherEcran('Demontage ' + Frontier_DeconCur + '/' + Frontier_DeconTotal);",
        "    CallLater(Frontier_DeconDelay, Frontier_DeconTick);",
        "  } else {",
        "    string res = 'DEMONTAGE: ' + Frontier_DeconRetires + '/' + Frontier_DeconTotal + ' blocs retires';",
        "    if (Frontier_DeconPlein) { res = res + ' (coffres pleins, ' + Frontier_DeconLaisses + ' laisses)'; }",
        "    Frontier_DeconAfficher(res + ' - structure ' + Frontier_DeconSt.Id);",
        "    Frontier_DeconEnCours = false;",
        "    Frontier_DeconSt = null;",
        "    Frontier_DeconMaison = null;",
        "    Frontier_DeconCS = null;",
        "    Frontier_DeconPos = null;",
        "    Frontier_DeconTypes = null;",
        "  }",
        "}",
        "void Frontier_DeconBlocs() { Frontier_DeconLancer(0); }",
        "void Frontier_DeconRessources() { Frontier_DeconLancer(1); }",
    ]
    return '<nl>'.join(L)


def _fonc_outils() -> str:
    """Outils rapides : stats structure, vidage des containers TRASH, et le
    helper de log commun. Tout passe par l'API Eleon.Modding ; pas de mod."""
    L = [
        "void Frontier_LogTools(string s) {",
        "  UnityEngine.Debug.Log('APP-TOOLS: ' + s);",
        "  Frontier_EcrireEcran(LocalStructure, '" + LOG_LCD + "', s);",
        "}",
        # un reservoir ABSENT rend null (vecu 09/12 : vaisseau amarre sans
        # reservoir de fuel -> NRE dans les stats, appelées par RAFRAICHIR
        # TOUS/AUTO) : tout acces passe par le lecteur garde
        "string Frontier_TxtTank(IStructureTank t) {<nl>"
        "  return t != null ? (int)t.Content + '/' + (int)t.Capacity : "
        "'n/a';<nl>"
        "}<nl>"
        "void Frontier_StatsAfficher() {",
        "  Frontier_Trace('stats');",
        "  if (LocalStructure == null) { Frontier_LogTools('stats: structure introuvable'); return; }",
        "  IStructure st = LocalStructure;",
        "  string s = '';",
        "  if (st.Entity != null) { s = st.Entity.Name + ' [' + st.Entity.Type + ']'; }",
        "  s = s + '\\nBlocs ' + st.BlockCount + '  Devices ' + st.DeviceCount;",
        "  s = s + '\\nMasse ' + (int)st.TotalMass + ' kg';",
        "  s = s + '\\nFuel ' + Frontier_TxtTank(st.FuelTank);",
        "  s = s + '\\nO2 ' + Frontier_TxtTank(st.OxygenTank);",
        "  s = s + '\\nPentaxid ' + Frontier_TxtTank(st.PentaxidTank);",
        "  s = s + '\\nBouclier ' + (st.IsShieldActive ? 'ON' : 'OFF') + ' ' + st.ShieldLevel;",
        # DamageLevel = FRACTION DE BLOCS DETRUITS (ratio IL A/B, doc API
        # 0..1) : un bloc seulement abime ne compte pas (vecu 09/12, reste
        # a 0) et l'API n'expose pas les HP par bloc.
        "  s = s + '\\nDetruits ' + (int)(st.DamageLevel * 100f) + '%';",
        "  s = s + '\\nPuiss. ' + st.PowerOutCapacity + ' prod / ' + st.PowerConsumption + ' conso';",
        "  IPlayer pil = st.Pilot;",
        "  s = s + '\\nPilote ' + (pil != null ? pil.Name : 'aucun');",
        "  List<IPlayer> pass = st.GetPassengers();",
        "  int np = pass == null ? 0 : pass.Count;",
        "  s = s + '\\nPassagers ' + np;",
        "  if (pass != null) {",
        "    for (int i = 0; i < np && i < 5; i++) { s = s + ' ' + pass[i].Name; }",
        "  }",
        "  List<IStructure> dock = st.GetDockedVessels();",
        "  int nd = dock == null ? 0 : dock.Count;",
        "  s = s + '\\nAmmarres ' + nd;",
        "  if (dock != null) {",
        "    for (int i = 0; i < nd && i < 5; i++) {",
        "      IStructure d = dock[i];",
        "      if (d == null) { continue; }",
        "      string dn = d.Entity != null ? d.Entity.Name : ('#' + d.Id);",
        "      s = s + '\\n  ' + dn + ' fuel ' + Frontier_TxtTank(d.FuelTank);",
        "    }",
        "  }",
        "  Frontier_EcrireEcran(st, '" + STATS_LCD + "', s);",
        "  UnityEngine.Debug.Log('APP-TOOLS: stats ' + st.Id);",
        "}",
        "void Frontier_TrashVider() {",
        "  Frontier_Trace('vider');",
        "  if (LocalStructure == null) { Frontier_LogTools('vider: structure introuvable'); return; }",
        "  string[] noms = LocalStructure.GetAllCustomDeviceNames();",
        "  if (noms == null) { Frontier_LogTools('vider: aucun device'); return; }",
        "  Array.Sort(noms);",
        "  int piles = 0;",
        "  int items = 0;",
        "  int conts = 0;",
        "  foreach (string n in noms) {",
        "    if (n == null) { continue; }",
        "    if (n != '" + TRASH_NAME + "' && !n.StartsWith('" + TRASH_NAME + "_')) { continue; }",
        "    IContainer c = LocalStructure.GetDevice<IContainer>(n);",
        "    if (c == null) { continue; }",
        "    List<ItemStack> l = c.GetContent();",
        "    if (l != null) {",
        "      foreach (var st in l) { piles = piles + 1; items = items + st.count; }",
        "    }",
        "    c.Clear();",
        "    conts = conts + 1;",
        "  }",
        "  Frontier_LogTools('TRASH: ' + conts + ' container(s), ' + piles + ' piles / ' + items + ' items vides');",
        "}",
    ]
    return '<nl>'.join(L)


def _fonc_transfert() -> str:
    """Transfert manuel d'un container vers un autre, y compris une autre
    structure chargee ou amarree (`SOURCE>@VAISSEAU:DEST`, nom visible dans
    le menu P ; l'ancien #ID:DEST est remplace : ID invisible en jeu et
    API_GetStructure non resolue sur un amarre). Reprend
    Frontier_Deposer/Retirer : AddItems renvoie 0, on mesure par delta et
    on annule le depassement. Les noms de coffres sont LOCAUX a chaque
    structure : TR_1 sur la base et TR_1 sur le CV coexistent."""
    L = [
        "IStructure Frontier_TransVaisseau(string nom) {",
        "  IStructure maison = LocalStructure;",
        "  IStructure prem = null;",
        "  float dmin = 1e9f;",
        "  Vector3 pos = Vector3.zero;",
        "  bool refok = maison != null && maison.Entity != null;",
        "  if (refok) { pos = maison.Entity.Position; }",
        "  if (maison != null) {",
        "    List<IStructure> amarr = maison.GetDockedVessels();",
        "    if (amarr != null) {",
        "      foreach (IStructure d in amarr) {",
        "        if (d == null || d.Entity == null || d.Entity.Name == null) { continue; }",
        "        if (!d.Entity.Name.Equals(nom, StringComparison.OrdinalIgnoreCase)) { continue; }",
        "        float dd = refok ? Vector3.Distance(pos, d.Entity.Position) : 0f;",
        "        if (prem == null || dd < dmin) { prem = d; dmin = dd; }",
        "      }",
        "    }",
        "  }",
        "  if (ModManager.ModApi != null && ModManager.ModApi.ClientPlayfield != null && ModManager.ModApi.ClientPlayfield.Entities != null) {",
        "    foreach (var kv in ModManager.ModApi.ClientPlayfield.Entities) {",
        "      IEntity e = kv.Value;",
        "      if (e == null || e.Structure == null || e.Name == null) { continue; }",
        "      if (!e.Name.Equals(nom, StringComparison.OrdinalIgnoreCase)) { continue; }",
        "      float dd2 = refok ? Vector3.Distance(pos, e.Position) : 0f;",
        "      if (prem == null || dd2 < dmin) { prem = e.Structure; dmin = dd2; }",
        "    }",
        "  }",
        "  return prem;",
        "}",
        "void Frontier_Transferer() {",
        "  Frontier_Trace('transfert');",
        "  if (LocalStructure == null) { Frontier_LogTools('transfert: structure introuvable'); return; }",
        "  if (!IsInputOk()) { return; }",
        "  string txt = InputResultAsString();",
        "  if (txt == null) { Frontier_LogTools('transfert: entree vide'); return; }",
        "  Frontier_TransExecuter(txt.Trim());",
        "}",
        "void Frontier_TransRejouer() {",
        "  Frontier_Trace('transfert rejouer');",
        "  if (LocalStructure == null) { Frontier_LogTools('transfert: structure introuvable'); return; }",
        "  if (Frontier_TransDer == null || Frontier_TransDer == '') { Frontier_LogTools('transfert: rien de memorise'); return; }",
        "  UnityEngine.Debug.Log('APP-TOOLS: transfert rejoue: ' + Frontier_TransDer);",
        "  Frontier_TransExecuter(Frontier_TransDer);",
        "}",
        "void Frontier_TransExecuter(string txt) {",
        "  if (LocalStructure == null) { Frontier_LogTools('transfert: structure introuvable'); return; }",
        "  int p = txt.IndexOf('>');",
        "  if (p <= 0) { Frontier_LogTools('transfert: format SOURCE>DEST attendu'); return; }",
        "  string srcNom = txt.Substring(0, p).Trim();",
        "  string dstSpec = txt.Substring(p + 1).Trim();",
        "  if (srcNom == '') { Frontier_LogTools('transfert: source vide'); return; }",
        "  IStructure dstSt = LocalStructure;",
        "  string dstNom = dstSpec;",
        "  if (dstSpec.StartsWith('@')) {",
        "    int c = dstSpec.IndexOf(':');",
        "    if (c <= 1) { Frontier_LogTools('transfert: format @VAISSEAU:DEST attendu'); return; }",
        "    dstNom = dstSpec.Substring(c + 1).Trim();",
        "    dstSt = Frontier_TransVaisseau(dstSpec.Substring(1, c - 1).Trim());",
        "    if (dstSt == null) { Frontier_LogTools('transfert: aucun vaisseau de ce nom (amarre ou charge autour)'); return; }",
        "  }",
        "  if (dstNom == '') { Frontier_LogTools('transfert: destination vide'); return; }",
        "  IContainer src = LocalStructure.GetDevice<IContainer>(srcNom);",
        "  if (src == null) { Frontier_LogTools('transfert: source ' + srcNom + ' introuvable'); return; }",
        "  IContainer dst = dstSt.GetDevice<IContainer>(dstNom);",
        "  if (dst == null) { Frontier_LogTools('transfert: destination ' + dstNom + ' introuvable'); return; }",
        "  if (srcNom == dstNom && dstSt.Id == LocalStructure.Id) { Frontier_LogTools('transfert: source = destination'); return; }",
        # memorise l'entree dans la sauvegarde (lisible apres redemarrage)
        "  if (txt != Frontier_TransDer) { Frontier_TransDer = txt; SetGlobalVar('Frontier_TransDer', txt); }",
        "  int total = 0;",
        "  int piles = 0;",
        "  List<ItemStack> lots = src.GetContent();",
        "  if (lots == null) { Frontier_LogTools('transfert: source vide'); return; }",
        "  foreach (var lot in lots) {",
        "    if (lot.count <= 0) { continue; }",
        "    int mv = Frontier_Deposer(dst, lot.id, lot.count);",
        "    if (mv > 0) {",
        "      int out2 = Frontier_Retirer(src, lot.id, mv);",
        "      if (out2 < mv) { Frontier_Retirer(dst, lot.id, mv - out2); }",
        "      total = total + out2;",
        "      piles = piles + 1;",
        "    }",
        "  }",
        "  Frontier_LogTools('TRANSFERT ' + srcNom + '>' + dstNom + ': ' + total + ' items, ' + piles + ' piles');",
        "}",
    ]
    return '<nl>'.join(L)


def _fonc_trsrap() -> str:
    """Transfert rapide TR_* : liste numerotee des structures chargees
    portant des coffres TR_* (console + amarrees + playfield, 10 km),
    transfert de TOUS les TR_* source vers TOUS les TR_* destination
    par un simple numero-tiret-numero (1-3 ; 1>3 aussi accepte).
    Ecran ECRAN_TRANSFERT re-ecrit par
    chaque action (entry Execute, VALIDER et RAFRAICHIR appellent tous
    Frontier_TrsRapLister). Candidats par REFERENCE IStructure stockee
    (jamais GetStructure : il rend null sur un vaisseau amarre, vecu
    08/12 « Structure non chargee »). Pieges : ItemStack est une struct
    (lot.count <= 0, jamais lot == null — CS0019 vecu 08/12) et le
    rollback retire le trop-percu de la destination (v3 avait Deposer,
    qui dupliquait)."""
    L = [
        "static List<IStructure> Frontier_TrsSts = new List<IStructure>();",
        "static string Frontier_TrsRapport = '';",
        "List<string> Frontier_TrsRapNoms(IStructure st) {",
        "  List<string> res = new List<string>();",
        "  if (st == null) { return res; }",
        "  string[] noms = st.GetAllCustomDeviceNames();",
        "  if (noms == null) { return res; }",
        "  foreach (string n in noms) {",
        "    if (n != null && n.StartsWith('TR_')) { res.Add(n); }",
        "  }",
        "  res.Sort();",
        "  return res;",
        "}",
        "List<IStructure> Frontier_TrsRapSts() {",
        "  IStructure maison = LocalStructure;",
        "  Dictionary<int, IStructure> vus = new Dictionary<int, IStructure>();",
        "  Vector3 pos = Vector3.zero;",
        "  bool refok = false;",
        "  if (maison != null) {",
        "    vus[maison.Id] = maison;",
        "    if (maison.Entity != null) { pos = maison.Entity.Position; refok = true; }",
        "    List<IStructure> amarr = maison.GetDockedVessels();",
        "    if (amarr != null) {",
        "      foreach (IStructure d in amarr) { if (d != null) { vus[d.Id] = d; } }",
        "    }",
        "  }",
        "  if (ModManager.ModApi != null && ModManager.ModApi.ClientPlayfield != null && ModManager.ModApi.ClientPlayfield.Entities != null) {",
        "    foreach (var kv in ModManager.ModApi.ClientPlayfield.Entities) {",
        "      IEntity e = kv.Value;",
        "      if (e == null || e.Structure == null) { continue; }",
        "      if (vus.ContainsKey(e.Structure.Id)) { continue; }",
        "      if (refok && Vector3.Distance(pos, e.Position) > 10000f) { continue; }",
        "      vus[e.Structure.Id] = e.Structure;",
        "    }",
        "  }",
        "  List<IStructure> res = new List<IStructure>();",
        "  foreach (var kv in vus) {",
        "    if (kv.Value != null && Frontier_TrsRapNoms(kv.Value).Count > 0) { res.Add(kv.Value); }",
        "  }",
        "  if (refok) {",
        "    res.Sort(delegate(IStructure a, IStructure b) {",
        "      float da = a.Entity != null ? Vector3.Distance(pos, a.Entity.Position) : 1e9f;",
        "      float db = b.Entity != null ? Vector3.Distance(pos, b.Entity.Position) : 1e9f;",
        "      return da.CompareTo(db);",
        "    });",
        "  } else {",
        "    res.Sort(delegate(IStructure a, IStructure b) { return a.Id - b.Id; });",
        "  }",
        "  return res;",
        "}",
        "int Frontier_TrsRapPiles(IStructure st) {",
        "  int piles = 0;",
        "  foreach (string nm in Frontier_TrsRapNoms(st)) {",
        "    IContainer c = st.GetDevice<IContainer>(nm);",
        "    if (c == null) { continue; }",
        "    List<ItemStack> cc = c.GetContent();",
        "    if (cc == null) { continue; }",
        "    foreach (var lot in cc) { if (lot.count > 0) { piles = piles + 1; } }",
        "  }",
        "  return piles;",
        "}",
        "void Frontier_TrsRapLister() {",
        "  Frontier_Trace('transfert TR liste');",
        "  IStructure maison = LocalStructure;",
        "  if (maison == null) { return; }",
        "  Frontier_TrsSts = Frontier_TrsRapSts();",
        "  string s = 'TRANSFERT RAPIDE TR_*\\n';",
        "  int k = 1;",
        "  foreach (IStructure st in Frontier_TrsSts) {",
        "    string nom = st.Entity != null ? st.Entity.Name : ('#' + st.Id);",
        "    string marque = maison.Id == st.Id ? ' (console)' : '';",
        "    s = s + k + '. ' + nom + marque + ' : ' + Frontier_TrsRapPiles(st) + ' piles\\n';",
        "    if (k == 15) { s = s + '... (' + Frontier_TrsSts.Count + ' structures au total)\\n'; break; }",
        "    k = k + 1;",
        "  }",
        "  if (k == 1) { s = s + 'Aucune structure avec des TR_* autour (10 km)\\n'; }",
        "  s = s + '\\nTapez SOURCE-DESTINATION (ex. 1-3) puis VALIDER\\n';",
        "  if (Frontier_TrsDer != null && Frontier_TrsDer != '') { s = s + 'Dernier : ' + Frontier_TrsDer + ' (REFAIRE)\\n'; }",
        "  if (Frontier_TrsRapport != '') { s = s + '\\n' + Frontier_TrsRapport; }",
        "  Frontier_EcrireEcran(maison, '" + TRSRAP_LCD + "', s);",
        "}",
        "void Frontier_TrsRapRaz() {",
        "  Frontier_Trace('transfert TR raz');",
        "  Frontier_TrsRapport = '';",
        "  Frontier_TrsRapLister();",
        "}",
        "void Frontier_TrsRapTransferer() {",
        "  Frontier_Trace('transfert TR');",
        "  if (!IsInputOk()) { return; }",
        "  string v = InputResultAsString();",
        "  if (v == null) { return; }",
        "  Frontier_TrsRapExecuter(v.Trim());",
        "}",
        "void Frontier_TrsRapRejouer() {",
        "  Frontier_Trace('transfert TR rejouer');",
        "  if (Frontier_TrsDer == null || Frontier_TrsDer == '') { Frontier_LogTools('TR: aucun transfert memorise'); return; }",
        "  Frontier_TrsRapExecuter(Frontier_TrsDer);",
        "}",
        "void Frontier_TrsRapExecuter(string v) {",
        "  if (Frontier_TrsSts.Count == 0) { Frontier_LogTools('TR: aucune structure listee'); return; }",
        "  int p = v.IndexOf('>');",
        "  if (p < 0) { p = v.IndexOf('-'); }",
        "  if (p <= 0 || p >= v.Length - 1) { Frontier_LogTools('TR: format 1-3 attendu'); return; }",
        "  int ns;",
        "  int nd;",
        "  if (!int.TryParse(v.Substring(0, p).Trim(), out ns) || !int.TryParse(v.Substring(p + 1).Trim(), out nd)) { Frontier_LogTools('TR: numeros invalides'); return; }",
        "  if (ns < 1 || ns > Frontier_TrsSts.Count || nd < 1 || nd > Frontier_TrsSts.Count) { Frontier_LogTools('TR: numero hors liste (1-' + Frontier_TrsSts.Count + ')'); return; }",
        "  if (ns == nd) { Frontier_LogTools('TR: source = destination'); return; }",
        # memorise l'entree dans la sauvegarde (dbplayer_string : relue a
        # l'ouverture de la console, meme apres redemarrage du jeu)
        "  if (v != Frontier_TrsDer) { Frontier_TrsDer = v; SetGlobalVar('Frontier_TrsDer', v); }",
        "  IStructure srcSt = Frontier_TrsSts[ns - 1];",
        "  IStructure dstSt = Frontier_TrsSts[nd - 1];",
        "  if (srcSt == null || dstSt == null) { Frontier_LogTools('TR: structure non chargee'); return; }",
        "  string snom = srcSt.Entity != null ? srcSt.Entity.Name : ('#' + srcSt.Id);",
        "  string dnom = dstSt.Entity != null ? dstSt.Entity.Name : ('#' + dstSt.Id);",
        "  string s = 'TRANSFERT TR : ' + snom + ' -> ' + dnom + '\\n';",
        "  List<IContainer> dsts = new List<IContainer>();",
        "  foreach (string n in Frontier_TrsRapNoms(dstSt)) {",
        "    IContainer dc = dstSt.GetDevice<IContainer>(n);",
        "    if (dc != null) { dsts.Add(dc); }",
        "  }",
        "  if (dsts.Count == 0) { Frontier_LogTools('TR: aucun TR_* en destination'); return; }",
        "  int total = 0;",
        "  int piles = 0;",
        "  bool plein = false;",
        "  foreach (string sn in Frontier_TrsRapNoms(srcSt)) {",
        "    IContainer sc = srcSt.GetDevice<IContainer>(sn);",
        "    if (sc == null) { continue; }",
        "    List<ItemStack> lots = sc.GetContent();",
        "    if (lots == null || lots.Count == 0) { continue; }",
        "    int t0 = 0;",
        "    int p0 = 0;",
        "    foreach (var lot in lots) {",
        "      if (lot.count <= 0) { continue; }",
        "      int reste = lot.count;",
        "      foreach (IContainer dc in dsts) {",
        "        if (reste <= 0) { break; }",
        "        int mv = Frontier_Deposer(dc, lot.id, reste);",
        "        if (mv > 0) {",
        "          int out2 = Frontier_Retirer(sc, lot.id, mv);",
        "          if (out2 < mv) { Frontier_Retirer(dc, lot.id, mv - out2); }",
        "          reste = reste - out2;",
        "          t0 = t0 + out2;",
        "        }",
        "      }",
        "      if (reste > 0) { plein = true; break; }",
        "      p0 = p0 + 1;",
        "    }",
        "    total = total + t0;",
        "    piles = piles + p0;",
        "    if (t0 > 0) { s = s + sn + ' : ' + t0 + ' items, ' + p0 + ' piles\\n'; }",
        "    if (plein) { s = s + 'DESTINATION PLEINE : transfert arrete\\n'; break; }",
        "  }",
        "  if (total <= 0) { s = s + 'Rien a transferer (sources vides)\\n'; }",
        "  else { s = s + 'TOTAL ' + total + ' items, ' + piles + ' piles\\n'; }",
        "  Frontier_TrsRapport = s;",
        "  UnityEngine.Debug.Log('APP-TOOLS: transfert TR ' + total + ' items (' + snom + ' -> ' + dnom + ')');",
        "  Frontier_TrsRapLister();",
        "}",
    ]
    return '<nl>'.join(L)


def _fonc_radar() -> str:
    """Radar : entites chargees autour de la structure, une fois ou en auto
    toutes les 10 s. Pas de scan de blocs, donc pas de hitch ; ecran dédié
    ECRAN_RADAR (les AFFICHAGE* du tri ne sont pas touches)."""
    L = [
        "static int Frontier_RadarRange = 5000;",
        "static bool Frontier_RadarAutoOn = false;",
        "static IStructure Frontier_RadarMaison = null;",
        "int Frontier_RadarLireRayon() {",
        "  int r = 5000;",
        "  string v = InputResultAsString();",
        "  if (v != null && v.Trim() != '') { int x; if (int.TryParse(v.Trim(), out x)) { r = x; } }",
        "  if (r < 100) { r = 100; }",
        "  if (r > 50000) { r = 50000; }",
        "  Frontier_RadarRange = r;",
        "  return r;",
        "}",
        "void Frontier_RadarAfficher(int r) {",
        "  if (Frontier_RadarMaison == null) { Frontier_RadarMaison = LocalStructure; }",
        "  if (Frontier_RadarMaison == null || Frontier_RadarMaison.Entity == null) { return; }",
        "  IStructure st = Frontier_RadarMaison;",
        "  Vector3 basePos = st.Entity.Position;",
        "  if (ModManager.ModApi == null || ModManager.ModApi.ClientPlayfield == null || ModManager.ModApi.ClientPlayfield.Entities == null) { return; }",
        "  List<IEntity> l = new List<IEntity>();",
        "  foreach (var kv in ModManager.ModApi.ClientPlayfield.Entities) {",
        "    IEntity e = kv.Value;",
        "    if (e == null) { continue; }",
        "    if (e.Id == st.Id) { continue; }",
        "    EntityType ty = e.Type;",
        "    if (ty == EntityType.Player || ty == EntityType.AstRes || ty == EntityType.AstVoxel || ty == EntityType.Animal || ty == EntityType.Item || ty == EntityType.DropContainer || ty == EntityType.PlayerBackpack) { continue; }",
        "    float d = Vector3.Distance(basePos, e.Position);",
        "    if (d > (float)r) { continue; }",
        "    l.Add(e);",
        "    if (l.Count >= 80) { break; }",
        "  }",
        "  l.Sort(delegate(IEntity a, IEntity b) {",
        "    return Vector3.Distance(basePos, a.Position).CompareTo(Vector3.Distance(basePos, b.Position));",
        "  });",
        # les ecrans ECRAN_RADAR* poses sont des PAGES (ecran 1 = plus
        # proches...) : 4 ecrans = 80 entites au lieu de 30 tronquees
        "  string[] tous = st.GetAllCustomDeviceNames();",
        "  List<string> ecr = new List<string>();",
        "  if (tous != null) {",
        "    foreach (string nm in tous) {",
        f"      if (nm != null && (nm == '{RADAR_LCD}' || nm.StartsWith('{RADAR_LCD}_'))) {{ ecr.Add(nm); }}",
        "    }",
        "  }",
        "  ecr.Sort();",
        "  int nb = ecr.Count;",
        "  if (nb == 0) { UnityEngine.Debug.Log('APP-TOOLS: radar sans ecran'); return; }",
        "  int par = (l.Count + nb - 1) / nb;",
        "  int ecrits = 0;",
        "  for (int i = 0; i < nb; i++) {",
        "    string s = 'RADAR ' + r + ' m (' + l.Count + ')';",
        "    if (nb > 1) { s = s + ' [' + (i + 1) + '/' + nb + ']'; }",
        "    int deb = i * par;",
        "    int fin = deb + par;",
        "    if (fin > l.Count) { fin = l.Count; }",
        "    for (int k = deb; k < fin; k++) {",
        "      IEntity e = l[k];",
        "      float d = Vector3.Distance(basePos, e.Position);",
        "      s = s + '\\n' + e.Type.ToString() + ' ' + e.Name + ' #' + e.Id + ' ' + (int)d + 'm';",
        "    }",
        "    if (deb >= l.Count) { s = s + '\\n-'; }",
        "    ILcd lcd = st.GetDevice<ILcd>(ecr[i]);",
        "    if (lcd != null) { lcd.SetText(s); ecrits = ecrits + 1; }",
        "  }",
        "  UnityEngine.Debug.Log('APP-TOOLS: radar ' + l.Count + ' entites sur ' + ecrits + ' ecran(s)');",
        "}",
        "void Frontier_RadarScan() {",
        "  Frontier_Trace('radar');",
        "  if (LocalStructure == null) { return; }",
        "  Frontier_RadarMaison = LocalStructure;",
        "  Frontier_RadarAfficher(Frontier_RadarLireRayon());",
        "}",
        "void Frontier_RadarAuto() {",
        "  Frontier_Trace('radar auto');",
        "  if (LocalStructure == null) { return; }",
        "  Frontier_RadarMaison = LocalStructure;",
        "  Frontier_RadarRange = Frontier_RadarLireRayon();",
        "  Frontier_RadarAfficher(Frontier_RadarRange);",
        # une seule boucle CallLater : un 2e AUTO ne doit pas en empiler une
        "  if (Frontier_RadarAutoOn) { return; }",
        "  Frontier_RadarAutoOn = true;",
        "  CallLater(" + str(RADAR_AUTO_S) + ".0f, Frontier_RadarTick);",
        "}",
        "void Frontier_RadarTick() {",
        "  if (!Frontier_RadarAutoOn) { return; }",
        "  Frontier_RadarAfficher(Frontier_RadarRange);",
        "  CallLater(" + str(RADAR_AUTO_S) + ".0f, Frontier_RadarTick);",
        "}",
        "void Frontier_RadarStop() {",
        "  Frontier_RadarAutoOn = false;",
        "  UnityEngine.Debug.Log('APP-TOOLS: radar auto stoppe');",
        "}",
    ]
    return '<nl>'.join(L)


def _fonc_ambiance() -> str:
    """Lumieres (toutes celles de la structure) + devices `POWER_*`.
    ILight expose couleur/intensite/clignotement ; IBlock.Set(active) pour
    les devices nommes POWER_ (aucun device non marque n'est touche)."""
    L = [
        "void Frontier_Lumieres(int mode) {",
        "  Frontier_Trace('lumieres');",
        "  if (LocalStructure == null) { return; }",
        "  IDevicePosList l = LocalStructure.GetDevices(DeviceTypeName.Light);",
        "  if (l == null) { return; }",
        "  int n = 0;",
        "  for (int i = 0; i < l.Count; i++) {",
        "    ILight li = LocalStructure.GetDevice<ILight>(l.GetAt(i));",
        "    if (li == null) { continue; }",
        "    if (mode == 0) { li.SetColor(new Color(1f, 1f, 1f)); li.SetIntensity(1f); li.SetBlinkData(0f, 0f, 0f); }",
        "    else if (mode == 1) { li.SetColor(new Color(1f, 0.1f, 0.1f)); li.SetIntensity(1f); li.SetBlinkData(0f, 0f, 0f); }",
        "    else if (mode == 2) { li.SetColor(new Color(0.1f, 1f, 0.1f)); li.SetIntensity(1f); li.SetBlinkData(0f, 0f, 0f); }",
        "    else if (mode == 3) { li.SetColor(new Color(1f, 0.1f, 0.1f)); li.SetIntensity(1f); li.SetBlinkData(1f, 0.5f, 0f); }",
        "    else if (mode == 4) { li.SetBlinkData(0f, 0f, 0f); }",
        "    else if (mode == 5) { li.SetIntensity(0f); }",
        "    else if (mode == 6) { li.SetIntensity(1f); }",
        "    n = n + 1;",
        "  }",
        "  Frontier_LogTools('LUMIERES: ' + n + ' lampes, mode ' + mode);",
        "}",
        "void Frontier_Power(bool active) {",
        "  Frontier_Trace('power');",
        "  if (LocalStructure == null) { return; }",
        "  string[] noms = LocalStructure.GetAllCustomDeviceNames();",
        "  if (noms == null) { return; }",
        "  Array.Sort(noms);",
        "  int n = 0;",
        "  foreach (string nom in noms) {",
        "    if (nom == null || !nom.StartsWith('" + POWER_PREFIX + "')) { continue; }",
        "    List<VectorInt3> pos = LocalStructure.GetDevicePositions(nom);",
        "    if (pos == null) { continue; }",
        "    for (int i = 0; i < pos.Count; i++) {",
        "      IBlock b = LocalStructure.GetBlock(pos[i]);",
        "      if (b == null) { continue; }",
        "      b.Set(null, null, null, active);",
        "      n = n + 1;",
        "    }",
        "  }",
        "  Frontier_LogTools('POWER_: ' + n + ' bloc(s) ' + (active ? 'actives' : 'desactives'));",
        "}",
    ]
    return '<nl>'.join(L)


def _arbre(info: dict, decon: dict) -> str:
    """Genere le texte complet de la section APPS (hub + noeuds) pour
    insertion entre APPS_MARKER et TRADERS_MARKER dans Dialogues.ecf.
    Les declarations Variables du hub et du noeud Apprendre restent dans
    leurs noeuds respectifs (chacun charge les siennes a l'entree)."""
    cats_cs = ', '.join(f"'{c}'" for c in CATS)
    ids = sorted(info)
    total = sum(len(f"{{ {i}, '{info[i]}' }}") for i in ids)
    bornes = [0.105, 0.337, 0.567, 0.75, 1.0]
    parts: list = [[], [], [], [], []]
    acc = 0
    for iid in ids:
        frac = acc / total
        b = 0
        while b < 4 and frac > bornes[b]:
            b += 1
        parts[b].append(iid)
        acc += len(f"{{ {iid}, '{info[iid]}' }}")
    tranches = [{i: info[i] for i in p} for p in parts]
    noms_tr = ['infosA', 'infosB', 'infosC', 'infosD', 'infosE']
    # les 5 dictionnaires sont des CHAMPS de la classe : Frontier_Valeur
    # les référence tous (vecu 17/11 : fonc_sonder/fonc_triok construits
    # mais jamais injectés -> infosB..E inconnus -> classe morte)
    decl_tr = ''.join(
        f"Dictionary<int, string> {n} = new Dictionary<int, string>() {{ "
        + _dict_info(tranches[k]) + ' };<nl>'
        for k, n in enumerate(noms_tr))
    cle_look = ''.join(
        f"  if ({n}.TryGetValue(k, out v)) {{ return true; }}<nl>"
        for n in noms_tr)
    brut_look = ''.join(
        f"  if ({n}.TryGetValue(id, out v)) {{ return true; }}<nl>"
        for n in noms_tr)
    trouve_look = ''.join(
        f"  foreach (var kv in {n}) {{ if (Frontier_NomItem(kv.Value) == "
        "nom) { id = kv.Key; code = Frontier_Code(kv.Value); "
        "return true; } }<nl>"
        for n in noms_tr)
    fonc = (
        f"string[] CATS = new string[] {{ {cats_cs} }};<nl>"
        + _fonc_memoire() +
        "static int Frontier_Idx = 0;<nl>"
        "static string Frontier_Nom = '';<nl>"
        "static string Frontier_Pref = '';<nl>"
        "static bool Frontier_AutoOn = false;<nl>"
        + decl_tr +
        "int Frontier_Cle(int id) {<nl>"
        "  return id >= 8192 ? id - 8192 : id + 100000;<nl>"
        "}<nl>"
        "bool Frontier_Valeur(int id, out string v) {<nl>"
        "  int k = Frontier_Cle(id);<nl>"
        + cle_look +
        "  if (infosE.TryGetValue(k, out v)) { return true; }<nl>"
        + brut_look +
        "  if (infosE.TryGetValue(id, out v)) { return true; }<nl>"
        "  v = null;<nl>"
        "  return false;<nl>"
        "}<nl>"
        "int Frontier_Code(string v) {<nl>"
        "  int p = v.IndexOf('|');<nl>"
        "  return p < 0 ? int.Parse(v) : int.Parse(v.Substring(0, p));<nl>"
        "}<nl>"
        "string Frontier_NomItem(string v) {<nl>"
        "  int p = v.IndexOf('|');<nl>"
        "  return p < 0 ? null : Loc(v.Substring(p + 1));<nl>"
        "}<nl>"
        # recherche INVERSE (nom interne -> id + code), pour APPRO_<Item> :
        # perdue dans la reecriture du 17/11 -> CS0103 sur tout l'arbre
        "bool Frontier_Trouver(string nom, out int id, out int code) {<nl>"
        "  id = -1;<nl>"
        "  code = -1;<nl>"
        + trouve_look +
        "  return false;<nl>"
        "}<nl>"
        "int Frontier_Stock(IContainer c, int id) {<nl>"
        "  int t = 0;<nl>"
        "  foreach (var st in c.GetContent()) {<nl>"
        "    if (Frontier_Cle(st.id) == Frontier_Cle(id)) { "
        "t = t + st.count; }<nl>"
        "  }<nl>"
        "  return t;<nl>"
        "}<nl>"
        # retrait VERIFIE par SetContent : RemoveItems ne retire RIEN sur
        # ces containers (vecu 17/11, log 'deplaces=0')
        "int Frontier_Retirer(IContainer c, int id, int qty) {<nl>"
        "  int av = Frontier_Stock(c, id);<nl>"
        "  if (av <= 0) { return 0; }<nl>"
        "  if (qty > av) { qty = av; }<nl>"
        "  var neuf = new List<ItemStack>();<nl>"
        "  int reste = qty;<nl>"
        "  foreach (var st0 in c.GetContent()) {<nl>"
        "    var st = st0;<nl>"
        "    if (reste > 0 && Frontier_Cle(st.id) == Frontier_Cle(id)) {<nl>"
        "      int pris = st.count < reste ? st.count : reste;<nl>"
        "      st.count = st.count - pris;<nl>"
        "      reste = reste - pris;<nl>"
        "    }<nl>"
        "    if (st.count > 0) { neuf.Add(st); }<nl>"
        "  }<nl>"
        "  c.SetContent(neuf);<nl>"
        "  return av - Frontier_Stock(c, id);<nl>"
        "}<nl>"
        # depot : AddItems retourne le RESTANT (0 = tout entre, preuve :
        # moteur PrintProcess + ConveyorHelpers officiel), JAMAIS l'ajoute.
        # On mesure donc le reel par difference de stock ; si AddItems
        # refuse une pile entiere alors qu'une place existe (cas connu du
        # moteur), depot explicite sur un slotIdx libre — un slotIdx deja
        # pris ecraserait la pile existante (SetContent ecrit a l'index).
        "int Frontier_Deposer(IContainer c, int id, int qty) {<nl>"
        "  int av = Frontier_Stock(c, id);<nl>"
        "  c.AddItems(id, qty);<nl>"
        "  int mv = Frontier_Stock(c, id) - av;<nl>"
        "  if (mv <= 0) {<nl>"
        "    var dl = c.GetContent();<nl>"
        "    int ns = 0;<nl>"
        "    foreach (var d in dl) { if (d.slotIdx >= ns) { ns = d.slotIdx "
        "+ 1; } }<nl>"
        "    var st = new ItemStack(id, qty);<nl>"
        "    st.slotIdx = (byte)ns;<nl>"
        "    dl.Add(st);<nl>"
        "    c.SetContent(dl);<nl>"
        "    mv = Frontier_Stock(c, id) - av;<nl>"
        "  }<nl>"
        "  if (mv > qty) { mv = qty; }<nl>"
        "  return mv;<nl>"
        "}<nl>"
        "void Frontier_AfficherEcran(int avance) {<nl>"
        "  int nb2 = 0;<nl>"
        "  Frontier_Idx = Frontier_Idx + avance;<nl>"
        "  if (Frontier_Idx < 0) { Frontier_Idx = 0; }<nl>"
        "  int idx = Frontier_Idx;<nl>"
        "  string nsrc = Frontier_Nom;<nl>"
        f"  if (nsrc == '' || nsrc == null) {{ nsrc = '{SONDE_NAME}'; }}<nl>"
        "  string[] ecrans = LocalStructure.GetAllCustomDeviceNames();<nl>"
        "  Array.Sort(ecrans);<nl>"
        "  foreach (string nmec in ecrans) {<nl>"
        f"    if (!nmec.StartsWith('{LCD_PREFIX}')) {{ continue; }}<nl>"
        "    string cible2 = nsrc;<nl>"
        f"    if (nmec.StartsWith('{LCD_PREFIX}_')) {{ cible2 = "
        f"nmec.Substring({len(LCD_PREFIX) + 1}); }}<nl>"
        "    var src2 = LocalStructure.GetDevice<IContainer>(cible2);<nl>"
        "    if (src2 == null) { continue; }<nl>"
        "    var piles = src2.GetContent();<nl>"
        "    int npiles = piles.Count;<nl>"
        "    int deb = 0;<nl>"
        f"    if (npiles > 0) {{ deb = (idx * {LCD_PAGE_LINES}) % npiles; "
        "}<nl>"
        "    string s = cible2 + ' (' + npiles + ' piles)';<nl>"
        "    int k = 0;<nl>"
        f"    while (k < {LCD_PAGE_LINES} && k < npiles) {{<nl>"
        "      var p2 = piles[(deb + k) % npiles];<nl>"
        "      string val2;<nl>"
        "      if (Frontier_Valeur(p2.id, out val2)) {<nl>"
        "        s = s + '\\n' + Frontier_NomItem(val2) + ' x' + "
        "p2.count;<nl>"
        "      } else {<nl>"
        "        s = s + '\\n' + p2.id + ' x' + p2.count;<nl>"
        "      }<nl>"
        "      k = k + 1;<nl>"
        "    }<nl>"
        "    var lcd2 = LocalStructure.GetDevice<ILcd>(nmec);<nl>"
        "    if (lcd2 != null) { lcd2.SetText(s); nb2 = nb2 + 1; }<nl>"
        "  }<nl>"
        "  UnityEngine.Debug.Log('APP-LCD: page ' + idx + ' sur ' + nb2 + "
        "' ecran(s)');<nl>"
        f"  if (nb2 > 0) {{ CallLater({LCD_SCROLL_S}.0f, "
        "Frontier_ScrollSuivant); }<nl>"
        "}<nl>"
        "void Frontier_ScrollSuivant() {<nl>"
        "  Frontier_AfficherEcran(1);<nl>"
        "}<nl>"
        "void Frontier_AfficherSonde() {<nl>"
        "  Frontier_Idx = 0;<nl>"
        "  Frontier_AfficherEcran(0);<nl>"
        "}<nl>"
        "void Frontier_SonderNom() {<nl>"
        "  if (!IsInputOk()) { return; }<nl>"
        "  string nom2 = InputResultAsString();<nl>"
        "  var coffre = LocalStructure.GetDevice<IContainer>(nom2);<nl>"
        "  if (coffre == null) { UnityEngine.Debug.Log('APP-LCD: ' + nom2 + "
        "' introuvable'); return; }<nl>"
        "  Frontier_Trace('sonde ' + nom2);<nl>"
        "  Frontier_Nom = nom2;<nl>"
        "  Frontier_Idx = 0;<nl>"
        "  Frontier_AfficherEcran(0);<nl>"
        "}<nl>"
        "void Frontier_TrierTri() {<nl>"
        f"  var src = LocalStructure.GetDevice<IContainer>('{TRI_NAME}');<nl>"
        f"  if (src == null) {{ UnityEngine.Debug.Log('APP-TRI: {TRI_NAME} "
        "introuvable'); return; }<nl>"
        "  Frontier_Trace('trier');<nl>"
        "  int total = 0;<nl>"
        "  int vus = 0;<nl>"
        "  int routes = 0;<nl>"
        "  string sans = '';<nl>"
        "  string pref = AddToGlobalVar('Frontier_Tri_Pref', '');<nl>"
        "  if (pref == null || pref == '') { pref = 'TRI'; }<nl>"
        "  Frontier_Pref = pref;<nl>"
        "  string[] tous = LocalStructure.GetAllCustomDeviceNames();<nl>"
        "  Array.Sort(tous);<nl>"
        "  foreach (var lot in src.GetContent()) {<nl>"
        "    vus = vus + 1;<nl>"
        "    int restant = lot.count;<nl>"
        # 1) APPRIS : le nom de coffre memorise prime sur le classement
        # automatique (coffres libres du joueur : TRI_Armures_A...)
        "    string dest = Frontier_Destin(lot.id);<nl>"
        "    if (dest != null) {<nl>"
        "      var dd = LocalStructure.GetDevice<IContainer>(dest);<nl>"
        "      if (dd != null) {<nl>"
        "        int mvd = Frontier_Deposer(dd, lot.id, restant);<nl>"
        "        UnityEngine.Debug.Log('APP-TRI: appris id=' + lot.id + "
        "' vers ' + dest + ' mv=' + mvd + '/' + restant);<nl>"
        "        if (mvd > 0) {<nl>"
        "          int outd = Frontier_Retirer(src, lot.id, mvd);<nl>"
        "          if (outd < mvd) { Frontier_Retirer(dd, lot.id, "
        "mvd - outd); }<nl>"
        "          total = total + outd;<nl>"
        "          restant = restant - outd;<nl>"
        "        }<nl>"
        "      }<nl>"
        "    }<nl>"
        "    if (restant <= 0) { continue; }<nl>"
        # 2) classement automatique pour ce qui reste
        "    string val3b;<nl>"
        "    if (!Frontier_Valeur(lot.id, out val3b)) { continue; }<nl>"
        "    int code3 = Frontier_Code(val3b);<nl>"
        "    if (code3 < 0) { continue; }<nl>"
        "    routes = routes + 1;<nl>"
        "    string cat = CATS[code3];<nl>"
        "    bool suivi = false;<nl>"
        "    foreach (string nmdev in tous) {<nl>"
        "      if (!nmdev.StartsWith(pref + '_' + cat)) { continue; }<nl>"
        "      var dst = LocalStructure.GetDevice<IContainer>(nmdev);<nl>"
        "      if (dst == null) { continue; }<nl>"
        "      suivi = true;<nl>"
        # depot par Frontier_Deposer : empile sur pile existante, CREE la
        # pile si aucune (le bug mv=0 du 17/11 : le SetContent direct ne
        # transferait que si une pile existait deja dans le coffre cible)
        "      int mv = Frontier_Deposer(dst, lot.id, restant);<nl>"
        "      UnityEngine.Debug.Log('APP-TRI: ajout id=' + lot.id + ' "
        "vers ' + nmdev + ' mv=' + mv + '/' + restant);<nl>"
        "      if (mv > 0) {<nl>"
        "        int out2 = Frontier_Retirer(src, lot.id, mv);<nl>"
        "        if (out2 < mv) { Frontier_Retirer(dst, lot.id, "
        "mv - out2); }<nl>"
        "        total = total + out2; restant = restant - out2;<nl>"
        "        if (out2 <= 0) { break; }<nl>"
        "      }<nl>"
        "      if (restant <= 0) { break; }<nl>"
        "    }<nl>"
        "  }<nl>"
        "  UnityEngine.Debug.Log('APP-TRI: vus=' + vus + ' classes=' + "
        "routes + ' deplaces=' + total + ' sansCoffre=' + sans);<nl>"
        "  string res = 'TRI : ' + total + ' deplaces';<nl>"
        "  if (sans != '') { res = res + '\\nSans coffre :' + sans; }<nl>"
        "  else if (total == 0 && vus > 0) { res = res + '\\nRien a "
        "deplacer'; }<nl>"
        "  string[] ecr = LocalStructure.GetAllCustomDeviceNames();<nl>"
        "  Array.Sort(ecr);<nl>"
        "  foreach (string ne in ecr) {<nl>"
        f"    if (!ne.StartsWith('{LCD_PREFIX}')) {{ continue; }}<nl>"
        "    var le = LocalStructure.GetDevice<ILcd>(ne);<nl>"
        "    if (le != null) { le.SetText(res); }<nl>"
        "  }<nl>"
        "}<nl>"
        "void Frontier_ChargePref() {<nl>"
        "  string p = AddToGlobalVar('Frontier_Tri_Pref', '');<nl>"
        "  if (p == null || p == '') { p = 'TRI'; }<nl>"
        "  Frontier_Pref = p;<nl>"
        "}<nl>"
        "void Frontier_SetPrefix() {<nl>"
        "  if (!IsInputOk()) { return; }<nl>"
        "  string val = InputResultAsString();<nl>"
        "  if (val == null || val == '') { val = 'TRI'; }<nl>"
        "  SetGlobalVar('Frontier_Tri_Pref', val);<nl>"
        "  Frontier_Pref = val;<nl>"
        "  UnityEngine.Debug.Log('APP-TRI: prefix = ' + val);<nl>"
        "}<nl>"
        # remplissage d'UN item : stock cible - present, pioche dans les
        # TRI_<categorie>. Factorise : sert au mode memorise ET au mode
        # historique APPRO_<Item>[_qty].
        "int Frontier_ApproUn(IContainer dsta, int cid, int qty, "
        "string pref, string[] tous) {<nl>"
        "  int deja = 0;<nl>"
        "  foreach (var sta in dsta.GetContent()) { if (Frontier_Cle("
        "sta.id) == cid) { deja = deja + sta.count; } }<nl>"
        "  int manque = qty - deja;<nl>"
        "  if (manque <= 0) { return 0; }<nl>"
        "  string vv; int cdc = -1;<nl>"
        "  if (Frontier_Valeur(cid, out vv)) { cdc = Frontier_Code(vv); }<nl>"
        "  if (cdc < 0) { return 0; }<nl>"
        "  string cat = CATS[cdc];<nl>"
        "  int ops = 0;<nl>"
        "  foreach (string nsa in tous) {<nl>"
        "    if (!nsa.StartsWith(pref + '_' + cat)) { continue; }<nl>"
        "    var srca = LocalStructure.GetDevice<IContainer>(nsa);<nl>"
        "    if (srca == null) { continue; }<nl>"
        "    foreach (var st2 in srca.GetContent()) {<nl>"
        "      if (Frontier_Cle(st2.id) != cid) { continue; }<nl>"
        "      int mv = Frontier_Deposer(dsta, st2.id, manque);<nl>"
        "      if (mv > 0) {<nl>"
        "        int out3 = Frontier_Retirer(srca, st2.id, mv);<nl>"
        "        if (out3 < mv) { Frontier_Retirer(dsta, st2.id, "
        "mv - out3); }<nl>"
        "        ops = ops + out3; manque = manque - out3;<nl>"
        "      }<nl>"
        "      if (manque <= 0) { break; }<nl>"
        "    }<nl>"
        "    if (manque <= 0) { break; }<nl>"
        "  }<nl>"
        "  return ops;<nl>"
        "}<nl>"
        # memorise le contenu ACTUEL d'un coffre : item -> quantite
        # TOUS les coffres APPRO en un clic : indispensable avec un
        # constructeur par craft (20 coffres = 20 saisies sinon). Un
        # coffre VIDE est ignore : il est en cours de craft, on garde sa
        # cible memorisee.
        "void Frontier_ApprMemoriserTout() {<nl>"
        "  Frontier_Trace('memoriser tous');<nl>"
        "  string[] tous = LocalStructure.GetAllCustomDeviceNames();<nl>"
        "  Array.Sort(tous);<nl>"
        "  int n = 0;<nl>"
        "  foreach (string nm in tous) {<nl>"
        "    if (nm != 'APPRO' && !nm.StartsWith('APPRO_')) { continue; }<nl>"
        "    var c = LocalStructure.GetDevice<IContainer>(nm);<nl>"
        "    if (c == null) { continue; }<nl>"
        "    string s = Frontier_ApprSnap(c);<nl>"
        "    if (s == '') { continue; }<nl>"
        "    Frontier_Appr = Frontier_ApprMaj(nm, s);<nl>"
        "    n = n + 1;<nl>"
        "  }<nl>"
        "  SetGlobalVar('Frontier_Appr', Frontier_Appr);<nl>"
        "  UnityEngine.Debug.Log('APP-APPRO: ' + n + ' coffres "
        "memorises');<nl>"
        "}<nl>"
        "void Frontier_ApprMemoriser() {<nl>"
        "  Frontier_Trace('memoriser un');<nl>"
        "  if (!IsInputOk()) { return; }<nl>"
        "  string nom = InputResultAsString();<nl>"
        "  var c = LocalStructure.GetDevice<IContainer>(nom);<nl>"
        "  if (c == null) { UnityEngine.Debug.Log('APP-APPRO: ' + nom + "
        "' introuvable'); return; }<nl>"
        "  Frontier_Appr = Frontier_ApprMaj(nom, Frontier_ApprSnap(c));<nl>"
        "  SetGlobalVar('Frontier_Appr', Frontier_Appr);<nl>"
        "  UnityEngine.Debug.Log('APP-APPRO: ' + nom + ' memorise');<nl>"
        "}<nl>"
        "void Frontier_Approvisionner() {<nl>"
        "  Frontier_Trace('appro');<nl>"
        # HORS ETAT (CallLater de l'auto) : AddToGlobalVar echoue -> la
        # fonction mourait a sa premiere ligne et l'auto ne faisait rien
        # (vecu 18/11). Frontier_Pref est le miroir static, charge a
        # l'entree du hub.
        "  string pref = Frontier_Pref;<nl>"
        "  if (pref == null || pref == '') { pref = 'TRI'; }<nl>"
        "  string[] tous = LocalStructure.GetAllCustomDeviceNames();<nl>"
        "  Array.Sort(tous);<nl>"
        "  int ops = 0;<nl>"
        "  foreach (string nma in tous) {<nl>"
        "    if (nma != 'APPRO' && !nma.StartsWith('APPRO_')) { continue; "
        "}<nl>"
        "    var dsta = LocalStructure.GetDevice<IContainer>(nma);<nl>"
        "    if (dsta == null) { continue; }<nl>"
        # 1) coffre MEMORISE : liste id:qty -> plusieurs items par coffre
        "    string lst = Frontier_ApprDe(nma);<nl>"
        "    if (lst != null) {<nl>"
        "      int p = 0;<nl>"
        "      while (p < lst.Length) {<nl>"
        "        int f = lst.IndexOf(',', p);<nl>"
        "        if (f < 0) { f = lst.Length; }<nl>"
        "        string paire = lst.Substring(p, f - p);<nl>"
        "        int c2 = paire.IndexOf(':');<nl>"
        "        if (c2 > 0) {<nl>"
        "          int cid2 = int.Parse(paire.Substring(0, c2));<nl>"
        "          int q2 = int.Parse(paire.Substring(c2 + 1));<nl>"
        "          ops = ops + Frontier_ApproUn(dsta, cid2, q2, pref, "
        "tous);<nl>"
        "        }<nl>"
        "        p = f + 1;<nl>"
        "      }<nl>"
        "      continue;<nl>"
        "    }<nl>"
        # 2) mode historique : APPRO_<Item>[_qty]
        "    string spec = nma.Substring(5);<nl>"
        "    if (spec.StartsWith('_')) { spec = spec.Substring(1); }<nl>"
        "    int qty = 1000;<nl>"
        "    int uss = spec.LastIndexOf('_');<nl>"
        "    if (uss > 0) {<nl>"
        "      string fin = spec.Substring(uss + 1);<nl>"
        "      bool tst = fin.Length > 0;<nl>"
        "      foreach (char ch in fin) { if "
        "('0123456789'.IndexOf(ch) < 0) { tst = false; } }<nl>"
        "      if (tst) { qty = int.Parse(fin); spec = "
        "spec.Substring(0, uss); }<nl>"
        "    }<nl>"
        "    int cid; int cdc;<nl>"
        "    if (!Frontier_Trouver(spec, out cid, out cdc)) { continue; }<nl>"
        "    if (cdc < 0) { continue; }<nl>"
        "    ops = ops + Frontier_ApproUn(dsta, cid, qty, pref, tous);<nl>"
        "  }<nl>"
        "  UnityEngine.Debug.Log('APP-APPRO: ' + ops + ' items "
        "deplaces');<nl>"
        "}<nl>"
        "void Frontier_ApproAuto() {<nl>"
        "  if (!Frontier_AutoOn) { return; }<nl>"
        "  UnityEngine.Debug.Log('APP-APPRO: tick auto');<nl>"
        "  Frontier_Approvisionner();<nl>"
        "  CallLater(300.0f, Frontier_ApproAuto);<nl>"
        "}<nl>"
        "void Frontier_AutoMarche() {<nl>"
        "  Frontier_AutoOn = true;<nl>"
        "  UnityEngine.Debug.Log('APP-APPRO: auto demarre');<nl>"
        "  Frontier_ApproAuto();<nl>"
        "}<nl>"
        "void Frontier_AutoStop() {<nl>"
        "  Frontier_AutoOn = false;<nl>"
        "  UnityEngine.Debug.Log('APP-APPRO: auto stoppe');<nl>"
        "}<nl>"
        "void Frontier_ListerCats() {<nl>"
        "  string pref2 = AddToGlobalVar('Frontier_Tri_Pref', '');<nl>"
        "  if (pref2 == null || pref2 == '') { pref2 = 'TRI'; }<nl>"
        "  string s = 'Coffres de tri :';<nl>"
        "  foreach (string c in CATS) { s = s + '\\n' + pref2 + '_' + c; "
        "}<nl>"
        "  string[] ec = LocalStructure.GetAllCustomDeviceNames();<nl>"
        "  Array.Sort(ec);<nl>"
        "  foreach (string n2 in ec) {<nl>"
        f"    if (!n2.StartsWith('{LCD_PREFIX}')) {{ continue; }}<nl>"
        "    var l3 = LocalStructure.GetDevice<ILcd>(n2);<nl>"
        "    if (l3 != null) { l3.SetText(s); }<nl>"
        "  }<nl>"
        "}<nl>"
        # RAFRAICHIR TOUS : les ecrans d'outils ont chacun leur contenu ;
        # le tri se rafraichit en remettant le defilement a zero. Les
        # fonctions vivent dans d'autres etats du meme arbre (classe
        # fusionnee par le moteur). ECRAN_LOG/DECON ne sont pas
        # re-calculables (rapport de la derniere action).
        "static bool Frontier_EcransAutoOn = false;<nl>"
        "void Frontier_ToutRafraichir() {<nl>"
        "  Frontier_Trace('tout rafraichir');<nl>"
        "  if (LocalStructure == null) { return; }<nl>"
        "  Frontier_AfficherSonde();<nl>"
        "  Frontier_TrsRapLister();<nl>"
        "  Frontier_StatsAfficher();<nl>"
        "  if (Frontier_RadarMaison == null) { Frontier_RadarMaison = "
        "LocalStructure; }<nl>"
        "  Frontier_RadarAfficher(Frontier_RadarRange);<nl>"
        "  UnityEngine.Debug.Log('APP-TOOLS: tous les ecrans "
        "rafraichis');<nl>"
        "}<nl>"
        # AUTO : substitut au capteur volumetrique (non expose par l'API
        # mod, verifie dans la decompilation) : boucle CallLater qui
        # rafraichit les ecrans d'outils toutes les 10 s, HORS dialogue
        # (pattern radar auto). SANS Frontier_AfficherSonde : le defilement
        # du tri se chaine tout seul, un rappel par tick empilerait les
        # chaines et accelererait le scroll.
        "void Frontier_AutoEcrans() {<nl>"
        "  Frontier_Trace('auto ecrans');<nl>"
        "  if (Frontier_EcransAutoOn) { return; }<nl>"
        "  if (LocalStructure == null) { return; }<nl>"
        "  Frontier_EcransAutoOn = true;<nl>"
        "  UnityEngine.Debug.Log('APP-TOOLS: auto ecrans demarre (10 "
        "s)');<nl>"
        "  CallLater(10.0f, Frontier_AutoEcransTick);<nl>"
        "}<nl>"
        "void Frontier_AutoEcransTick() {<nl>"
        "  if (!Frontier_EcransAutoOn) { return; }<nl>"
        "  Frontier_TrsRapLister();<nl>"
        "  Frontier_StatsAfficher();<nl>"
        "  if (Frontier_RadarMaison == null) { Frontier_RadarMaison = "
        "LocalStructure; }<nl>"
        "  Frontier_RadarAfficher(Frontier_RadarRange);<nl>"
        "  CallLater(10.0f, Frontier_AutoEcransTick);<nl>"
        "}<nl>"
        "void Frontier_AutoStopEcrans() {<nl>"
        "  Frontier_Trace('auto ecrans stop');<nl>"
        "  Frontier_EcransAutoOn = false;<nl>"
        "  UnityEngine.Debug.Log('APP-TOOLS: auto ecrans stoppe');<nl>"
        "}<nl>"
        "void Frontier_ListeAide() {<nl>"
        "  Frontier_Trace('aide atelier');<nl>"
        "  OpenHtmlWindow('Console atelier - aide', "
        f"'%SHARED_DATA%/{AIDE_FILE}', 0.14f, 0.14f, 0.72f, "
        "0.80f);<nl>"
        "}")
    hub = ('{ +Dialogue Name: Frontier_AppAtelier\n'
           '  NPCName: "Console d\'atelier"\n'
           + _vars_memoire() +
           '  Output: "Atelier : liez vos blocs par leur NOM. Le tri '
           'ventile par sous-categorie (voir LISTER). RAFRAÎCHIR TOUS '
           f'refait tous les ecrans ; AUTO les refait ({LCD_SCROLL_S} '
           's)."\n'
           f'  Functions: "{fonc}"\n'
           # charge le prefixe dans le miroir static DES L'ENTREE : l'auto
           # (CallLater) lit Frontier_Pref hors etat, ou AddToGlobalVar
           # echoue. Sans ca l'auto ne faisait rien (vecu 18/11).
           "  Execute: \"Frontier_ChargePref(); Frontier_Trace('atelier');\"\n"
           '  Option_1: "RAFRAÎCHIR TOUS les écrans"\n'
           '  OptionExecute_1: "Frontier_ToutRafraichir()"\n'
           '  OptionNext_1: Frontier_AppAtelier\n'
           '  Option_2: "TRIER le coffre TRI"\n'
           '  OptionExecute_2: "Frontier_TrierTri()"\n'
           '  OptionNext_2: Frontier_AppAtelier_TriOk\n'
           '  Option_3: "SONDER un container (par nom)"\n'
           '  OptionNext_3: Frontier_AppAtelier_Sonder\n'
           '  Option_4: "CHANGER le prefix de tri"\n'
           '  OptionNext_4: Frontier_AppAtelier_Pref\n'
           '  Option_5: "LISTER les coffres de tri"\n'
           '  OptionExecute_5: "Frontier_ListerCats()"\n'
           '  OptionNext_5: Frontier_AppAtelier\n'
           '  Option_6: "APPRENDRE mes rangements"\n'
           '  OptionNext_6: Frontier_AppAtelier_Apprendre\n'
           '  Option_7: "AIDE"\n'
           '  OptionNext_7: Frontier_AppAtelier_AideOuverture\n'
           '  Option_8: "APPROVISIONNER les coffres de craft"\n'
           '  OptionNext_8: Frontier_AppAtelier_Appro\n'
           '  Option_9: "DEMONTER une structure (noyau DEMANTELER)"\n'
           '  OptionNext_9: Frontier_AppAtelier_Decon\n'
           '  Option_10: "OUTILS RAPIDES (transfert, stats, radar)"\n'
           '  OptionNext_10: Frontier_AppAtelier_Outils\n'
           # Le menu du jeu n'affiche que 12 options (vecu 12/12 : tout ce qui
           # suit la 12e n'apparait jamais, sans erreur). Le hub tient donc en
           # 12 entrees AFFICHEES, Quitter compris ; AUTO / STOP AUTO ont
           # migre dans OUTILS RAPIDES, et une entree de plus irait aussi
           # dans un sous-menu.
           '  Option_11: "Quitter"\n'
           '  OptionNext_11: End\n'
           '}\n'
           # ---------------------------------------------------------------
           # Le bloc Frontier_AppAtelier_Prime est defini plus bas, apres le
           # sous-menu OUTILS RAPIDES (c'est la que l'option d'entree vit :
           # le hub est deja plein a 13 options, le menu n'en affiche que 12).
           '{ +Dialogue Name: Frontier_AppAtelier_Apprendre\n'
           '  NPCName: "Console d\'atelier"\n'
           '  Output: "Apprentissage : rangez les objets dans les bons '
           'coffres TRI_*, puis APPRENDRE memorise vos choix."\n'
           f'  Functions: "{_fonc_apprendre()}"\n'
           '  Execute: "Frontier_Apprendre();"\n'
           '  Option_1: "OUBLIER la memoire"\n'
           '  OptionExecute_1: "Frontier_Oublier()"\n'
           '  OptionNext_1: Frontier_AppAtelier\n'
           '  Option_2: "Retour"\n'
           '  OptionNext_2: Frontier_AppAtelier\n'
           '}\n'
           '{ +Dialogue Name: Frontier_AppAtelier_AideOuverture\n'
           '  NPCName: "Console d\'atelier"\n'
           '  Output: "Ouverture de l\'aide — patientez quelques '
           'secondes."\n'
           '  Functions: "void Frontier_AideOuvrir() {<nl>  '
           "Frontier_Trace('aide html');<nl>  "
           'OpenHtmlWindow(\'Console atelier - aide\', '
           f"'%SHARED_DATA%/{AIDE_FILE}', 0.14f, 0.14f, 0.72f, "
           '0.80f);<nl>}"\n'
           '  Execute: "Frontier_AideOuvrir();"\n'
           '  Option_1: "Retour"\n'
           '  OptionNext_1: Frontier_AppAtelier\n'
           '}\n'
           '{ +Dialogue Name: Frontier_AppAtelier_Appro\n'
           '  NPCName: "Console d\'atelier"\n'
           '  Output: "Maintient a niveau les containers APPRO_<Item>, '
           'ou un coffre APPRO memorise (plusieurs items)."\n'
           '  Option_1: "APPROVISIONNER"\n'
           '  OptionExecute_1: "Frontier_Approvisionner()"\n'
           '  OptionNext_1: Frontier_AppAtelier_Appro\n'
           '  Option_2: "DEMARRER l auto (toutes les 5 min)"\n'
           '  OptionExecute_2: "Frontier_AutoMarche()"\n'
           '  OptionNext_2: Frontier_AppAtelier_Appro\n'
           '  Option_3: "ARRETER l auto"\n'
           '  OptionExecute_3: "Frontier_AutoStop()"\n'
           '  OptionNext_3: Frontier_AppAtelier_Appro\n'
           '  Option_4: "MEMORISER TOUS les coffres APPRO"\n'
           '  OptionExecute_4: "Frontier_ApprMemoriserTout()"\n'
           '  OptionNext_4: Frontier_AppAtelier_Appro\n'
           '  Option_5: "MEMORISER UN coffre APPRO (par nom)"\n'
           '  OptionNext_5: Frontier_AppAtelier_ApproMem\n'
           '  Option_6: "Retour"\n'
           '  OptionNext_6: Frontier_AppAtelier\n'
           '}\n'
           '{ +Dialogue Name: Frontier_AppAtelier_ApproMem\n'
           '  NPCName: "Console d\'atelier"\n'
           '  Output: "Remplissez un coffre a la main (plusieurs items et '
           'quantites), nommez-le APPRO, puis tapez son nom : ce contenu '
           'deviendra la cible, rechargee depuis les coffres TRI."\n'
           '  Input: "Nom du coffre APPRO :"\n'
           '  Option_1: "MEMORISER ce contenu"\n'
           '  OptionExecute_1: "Frontier_ApprMemoriser()"\n'
           '  OptionNext_1: Frontier_AppAtelier_Appro\n'
           '  Option_2: "Retour"\n'
           '  OptionNext_2: Frontier_AppAtelier_Appro\n'
           '}\n'
           '{ +Dialogue Name: Frontier_AppAtelier_Pref\n'
           '  NPCName: "Console d\'atelier"\n'
           '  Output: "Tapez le nouveau prefixe ; vide = TRI."\n'
           '  Input: "Nouveau prefix de tri :"\n'
           '  Option_1: "APPLIQUER"\n'
           '  OptionExecute_1: "Frontier_SetPrefix()"\n'
           '  OptionNext_1: Frontier_AppAtelier\n'
           '  Option_2: "Retour"\n'
           '  OptionNext_2: Frontier_AppAtelier\n'
           '}\n'
           '{ +Dialogue Name: Frontier_AppAtelier_Sonder\n'
           '  NPCName: "Console d\'atelier"\n'
           '  Output: "Tapez le nom du container à afficher."\n'
           '  Input: "Nom du container a sonder :"\n'
           '  Option_1: "AFFICHER"\n'
           '  OptionExecute_1: "Frontier_SonderNom()"\n'
           '  OptionNext_1: Frontier_AppAtelier_Sonder\n'
           '  Option_2: "Retour"\n'
           '  OptionNext_2: Frontier_AppAtelier\n'
           '}\n'
           '{ +Dialogue Name: Frontier_AppAtelier_TriOk\n'
           '  NPCName: "Console d\'atelier"\n'
           '  Output: "Tri effectué."\n'
           '  Option_1: "Retour"\n'
           '  OptionNext_1: Frontier_AppAtelier\n'
           '}\n'
           '{ +Dialogue Name: Frontier_AppAtelier_Decon\n'
           '  NPCName: "Console d\'atelier"\n'
           f'  Output: "Demontage : noyau renomme {DECON_MARK}, coffres '
           f'{DECON_PREFIX} (DECON_1, DECON_A...) sur cette structure. Le '
           'demontage prend ~10 s et les blocs disparaissent '
           'progressivement ; le noyau reste en place. Resultat sur les '
           f'ecrans {DECON_LCD} et le journal."\n'
           f'  Functions: "{_fonc_decon(decon)}"\n'
           '  Option_1: "DEMONTER en BLOCS (100 %)"\n'
           '  OptionExecute_1: "Frontier_DeconBlocs()"\n'
           '  OptionNext_1: Frontier_AppAtelier_Decon\n'
           '  Option_2: "DEMONTER en RESSOURCES (100 %)"\n'
           '  OptionExecute_2: "Frontier_DeconRessources()"\n'
           '  OptionNext_2: Frontier_AppAtelier_Decon\n'
           '  Option_3: "Retour"\n'
           '  OptionNext_3: Frontier_AppAtelier\n'
           '}\n'
           '{ +Dialogue Name: Frontier_AppAtelier_Outils\n'
           '  NPCName: "Console d\'atelier"\n'
           f'  Output: "Outils rapides. Transfert = SOURCE>DEST '
           f'(ou SOURCE>#ID:DEST). Stats sur {STATS_LCD}, radar sur '
           f'{RADAR_LCD}, resultats sur {LOG_LCD}."\n'
           f'  Functions: "{_fonc_outils()}"\n'
           '  Option_1: "TRANSFERER un container"\n'
           '  OptionNext_1: Frontier_AppAtelier_Transfert\n'
           '  Option_2: "STATS du vaisseau"\n'
           '  OptionExecute_2: "Frontier_StatsAfficher()"\n'
           '  OptionNext_2: Frontier_AppAtelier_Outils\n'
           '  Option_3: "RADAR"\n'
           '  OptionNext_3: Frontier_AppAtelier_Radar\n'
           '  Option_4: "AMBIANCE (lumieres / POWER_)"\n'
           '  OptionNext_4: Frontier_AppAtelier_Ambiance\n'
           '  Option_5: "VIDER les containers TRASH"\n'
           '  OptionExecute_5: "Frontier_TrashVider()"\n'
           '  OptionNext_5: Frontier_AppAtelier_Outils\n'
           f'  Option_6: "TRANSFERT RAPIDE TR_* (numerote, ecran '
           f'{TRSRAP_LCD})"\n'
           # l'Execute d'un etat ne se declenche PAS a la navigation (vecu
           # 09/12 : liste perimee a l'ouverture) : le refresh se met sur
           # l'OptionExecute de l'option D'ENTREE, lui est garanti.
           '  OptionExecute_6: "Frontier_TrsRapLister()"\n'
           '  OptionNext_6: Frontier_AppAtelier_TrsRap\n'
           '  Option_7: "PRIME DES ARCHIVES (100 000 000 cr)"\n'
           '  OptionNext_7: Frontier_AppAtelier_Prime\n'
           # AUTO / STOP AUTO ont migre ici : le hub doit tenir en 12 options
           # affichees, Quitter compris (menu du jeu)
           '  Option_8: "AUTO écrans (10 s)"\n'
           '  OptionExecute_8: "Frontier_AutoEcrans()"\n'
           '  OptionNext_8: Frontier_AppAtelier_Outils\n'
           '  Option_9: "STOP AUTO écrans"\n'
           '  OptionExecute_9: "Frontier_AutoStopEcrans()"\n'
           '  OptionNext_9: Frontier_AppAtelier_Outils\n'
           '  Option_10: "Retour"\n'
           '  OptionNext_10: Frontier_AppAtelier\n'
           '}\n'
           # ---------------------------------------------------------------
           # PRIME DES ARCHIVES (100 M, une seule fois). Placee ICI et non dans
           # le hub : le menu n'affiche que 12 options (vecu 12/12), et le hub
           # en a deja 13. Sous-menu OUTILS RAPIDES = 6 entrees + celle-ci.
           # Le Badge (ou le Memorial) doit etre en poche et la prime pas
           # encore versee ; rien n'est consomme.
           '{ +Dialogue Name: Frontier_AppAtelier_Prime\n'
           '  NPCName: "Console d\'atelier"\n'
           '  Output: "Prime des archives : 100 000 000 crédits, versee UNE '
           'seule fois par joueur, avec le Badge des archives ou le Memorial '
           'de la Terre en inventaire. Rien n\'est consomme."\n'
           "  Execute: \"if (Frontier_Prime <= 0 && (HasItem("
           "'BadgeArchivesTerre', 1) || HasItem('MemorialTerre', 1))) { "
           "Player.Credit += 100000000; Frontier_Prime = 1; }\"\n"
           '  Option_1: "Retour"\n'
           '  OptionNext_1: Frontier_AppAtelier_Outils\n'
           '}\n'
           '{ +Dialogue Name: Frontier_AppAtelier_Transfert\n'
           '  NPCName: "Console d\'atelier"\n'
           '  Output: "Tapez SOURCE>DEST : deux coffres de CETTE '
           'structure. Ou SOURCE>@VAISSEAU:DEST pour un coffre du '
           'vaisseau nomme (menu P, amarre ou charge autour) ; un meme '
           'nom de coffre peut exister sur deux structures sans '
           'conflit."\n'
           '  Input: "SOURCE>DEST :"\n'
           f'  Functions: "{_fonc_transfert()}"\n'
           '  Option_1: "TRANSFERER"\n'
           '  OptionExecute_1: "Frontier_Transferer()"\n'
           '  OptionNext_1: Frontier_AppAtelier_Outils\n'
           '  Option_2: "REFAIRE le dernier transfert"\n'
           '  OptionExecute_2: "Frontier_TransRejouer()"\n'
           '  OptionNext_2: Frontier_AppAtelier_Transfert\n'
           '  Option_3: "Retour"\n'
           '  OptionNext_3: Frontier_AppAtelier_Outils\n'
           '}\n'
           '{ +Dialogue Name: Frontier_AppAtelier_TrsRap\n'
           '  NPCName: "Console d\'atelier"\n'
           f'  Output: "Transfert rapide : la liste des structures avec '
           'des coffres TR_* (structures chargees, 10 km) est sur '
           f'l\'ecran {TRSRAP_LCD}, rafraichie a chaque action."\n'
           f'  Functions: "{_fonc_trsrap()}"\n'
           '  Execute: "Frontier_TrsRapLister();"\n'
           '  Option_1: "VALIDER un transfert (1-3)"\n'
           '  OptionNext_1: Frontier_AppAtelier_TrsRapSaisie\n'
           '  Option_2: "REFAIRE le dernier transfert"\n'
           '  OptionExecute_2: "Frontier_TrsRapRejouer()"\n'
           '  OptionNext_2: Frontier_AppAtelier_TrsRap\n'
           '  Option_3: "RAFRAICHIR (efface le rapport)"\n'
           '  OptionExecute_3: "Frontier_TrsRapRaz()"\n'
           '  OptionNext_3: Frontier_AppAtelier_TrsRap\n'
           '  Option_4: "Retour"\n'
           '  OptionNext_4: Frontier_AppAtelier_Outils\n'
           '}\n'
           '{ +Dialogue Name: Frontier_AppAtelier_TrsRapSaisie\n'
           '  NPCName: "Console d\'atelier"\n'
           '  Output: "Tapez le numero SOURCE, un tiret, puis le numero '
           'DESTINATION (ex. 1-3 ; 1>3 marche aussi). Tous les TR_* de '
           'la source vont dans les TR_* de la destination."\n'
           '  Input: "SOURCE-DESTINATION (ex. 1-3) :"\n'
           '  Option_1: "VALIDER"\n'
           '  OptionExecute_1: "Frontier_TrsRapTransferer()"\n'
           '  OptionNext_1: Frontier_AppAtelier_TrsRap\n'
           '  Option_2: "Retour"\n'
           '  OptionNext_2: Frontier_AppAtelier_TrsRap\n'
           '}\n'
           '{ +Dialogue Name: Frontier_AppAtelier_Radar\n'
           '  NPCName: "Console d\'atelier"\n'
           f'  Output: "Radar des entites chargees, ecran {RADAR_LCD}. '
           'Rayon 100 a 50000 m ; AUTO toutes les 10 s."\n'
           '  Input: "Rayon en metres (defaut 5000) :"\n'
           f'  Functions: "{_fonc_radar()}"\n'
           '  Option_1: "SCANNER"\n'
           '  OptionExecute_1: "Frontier_RadarScan()"\n'
           '  OptionNext_1: Frontier_AppAtelier_Radar\n'
           '  Option_2: "AUTO (10 s)"\n'
           '  OptionExecute_2: "Frontier_RadarAuto()"\n'
           '  OptionNext_2: Frontier_AppAtelier_Radar\n'
           '  Option_3: "STOP AUTO"\n'
           '  OptionExecute_3: "Frontier_RadarStop()"\n'
           '  OptionNext_3: Frontier_AppAtelier_Radar\n'
           '  Option_4: "Retour"\n'
           '  OptionNext_4: Frontier_AppAtelier_Outils\n'
           '}\n'
           '{ +Dialogue Name: Frontier_AppAtelier_Ambiance\n'
           '  NPCName: "Console d\'atelier"\n'
           '  Output: "Lumieres de la structure ; devices dont le nom '
           f'commence par {POWER_PREFIX} uniquement."\n'
           f'  Functions: "{_fonc_ambiance()}"\n'
           '  Option_1: "LUMIERES BLANCHES"\n'
           '  OptionExecute_1: "Frontier_Lumieres(0)"\n'
           '  OptionNext_1: Frontier_AppAtelier_Ambiance\n'
           '  Option_2: "LUMIERES ROUGES"\n'
           '  OptionExecute_2: "Frontier_Lumieres(1)"\n'
           '  OptionNext_2: Frontier_AppAtelier_Ambiance\n'
           '  Option_3: "LUMIERES VERTES"\n'
           '  OptionExecute_3: "Frontier_Lumieres(2)"\n'
           '  OptionNext_3: Frontier_AppAtelier_Ambiance\n'
           '  Option_4: "CLIGNOTANT ROUGE"\n'
           '  OptionExecute_4: "Frontier_Lumieres(3)"\n'
           '  OptionNext_4: Frontier_AppAtelier_Ambiance\n'
           '  Option_5: "STOP CLIGNOTEMENT"\n'
           '  OptionExecute_5: "Frontier_Lumieres(4)"\n'
           '  OptionNext_5: Frontier_AppAtelier_Ambiance\n'
           '  Option_6: "TOUT ETEINDRE"\n'
           '  OptionExecute_6: "Frontier_Lumieres(5)"\n'
           '  OptionNext_6: Frontier_AppAtelier_Ambiance\n'
           '  Option_7: "TOUT ALLUMER"\n'
           '  OptionExecute_7: "Frontier_Lumieres(6)"\n'
           '  OptionNext_7: Frontier_AppAtelier_Ambiance\n'
           f'  Option_8: "ACTIVER {POWER_PREFIX}*"\n'
           '  OptionExecute_8: "Frontier_Power(true)"\n'
           '  OptionNext_8: Frontier_AppAtelier_Ambiance\n'
           f'  Option_9: "DESACTIVER {POWER_PREFIX}*"\n'
           '  OptionExecute_9: "Frontier_Power(false)"\n'
           '  OptionNext_9: Frontier_AppAtelier_Ambiance\n'
           '  Option_10: "Retour"\n'
           '  OptionNext_10: Frontier_AppAtelier_Outils\n'
           '}')
    return hub


def _write_dialogues(sc: Path, info: dict, decon: dict) -> None:
    dlg = _read(sc / 'Dialogues.ecf').rstrip('\n')
    i_tr = dlg.find(TRADERS_MARKER)
    i_ap = dlg.find(APPS_MARKER)
    if 0 <= i_tr < i_ap:
        i_ap = -1
    if i_ap >= 0:
        tete = dlg[:i_ap].rstrip('\n')
    elif i_tr >= 0:
        tete = dlg[:i_tr].rstrip('\n')
    else:
        tete = dlg
    suite = dlg[i_tr:].rstrip('\n') if i_tr >= 0 else ''
    partie = APPS_MARKER + '\n' + _arbre(info, decon)
    if suite:
        nouveau = tete + '\n\n' + partie + '\n\n' + suite + '\n'
    else:
        nouveau = tete + '\n\n' + partie + '\n'
    _write(sc / 'Dialogues.ecf', nouveau)
    # textes de dialogue -> cles localisees (Dialogues.csv porte les
    # colonnes FR/EN/DE/RU ; les {expr} du jeu sont evalues apres) ;
    # passe sur TOUT le fichier : elle couvre aussi les cles posees par
    # une regen precedente et les textes statiques des traders
    from core import dialogues_i18n
    dialogues_i18n.fichier(sc / 'Dialogues.ecf', sc / 'Dialogues.csv')


def _merge_loc_apps(loc_text: str) -> str:
    """Reecrit les libelles des blocs atelier, idempotent. Purge limitee
    aux cles de LOCS_ATELIER et a SON commentaire de section : ceux du
    commerce survivent."""
    propres = {k for k, _en, _fr in LOCS_ATELIER}
    kept = [ln for ln in loc_text.rstrip('\n').splitlines()
            if ln.split(',')[0].strip('"') not in propres
            and not ln.strip().startswith('# ===== Console atelier')]
    kept += ['', '# ===== Console atelier Frontier-FR =====']
    kept += [_csv_row(k, en, fr, *LOCS_DE_RU.get(k, ('', '')))
             for k, en, fr in LOCS_ATELIER]
    return '\n'.join(kept) + '\n'


def regen_apps(scenario_root: str | Path) -> dict:
    root = Path(scenario_root)
    # bloc APPS = modele du bundle modelsFrontier + TechTreeNames Frontier :
    # hors Frontier-FR, l'ecriture casserait l'UI du constructeur (03/12).
    from core.console_traders import frontier_bundle_ok
    if not frontier_bundle_ok(root):
        raise RuntimeError(
            "bundle modelsFrontier absent : les consoles APPS Frontier ne "
            "sont pas disponibles dans ce scenario")
    sc = root / 'Content' / 'Configuration'
    items_txt = _read(sc / 'ItemsConfig.ecf')
    blocks_txt = _read(sc / 'BlocksConfig.ecf')
    tpl_txt = _read(sc / 'Templates.ecf')
    info = _catalogue(items_txt, blocks_txt,
                      _read(sc / 'TraderNPCConfig.ecf'))
    # tables lues AVANT _merge_blocks : les blocs/recettes de la console
    # n'ont pas de template, les ajouter ne changerait rien au demontage.
    decon = _decon_tables(items_txt, blocks_txt, tpl_txt)
    blocks_new, blk_added = _merge_blocks(blocks_txt)
    _write(sc / 'BlocksConfig.ecf', blocks_new)
    tpl_new, tpl_added = _merge_templates(tpl_txt)
    _write(sc / 'Templates.ecf', tpl_new)
    _write_dialogues(sc, info, decon)
    par_cat: dict = {}
    for val in info.values():
        code = val.split('|', 1)[0]
        if int(code) >= 0:
            par_cat[CATS[int(code)]] = par_cat.get(CATS[int(code)], 0) + 1
    aide = root / 'SharedData' / AIDE_FILE
    aide.parent.mkdir(parents=True, exist_ok=True)
    aide.write_text(_aide_html(par_cat), encoding='utf-8')
    # une page par langue traduite (la barre en haut de chaque page les lie)
    from core import aide_i18n
    for lg in aide_i18n.dispo():
        (aide.parent / f'Console_Aide_{lg}.html').write_text(
            _aide_html(par_cat, lg), encoding='utf-8')
    loc = root / 'Extras' / 'Localization.csv'
    loc.parent.mkdir(parents=True, exist_ok=True)
    _write(loc, _merge_loc_apps(
        loc.read_text(encoding='utf-8-sig') if loc.is_file() else ''))
    return {'apps_items': len(info), 'apps_routes': len(info),
            'apps_block': blk_added, 'apps_template': tpl_added,
            'decon_recettes': decon['n_recettes'],
            'decon_pickups': decon['n_pickups']}