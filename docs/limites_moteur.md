# Limites du moteur Empyrion — référentiel

Toutes les valeurs ci-dessous sont **vérifiées contre le chargement réel du jeu**
(v1.19.6, build 5188) et contre les fichiers de configuration vanilla officiels
(`Content/Configuration/`). Ce fichier est le référentiel à respecter pour toute
création ou modification de scénario.

## Identifiants de blocs (BlocksConfig.ecf)

| Limite | Valeur | Preuve |
|---|---|---|
| Id explicite max | **2047** | message de chargement : « Not allowed to assign a block id >= 2048 in BlocksConfig.ecf (…). Please leave the 'Id:' out! » — le bloc est rejeté (Id mis à -1) |
| Blocs TERRAIN | **0 à 255 réservés** | header officiel BlocksConfig : « Terrain blocks are stored for id=0 to id=255. Do NOT use other blocks there! » |
| Blocs par nom seul | **plage 2048 → 8192** (6144 emplacements) | code du chargeur 5188 : `CopySolution(2048, 8192, …)` dimensionne la table ; vérifié au chargement réel : 4177 blocs sans `Id:` (total > 4096) → READY, aucun « out of range ». Le commentaire du header officiel (« 2048 de plus → 4096 total ») est OBSOLÈTE |
| Encodage interne des Ids | jusqu'à **8191** (3 plages de 2048 marquées par drapeaux ≥2048 / ≥4096) | code de chargement (getter/setter d'Id compressé) |
| Doublon de nom | « Block X is overridden » : la 2ᵉ déclaration remplace la 1ʳᵉ (avertissement, pas un refus) | chargement réel |

À noter : un bloc vanilla commenté (`# Block Id: 2048`) montre que même le
contenu officiel respecte la barrière des 2048 pour les Id explicites.
Un bloc sans `Id:` dont le nom est absent du mapping de la sauvegarde déclenche
l'erreur FATALE « No block id mapping found for block X » (code du chargeur).

## Identifiants d'objets (ItemsConfig.ecf)

| Limite | Valeur | Preuve |
|---|---|---|
| Plage d'Id recommandée | **0 à 2047** | encodage interne des Ids sur 11 bits (masque 0x7FF) ; l'éditeur refuse un `Id >= 2048` dans ItemsConfig (vérifié en chargement réel) |
| Id vanilla max | 1444 (le contenu officiel laisse ~600 Id libres) | ItemsConfig vanilla |
| Items sans stack déclarée | pile par défaut **999** | code de chargement : absent de `StackSize` → 999 |

## Piles et objets

| Limite | Valeur | Preuve |
|---|---|---|
| `StackSize` vanilla | de 1 à 50 000 | ItemsConfig vanilla |
| Durée de vie d'un objet jeté | 200 s par défaut (`LifetimeOnDrop`) | header officiel ItemsConfig |
| Armures : boosters `SlotItems` | **15 entrées max** | header officiel ItemsConfig |
| Perceuses/forages : rayon | **≤ 5** | message du code : « Driller id={0}: Radius must be less or equal 5 » |

## Arbre technologique

| Limite | Valeur | Preuve |
|---|---|---|
| Chaîne `TechTreeParent` | **5 niveaux max** (exception « TechTree recursion error » au-delà) | code de chargement |
| Niveaux de déverrouillage | 9 paliers : 1 / 3 / 5 / 7 / 10 / 12 / 15 / 20 / 25 (`UnlockLevel` vanilla ≤ 25) | ItemsConfig + BlocksConfig vanilla |
| En-têtes de niveau affichés (F3) | **9 par catégorie** ; au-delà, les derniers en-têtes ne sont pas dessinés (les nœuds restent placés dans la grille, sans libellé) | vecu 04/12 : CV Frontier à 11 niveaux distincts (8 et 11 hors échelle) → colonnes 20/25 sans en-tête, arbre cru « limité à 15 » ; en créatif (vanilla, 9 niveaux) les 20/25 s'affichent |
| `UnlockCost` vanilla | jusqu'à 86 | configs vanilla |
| Continuité des voies | le jeu signale « Item unlock level of higher tier <= lower tier: X » quand un enfant a un niveau inférieur ou égal à son parent | message de chargement |

Regle : rester a **9 niveaux distincts maximum par categorie**, en
s'alignant sur l'echelle du jeu. Les niveaux hors echelle (8, 11, 17...)
consomment un en-tete et peuvent tronquer les derniers (vecu 04/12 :
`UnlockLevel` 8 et 11 dans CV/Base/Hover, 17 dans SV, remappes sur
7/10/12/15/20/25 en preservant enfant > parent). Controle prelaunch :
`scan_tech_tree_headers`.

## Blueprints (fabriqués et POI)

| Limite | Valeur | Preuve |
|---|---|---|
| `MaxCount` par bloc | chaque bloc peut limiter son nombre par blueprint (ex : réacteur de warp, noyau) ; sans le champ, pas de limite | code de chargement + BlocksConfig vanilla |
| `ForceMaxCount` | force la limite même si le niveau de difficulté la désactive | header officiel BlocksConfig |
| Groupes de blocs (BlockGroups) | `MaxCount` obligatoire sur chaque groupe : « Property 'MaxCount' missing in BlockGroups » | message de chargement |
| Dépassement | « Prefab uses too many of these blocks: » liste blocs interdits ou excédentaires au chargement d'un POI | messages de chargement |

## Galaxie (GalaxyConfig.ecf)

| Limite | Valeur | Preuve |
|---|---|---|
| Régions stellaires | `Child StarRegion_1` à `StarRegion_99` (99 max) | header officiel GalaxyConfig |
| Territoires | `Child Territory_1` à `Territory_20` (20 max) ; 1-10 factions `Other_` par territoire | header officiel GalaxyConfig |
| Modèles de soleils | liste fermée : SunBlueGiant, SunWhiteDwarf, SunYellowWhite, SunYellow, SunRedGiant, SunRedDwarf, SunNeutron, BlackHole ; seule la liste des classes est personnalisable, pas les modèles | header officiel GalaxyConfig |
| Étoiles doubles | `CompanionStarClass:` ajoutée à une définition StarClass ; 2ᵉ étoile décorative | header officiel GalaxyConfig |

## Divers

| Limite | Valeur | Preuve |
|---|---|---|
| **Référence ECF inexistante** | tout nom cité (`Material`, `AmmoType`, `Sfx*`, `Pfx*`) doit exister dans les configs du **scénario** — pas seulement dans la vanille. Un `Material` inconnu lève `System.Exception: Material 'x' not found in item 'N'` pendant `ConfigFile.load`, le playfield est abandonné (`NullReferenceException` dans `DeployPciture`) et le **jeu crashe**. Vécu 12/11 avec `Material: metalweapon` (vanille) importé dans RE2-FR, qui ne déclare plus ce matériau : corriger en `Device` (celui des `TurretMS*Weapon` du scénario). | log client 22:34, `GroupTree.TestDevice` → `EcfFile.ParseLines` |
| **Importer un item de la vanille** | vérifier dans le scénario : `Material`, `AmmoType`, `Meshfile` (`@models/...`), `Sfx*` ; ids libres (RE2 vit jusqu'à 2010) ; le nom n'a pas été réassigné (`RocketLauncherMSWeapon` occupait l'id 110, repris par `CannonCVT1Weapon`) | ItemsConfig RE2-FR |

| Limite | Valeur | Preuve |
|---|---|---|
| PrixEquipage/défense BA | « BA Defense: Scenario price exceeds max price, the price will be reduced » : les prix de scénario sont plafonnés à l'import | message de chargement |
| Placer un bloc | `AllowPlacingAt: "Base,MS,SS,GV,Terrain"` | header officiel BlocksConfig |
| Explosions | types 1-9 (listés dans le header BlocksConfig) | header officiel BlocksConfig |
| Masse affichée | blocs de coque : ×0.125 en petite grille (HV/SV), ×8 en grande grille (BA/CV) | header officiel BlocksConfig |
| Chargement des configs | blocs → items → matériaux ; un fichier `BlocksConfig.ecf` de scénario REMPLACE entièrement celui de la base (les entrées manquantes font perdre les blocs aux POIs qui les référencent) | messages de chargement |

## Plafonds non déterminés (à documenter plus tard)

- Nombre max de playfields, de secteurs et de systèmes : aucune borne explicite
  ; les scénarios de la communauté en
  comptent des milliers (RE2-ATL-PRO : 1615 playfields chargés, vérifié).
- Coordonnées des secteurs : plage utile observée ±1000 dans les scénarios
  existants, sans borne explicite.
- Taille maximale d'une structure éditable : non rencontrée dans le code de
  chargement (limite éventuellement côté éditeur de blueprint, pas au
  chargement de scénario).

## WRN du log client sans action (verifies 29-30/10/2026)

- « Too many templates (in group?) — describing/updating only the first 15 » :
  garde-fou d'affichage du constructeur — quand un ingredient est utilise
  dans plus de 15 recettes, seules les 15 premieres sont decrites/mises a
  jour dans l'UI. Present aussi sur RE2 beta (SteelPlate y est dans 241
  recettes) ; amplifie sur ATL par le nombre de recettes autogenerees
  (4477 sorties de templates vs 953 chez RE2). Aucun groupe de sortie ne
  depasse 15 ; rien a corriger dans les fichiers.
- « PDA: Missing Name parameter in action 'CAA_PoiDiscovered_T:-_N:...' » :
  evaluation des chapitres tutoriels herites de RE2 (Visibility: Never,
  eden_pda_*) dont les activations PoiDiscovered ciblent des POI absents
  du playfield visite. Sans effet de jeu (la popup ne part simplement
  pas). Correctif applique le 30/10 : GuidingDistance: -1 (idiome
  vanilla) ajoute aux 3 activations sans guidage (Eden_AsteroidIceT3,
  Eden_AsteroidRichT1, Eden_HarvestVoidiumT1) + synchro production —
  a confirmer par le prochain log ; sinon rester sans action.
- « Item unlock level of higher tier <= lower tier: FieldRepairStation » :
  incoherence d'UnlockLevel heritee de la base, sans effet de jeu
  (l'item reste craftable) ; connue, non corrigee volontairement.
- « IdMapping: no name for id ARE_... » : blocs du mod ARE dans un prefab
  RE2 (POISeigeBrakerMK1RE) — non corrigeable hors retrait du prefab.


---
*Vérifié sur Empyrion v1.19.6 (build 5188), octobre 2026. Règles formulées
d'après le chargement réel du jeu et les fichiers de configuration officiels
livrés avec celui-ci.*

## Controle avant lancement (obligatoire apres toute edition ECF)

`python tools/ecf_lint.py <scenario>/Content/Configuration` → **0 erreur** avant
de lancer le jeu. Deux crashs vecus le 12/11 venaient de la :
`Material` inconnu du scenario (`metalweapon`, materiau vanille) et blocs
`+LootGroup` ecrits dans `Containers.ecf` (ce fichier n'admet que
`Container`). Dans les deux cas : `Exception`/`IndexOutOfRangeException` dans
`EcfFile.ParseLines`, playfield abandonne, `NullReferenceException` dans
`DeployPciture`, **crash** — et le parseur Python du projet ne voit rien.

Accolade desequilibree hors des trois gros fichiers (`Templates`,
`BlocksConfig`, `ItemsConfig`, deja couverts par `_check_brace_depth`) :
un `}` orphelin logue « ECF config Element contains an unexpected '}' in
line N -- ECF reading stopped » puis « Config file X missing » — le
fichier entier est ignore (vecu 04/12, `BAIConfig.ecf`). `scan_ecf_braces`
(prelaunch) le detecte : **erreur** pour une fermante en trop,
**avertissement** pour un bloc laisse ouvert en fin de fichier (le moteur
le referme a l'EOF, donc tolere aujourd'hui).

## Bilan avant lancement : les avertissements, classés (12/11/2026)

`python tools/prelaunch_check.py <scenario> --all` → **0 erreur**, 71
avertissements en dev (72 en prod : +1 départ non validé). Parti de 166.

| # | Famille | Avant | Après | Reste | Pourquoi |
|---|---|---|---|---|---|
| A | `spawn` W311 (zones inertes) | 70 | 70 | 70 | **Neutralisation ANNULÉE** : commenter les items orphelins a avalé des en-têtes `SpawnZones:` dans 19 playfields -> « Property 'BiomesExcluded' not found on type 'SpawnRateZoneData' » + playfield refusé + **crash au chargement des planètes**. Fichiers restaurés depuis backup. Contrôle ajouté (`scan_spawnzone_schema`). À reprendre via l'éditeur de playfields, en supprimant le bloc (jamais en commentant une ligne d'en-tête). |
| B | `playfields` Compound | 37 | 0 | 0 | 5 sous-descripteurs `IsCompoundSubDesc` recopiés depuis un playfield sain (3 fichiers), `CompoundZiraxSentryT1` retiré des 2 `TestOrbit*` (aucune déclaration nulle part). |
| C | `prefabs` IdMapping | 30 | 30 | 30 | 139 noms manquants : 32 décoratifs **substitués** (1 580 prefabs, 5 707 mappings, cellules intactes) ; restent 107 blocs **fonctionnels** (boucliers, CPU, téléporteurs, minerais, leurres) : les substituer changerait le jeu, et 134 n'ont aucune définition source (94 mod externe, 44 DLC). |
| D | `poi_groups` | 15 | 12 | 12 | 3 groupes pointés vers un prefab existant (`R2TraderAuxT2`→`EPH_R2TraderAuxT1`, `CivilSettlementO2`→`BA_CivilSettlementO`, `R2KrielDroneBase`→`Eden_BA_KrielDroneBase`). Les 12 autres n'ont **aucun prefab nulle part** (ni scénario, ni quarantaine, ni vanille). |
| E | `values` | 5 | 0 | 0 | `IsScavenger: True` → `100` (forme numérique, la seule utilisée par la vanille). |
| F | `dialogues` | 7 | 0 | 0 | 3 cibles corrigées (`Eden_Telepad_Deny`, `Eden_PurgStartPod2_Log3`, `Eden_ExpeditionGeneral_Deny`) + 4 états écrits pour le marchand de colis (`Eden_MissionSmugglerNPCGive/Take_Greet|Deny`) avec 6 lignes de localisation EN/FR. |
| G | `engine` (arbre techno) | 2 | 1 | 1 | `ContainerAmmoSmall` remis au niveau 3 ; `FieldRepairStation` reste (incohérence vanilla assumée). |

Reste **71 avertissements**, dont **65 réellement corrigeables** (28 A + 30 C +
12 D moins recouvrements) mais tous bloqués par la même cause : des sources
absentes (DLC/mod) ou une chirurgie qui demande l'éditeur de playfields.

## Materiau d'entite inexistant : silencieux, et la resistance aux degats tombe au defaut

- **Symptome** : une creature encaisse (ou non) comme les autres, sans que son
  `Material:` ne corresponde a quoi que ce soit. Aucune ligne au log du client.
- **Cause** : `EClassConfig.ecf` accepte n'importe quelle chaine dans
  `Material:`. Si le nom n'est declare nulle part dans le `MaterialConfig.ecf`
  du scenario, le moteur ne trouve aucune definition et retombe sur un
  comportement par defaut. La vanille n'utilise que **2** materiaux dans son
  EClassConfig, tous declares.
- **Cas vecu (12/11)** : 131 entites de RE2-FR portaient 9 materiaux absents
  des 49 du scenario (`Mechanical`, `CreatureHard`, `CreatureSoft`,
  `DronePlanet`, `DroneSpace`, `HumanHard`, `HumanSoft`, `Ore`, `Player`).
  Consequence concrete : la correction v1.20 « les shotguns font a nouveau des
  degats contre les Turret Robots / Mechanoids / Androids » passe par le
  materiau de ces 3 entites — elle ne nous atteint pas, nos versions portant
  `Mechanical`.
- **Correctif** : declarer les materiaux dans `MaterialConfig.ecf` (copie d'une
  definition existante : `damage_category`, `surface_category`,
  `particle_category`, `stepsound`), ou pointer une entite sur un materiau
  declare (`metal`).
- **Applique le 12/11** : `metal` et `metalhard` copies tels quels de la base
  dans notre `MaterialConfig` (nos 49 materiaux ne les contenaient pas), puis
  report des 131 entites — `Mechanical`/`DronePlanet`/`DroneSpace`/
  `CreatureSoft` -> `metal`, `CreatureHard` -> `metalhard`,
  `HumanHard`/`HumanSoft`/`Player` -> `Human`, `Ore` -> `stone`. Bilan apres :
  111 avertissements (le notre a disparu), 0 erreur. Sauvegarde :
  `C:/Dev/_backup_prefabs_color/2026-11-12_materiaux/`.
- **Controle** : `scan_entity_materials` (`core/config_hygiene.py`) ->
  avertissement au bilan avant lancement, un par famille de materiaux.

## NRE a la creation de partie : deux playfields SPATIAUX dans un meme secteur

- **Symptome** : creation de partie impossible. Log client, sans aucun message
  prealable dans certains cas :
  `NullReferenceException at PackageSite.IncreaseStub <- FindDisk`.
- **Cause (prouvee par bissection, 13/11)** : un secteur ne peut porter
  QU'UN playfield spatial (corpus vanille : 0 secteur sur 360 en a deux). La
  reintegration des orphelins avait ajoute `Lava_Orbit` et
  `LavaCollided2_Orbit` dans un secteur qui avait deja son orbite -> le
  moteur cree un POI sans donnees de playfield et casse la creation de
  partie. **Systematique** ; le point d'apparition dans le log varie avec la
  graine, ce qui a fait perdre quatre essais (les `No BP group` et les
  `RadialInfo` observes n'etaient que des voisins d'ordre d'instanciation).
- **Preuve** : vanille + 4 secteurs ajoutes (aucun secteur double) = demarre ;
  vanille + le seul bloc fautif = crash ; vanille + ces 103 ajouts avec les
  doublons repares (9 playfields spatiaux deplaces dans leur propre secteur)
  = a valider en jeu.
- **Correctif** : `_host_sectors` (`core/playfield_reintegrate.py`) ecarte
  desormais un secteur hote qui porte deja un playfield spatial ; a defaut
  d'hote libre, l'orbite prend son propre secteur.
- **Controle** : `scan_sector_double_space` (`core/config_hygiene.py`) ->
  avertissement au bilan. Mesure : vanille 0, Frontier-FR 0 apres
  reparation, RE2-FR 23 (`SpaceWarpTargetFixed` + orbite, se lance) d'ou un
  avertissement et non une erreur.

## Cle `GroupName:` orpheline dans un `space_dynamic.yaml`

- **Symptome** : meme NRE, precede de `Blueprint group 'X' not found or
  empty!`.
- **Cause** : bloc de POI a moitie commente (`- Type:` en commentaire,
  `GroupName:` reste actif) -> POI sans type ni prefab. Vecu :
  `SpaceTradingStationStarter` / `JunkYardSpace`.
- **Correctif** : commenter la cle (fait, `.bak_20261114`).
- **Controle** : `scan_space_poi_groups` (erreur au bilan ; vanille 2 cas,
  RE2-FR 0).

## Reintegration de playfields orphelins : playfields poses dans les secteurs de warp

- **Symptome** : aucun crash isole a ce jour ; composition hors corpus.
- **Cause** : `_host_sectors` (`core/playfield_reintegrate.py`) acceptait un
  secteur `SpaceWarpTarget` comme hote pour une lune ou une orbite. Le corpus
  vanilla n'y met **qu'une** entree (0 secteur sur 360), la reintegration en
  a compose 26 (lune/orbite au meme offset que la porte).
- **Correctif** : un secteur contenant un `SpaceWarpTarget` n'est plus jamais
  hote ; un playfield d'instance (`Instance:`) n'est plus propose du tout.
  **Non prouve** comme cause de crash (RE2-FR porte 59 compositions analogues
  et se lance) : garde par prudence, pas par certitude.
- **Controle** : `scan_sector_composition` (`core/config_hygiene.py`) ->
  avertissement au bilan avant lancement.

## `Sectors.yaml` sans en-tete : le jeu refuse de lancer (crash a la selection)

- **Symptome** : le scenario ne se charge meme pas ; dans le log client,
  `YamlDotNet ... Property 'Name' not found on type
  ...StubTreeRegistryCollection` puis `No sectors specified`.
- **Cause** : le fichier a perdu ses premieres lignes (`GalaxyMode:`,
  `Sectors: []`, `SolarSystems:`). Le YAML reste valide — c'est une
  propriete attendue qui manque a la deserialisation. Vecu 13/11 : une
  reecriture automatique du fichier (reconstruction systeme par systeme)
  avait laisse le fichier commencer directement sur `  - Name: Ellyon`.
- **Correctif** : restaurer l'en-tete (7 lignes de la vanille).
- **Controle** : `scan_sectors_header` (`core/config_hygiene.py`) -> erreur.
  `yamlcheck` ne le voit PAS (YAML valide) : c'est bien un controle a part.


## Systeme avec soleil sans secteur SpaceWarpTarget : crash au warp (obligation de quitter)

- **Symptome** : le jeu se lance, la partie demarre ; au warp VERS le
  systeme, `Loading playfield '<Systeme> [Sun Right]'`,
  `-ERR- Sector for playfield '<Systeme> [Sun Right]' not found`,
  `DirectoryNotFoundException` sur le playfield_debug.yaml inexistant, puis
  `ArgumentNullException: Value cannot be null. Parameter name: key` en
  boucle a chaque frame (1520x) — le client est bloque, il faut quitter.
- **Cause** : les systemes au format EVO ont chacun 6 secteurs d'arrivee
  autour du soleil (`<Systeme> [Sun Right/Left/Top/Bottom/Front/Back]`,
  playfield type `SpaceWarpTarget`) : le routeur warp vise ces secteurs
  comme porte d'entree du systeme. Un systeme cree par conversion du
  format legacy (scenarios officiels anciens : liste plate `Sectors:`,
  warp direct entre orbites par listes `Allow`) n'en a pas — vecu 15/11
  avec l'integration de Shadows of Starlight dans Frontier-FR.
- **Correctif** : ajouter les 6 secteurs SpaceWarpTarget autour du soleil
  (coordonnees `[4,0,0]` / `[-4,0,0]` / `[0,4,0]` / `[0,-4,0]` /
  `[0,0,4]` / `[0,0,-4]`, `SectorMapType: None`, playfield type
  `SpaceWarpTarget` — dossier present en vanille). Exception legitime : les
  systemes d'instance (marque `# INSTANCE`, atteints par teleport PDA).
- **Controle** : `scan_sun_warp_targets` (`core/config_hygiene.py`) ->
  erreur au bilan avant lancement (exclut les systemes d'instance et le
  style flow ancien). Tests : `test_system_without_warp_targets_is_an_error`,
  `test_system_with_warp_targets_and_instance_are_clean`.

## Cle `Probability` dans les POIs d'un playfield_static : scenario impossible a selectionner

- **Symptome** : crash/erreur des l'ajout du scenario dans le menu (avant
  la creation de partie) ; log client : `YamlDotNet ... Property
  'Probability' not found on type 'PoiData+RandomPoiData'` puis `Issue
  with deserializing playfield data!` + `NullReferenceException`.
- **Cause** : `Probability` n'existe pas sur PoiData.RandomPoiData ni
  FixedPoiData (deobfusque 1.20.1 PoiData.cs : seul `SpaceDefenseProbability`
  existe). La vanille n'a AUCUN `Probability` dans ses playfield_static.yaml
  (verifie : 0) — les POIs statiques spawneront toujours sans cette cle.
  Les POIs SPATIAUX (`space_dynamic.yaml`, autre classe de donnees) l'admettent
  — d'ou la confusion possible. Vecu 15/11 : 96 statics avec des POIs ajoutes
  portant `Probability: 1` (les POIs legacy `playfield.yaml` sont couverts par
  `scan_poi_keys` qui flaggait deja cette cle).
- **Correctif** : supprimer les lignes `Probability:` des sections POIs des
  playfield_static.yaml (garantir la presence par `CountMinMax: [n,n]`).
- **Controle** : `scan_static_probability` (`core/config_hygiene.py`) ->
  erreur. Tests : `test_static_probability_is_an_error`,
  `test_static_without_probability_is_clean`.

## Variable C# non declaree dans une fonction dialogue generee : etat non compilable + spam « Cannot process 'DialogOption' »
- **Symptome** : le bouton de vente du container « VENTE » ne vend rien,
  aucun message d'erreur en jeu ; le log client se remplit de
  `error CS0103: The name 'vendus' does not exist in the current context`
  + `Error compiling dialogue logic in state 'Frontier_TraderHub2'`, puis
  324 `Cannot process 'DialogOption' event for action 'CAA_DialogOption_...'`
  (evenements PDA en attente rejetes tant que le script est casse).
- **Cause** : la fonction C# generee (`Functions:` d'un noeud Dialogue)
  incrementait `vendus` et `total` sans les declarer. Le compilateur
  dialogue du jeu rejette l'etat ENTIer : non seulement la fonction est
  morte, mais tout evenement DialogOption en attente du PDA est rejete en
  boucle. Aucun retour au joueur.
- **Correctif** : declarer les compteurs au debut de la fonction generee
  (`int vendus = 0;` / `int total = 0;`, un statement par ligne `<nl>`)
  dans `core/console_traders.py`, regenerer (mode fusion) et deployer prod.
- **Controle** : `scan_dialogue_vars` (`core/config_hygiene.py`) -> erreur
  (toute variable auto-referencee `X = X ...` doit etre declaree dans le
  bloc `Functions:` ou en `Variable_N:` du noeud). Test :
  `test_dialogue_var_undeclared_is_an_error`.

## Items d'un scenario : ids d'inventaire remappes +8192 au runtime
- **Symptome** : un matching par Id entre `GetContent()`/inventaire et les
  ids de l'ItemsConfig du scenario ne matche jamais (vente container :
  201 prix connus, 0 stack vendu). Traces : stack id=8416 pour
  IronIngot declare Id: 224 (ecart +8192 constant sur 4 stacks).
- **Cause** : le moteur remappe les ids d'inventaire des items declares
  dans l'ItemsConfig d'un scenario : id runtime = id config + 8192. Meme
  les ids vanille redeclares (IronIngot 224) sont remappes. Verifie en jeu
  16/11 (4/4 stacks, log 5232).
- **Correctif** : dans le C# genere, lookup double
  `TryGetValue(item.id, out p) || TryGetValue(item.id - 8192, out p)`
  avec `int p;` declare avant (`out int p` deux fois dans le meme if =
  CS0136). Les acces par NOM (AddItem/RemoveItem) ne sont pas concernes.
- **Controle** : pas de scan possible (comportement moteur, pas de donnee
  fautive) — le lookup double est dans le generateur
  (`core/console_traders.py`, Frontier_VendreContainer) ; fiche cerveau
  `items-scenario-ids-runtime-plus-8192`.

## Transfert d'items par (id, quantite) : le `meta` de pile est perdu
- **Symptome** : deplacer des stacks entre containers avec
  `IContainer.AddItems(int type, int count)` / `RemoveItems` — la
  signature n'a AUCUN parametre meta : la pile arrive avec meta = 0.
- **Cause** : `AddItems` fabrique une pile neuve a partir de (id, qte) ;
  seul `SetContent(List<ItemStack>)` transporte des piles completes
  (type `ItemStack` efface par la deobfuscation : champs non listables).
- **Ce que ce n'est PAS** : le tier/rarete d'une arme (T1, T2, Epic...)
  n'est pas un meta — ce sont des ITEMS DISTINCTS (ids distincts :
  RocketLauncherT2 = 33, RocketLauncherEpic = 34), donc le tier SUIT
  l'id et survit au transfert. Verifie sur Frontier-FR : aucun champ
  Quality/Meta dans l'ItemsConfig, et les dialogues vanille n'utilisent
  `meta` que pour `Token` (jetons, variantes). `Token` (Id 1305, ni
  Category ni Ref) n'est pas route par le tri.
- **Decision 16/11** : router les armes est donc sans risque de tier ;
  le seul item a meta du scenario (Token) reste hors routes. Si un item
  a variantes devait entrer dans le tri, passer par `SetContent`
  (piles completes) avec relecture de verification.
- **Controle** : pas de scan possible (comportement moteur) ; a
  revalider en jeu si un item a meta entre dans le tri.

## CallLater : les variables de dialogue (AddToGlobalPfVar) echouent hors etat
- **Symptome** : une fonction dialogue relancee par `CallLater(f, delai)`
  s'execute bien (les traces sortent, l'ecran se met a jour) mais toute
  ecriture de variable de dialogue echoue :
  `SQLiteException ... NOT NULL constraint failed: DialogueVars.state`,
  avec `1=Frontier_Lcd_Idx`, `3=` (state vide). L'effet visible : la
  valeur ne progresse pas (ecran bloque en page 1, log repete).
- **Cause** : `CallLater` execute le callback HORS de tout etat de
  dialogue ; le compilateur n'a pas de `state` courant a passer a
  l'INSERT dans `DialogueVars`, et la colonne est NOT NULL. Les acces a
  la structure (GetAllCustomDeviceNames, GetDevice, SetText) restent
  valides — seule la base de variables casse.
- **Correctif** : pour l'etat ephemeres d'une boucle d'animation, utiliser
  des champs `static` de la classe generee (`static int Frontier_Idx`)
  au lieu de `AddToGlobalVar`/`AddToGlobalPfVar`. Les vars de dialogue
  restent bonnes pour la persistance (prefixe de tri), lues et ecrites
  depuis un etat.
- **Controle** : `tests/test_console_apps.py` verifie l'absence de
  `GlobalPfVar` dans l'arbre genere et la presence des champs `static`.
  Vecu 16/11 (log 185524).
- **2e forme (vecu 18/11)** : `Frontier_Approvisionner` commencait par
  `AddToGlobalVar('Frontier_Tri_Pref', '')` — la meme API echoue hors
  etat : la fonction mourait a sa PREMIERE ligne, donc l'appro
  automatique (CallLater 5 min) ne faisait jamais rien, en silence
  (seule la premiere passe, lancee depuis l'option, marchait). Correctif :
  lire le miroir `static string Frontier_Pref`, charge a l'entree du hub
  par `Frontier_ChargePref()` (`Execute:` du state). Regle generale : TOUT
  code atteignable depuis un CallLater doit eviter les API d'etat.

## Parseur ECF : `Name: (\w+)` casse les noms a point et avale les commentaires
- **Symptome** : des items restent sans nom dans l'interface (id seul) et
  disparaissent silencieusement du catalogue des traders ; un item comme
  `5.8mmBullet` (ou `12.7mmBullet`, `8.3mmBullet`) n'est jamais reconnu.
- **Cause** : dans une declaration `{ +Item Id: 54, Name: 5.8mmBullet,
  Ref: 50Caliber`, un motif `(\w+)` s'arrete au point et capture `5` ;
  l'item est alors inconnu du mapping (donc non classe, non nomme, non
  vendu). Symetriquement, `Name: AssaultRifle    # T1` livre le nom suivi
  du commentaire si le motif l'accepte tel quel.
- **Correctif** : motif commun `ITEM_NAME = r'([^\s,#]+)'`
  (`core/console_traders.py`, importe par `core/console_apps.py`) : coupe
  a l'espace, a la virgule et au commentaire, garde les points.
- **Controle** : `test_noms_a_point_et_commentaires`
  (`tests/test_console_apps.py`). Vecu 17/11 : +532 noeuds de dialogue
  traders recuperes, `skipped` 100 -> 68.

## Chemins d'assets dans un dialogue : %SHARED_DATA% est le seul relatif au scenario
- **Symptome** : une page HTML (ou une image) livree avec le scenario ne
  s'affiche pas dans le panneau `OpenHtmlWindow` ; en Workshop elle est
  absente chez les joueurs.
- **Cause** : `%CONTENT_DIR%` pointe le dossier `Content` du **jeu**
  (verifie : `Content/Extras/Assets/Akua_7.jpg` existe la-bas, pas dans
  le scenario), donc tout ce qu'on y met n'est PAS livre avec le
  scenario. `%SHARED_DATA%` pointe `<scenario>/SharedData` (usage de
  RE2-FR pour ses images).
- **Correctif** : placer les assets du scenario dans
  `Content/Scenarios/<nom>/SharedData/` et les referencer par
  `%SHARED_DATA%/fichier.html`. `core.console_apps.regen_apps` y genere
  `Console_Aide.html`, ouvert par l'option AIDE de la console.
- **Controle** : `test_aide_html_generee` verifie le fichier, la presence
  de `%SHARED_DATA%` dans le dialogue et l'absence d'asset externe.

## Functions: ne contient que des DECLARATIONS ; declencheur = Execute:
- **Symptome** : un Functions portant un APPEL nu (`OpenHtmlWindow(...)`)
  casse la compilation de TOUTE la classe de l'arbre : `CS1520 Method must
  have a return type` + `CS0501 'Dialogue<Arbre>(?, ?, ?, ?, ?, ?)' must
  declare a body` — console vide a l'ouverture, figage au F (le moteur
  recompile en boucle : « trying to compile again »). Vecu 17/11 (log
  034353).
- **Cause** : les valeurs Functions sont emises telles quelles au niveau
  CLASSE : elles doivent declarer des membres (`void F() { ... }`). Un
  appel doit etre declare en fonction puis declenche par le champ
  `Execute:` du state (code lance a l'ENTREE du state — usage vanilla :
  DF_Campaign_Helper).
- **Correctif** : `Functions: "void F() {<nl>  Appel(...);<nl>}"` +
  `Execute: "F();"`.
- **Controle** : `scan_dialogue_functions` -> erreur prelaunch (bare_call).

## Dictionary C# : un bloc et un item peuvent partager le meme numero d'id
- **Symptome** : `ArgumentException: An item with the same key has already
  been added. Key: 600` a l'execution de Frontier_VendreContainer — la
  vente du container ne fait rien (l'exception tue la fonction).
- **Cause** : le dictionnaire des prix melange ids ItemsConfig et
  BlocksConfig : `600` existe des deux cotes -> l'initialiseur de
  Dictionary (semantique Add) refuse le doublon.
- **Correctif** : dedoublonner par id a la generation (meilleur prix
  conserve) ; pareil pour tout dictionnaire id->x issu des deux configs.
- **Controle** : `scan_dialogue_functions` (dup_key) -> erreur prelaunch.

## Litteraux char interdits dans le C# dialogue : apostrophes -> guillemets
- **Symptome** : `CS0019: Operator '<' cannot be applied to operands of
  type 'char' and 'string'` sur `ch < '0'`.
- **Cause** : le preprocesseur convertit TOUTES les apostrophes du champ
  en guillemets : `'0'` devient `"0"` (string). Les litteraux char
  n'existent donc pas dans le code dialogue.
- **Correctif** : comparer via une chaine (`"0123456789".IndexOf(ch) < 0`).

## Guillemet dans une valeur ECF : « ECF reading aborted », tout le reste est perdu
- **Symptome** : `ECF config line 23312 is malformed -- ECF reading
  aborted!` puis, en cascade, `Dialogue start state 'Frontier_AppAtelier'
  not found`, `'Frontier_TraderHub2' not found` : les consoles s'ouvrent
  VIDES, alors que les etats existent bien dans le fichier. Aucune erreur
  de compilation C# n'apparait (le parseur ECF n'est jamais alle si loin).
- **Cause** : la valeur `Functions: "..."` est delimitee par des
  guillemets ; y ecrire un guillemet (ex. `"0123456789"`) en ajoute deux
  et la ligne devient malformee. La lecture du fichier s'ARRETE la : tout
  ce qui suit (dont tous nos noeuds, places en fin de fichier) n'existe
  pas pour le jeu. Vecu 17/11 (log 045650) : un correctif C# (test de
  chiffres) ecrit avec des guillemets au lieu d'apostrophes.
- **Correctif** : dans une valeur ECF, toute chaine C# s'ecrit avec des
  APOSTROPHES (`'0123456789'`) — le preprocesseur les convertit en
  guillemets a la compilation. Regle a appliquer aux generateurs.
- **Controle** : `scan_dialogue_functions` (type `quotes`) -> erreur
  prelaunch si une ligne `Functions:` ne porte pas exactement 2
  guillemets. Test : `test_dialogue_functions_bare_call_et_dup_key`.

## Une option dont le noeud cible n'est pas charge est MASQUEE
- **Symptome** : une option ajoutee dans un menu n'apparait pas du tout
  en jeu, alors que la ligne `Option_N:` est bien dans le fichier.
- **Cause** : si le `OptionNext_N` pointe vers un etat inexistant (non
  charge, ou supprime), le moteur omet silencieusement l'option au lieu
  de l'afficher inerte. Vecu 17/11 : l'aide de la console commerce
  pointait vers un noeud place APRES la ligne qui cassait la lecture ECF.
- **Correctif** : verifier que les etats cibles existent apres toute
  regeneration (le prelaunch voit maintenant les lignes malformees, qui
  sont la cause habituelle).

## RemoveItems ne retire RIEN sur les containers de dialogue : utiliser SetContent
- **Symptome** : `AddItems` ajoute bien (l'objet apparait dans la
  destination) mais `RemoveItems(type, n)` ne retire rien, quel que soit
  l'id fourni (id, id-8192, id+8192) — duplication. Vecu 17/11 : tri des
  coffres `TRI` et vente du container `VENTE`, log `deplaces=0` alors que
  les destinations se remplissaient.
- **Cause** : `RemoveItems` boucle sur les slots et compare
  `slot.RemoveSymbol()` a l'entier fourni ; cette comparaison ne correspond
  pas a l'id expose par `GetContent()` sur ces containers, et l'echec est
  totalement silencieux (aucune exception, aucun retour d'erreur).
- **Correctif** : **ne pas utiliser RemoveItems**. `IContainer.SetContent`
  est deterministe : `GetContent()` renvoie des piles portant leur
  `slotIdx` ; on reconstruit la liste avec les quantites reduites (ou la
  pile omise si elle tombe a 0) et on la repasse a `SetContent`, qui
  reinstalle chaque pile dans son slot. Utilise par le tri,
  l'approvisionnement et la vente (`core/console_apps.py`,
  `core/console_traders.py`).
- **Controle** : les tests verifient la presence de
  `c.SetContent(neuf)` / `List<ItemStack>` et l'absence de retrait par
  `RemoveItems` dans les arbres generes.
- **MAJ 1.21** : `IContainer.SetContent` est REFUSE aux scripts de dialogue
  par la politique de securite du moteur — voir la section « 1.21 : ... » en
  fin de fichier. Utiliser `RemoveItems` avec l'id brut de la pile.

## (historique) RemoveItems n'est PAS symetrique de AddItems
- **Symptome** : un tri/vente « fonctionne » — les items apparaissent bien
  dans la destination ou le credit monte — mais ils restent AUSSI dans la
  source : **duplication**. Vecu 17/11 (tri des coffres TRI).
- **Cause** : `AddItems(int type, int count)` fabrique un item par type-id
  (`new OptionsSerializer(type)`), tandis que `RemoveItems(int itemType,
  int count)` boucle sur les piles et compare `pile.RemoveSymbol()` a
  l'entier fourni. Les deux ne designent pas le meme identifiant : l'id
  d'inventaire (runtime) differe de l'id de config (+8192). Le retrait ne
  trouve aucune pile, ne retire rien, et ne signale rien.
- **Correctif** : ne jamais supposer qu'un retrait a eu lieu. Utiliser un
  retrait MESURE (`Frontier_Retirer`) : compter avant, appeler
  `RemoveItems`, recompter, retenter avec `id - 8192` puis `id + 8192` si
  la quantite n'a pas baisse, et retourner le delta reel. Cote appelant,
  ne crediter/afficher que le delta, et **annuler l'ajout** en destination
  s'il est superieur au delta (sinon duplication).
- **Controle** : pas de scan possible (comportement moteur) ; helper present
  dans les deux arbres (atelier : tri + appro ; commerçants : vente du
  container) et verifie par les tests de generation.

## Menu de dialogue : la numerotation des options doit etre CONTIGUE
- **Symptome** : une option ajoutee ne s'affiche jamais en jeu, alors que
  la ligne `Option_N:` et son `OptionNext_N` sont bien presentes et que
  l'etat cible existe. Vecu 17/11 : le hub commercant numerotait 1, 2, 8
  (AIDE), 9 (Quitter) ; l'aide n'apparaissait pas.
- **Cause** : le moteur parcourt les options dans l'ordre et s'arrete au
  premier numero manquant — memes les options d'avant le trou restent
  affichees, ce qui masque la cause.
- **Correctif** : numeroter 1, 2, 3, ... sans trou (`console_traders`
  utilise un compteur `hub_opt`).

## Output de dialogue : interpolation C#, donc pas d'apostrophe dans {…}
- **Symptome** : les deux consoles s'ouvrent VIDES (aucun texte), log
  `CS1012: Too many characters in character literal` en rafale, puis
  `Error compiling dialogue logic in state 'Frontier_AppAtelier'`.
- **Cause** : chaque `Output:` est emis en `return $"<texte>";` (voir
  DialogueSystem : `stringBuilder4.Append("  return $\"" + ...)`), **sans**
  passer par la conversion apostrophe -> guillemet appliquee aux
  `Functions:` (parseCode). Ecrire une expression a apostrophes dans une
  interpolation, ex. `{AddToGlobalVar('X', 0)}`, forme un LITTERAL
  CARACTERE multi-caracteres -> CS1012, et l'arbre entier est perdu.
  Vecu 17/11.
- **Correctif** : ne mettre dans `{...}` que des valeurs simples (variable,
  propriete comme `Player.Credit`, ou APPEL DE FONCTION sans argument :
  `{Frontier_Dispo()}`). Toute chaine C# doit rester dans `Functions:`.
- **Controle** : `scan_dialogue_functions` (type `output_char`) -> erreur
  prelaunch si une interpolation d'Output contient une apostrophe.

## Boucle foreach : la variable d'iteration n'est pas modifiable (CS1654)
- **Symptome** : `CS1654: Cannot modify members of 'st' because it is a
  'foreach iteration variable'`, arbre mort.
- **Cause** : `foreach (var st in c.GetContent()) { st.count = ...; }` —
  en C#, l'element d'iteration est en lecture seule (struct copie).
- **Correctif** : copier d'abord (`var st = st0;`) puis modifier la copie
  et l'ajouter a la nouvelle liste. Vecu 17/11 dans le retrait par
  SetContent.

## Variable declaree deux fois dans un MEME arbre : CS0102, console vide
- **Symptome** : la console s'ouvre VIDE (aucun texte, aucune option),
  sans autre message en jeu ; log : `CS0102: The type
  'Dialogue<Arbre>' already contains a definition for '<Variable>'` puis
  des `CS0229: Ambiguity between ...`.
- **Cause** : le compilateur fusionne les `Variable_N` de TOUS les etats
  d'un arbre dans une seule classe. Declarer la meme variable dans deux
  etats du meme arbre (ici `Frontier_DV2` dans le hub T2 et dans le noeud
  du container VENTE) rend la classe non compilable. Deux arbres
  DIFFERENTS (T1 et T2) peuvent legitimement reutiliser un nom. Vecu
  17/11, 2e forme : un CHAMP C# du bloc Functions declare deux fois
  (`static bool Frontier_AutoOn` puis `bool Frontier_AutoOn`), meme
  sanction CS0102.
- **Correctif** : declarer la variable dans UN seul etat ; la fusion la
  rend visible partout dans l'arbre. Pour les champs C# du Functions :
  un seul emplacement de declaration dans la chaine generee.
- **Controle** : `scan_dialogue_dup_vars` -> erreur prelaunch (parcours
  des arbres depuis les `DialogueState` des blocs Frontier_*) pour les
  `Variable_N` ; pour les champs C# :
  `test_classe_functions_compile_membres_uniques` (membres de niveau 0
  du bloc Functions declares exactement une fois). Test ECF :
  `test_dialogue_dup_var_intra_arbre`.
- **Piege du controle** : les regex ancrees sur `\n` echouent sur un
  fichier CRLF (read_bytes ne normalise pas) — normaliser avant de parser.

## Le RETOUR de AddItems est le RESTANT (0 = tout est entre), pas l'ajoute
- **Symptome** : le tri « envoie » bien les objets dans les coffres de
  destination, mais `mv=0` dans les traces et rien n'est retiré de la
  source — duplication. Vecu 17/11 (log 104018 :
  `APP-TRI: ajout id=266 vers TRI_Minerais_A mv=0/1000` alors que l'objet
  arrivait bien).
- **Cause DEMONTREE (deobfuscation 17/11)** : `int AddItems(type, count)`
  appelle `PrintProcess` : le compteur interne part de `count` et est
  DECREMENTE a chaque item empile ; la valeur retournee est ce RESTANT.
  Retour 0 = tout est entre ; retour N = N items non acceptes. Preuves
  croisees : moteur (PrintProcess/OrderVector), tests officiels
  EmpyrionScripting (`boxA.n(1,1).Returns(0)`, `boxB.n(1,10).Returns(1)`),
  et le tri officiel ConveyorHelpers (`count = target.AddItems(...)`,
  `count > 0` = re-empiler pour plus tard).
- **Correctif** : `Frontier_Deposer` (console_apps) : AddItems puis
  mesure REELLE par difference de stock (`Frontier_Stock` avant/apres),
  independante de la semantique du retour.
- **Controle** : test verifiant `int mv = Frontier_Deposer(dst, lot.id,
  restant);` dans l'arbre atelier (l'ancienne forme `int avd` + mesure
  inline a ete remplacee).

## Item et bloc peuvent partager le meme id : deux espaces de cles obligatoires
- **Symptome** : le tri classe des blocs dans la categorie d'ITEMS sans
  rapport — sieges passagers dans « Minerais », tourelles dans
  « Armes joueur ». Vecu 17/11.
- **Cause** : un item et un bloc portent souvent le MEME numero
  d'identification (669 collisions dans Frontier-FR : item 266 =
  minerai, bloc 266 = PassengerSeatMS). Un dictionnaire id -> categorie
  ne peut pas les distinguer : le bloc heritait de la categorie de
  l'item.
- **Distinction reelle** : au runtime un ITEM est remappe `+8192`, un
  BLOC garde son id. On utilise donc deux espaces de cles dans le meme
  dictionnaire : `id` pour les items, `100000 + id` pour les blocs, avec
  `Frontier_Cle(id) = id >= 8192 ? id - 8192 : id + 100000`. Toutes les
  comparaisons de piles (comptage, retrait) passent par cette cle, sinon
  un item et un bloc homonymes se comptent ensemble.
- **Controle** : `test_sous_categories_reelles` verifie les cles 100xxx.

## Apprentissage du tri : memoriser le NOM du coffre, pas la sous-categorie
- **Symptome** : un coffre cree par le joueur (`TRI_Armures_A`,
  `TRI_Carburant_A`, `TRI_Boost_A`) est IGNORE par l'option APPRENDRE :
  l'objet range a la main dedans, puis TRIER, repart au classement
  automatique (Divers / Composants / Medical). Vecu 17/11.
- **Cause** : l'apprentissage cherchait la sous-categorie dans le NOM du
  coffre (`for (i...) if (nd.StartsWith(pref + '_' + CATS[i])) idx = i;`
  puis `if (idx < 0) continue;`). Tout coffre hors des 15 categories
  figees etait saute en silence. Renommer ne suffit pas : deux objets
  voulus ensemble par le joueur tombent dans des categories differentes
  (ArmorLight -> Divers, EnergyCell -> Composants, BioFuel -> Divers).
- **Correctif** : la memoire stocke la DESTINATION PAR NOM de coffre
  (une seule variable `Frontier_Dest`, format `,id=NomCoffre,`) ; le tri
  essaie d'abord cette destination, puis retombe sur le classement
  automatique pour le reste. APPRENDRE parcourt tout container
  `<prefix>_*` et ne memorise que les ECARTS (ce que le classement auto
  enverrait deja dans CE coffre n'est pas grave).
  Effet de bord bienvenu : 15 variables `Frontier_M0..M14` -> 1, donc
  plus de risque de CS0102 sur ces declarations.
- **Controle** : `test_apprentissage_coffres_libres` (aucun filtre
  `CATS[i]` dans l'apprentissage, ordre `Frontier_Destin` avant
  `CATS[code3]`, format `,id=NomCoffre,`).
- **Limite connue** : le nom du coffre est stocke entre deux separateurs
  `,` et `=` ; un nom de coffre contenant une virgule ou un `=` casserait
  la lecture de cette entree.

## TechTreeNames inconnu : l'UI du CONSTRUCTEUR casse (SetLabel)
- **Symptome** : a chaque ouverture du constructeur, 2 lignes rouges
  `Could not find method 'SetLabel' on UIScrollablePopupList`. Aucun
  message en jeu, aucune consequence visible — mais le log se remplit.
- **Cause DEMONTREE (18/11)** : `TechTreeNames: "Commercants"` sur un
  bloc. Le constructeur parcourt les recettes et leurs onglets
  technologiques ; il ne connait que les valeurs du jeu (`Base`,
  `Capital Vessel`, `Small Vessel`, `Hover Vessel`, plus `Hidden` et
  `Schematics` utilises par RE2). Une valeur inventee le fait echouer sur
  la liste deroulante (`UIScrollablePopupList` n'a pas `SetLabel`).
- **Diagnostic** : le log n'indique pas l'action. Des traces horodatees
  `APP-TRACE:` dans les consoles ont permis de correler : les SetLabel
  suivaient les ouvertures du hub atelier... mais c'est en fait le
  CONSTRUCTEUR, ouvert juste apres, qui les produit.
- **Correctif** : utiliser un onglet existant (`TechTreeNames: "Base"`).
  Le bloc reste deblocable, il apparait simplement dans l'onglet Base.
- **A ne pas confondre** : `Hidden` et `Schematics` sont des valeurs
  SPECIALES du jeu (RE2 les utilise) — elles fonctionnent, contrairement
  a un nom libre.
- **Controle** : `scan_blocks_techtree_inconnu` -> avertissement prelaunch
  (liste des valeurs connues ; non bloquant, un onglet special du jeu
  peut legitimement apparaitre).

## Deux coffres de meme nom : un seul est vu par les dialogues
- **Symptome** : un coffre ne recoit jamais rien au tri, ou un
  approvisionnement ne remplit qu'un des deux coffres, sans erreur.
- **Cause** : Empyrion N'INTERDIT PAS deux containers portant le meme
  nom. Or nos consoles y accedent par NOM : `LocalStructure.
  GetDevice<IContainer>(nom)` rend UN device (le premier trouve, sans
  ordre garanti aux yeux du script). Le second bloc du meme nom est
  invisible pour le tri, l'appro et les ecrans lies.
- **Correctif** : noms uniques. Le generateur ne peut pas le detecter a
  l'avance (les noms vivent dans la sauvegarde, pas dans les configs) :
  c'est au joueur de veiller a l'unicite. Documente en tete des regles
  de l'aide atelier.
- **Controle** : `test_aide_atelier_complete` exige que l'aide cite ce
  piege, pour qu'il ne disparaisse pas d'une reecriture.

## Cout de compilation d'un arbre de dialogue : une methode PAR ITEM coute cher
- **Symptome** : plusieurs secondes de gel a la premiere ouverture d'une
  console d'un gros scenario, alors que les actions ensuite sont fluides.
- **Cause (mesuree)** : le moteur compile le C# de l'arbre au premier
  acces et le met en cache par NOM DE RACINE (`cachedCompiledScripts`,
  `DialogueSystem.cs:1080`). Le cout suit donc le VOLUME de code :
  6 020 blocs `Functions` = 643 Ko de C# pour 3 arbres, soit ~214 Ko par
  arbre. L'essentiel venait d'une methode `Frontier_Dispo<tag>_<s>_<i>()`
  generee par item (~2 000 par arbre) juste pour afficher un stock.
- **Correctif** : UNE fonction parametree `Frontier_Dispo(t, i, smax)`
  declaree dans le hub, appelee dans l'interpolation de l'Output
  (`{Frontier_Dispo(3, 739, 500)}`). Mesure apres : 215 blocs Functions,
  **96 Ko de C# (-85 %)**, compilation `csc` 0,47 s -> 0,22 s.
- **Autres limites du parseur** : `Execute_N` et `OptionExecute_N` sont
  TRONQUES a 150 caracteres (`DialogueSystem.cs:775`, avec log d'erreur) ;
  `Functions:` n'a aucune limite (parseur distinct).
- **SP/MP** : la compilation est par arbre et mise en cache pour la
  session, cote CLIENT. Le serveur ne compile rien ; chaque joueur paie
  une fois, au premier contact.
- **Regle** : ne jamais generer une methode par item/par marchand. Une
  fonction parametree + des arguments dans l'Output suffisent.

## Console VIDE : toujours une classe C# morte — la VERIFIER par compilation
- **Symptome** : la fenetre de dialogue s'ouvre sans texte ni option ;
  aucun message en jeu. Log client : `error CSxxxx` puis « Error
  compiling dialogue logic ». Vecu 17/11 (plusieurs sessions) : 15 ×
  CS0102 (`Frontier_M0..M14` declares dans le hub ET dans le noeud
  APPRENDRE — le compilateur fusionne les Variable_N de tous les etats
  d'un arbre) + 1 × CS0103 (`Frontier_Trouver` appelee par l'APPRO,
  disparue d'une reecriture).
- **Cause** : les scans regex de `config_hygiene` ne couvrent que les
  pieges CONNUS ; tout autre erreur C# (type, surcharge, ambiguite,
  membre absent) passe sans un mot et seule la fenetre vide le signale.
- **Correctif** : `Frontier_M*` declarees dans UN SEUL etat (le hub, qui
  lit la memoire ; APPRENDRE la reconstruit depuis les coffres) ;
  declarer toute fonction appelee.
- **CONTROLE (le vrai)** : `test_arbres_dialogue_compilent` compile le
  C# de chaque arbre avec `csc.exe` du .NET Framework et echoue sur
  toute erreur CS. Il rejoue le pre-processeur du jeu — `<nl>` -> saut
  de ligne, apostrophe -> guillemet (verifie : sans cette conversion les
  litteraux donnent CS1012) — fusionne les etats PAR ARBRE et type les
  variables selon `param1` (`dbplayer_int` -> int, sinon string ; sinon
  CS0029). Limite : csc du Framework est en C# 5, le `?.` du code
  traders est neutralise (le jeu compile en Roslyn).
- **Piege du controle regex (vecu le meme soir)** : `scan_dialogue_dup_vars`
  et `scan_dialogue_fonctions_manquantes` cherchaient la racine d'un
  arbre avec `Name: ...\n(?:.*?\n)?  DialogueState:` — UNE seule ligne
  intercalaire toleree. Le bloc de la console d'atelier en a TROIS
  (CustomIcon, Class, DialogueState) : ces deux scans etaient AVEUGLES a
  l'atelier et n'ont rien signale. Corrige par `_racines_dialogue()`
  (lecture de tout le corps du bloc). Lecon : un garde-fou muet doit
  etre teste sur un cas REEL, pas seulement sur son cas nominal.

## Fonction appelee mais non declaree dans l'arbre : CS0103, console vide
- **Symptome** : la console s'ouvre VIDE ; log `CS0103: The name
  'Frontier_Xxx' does not exist in the current context` puis
  `Error compiling dialogue logic in state '...'`. Vecu 17/11 (log
  110340) : `Frontier_Cle` utilisee par Frontier_Stock/Frontier_Retirer
  sans que sa declaration ait ete inseree.
- **Cause** : les Functions de tous les etats d'un arbre sont fusionnees
  en UNE classe ; une fonction appelee doit y etre declaree quelque part.
  Un patch du generateur qui n'insere que les appels produit ce cas, et
  rien ne le signale cote ECF. Vecu 17/11, 2e forme (le pire) : un CHAMP
  reference non declare — les dictionnaires `infosB..E` construits par le
  generateur Python mais jamais injectes dans la chaine C# : classe
  morte, PLUS RIEN de l'atelier ne marchait (tri, LCD, appro), sans
  erreur visible cote generateur car le code Python etait syntaxiquement
  sain.
- **Correctif** : declarer la fonction/le champ (n'importe quel etat de
  l'arbre) ; cote generateur, toute sous-chaine construite doit etre
  CONCATENEE dans la valeur finale — une variable Python non utilisee
  est un bug, pas du code mort inoffensif.
- **Controle** : `scan_dialogue_fonctions_manquantes` -> erreur prelaunch
  (parcours des arbres, declarations vs appels) ;
  `test_classe_functions_compile_membres_uniques` verifie que les 5
  dictionnaires cites par `Frontier_Valeur` sont declares exactement une
  fois dans le Functions.

## ItemStack porte son slotIdx : SetContent ecrit A L'INDEX, creation de pile = slot libre
- **Symptome** : depot par `GetContent()` + `SetContent(liste)` qui ne
  fait rien (mv=0, l'objet n'apparait pas alors que le coffre a des cases
  libres) ou qui ECRASE la premiere pile du container.
- **Cause** : chaque `ItemStack` a un champ public `slotIdx` (byte) ;
  `SetContent` fait `Clear()` puis ecrit chaque pile a `itemStack.slotIdx`.
  Un `new ItemStack(id, qty)` sans slotIdx vaut 0 -> il ecrase le slot 0 ;
  ajouter deux stacks neufs s'ecrase mutuellement. Preuve : moteur
  (SetContent : `keywordsID[itemStack.slotIdx] = ...`, warning « Cannot
  write to slot » au-dela de la capacite) et code officiel
  EmpyrionScripting `ItemsData.UniqueSlots()` qui REINDEXE
  `slotIdx = 0,1,2,...` avant chaque SetContent d'ajout.
- **Correctif** : `Frontier_Deposer` prend `max(slotIdx des piles
  existantes) + 1` pour la nouvelle pile (fallback du depot si AddItems
  refuse) ; au-dela de la capacite le moteur ignore proprement la pile
  (warning) — aucun ecrasement.
- **Controle** : test verifiant `st.slotIdx = (byte)ns;` dans l'arbre
  atelier.

## Category: Weapons contient armes ET munitions : deux criteres suffisent
- **Symptome** : des munitions (roquettes, charges de tourelle) atterrissent
  dans la categorie des armes, et inversement des tourelles dans les
  munitions. Vecu 17/11.
- **Cause** : le jeu range armes ET munitions sous `Category: Weapons`
  (217 items dans Frontier-FR) ; le nom seul ne suffit pas (`Turret
  MSRocketWeapon` est une arme, `rocketDrone` est une munition).
- **Criteres exhaustifs** (verifies sur les 217 items) :
  1. un nom contenant `Weapon` est une ARME (tourelles, armes de vaisseau,
     drones) — y compris quand `Weapon` n'est pas en fin de nom
     (`TurretEnemyLaserWeaponBlack`) ;
  2. sinon, un consommable EMPILABLE (`HoldType: 0` et `StackSize > 1`)
     est une MUNITION ; les exceptions nommees (Oxygen, Respirator,
     Extinguisher, Explosives, Constructor, Unit, Bay, Fuel, EnergyCell)
     partent en Divers/Composants ;
  3. les projectiles nommes (Charge, Bolt, Grenade, Bullet, Shells, Ammo,
     Rocket sans Launcher) sont des munitions meme sans StackSize.
- **Piege annexe** : `50Caliber` est la munition de reference et sert de
  `Ref` a des objets qui n'en sont pas (BioFuel, Category: Components) —
  la regle ne doit s'appliquer qu'en l'absence de Category explicite.
- **Resultat** : 99 munitions, 0 arme residuelle.

## Valeur ECF coupee par un saut de ligne : lecture du fichier AVORTEE
- **Symptome** : `ECF config line N is malformed -- ECF reading aborted!`
  puis `Dialogue start state '...' not found` — la console s'ouvre VIDE,
  sans AUCUNE erreur C# (le parseur n'arrive jamais jusqu'a la
  compilation). Vecu 17/11 (log 120714) : un `
` non echappe dans le
  generateur avait coupe une valeur `Functions:`.
- **Cause** : une valeur ECF `Cle: "..."` doit tenir sur UNE ligne. Un vrai
  saut de ligne la coupe, et la lecture du fichier entier s'arrete la :
  tout ce qui suit (dont tous nos etats, en fin de fichier) n'existe pas.
- **Correctif** : dans le generateur, ecrire un echappement C# (deux
  caracteres `\` + `n`) et non un saut de ligne Python ; verifier que la
  ligne generee se termine par son guillemet.
- **Controle** : `scan_ecf_valeurs_coupees` -> erreur prelaunch quand une
  ligne Functions/Output/Execute porte un nombre impair de guillemets.

## AddToGlobalVar ne LIT pas : il renvoie la valeur ajoutee
- **Symptome** : une valeur ecrite par `SetGlobalVar` puis relue par
  `AddToGlobalVar(nom, 0)` revient toujours a 0 ; toute logique
  « memoire » reste sans effet (vecu 17/11 : l'apprentissage des
  destinations de tri ne prenait jamais).
- **Cause** : dans le client 1.20.1,
  `int API_AddToGlobalVar_Int(string name, int addVal)` fait un
  `IncreaseToolbox(...)` puis **`return _addVal`** — la valeur ajoutee,
  pas la nouvelle valeur. `SetGlobalVar` renvoie de meme `_val`. Il
  n'existe donc AUCUNE API de lecture a nom dynamique.
- **Seul mecanisme de lecture** : declarer la valeur en
  `Variable_N: "Nom", param1: dbplayer_string` (ou `dbplayer_int`,
  `dbglobal_int`...) : le compilateur recharge la valeur depuis la base
  dans une propriete C# a l'ENTREE du state.
- **Correctif applique** : la memoire d'apprentissage du tri est stockee
  en 15 listes `Frontier_M0..M14` (`dbplayer_string`, format ",id,id,"),
  ecrites par `SetGlobalVar` et LUES via les variables du hub ;
  `Frontier_Memo(id)` renvoie la categorie memorisee ou -1.

## Les variables dbplayer_* sont chargees PAR ETAT : les declarer la ou on les lit
- **Symptome** : `CS0103: The name 'Frontier_M0' does not exist` sur les
  fonctions d'un etat alors que la variable est declaree dans un AUTRE
  etat du meme arbre (le hub). L'arbre ne compile pas, console VIDE.
- **Cause** : les `Variable_N: "X", param1: dbplayer_string` sont chargees
  a l'entree de CHAQUE etat (recuperation en base uniquement pour l'etat
  courant). Les declarer dans le hub ne les rend pas disponibles dans les
  autres etats de l'arbre.
- **Correctif** : declarer la variable DANS le noeud qui la lit. Ici, les
  15 listes de l'apprentissage sont generees dans le noeud Apprendre lui-
  meme (helper `_vars_memoire()` de core/console_apps.py).
- **Controle** : `test_apps_premiere_passe` verifie la presence des 15
  declarations dans le noeud Apprendre.

## Variable_N : la numerotation doit etre CONTIGUE (parseList casse au trou)
- **Symptome** : `CS0103: The name 'Variable...' does not exist` sur les
  variables d'un etat, alors qu'elles sont declarees dans son propre noeud.
  Vecu 17/11 (log 152351) : les 15 listes d'apprentissage etaient
  `Variable_8..Variable_22` -> aucune n'existait.
- **Cause** : `DialogueSystem.parseList(_el, "Variable_")` lit `Variable_1`,
  `Variable_2`... et **s'arrete au premier numero manquant** (`if
  (!_el.properties.HasKey(text)) break`). Des variables numerotees 8 a 22
  ne sont donc jamais parsees.
- **Correctif** : numeroter `Variable_1..Variable_N` sans trou dans chaque
  noeud (`core/console_apps.py`, `_vars_memoire` : `Variable_1..15`).
- **Controle** : verifier la contiguite apres toute generation (le scan
  des lignes malformees attrape le saut de ligne associe, mais pas le trou
  seul — le CS0103 au log reste l'indicateur).

## Cle de localisation effacee par une regen tierce (`Frontier_*`)
- **Symptome** : le bloc s'affiche en jeu sous son nom technique
  (`Frontier_Console_Atelier`) au lieu de son libelle, alors que la cle
  etait presente dans `Extras/Localization.csv` avant un clic Codex >
  Marchands.
- **Cause** : `_merge_loc` (`core/console_traders.py`) purgeait TOUTES les
  cles `Frontier_*` / `bkiFrontier_*` avant d'ecrire les siennes — une
  regen commerce effacait donc les cles de l'atelier. Et `regen_apps`
  n'ecrivait aucune cle : l'atelier n'etait jamais libelle.
- **Correctif** : chaque generateur ne purge QUE ses propres cles
  (`Frontier_Console_Commercant*` + `Frontier_Licence_*` cote commerce,
  `LOCS_ATELIER` cote atelier) et `regen_apps` ecrit ses 4 cles.
- **Controle** : `scan_blocs_frontier_loc` (prelaunch, warning) liste les
  blocs `Frontier_*` dont la cle `Info:` manque au Localization.csv ; les
  trois blocs vanilla qui pointent vers la cle d'un autre bloc
  (RadarTracker, TrapDoor, HeavyWindowA) sont hors cible.

## `ShowUser: Yes` sur une deco de biome = crash au chargement du playfield
- **Symptome** : `NullReferenceException` dans
  `InstancingManager.AddPrefab(BlockId)` appele par
  `DecorationManager.LoadBiomeDefinition`, immediatement apres
  `[Decoration] Start Loading Deco Presets` — le playfield ne charge pas
  (vecu 18/11 : crash d'Akua apres avoir passe `HollywoodJuniperDesktop` en
  `ShowUser: Yes`).
- **Cause** : un bloc `Shape: Deco` (arbre/plante/rocher de biome, ici
  `Ref: AlaskaCedarBare`) n'est un `ImageContext` que tant qu'il reste
  invisible ; rendu visible, `AddPrefab` caste quand meme le config en
  `ImageContext` et dereference `null`.
- **Correctif** : laisser `ShowUser: No` (ou ne pas ecrire la ligne, pour
  heriter du parent) sur tout bloc `Shape: Deco`. Les deployables visibles
  (tentes, lampes, `AutoMiningDevice`) portent `IsTerrainDecoration: true`
  et ne sont PAS concernes.
- **Controle** : `scan_deco_showuser` -> erreur prelaunch
  (`InstancingManager.AddPrefab` cite dans le message).

## Le scan radar n'existe que par l'arme de vaisseau (pas de radar de base)
- **Symptome** : un bloc de base equipe de `WeaponItem: DetectorCVWeapon` +
  `Class: TurretManual` ouvre bien le panneau tourelle (F), mais ni clic
  gauche ni clic droit ne declenche le scan.
- **Cause** : le scan est porte par le `RadarScan` du provider de device
  `DriveToken`, atteint uniquement par le tir d'une arme de VAISSEAU
  (l'item `DetectorCVWeapon` a `IsRadarItem`). Aucune classe de bloc
  `Class:` ne fournit ce provider : la liste vanilla n'a ni `Radar` ni
  `Detector` (74 classes).
- **Correctif** : laisser le radar sur un vaisseau (`AllowPlacingAt: MS`,
  il apparait dans la barre d'armes). Un radar de base fonctionnel exigerait
  un mod client.

## Template non ferme : tout Templates.ecf est avorte (`too many child levels`)
- **Symptome** : au chargement du scenario, le log client affiche
  `ECF config Template contains too many child levels in line N -- ECF
  reading aborted!` puis `Config file Templates missing`, suivi de
  `NullReferenceException` ; le jeu crashe (vecu 19/11, crash au demarrage
  de Frontier-FR).
- **Cause** : un bloc `{ +Template ... }` n'a pas sa derniere accolade
  fermante — typiquement un template vanilla commente ligne par ligne
  qu'on reactive a la main : le `# }` final est oublie, les templates
  suivants deviennent ses enfants et le chargeur atteint un
  `{ Child Inputs` au niveau 3 (illimite : 2) et jette TOUT le fichier.
- **Correctif** : verifier l'equilibre des accolades du bloc reactive (le
  fermer avant tout bloc suivant). Ne jamais reactiver un bloc vanilla sans
  verifier sa derniere ligne `}`.
- **Controle** : `core/engine_loaders.py` (profondeur max 2) -> erreur
  prelaunch ; test `tests/test_launch_check.py`.

## Template d'un item absent : le chargeur avorte TOUS les templates suivants
- **Symptome** : log client / prelaunch
  `No item/block with name 'X' existing`, puis les recettes suivantes
  n'existent plus (le chargeur jette le reste du fichier) ; vecu 19/11 avec
  `Ketchup`, `BakedPumpkin` et `HotDog` reactives.
- **Cause** : `{ +Template Name: X }` exige que `X` existe dans
  ItemsConfig.ecf ou BlocksConfig.ecf DU SCENARIO (la config du scenario
  remplace celle de la base). Ces trois recettes sont commentees en vanilla
  justement parce que leurs items n'existent nulle part ; les reactiver est
  impossible sans creer l'item.
- **Correctif** : laisser ces templates commentes (ou creer l'item avant de
  les activer). Un template reactive doit avoir son `Name` present dans les
  configs du scenario.
- **Controle** : `core/engine_loaders.py` (resolveur de noms) -> erreur
  prelaunch ; test `tests/test_engine_loaders.py`.

## Bloc custom : `Mesh-Damage-N` herite du Ref = « Damage model not found »
- **Symptome** : log client, quatre lignes
  `Damage model 'Mesh-Damage-0..3' not found on block GeneratorMST4`, et le
  bloc **ne peut plus etre retire au multi-outil** (vecu 20/11).
- **Cause** : le bloc herite par `Ref` (generateur vanilla) des cles
  `Mesh-Damage-1..4: Mesh/D0..D3`. Nos prefabs custom n'ont pas ces noeuds
  (`Mesh` ne contient que le visuel) : la liste des modeles de degats reste
  vide, et la destruction du bloc n'aboutit pas.
- **Correctif** : recreer la structure vanilla dans le prefab custom —
  noeuds `Mesh/D0..D3` contenant chacun une copie du visuel (le visuel ne
  reste PAS directement sous `Mesh`) — puis laisser/ecrire les cles
  `Mesh-Damage-1..4: Mesh/D0..D3`. ⚠ Pointer les cles sur `Mesh` rend le
  bloc **invisible** a la pose (le moteur masque le noeud qu'il traite
  comme modele de degats) — vecu 20/11.
- **Controle** : `core/config_hygiene.py : scan_custom_model_damage` ->
  avertissement prelaunch nommant le bloc et son `Ref` ; correction
  automatique `fix_custom_model_damage` ; test
  `tests/test_launch_check.py`.

## Bloc visible mais introuvable a la visee (debug info vide, inretirable)
- **Symptome** : le bloc se pose et s'affiche, mais le debug info en le visant
  n'affiche ni id ni nom, et le multi-outil ne le detruit pas. Les autres
  blocs (tanks custom, M3) fonctionnent (vecu 20/11, `GeneratorMST4`).
- **Cause** : le `BoxCollider` du prefab etait sur un enfant nu (sans
  script). Un collider enfant n'est accepte que s'il porte un composant
  (comme le `XRefP` du tank fuel) ; sinon la visee et la destruction, qui
  passent par le collider, ne trouvent pas le bloc.
- **Correctif** : mettre le `BoxCollider` sur la **racine** du prefab (taille
  du volume du bloc, centre au milieu du volume), comme le M3 et le tank O2.
- **Controle** : `tools/check_bundle_prefabs.py` (bundle : collider sur la
  racine ou porteur d'un script, `Mesh/D0..D3` pour les generateurs, aucun
  MeshFilter nul) — a lancer apres chaque `BuildFinalBundle`.

## Bloc custom qui flotte de 0,5 m : `ModelOffset` par defaut
- **Symptome** : le modele custom se pose 0,5 m au-dessus du sol (impression
  de levitation), alors que son origine est bien au bas du bloc.
- **Cause** : le moteur applique par defaut `ModelOffset = (0, 0.5, 0)` au
  modele (`new Vector3(0f, 0.5f, 0f)` dans `BlockShapeModelEntity.FindView`).
  Un prefab dont le bas est a y=0 est donc rendu de 0,5 a 1,5.
- **Correctif** : NE PAS toucher `ModelOffset` (il deplace aussi le
  **squelette de placement** : la console sortait a moitie a gauche et
  restait centree en hauteur). On garde le defaut et on **decale le modele
  dans le prefab** pour que son bas soit a `y = -0,5` : le moteur ajoute
  alors +0,5 et le modele se pose au bas du bloc.
- **Controle** : test en jeu (pose) ; pas de scan statique possible (le bon
  decalage depend de l'authoring du prefab).

## Modele de bloc custom « decale dans la boite » : partir d'un prefab vanilla
- **Symptome** : le modele est decale de 0,5 bloc dans le squelette de
  placement, quels que soient les offsets essayes (vecu 20/11, console
  atelier 2x1x1).
- **Cause** : chaque famille de blocs a sa propre origine de modele. Le
  prefab vanilla `ConsoleLargeMS02Prefab` (2x1x1) a son modele centre en
  **X = -0,5** ; un modele centre en X = 0 parait donc decale d'un demi
  bloc.
- **Correctif** : construire le prefab final **sur le prefab vanilla de la
  meme taille** (garder racine, `Colliders`, `MeshShadow`), remplacer
  seulement les groupes `Mesh/D0..Dn` par le visuel, calibre sur les bornes
  du modele vanilla. L'origine et le volume sont alors ceux du jeu.
- **Controle** : `tools/check_bundle_prefabs.py` (prefab present, `Mesh/D0..`,
  collider racine ou noeud `Colliders`, aucun MeshFilter nul) + test en jeu.

## Eolienne : pas de vent lisible au runtime (mecanisme RE2)
- **Symptome** : on veut une eolienne qui produise selon le vent ; aucune
  classe de bloc ne lit `WindSpeed` des playfields.
- **Cause** : `WindSpeed` (playfield_static.yaml, 0-50) ne pilote que du
  visuel (nuages, eau `KW_WindSpeed`, herbe). `IPlayfield` (mod API) ne
  l'expose pas : Name/PlayfieldType/PlanetType/PlanetClass seulement. Le
  serveur la recopie telle quelle (MethodType).
- **Correctif** : simuler par le **type de planete** (patron RE2
  `Eden_WindTurbine*`) : deux blocs idle (NPCDialogue) / active (sans
  Class, `EnergyIn` negatif) relies par un dialogue qui lit
  `ModManager.ModApi.ClientPlayfield.PlanetType`, whitelist de biomes, puis
  `ReplaceBlocks(StructureID, Idle, Active)`. La rotation des pales est un
  composant du prefab actif (RE2 : Animator ; nous : `SimpleRotateM`), elle
  ne depend d'aucun script moteur. Voir
  `ModelsFrontier/WindTurbine/` et la fiche cerveau
  `eolienne-re2-mecanisme-vent`.
- **Controle** : test en jeu (gate biome : activer sur une planete
  autorisee, refus sur Lave/Alien/Barren) ; pas de scan statique.

## FBX Unity : bake_space_transform casse les enfants d'un empty intermediaire
- **Symptome** : les pales de l'eolienne sortent aplaties et deplacees
  (pos (0,-8.95,6.85), rot 90 deg) apres l'import Unity ; bornes hors
  gabarit (Z 12.17 au lieu de 4.5).
- **Cause** : l'export Blender `bake_space_transform=True` cuit la chaine
  de parents dans les enfants ; avec un empty intermediaire (Rotor), les
  enfants portent une transform monde incoherente et les rotations locales
  (120 deg des pales) sont perdues dans le mauvais espace.
- **Correctif** : exporter TOUTES les pieces en enfants DIRECTS de la
  racine (les pales positionnees au moyeu, rotations propres conservees) ;
  l'empty `Rotor` est recree cote Unity (`SetupWindTurbineFinal`) autour
  des mesh deja centres au moyeu, et `SimpleRotateM` tourne cet empty
  (axe Z local = axe Y Blender, face joueur).
- **Controle** : bounds affichees par `SetupWindTurbine.Setup` (HORS GABARIT
  si depassement) + `check_bundle_prefabs.py`.

## Cle ECF dupliquee dans un bloc : crash dur au chargement
- **Symptome** : « ArgumentException: An item with the same key has already
  been added » puis NRE (ConfigHelper.UpdatePartition) en boucle a
  l'ouverture du scenario — le jeu ne charge pas (vecu 21/11 :
  `IsAccessible` en double dans Frontier_WindTurbineIdle, insertions
  successives d'un script de config).
- **Cause** : le parseur ECF du jeu stocke chaque propriete par nom dans un
  dictionnaire ; une propriete declaree deux fois dans le MEME bloc leve
  l'exception. Notre parseur interne (prelaunch) tolere les doublons et ne
  voyait donc rien.
- **Correctif** : retrait de la seconde occurrence + nouveau controle
  prelaunch `scan_ecf_duplicate_keys` (core/config_hygiene.py, branche
  hygiene de core/launch_check.py, severity error) : toute propriete
  declaree 2+ fois dans un bloc — meme niveau d'accolades — est signalee,
  avec fixer idempotent (`fix_ecf_duplicate_keys`, la premiere occurrence
  gagne). Un `Name` en entete AVANT la premiere virgule est l'identifiant
  de l'element (Block/Element/Dialogue) et n'entre pas dans le controle.
- **Controle** : `python tools/prelaunch_check.py <scenario>` — le scan est
  dans le bilan hygiene ; test tests/test_launch_check.py
  (test_hygiene_rules_are_flagged_with_fix + fixers).

## `TextureTable: 5` emprunte la palette de Rise of the Dark Faction

- **Symptome** : apres avoir mis `TextureTable: 5` sur `HullFullLarge`
  (Id 403), le pinceau des grandes coques n'offre plus que 10 textures
  (flesh/symelit) et la palette vanilla (couleurs + textures d'origine)
  a disparu — signale le 22/11.
- **Cause** : la palette 5 **n'est pas libre** : c'est celle du scenario
  Eleon **Rise of the Dark Faction** (textures 296-305). RDF l'utilise
  comme texture de base (`FleshFullLarge` → `Texture: 296` +
  `TextureTable: 5`, `SymelitArmorLargeBlocks` → `Texture: 299`). Un bloc
  n'a qu'UNE `TextureTable` : l'assigner remplace la palette par defaut
  du bloc au lieu de l'enrichir. La doc Frontier affirmait a tort que
  296-305 n'etaient utilises par aucun bloc vanilla.
- **Correctif** : retirer `TextureTable: 5` et garder `IsTextureable: true`
  (palette 0 = couleurs + textures vanilla). Applique le 22/11 a
  `HullFullLarge` dev + prod (backups `texturetable_20261122`).
- **Controle** : `core/config_hygiene.py : scan_dark_faction_palette`
  (warning, branche hygiene de `core/launch_check.py`) — signale tout bloc
  hors RDF qui emprunte `TextureTable: 5` ; test
  `tests/test_launch_check.py::test_texture_table_dark_faction_est_signale`.

## `Radius` des Driller : cap moteur a 5

- **Symptome** : log client 5232 au chargement du scenario —
  `-ERR- Driller id=1481: Radius must be less or equal 5` (vecu 23/11,
  `DrillAttachmentCVT2Weapon` avec `Radius: 8`). Pas de crash : le
  moteur refuse la valeur et le forage reste silencieusement au cap.
- **Cause** : le rayon de creusement d'un item `Class: Driller` est
  borne a 5 par le moteur (controle de charge au chargement des items).
  Toute valeur superieure est jetee, sans message en jeu.
- **Correctif** : garder `Radius` <= 5 sur tout Child `Class: Driller`
  (applique le 23/11 a `DrillAttachmentCVT2Weapon` : 8 -> 5, dev + prod).
- **Controle** : `core/config_hygiene.py : scan_driller_radius`
  (warning, branche hygiene de `core/launch_check.py`) ; test
  `tests/test_launch_check.py::test_driller_radius_cap_detecte`.

## Bloc sans `Id:` : sa position dans le fichier fixe son Id auto (sauvegardes)

- **Symptome** : au chargement d'une partie existante,
  `ArgumentException: An item with the same key has already been added.
  Key: 8191` dans `ActivatorSettings.BatchBuildDevice` (lecture de
  chunk / structure), puis le chunk est retire et le jeu s'arrete
  (vecu 23/11 apres ajout des 16 blocs d'armes T2).
- **Cause** : un bloc modde ne doit PAS porter `Id:` (le moteur refuse
  `Id >= 2048` : « Not allowed to assign a block id >= 2048 … Please
  leave the 'Id:' out! »). Sans Id, le moteur attribue un Id auto dans
  la plage 2048+ **selon l'ordre du fichier**. Inserer des blocs au
  milieu du fichier decale donc tous les blocs sans Id suivants : les
  sauvegardes referencees avec les anciens Ids tombent sur des blocs
  inconnus -> sentinelle 8191 en double -> crash.
- **Correctif** : **toujours ajouter les nouveaux blocs en FIN de
  `BlocksConfig.ecf`** (ordre stable pour tout l'existant), et declarer
  les blocs cibles de `Ref:` AVANT leurs enfants (sinon « Ref declared
  after »). Applique le 23/11 : 16 blocs T2 deplaces en fin de fichier,
  retracts avant leurs bases.
- **Controle** : le chargeur signale deja « Ref: X declare APRES Y »
  (bilan prelaunch). Aucun controle automatique fiable du decalage
  d'Ids auto ; regle de travail : ne jamais inserer un bloc sans Id au
  milieu du fichier.

## Constructeur : un bloc doit etre dans le `ChildBlocks` de son groupe

- **Symptome** : blocs visibles dans l'arbre technologique mais ABSENTS du
  constructeur (vecu 23/11 sur les 16 armes CV T2).
- **Cause** : le constructeur liste les blocs par **groupe** : il faut
  (1) un `TemplateRoot:` pointant vers un **bloc groupe** (bloc invisible
  `Class: TurretManual`, ex. `TurretMSProjectileBlocks`, PAS un template)
  et (2) le bloc cite dans le `ChildBlocks:` de ce groupe. Sans
  `TemplateRoot`, le bloc est son propre root (`previousSession =
  variableList`) mais reste invisible s'il n'est dans aucun ChildBlocks.
  L'arbre technologique, lui, ne lit que `TechTreeParent` — d'ou le
  decalage arbre OK / constructeur vide.
- **Correctif** : `TemplateRoot: <groupe>` + ajouter le nom du bloc a la
  liste `ChildBlocks` du groupe. Applique le 23/11 aux 16 blocs T2
  (Flak rattache a `TurretMSRocketBlocks` comme le vanilla, pas au
  groupe projectile).
- **Note** : le cout de craft suit le template du groupe (les variantes
  d'un groupe partagent la recette). Des couts T2 distincts exigeraient
  un bloc groupe T2 dedie + son template.
- **Variante avec son PROPRE Template (vecu 04/12)** : elle apparait
  deux fois dans le constructeur (objet craftable separe + choix au clic
  droit du groupe), alors que les variantes T1 n'ont pas de template.
  Seul le bloc GROUPE (sans `TemplateRoot`) porte une recette ; la
  variante herite via `TemplateRoot`. Applique aux 14 variantes de
  tourelles T2. Controle `scan_template_variant_recipes` (avertissement ;
  ignore `Target: ""`, les `Class: PlantGrowing` et les stations hors
  construction).

## Entree POI aplatie dans un commentaire : le POI n'existe pas

- **Symptome** : un playfield devrait avoir 2 donjons, en jeu il n'y en a
  aucun ; le log ne signale RIEN (vecu 23/11 sur
  `HomeworldArkenian_Inst_Moon`).
- **Cause** : le script d'insertion a perdu les sauts de ligne — tout le
  bloc `- GroupName: … / CountMinMax: … / Properties: …` s'est retrouve
  sur la ligne du marqueur `# Donjons aliens Frontier-FR (15/11)`. Le
  `#` transforme la ligne entiere en commentaire : le parseur YAML
  l'ignore, comme n'importe quel commentaire.
- **Correctif** : reecrire l'entree sur plusieurs lignes (une cle par
  ligne, indentation des items du playfield).
- **Controle** : `scan_poi_comment_swallow` (bilan prelaunch, warning) —
  un commentaire qui contient a la fois une ouverture d'entree
  (`- GroupName:`/`- Prefab:`/`- Type:`) et une autre cle POI
  (`CountMinMax:`, `Pos:`, `Properties:`…) est une entree aplatie. Un
  commentaire normal n'en porte qu'une (0 cas dans la vanille).

## `POIs:` en double dans un playfield : le dernier gagne

- **Symptome** : une passe insere des POI dans un playfield, ils
  n'apparaissent pas en jeu ; aucune erreur nulle part (vecu 23/11 :
  Hothouse, MoonForest).
- **Cause** : ces playfields vanille portent **deux cles `POIs:`** au
  niveau 0 — la premiere avec un `Random:` vide, la seconde avec la vraie
  liste. Le parseur retient la **derniere** ; inserer dans la premiere ne
  produit rien.
- **Correctif** : viser le **dernier** bloc `POIs:` (meme logique que le
  parseur). Lignes vides et commentaires entre `POIs:` et `Random:` sont
  aussi toleres : 4 playfields en portent (Onyx, ContAr1a95,
  Story_Instance_TashVision, TemperatePlateauStory) et une ancre trop
  stricte les sautait en silence.
- **Controle** : tests `test_duplicate_pois_blocks_targets_the_last_one`
  et `test_pois_header_with_blank_lines_before_random`.

## Prefab importe d'un autre scenario : `IdMapping` au spawn

- **Symptome** : un POI spawne mais des blocs manquent (trous, devices
  absents) ; le prelaunch liste `IdMapping: '<bloc>' absent de
  BlocksConfig/ItemsConfig`.
- **Cause** : un `.epb` embarque sa propre table `BlockIdMapping` avec des
  noms de blocs du scenario d'origine. Un prefab RE2 (Eden_*, Quantum…)
  importe tel quel dans Frontier-FR perd tous les blocs non declares.
  Verifier le prefab avec `EpbBlueprint` ne suffit pas (il mappe les IDs
  sur la config CIBLE) : c'est la verification IdMapping du prelaunch qui
  fait foi.
- **Correctif** : preferer un prefab local equivalent (ex. `R2DroneBase`
  mappe sur `BA_Xenu_DroneBase`, mines Colonists/Rados sur
  `BA_CivilExcavationSite`/`BA_CivilMiningHub`), ou importer aussi les
  blocs manquants (chantier separe).
- **Cas réglé (02/12)** : `Prefabs/BAO_PRO_RELAY.epb` (vanilla) référence
  4 devices Progenitor — `CommunicatorProgenitor01`, `ContainerProgenitor01`,
  `ContainerProgenitor01Large`, `LeverProgenitorStand` — définis nulle part
  dans la config globale : ils vivent dans le scénario du jeu
  `Content/Scenarios/Default Random EXP/Content/Configuration/BlocksConfig.ecf`,
  avec leur matériau `hullcombatcharged` (absent lui aussi de
  `MaterialConfig.ecf` global). Réintégrés **en fin** de `BlocksConfig.ecf`
  et de `MaterialConfig.ecf` (jamais au milieu : l'Id auto d'un bloc suit
  l'ordre du fichier) ; prelaunch 0 erreur, 4 avertissements IdMapping
  disparus. Contrôle : `_check_epb_idmapping` (prélaunch) — il listait déjà
  exactement ces 4 noms.

## Passes de conflit : perimetre des fichiers YAML

- **Symptome** : « tout le scenario » traite, mais quelques playfields
  restent sans conflit.
- **Cause** : `conflict_playfields` ne lisait que
  `playfield_static.yaml` et `space_playfields` que `space_dynamic.yaml`.
  Frontier-FR a 3 playfields de surface en `playfield.yaml` seul et 11
  playfields spatiaux legacy (Bro1 Orbites, GS_Ashon2Orbit,
  LavaEnd/LavaStarter Orbit, SpaceEmpty) dont le `DroneBaseSetup: Fixed:`
  est ecrit a la main (vaisseaux + waypoints scriptes).
- **Correctif** : `_surface_yaml()` retombe sur `playfield.yaml` (surface
  couverte). Les 11 espaces legacy restent hors pipeline : leur schema
  n'est pas celui de `space_dynamic.yaml`, et leurs vaisseaux sont des
  elements de script (Bro1/LavaEnd).

## Conflit spatial : densite vs derive (prelaunch)

- **Levier CPU/AI** : le nombre d'unites spatiales se regle par
  `_SPACE_ROSTER_SIZE`, `SPACE_DRONE_COUNT/RADIUS/PURSUIT` et
  `SPACE_VESSEL_COUNT/RADIUS/PURSUIT` (`core/conflict_warfare.py`),
  surchargeables par le script d'application. Frontier-FR est en profil
  **6 factions, 2 drones fixes + 1 patrouilleur** (~18 unites/secteur)
  depuis le 23/11 — plus de variete que le profil 4 factions a budget
  equivalent.
- **Controle** : `space_patrol_drift()` ne compte que les blocs
  `# conflict:auto` dont la faction est hors roster ou dont
  `AIManPatrolFactions` ne liste pas la faction du bloc. Comparer le
  texte re-rendu (ancien controle) signalait a tort un profil allege
  comme une derive (565 faux positifs).
- **Retrait de roster** : `_ensure_space_units` supprime NOS blocs
  marques des factions sorties ; les blocs natifs (vanille) ne sont
  jamais touches.

## `could not be placed` en cascade : biome de l'ancre et plage inversee (04/12)

Vecu sur Contact Point Alpha (GS_ConflictArid, planet size 3) : **74 POI
non places sur 158**, liste dominee par le cluster Talon/Tribal, puis
Farr/Kriel. Trois causes cumulees, aucune signalee par le moteur :

1. **Ancres verrouillees sur un biome absent.** `TribalBazarArid` et
   `TribalZiggurat` (marquees `POI ANCHOR`) n'acceptent que
   `Biome: [Oasis, OasisEdge]` ; la planete Conflict Zone n'a que du
   desert/dunes. 2000 essais echouent, puis TOUS leurs enfants
   (`TribalVillageAridMain/Aux`, `TalonWood`, `TribalField`,
   `TribalAridDefence`, `TalonStoneRuin`) echouent aussi : `SpawnPOINear`
   exige l'ancre posee. Meme piege pour `CivilMain/CivilSettlement` (Oasis,
   Marsh), `Eggs`, `EggsStarter`, `Ruins`, `Artifacts`.
2. **Plage inversee.** `SpawnPOINearRange: [5000, 1500]` (Farr) : le
   placeur lit `Max <= Min ? Min`, donc un anneau a **5000** — hors carte
   sur une size 3 ; `[5000,15000]` (Kriel) et `[3000,7000]` (Temple) ont le
   meme defaut. Les enfants (`FarrAuxT1/T2`, `TalonStoneRuin`) suivent.
3. **Anneau trop serre.** 5 a 8 enfants a `SpawnPOINearRange: [100,200]` :
   la separation initiale est de 190 blocs, l'anneau ne contient qu'un
   emplacement ; les essais s'epuisent avant que le rayon ne retombe a 60.

Correctif applique (dev + prod) : biomes des listes Oasis completes avec
`Dunes, Dunes_1, Sand, SandDrift, Sediment, Savanna, SavannaEdge,
Grassland, Rocks` ; plages remises dans l'ordre et bornees a 3500 max ;
anneaux enfants elargis a 500-700. `EpsilonAuxT2` (montagnes seules, relief
trop raide pour l'emprise) passe en `BiomesExcluded`.
Controle : `scan_poi_near_range` (avertissement prelaunch pour Min > Max).
Les deux echecs `NullPOI`/`SignalMarker03` a `SpawnPOIAvoidDistance: 42000`
sont **intentionnels** (« should usually fail »). Un monde deja genere
garde ses POI : il faut une **nouvelle partie** pour voir le correctif.

Consequence cote missions : une action PDA `Check: NearPoi` ne pose un
marqueur que si un POI du playfield courant porte l'un des `Names:`
(`NearPoiAction.SetPoiMarker`) — groupe non pose = aucun marqueur, aucune
erreur. Vecu 04/12 sur CPA (« Reperer une base hostile », cible
`EpsilonAuxT1`). Parade : un groupe de secours toujours pose dans `Names:`
(ex. `DroneBaseT1`) ou `AllowManualCompletion` (case cochable a la main).

## Bases de faction non placees : saturation, et `FactionTerritory` a NE PAS utiliser

- **Symptome** : des patrouilleurs volent sans base, aucun territoire de
  faction, aucune erreur au chargement autre que
  `RandomPlacer PlacePois: POI# 0 <prefab>: Placing FAILED after 2001 max
  iterations` (vecu 23/11 sur Akua : 5 bases sur 6, 4 mines).
- **Mesure des trois essais (meme planete, seeds differents)** :
  - sans rien : 12 non places, dont 1 POI Talon ;
  - `IsImportant` seul : 17 non places, **aucun Talon** (plantations) ;
  - avec `FactionTerritory: [All]` : **29 non places, dont les POI de
    mission Talon** (`BA_AkuaMissionSettlement`, Archery, GuardTower,
    `BA_TalonBlacksmith01`, `BA_TalonMarket01`) — region.
  → **`FactionTerritory: [All]` est ECARTE** : il perturbe la carte des
  territoires et fait echouer les POI natifs. Ne pas le remettre pour
  « debloquer » une base.
- **Correctif retenu** : `IsImportant: True` (2000 essais au lieu de 100)
  + nombres/rayons revus, distances `SpawnPOIAvoid` 1 500/900, petits
  prefabs locaux, et **`Territory: False` sur les mines** (7 a 13 par
  planete, elles ne doivent pas revendiquer de territoire).
- **POSITION DANS LA LISTE (02/12, Contact Point Alpha)** : les bases de
  faction etaient ajoutees **en fin** de `POIs: Random:`. Quand le
  remplissage natif (champs/ruines/oeufs) a deja pris les emplacements,
  les 8 bases passent en dernier et **5 echouent** (`Abyssal`, `Tesch`,
  `UCH`, `Wastelanders`, `Zirax`) — 50 POI non places sur 154. Correctif :
  le bloc conflit (bases + `R2DroneBase`) est insere **juste apres le
  cluster de depart** (les entrees consecutives qui referencent `START`),
  jamais en tete (NPE RandomPlacer : START pas encore pose) ni en fin de
  liste. Les **bases** passent aussi en `Territory: False` (comme les
  mines) pour ne pas bloquer les POI natifs places apres. Generateur :
  `_ensure_pois` / `_start_cluster_end` (`core/conflict_warfare.py`),
  test `test_conflict_entries_follow_start_cluster` ; applique aux 102
  playfields de surface le 02/12 (Akua exemptee), passe idempotente.
- **Filtre galactique et extension (02/12)** : le moteur ne pose un POI
  `Faction: X` que si la territoire galactique l'autorise
  (`P_0.OrderVector(faction)`, GalaxyConfig). Dans un systeme tenu par les
  maisons Zirax, seules Rados/Xenu/Zirax/Abyssal passent : les autres sont
  ignorees SANS message et n'apparaissent pas dans `N of M POIs could not
  be placed` (vecu sur EZOCM I). **Choix du 02/12 (demande Daflo)** : le
  conflit est etendu a TOUS les territoires — les bases portent
  `FactionTerritory: [All]` (idiome du corpus : `HVWarlordAttackT1`
  l'utilise) et restent `Territory: False`, donc elles ne revendiquent
  rien. **Exclusion : la planete mere de chaque faction** (`Homeworld*`
  planetaires, 17 playfields) reste 100 % native — `SKIP` du wrapper
  `tools/_conflict_frontier.py`, bases et patrouilleurs retires, mines
  conservees. Le test 23/11 (`[All]` cassait les POI Talon d'Akua) avait
  ete fait AVEC des bases qui revendiquaient le territoire : ne pas
  remettre `Territory: True`. Les bases portent aussi
  `Properties: Discovery: False` (visibles des l'arrivee).
- **Taille de planete (02/12)** : roster et distance d'evitement du START
  proportionnes a la taille **minimale** du template
  (`PlanetSize: SizeRange` du `playfield_dynamic.yaml`) : taille 2 -> 4
  bases / 500-300 m ; **taille 3+ -> recette d'origine** : 8 bases
  (planete) / 6 (lune) / 1500-900 m. Sans ca, une planete taille 2 ne
  pose qu'une base sur huit (Ioenav : 43 POI/100 non places). Les **4
  factions bleues/vertes** (Talon, Polaris, UCH, Trader) sont garanties
  dans chaque roster (planete 8 : 4 + Zirax + 3 ; lune/espace 6 : 4 +
  Zirax + 1 ; taille 2 : 3 + Zirax) : sans ca, la carte n'affiche que
  Pol/Tal/UCH et le reste en rouge.
- **PIEGE : reduire la densite casse les ancres Talon** (vecu 23/11).
  `pass_scale_pois(0.6)` sur Akua (88-91 → 68-69 POI) a fait echouer
  `AkuaMissionSettlement`, `AkuaMissionArchery`, `AkuaMissionGuardTower`
  et 2 `TalonWood` : les missions sont ancrees sur ces groupes
  (`SpawnPOINear`), et reduire les remplissages deplace leurs ancres.
  → Akua est **exemptee du conflit** (`SKIP = {"GS_Akua"}` dans
  `tools/_conflict_frontier.py`) et reste 100 % native, gisements inclus.
  Les bases de faction vont sur les 101 autres playfields de surface.
- **Territoire visible** : `Territory` est **true par defaut** sur
  `PoiData.RandomPoiData` ; nos **bases et nos mines** le passent a
  `False` (bases : 02/12) pour ne pas bloquer les POI natifs places
  apres. Consequence assumee : pas de territoire colore autour de nos
  bases de conflit.
- **Controle** : le log de creation de partie liste
  `[SSGUIPoi] ... N of M POIs could not be placed` ; compter les lignes
  `Placing FAILED` et verifier qu'aucun nom Talon n'y figure sur Akua. Le
  prelaunch ne voit pas ce probleme (placement aleatoire au runtime).

## PDA : une clé au mauvais niveau vide TOUT le PDA (les 3 sens)

**Symptôme** : le scénario se lance mais **le PDA est vide** — aucune
mission, aucun chapitre. Dans le log client :
`YamlDotNet: Exception when trying to deserialize from '.../Extras/PDA/PDA.yaml'`
puis `SerializationException: Property '<X>' not found on type
'Eleon.Pda.<Niveau>Data'` avec la ligne fautive, puis
`No or incomplete PDA data`. Aucun crash : le jeu tourne normalement.

**Cause** : `PDA.yaml` est désérialisé en objets typés. Un seul nom de
propriété inconnu **au niveau où il est écrit** fait rejeter **tout le
fichier**, pas seulement l'entrée. Trois sens possibles, un par niveau :

| Clé écrite au niveau… | Refusée si | Vu |
|---|---|---|
| **Chapitre** (indent 4) | inconnue de `ChapterData` | 23/11 `OnActivatePlayfieldOps` |
| **Chapitre** (indent 4) | elle n'existe qu'au niveau tâche | 13/11 `OnCompletePdaDataOps` |
| **Tâche** (indent 8) | inconnue de `TaskData` | 26/11 `Description` (chapitre d'accueil Frontier) |

Le piège du 26/11 est le plus vicieux : `Description` est une clé
parfaitement légitime **au niveau chapitre**, elle n'existe simplement pas
sur `TaskData`. Le texte se met dans la `Description` de l'**action** ou
du **chapitre**.

**Correctif** : `core/config_hygiene.py` porte les trois scans symétriques
— `scan_pda_chapter_keys`, `scan_pda_task_keys`, `scan_pda_task_level_keys`
— tous exposés en `severity="error"` dans `prelaunch_check`
(`_check_hygiene`), donc **avant** chaque lancement. Couverture :
`tests/test_launch_check.py` (un test par sens, avec les cas sains
`Names:`/`Faction:` à l'indentation 8 qui ne doivent PAS être signalés).
Le contrôle du niveau tâche lit l'arbre via `parse_yaml_text` :
l'indentation seule est ambiguë (les `Names:` des `ChapterActivation` et
les `Faction:` des `Rewards` vivent aussi à 8 espaces).

## PDA : ce que chaque levier fait vraiment (releve 23/11/2026)

Releve sur les 16 `PDA.yaml` du disque (RE2/ATL/vanille/Base Attack) pour
ecrire l'arc « La Ligne de Front ». Aucune de ces regles n'est documentee
par Eleon ; chaque affirmation a un precedent reel dans le corpus.

- **`StartMessage: dlg;<Bloc>|<sec>`** ouvre le dialogue du bloc a
  l'**activation du chapitre** (ex. `SM_TalesOfTash_Init`,
  `DF_Empyriopedia_DLC_Init`). La meme cle fonctionne au niveau **tache**
  (indentation 8 espaces : `SM_TalesOfTash_Init` sous un `TaskTitle`) ; elle
  part quand la tache devient active. C'est le seul moyen d'avoir un
  dialogue a choix en cours de mission **sans PNJ a placer dans un prefab**.
- **`Check: DialogOption`** : `Names:` = nom du **bloc de dialogue**
  (`{ +Dialogue Name: X`), `Value:` = numero d'**option** 1-based cliquee
  (`Value: 0` = bloc sans option, donc « ouvert »). Le bloc doit exister
  dans `Dialogues.ecf` ET etre atteint par un `OptionNext_N` — sinon le
  check ne part JAMAIS, sans une ligne au log (mission muette).
- **`Check: InventoryOpenedPoi`** : `Names:` = nom du **conteneur a
  l'interieur du POI** (nom de bloc, ex. `ContainerMS04Large`, ou nom pose
  dans le prefab, ex. `Tank2`, `Excavation Site`), **jamais** le
  `GroupName` du POI. Aucun `Types:`/`Amount:` dans le corpus : on ne peut
  pas « ouvrir le coffre du POI X » sans connaitre le nom interne de son
  conteneur.
- **`Check: ItemsPickedUp`** : `Types:` = id d'item (`Token:<meta>` accepte),
  `Amount:` = nombre. `Names:` n'est jamais utilise.
- **`Check: SubjectKilled`** : `Names:` = **Entity** d'`EClassConfig.ecf`
  (`ZiraxMinigun`, `DroneSmallFast01Minigun`...), jamais `Types:`.
- **`Check: BlockDestroyed` sur un NOYAU** : `Types:` doit lister **tous**
  les blocs `Name: Core*` de `BlocksConfig.ecf` du scenario — pas les trois
  noms vanille. Frontier-FR en definit **six** : `Core`, `CoreNPC`,
  `CoreNPCAdmin`, `CoreNPCcpu`, `CoreNoCPU`, `CorePlayerAdmin`. Un noyau
  `CoreNoCPU` detruit ne valide jamais une action qui ne liste que les trois
  noms vanille : **aucune ligne `ChapAct` au log**, mission bloquee sans
  erreur.
- **Recompenses** : les seuls `Type:` du corpus sont `XP`, `UP`,
  `Reputation`, `ReputationTarget`, `LevelTarget`, `LevelIncrease`,
  `DropBox`. **Il n'existe pas de `Type: Item`** (Default Base Attack donne
  un item avec `Item:`/`Count:` sans `Type:`, forme unique sur tout le
  disque) : pour remettre un objet, passer par `AddItem(...)` dans un
  `Execute` de dialogue. L'argent n'est pas une recompense non plus :
  `Player.Credit += n` dans un `OptionExecute`.
- **`AttackWave`/`WaveStart`** exige `Target:` = une **base fixe du
  playfield** (`Target: BaseAttackStarterBaseT7` dans Default Base Attack,
  declaree dans `playfield_static.yaml`). Sur nos playfields (aucune base
  fixe) la vague ne part pas. Pour un siege : `OnActivatePlayfieldOps` +
  `SpawnDrone: N; <EClass>; NearPlayer` (ou `AttackStructureNearPlayer`,
  `AttackNamedPOI; <nom>`). Forme complete a 7 champs (28/11) : voir
  « `SpawnDrone` : 7 champs » plus bas — sans faction explicite, le spawn
  prend la faction par defaut.
- **Chaine de chapitres** : sur le chapitre precedent,
  `ActivateChapterOnCompletion: pda_<jeton du suivant>` **et**
  `RewardedChapters: [meme jeton]` ; le suivant est
  `Activatable: WhenRewarded`. `Visibility: Never` ne bloque pas
  l'activation par `DialogOption` (idiome des chapitres a choix de RE2).
- **Ops en YAML** : `- SpawnDrone: 3; ...` en scalaire nu se relit comme un
  **mapping** (`SpawnDrone: "3; ..."`) par PyYAML comme par le parseur du
  jeu. Le corpus utilise `>-` ; l'ecriture par passe met la ligne entre
  apostrophes.
- **`OnActivatePlayfieldOps` n'existe QU'AU NIVEAU TACHE** (8 espaces).
  Ecrit sous un chapitre, YamlDotNet jette TOUT le fichier — « Property
  'OnActivatePlayfieldOps' not found on type 'Eleon.Pda.ChapterData' » puis
  « No or incomplete PDA data » — et le jeu tourne avec un **PDA vide**,
  aucune mission, sans crash (vecu 23/11, premier jet de « La Ligne de
  Front »). `scan_pda_task_keys` ne l'avait pas vu (liste recopiee incomplete
  en dur) : il lit desormais `core/pda/schema.TASK_ADVANCED_KEYS`.
- **Dialogue de chapitre sur activation par PROXIMITE = boucle** : un
  `StartMessage: dlg;` de chapitre dont l'activation est `NearPoi` /
  `NearUnit` / `NearResource` rejoue A CHAQUE evaluation du check, qui reste
  vrai tant que le joueur est dans le rayon : fermer le dialogue et bouger le
  rouvre sans fin (vecu 23/11 en jeu, « La Ligne de Front I »). Idiome
  correct (celui de RE2 pour « MISSION AVAILABLE ») : un **chapitre-palier
  sans dialogue** — activation par proximite + `PopupActivatesChapter` +
  `NotifyMessage`, `RepeatConditions` borne, et sur sa tache
  `OnCompletePdaDataOps: ChapterData: <lui-meme>;Activatable;Never;` — qui
  chaine (`ActivateChapterOnCompletion`) le chapitre de mission porteur du
  dialogue. Une activation par `PlayfieldTypeEntered` ou `DialogOption` est
  un evenement, donc sans boucle.
- - **PDA par SAUVEGARDE** : le jeu copie `Extras/PDA/PDA.yaml` + `PDA.csv`
  dans `Saves/Games/<partie>/PDA/` et lit CETTE copie. Modifier le scénario
  n'atteint donc **pas** une partie existante : le log montre
  `-ERR- YamlDotNet: Exception when trying to deserialize from '.../
  Saves/Games/<partie>/PDA/PDA.yaml'` puis « No or incomplete PDA data »,
  même si le fichier du scénario est bon (vecu 23/11). Deux façons de
  tester un nouveau PDA : **nouvelle partie**, ou copier
  `Extras/PDA/PDA.yaml` et `PDA.csv` du scénario dans le dossier `PDA/` de
  la sauvegarde (sauvegarder l'ancien couple avant). Les *dialogues* ne
  sont pas copiés : ils restent lus dans `Content/Configuration/`.
- **Controle** : `scan_pda_missing_dialogues` (prelaunch) signale tout
  dialogue cite par nos chapitres `pda_FL*` et absent de
  `Dialogues.ecf` — c'est le seul symptome totalement silencieux au log.
  `scan_pda_chapter_keys` compare chaque cle de niveau chapitre au schema
  `core/pda/schema.py` : c'est l'autre facon de vider le PDA sans erreur
  visible cote joueur (une cle inconnue = fichier entier rejete).

## PDA : op non cotee, minuterie, crepuscule, spawn (releve 28/11/2026)

Releve en ecrivant le « front visible » (phase 3 du plan de retention,
`tools/_frontier_front.py`), verifie contre le jeu lui-meme (client 1.20) :
le test de chargement reel ci-dessous a ete execute avec le deserialiseur YAML
embarque du jeu et ses types publics `Eleon.Pda`.

### Test de chargement reel d'un PDA (preuve locale)
- **PRINCIPE** : nos scans ne voient que ce qu'on leur apprend a voir (trois
  « PDA vide » en trois jours : cle au niveau chapitre, cle au niveau tache,
  op non cotee). Faire lire le fichier par le VRAI deserialiseur du jeu avec
  les VRAIS types (`Eleon.Pda.PdaData`) donne la reponse du moteur avant de
  lancer une partie.
- **CE QUE ÇA DONNE** : `OK chapters=1101` sur le PDA de Frontier avec le
  front ; sur le fichier d'avant correctif, `(Line: 38722, Col: 13):
  Exception during deserialization ---> Failed to create an instance of type
  'System.String'` — exactement le refus du jeu.
- **MOYEN** : sans SDK .NET — `csc.exe` du Framework (C# 5) contre les DLL du
  runtime .NET 8 et celles de `<jeu>/Client/Empyrion_Data/Managed`, execution
  par `dotnet` avec un `*.runtimeconfig.json`. La recette complete (fichier
  reponse, pieges) est dans la fiche cerveau
  `pda-chargement-reel-yamldotnet`.
- **LIMITE** : c'est le chargement qui est prouve, pas le comportement — une
  op correctement lue peut ne rien faire en jeu.
- Le **test de demarrage du dédié** (`core/dedi_boot_check.py`) ne couvre
  PAS le PDA : sans joueur, son log s'arrête a « Server started listening »
  et aucune ligne PDA n'y figure (constaté 28/11 sur 451 playfields). Il
  prouve le reste (ECF, yaml, prefabs, secteurs), pas les missions.

### Op de tache non cotee : TOUT le PDA rejete
- **SYMPTOME** : au chargement, le log donne `YamlDotNet: Exception when
  trying to deserialize from '.../PDA.yaml'` puis `No or incomplete PDA
  data` — plus aucune mission (accueil, contrats, campagnes vanille). Vecu
  28/11 sur le contrat de Livraison, present en dev ET en prod depuis le
  28/11 midi : `- InventoryOp: IronIngot#-30#0#0`.
- **CAUSE** : un item de liste nu `Op: valeur` se lit comme un MAPPING YAML,
  pas comme une chaine — et le deserialiseur rejette le fichier entier. Le
  corpus n'a jamais d'op nue (265 cotees entre apostrophes, 4 repliees en
  `>-`). Nos parseurs yamllite relisent la ligne telle quelle : le round-trip
  byte-identique masquait le defaut, et la validation PDA ne le voyait pas.
- **CORRECTIF** : coter chaque op : `- 'InventoryOp: IronIngot#-30#0#0'`
  (`tools/_frontier_pda.py` et `core/mission_arc.py` le font). Controle
  **`scan_pda_ops_unquoted`** (`core/config_hygiene.py`, expose dans
  `launch_check._check_hygiene`, severite *error*), test
  `test_pda_op_left_unquoted_is_an_error`.

### Minuterie : `WaitAction` oui, `SetTimer` non
- `Check: WaitAction` + `Amount: N` attend N **secondes reelles** (pas de
  temps de jeu) puis valide l'action. `AllowManualCompletion` reste possible.
  C'est le support d'une annonce differee : 300 s valent une heure de jeu
  avec le cycle de jour par defaut.
- `Check: SetTimer` est **obsolete** dans un PDA YAML : le moteur logue
  `PdaActionSetTimer(): obselete PDA action! Please remove!`. `SetTimer` /
  `TimerRate` ne servent qu'aux scripts C# (`Eleon.PdaScript.TimerAction`).

### Crepuscule et aube : `DayNightChange`
- `ChapterActivation: - Check: DayNightChange` EXIGE un seul `Names:`, valant
  `Sunrise` ou `Sunset` — sinon `Needs 'Sunrise' or 'Sunset' in 'Names'` a
  chaque evaluation. Idiome vanilla : avec `RepeatConditions` et `Group:`.
- `Playfields:` (nom AFFICHE du playfield, celui de `Sectors.yaml`) restreint
  aussi l'ARMEMENT des `ChapterActivation` : le moteur n'arme les checks que
  si la restriction du chapitre revient a `None`. Un chapitre limite a un
  playfield ne peut donc pas s'activer depuis un autre.

### `SpawnDrone` : 7 champs
`SpawnDrone: <n>;<EClass>;<NearPlayer|AttackStructureNearPlayer|
AttackNamedPOI>;<POI>;<faction>;<bool>;<bool>` — forme du corpus vanilla :
`'SpawnDrone: 3; DroneSmallFast01Minigun; NearPlayer; dummy; Zirax;false;false'`
- spawn a ~100 m du joueur (96 a 132 m, d'un cote au hasard) et 50 m
  au-dessus ; `AttackNamedPOI` vise un POI par son NOM, `AttackStructureNearPlayer`
  la structure du joueur la plus proche (sinon `No structure found`) ;
- `dummy` = POI sans objet pour `NearPlayer` ; le 1er bool lance la recherche
  d'une position valide quand il n'y a pas de cible, le 2e est transmis au
  spawn (le corpus ecrit `false;false`) ;
- sans faction explicite, le spawn prend la faction par defaut : toujours la
  nommer (un nom de `Factions.ecf`).
- Le `Names:` du `SubjectKilled` qui compte la vague = l'EClass spawnee.

## FactionWarfare : attaques de base (relevé 28/11/2026)

Vérifié contre le jeu lui-même (client 1.20) et la doc officielle en tête de
`FactionWarfare.ecf` (297 lignes de commentaires).

- Les « raids » sont le système **Base Attack** : une `FactionSettings` par
  faction (`BaseAttack_TimeBetweenAttacks`, `BaseAttack_ScenarioPrice`,
  `BaseAttack_TargetBaseSuitability` : `MinimalBaseStrength` 20,
  `MaxOwnerReputation` 12001), des `Unit` (`Category` unique dans tout le
  document, `CommandPointsLvl1` + `CommandPointsPerLevel`) et des `Scenario`
  (`IsInGroups`, `MaxPriceMultiplier`, `UnitN { Category, OptimalCount,
  MinCount, MaxLevel }`).
- La vague est choisie au **prix** : courbe du niveau de playfield
  (`PlayfieldLevelOverride: [min,max]` du `playfield_dynamic.yaml`, sinon
  calcul du moteur — ≈ 1 pour la plupart des planètes) + `TargetBaseStrengthToPriceMultiplier`
  × force de la base. Les quatre vagues d'une faction (1, 2, 5 puis 18 unités
  chez Zirax : 16-48, 15-60, 45-125, 141-873 points) font naturellement
  trois étapes.
- Fréquence en **heures de jeu**, valeurs ajoutées : 30 → 10 selon le niveau
  du playfield, plus 10 → 50 selon la réputation du propriétaire.
- Annonce native à l'écran (`igmBaseUnderAttack`) : rien à ajouter côté PDA.
- **Compter les pertes d'un raid côté PDA (`SubjectKilled`)** : les
  scénarios citent des **catégories** (`DroneMinigunEpsilon`,
  `DroneRocketRados`, `TroopTransportSerdu`…), mais toutes résolvent vers un
  petit jeu de **classes communes** — ce sont elles qu'il faut mettre dans
  `Names:` (vérifié en jeu 29/11 : une liste de classes jamais spawnées ne
  comptait que les transports) :

  | Ce qui apparaît | Classe EClass réelle |
  |---|---|
  | Drones minigun / rocket | `DroneBaseAttackMinigun` / `DroneBaseAttackRocket` |
  | Drones lourds | `DroneBaseAttackHeavyMinigun` / `DroneBaseAttackHeavyRocket` |
  | Bombardiers | `DroneBomberAttackBase` |
  | Transports de troupes | `DroneTroopsTransportBaseAttack` / `…BaseAttackSmall` |
  | Soldats débarqués (toutes factions) | `ZiraxMinigunBaseAttack` / `ZiraxShotgunBaseAttack` |

  Tableau complet catégories → classes : fiche cerveau
  `factionwarfare-raids-trois-etages`.
- `BAIConfig.ecf` ne contient aucun réglage d'attaque (préchargement des
  arbres IA). Côté PDA : aucun événement au début d'un raid, mais
  `Check: WaveDestroyed` se complète à la fin de toute vague.
- `core/conflict_warfare.py::_ensure_playfield_level` ne fait que réécrire
  une clé `PlayfieldLevelOverride` existante : sans la clé, la passe ne
  fixe aucun niveau.

## PDA : une clé absente de PDA.csv s'affiche BRUTE, sans erreur

- **SYMPTÔME** : la liste du PDA montre `pda_Frontier_Log1` au lieu du texte,
  et le panneau de droite garde l'en-tête vide. Aucune ligne au log : le
  fichier se charge parfaitement.
- **CAUSE** : le moteur résout chaque jeton de `PDA.yaml` (titre, description,
  messages) dans `PDA.csv`. Jeton absent = la clé est affichée telle quelle.
  Vécu 28/11 : les 6 datalogs, le titre du chapitre journal et celui du
  chapitre vidéo n'avaient jamais été écrits — les générer dans le YAML ne
  suffit pas.
- **CORRECTIF** : écrire la ligne CSV en même temps que le chapitre, pour
  **chaque** clé (titre de chapitre, `_T` de tâche, `_A` d'action, `_D` et
  `_AD` de description, `_OK` de message). Contrôle dans
  `tools/_frontier_pda.py` : après écriture, toute valeur `pda_Front…` citée
  par nos chapitres doit exister dans le CSV, sinon l'écriture est refusée
  (test `test_toute_cle_citee_existe_dans_le_csv`).
- **Piège annexe** : un nom de GROUPE (`Group: pda_Front_Groupe`) est aussi
  une clé de texte — sans ligne CSV, l'en-tête du groupe affiche la clé.

## `PoiDiscovered` compare au GroupName du POI, pas au DisplayName

- **SYMPTÔME** : un chapitre dont l'activation est
  `Check: PoiDiscovered` / `Names: [<nom affiché du POI>]` ne se déclenche
  jamais, sans un mot au log.
- **CAUSE** : le moteur compare le `Names:` au champ `valuesSet` du POI, et
  `valuesSet` reçoit le **`Header.GroupName` du prefab** (`ContextConverter`,
  `ConfigService`, `ConfigLoaderConnectionToken`) — jamais le `DisplayName`
  déclaré dans le playfield, jamais le `Name: [<prefab>]`. Le corpus du jeu
  ne cite d'ailleurs que des `GroupName:` (`TOTFontA`,
  `ProgenitorArtifacts`, `TemperateStarterTribalTower`…). Vécu 28/11 sur le
  journal de Vigie-1 : station déclarée `Name: [BAO_ARCCryoDataStation]` +
  `DisplayName: Vigie-1`, prefab de groupe `BAOARC` — « Vigie-1 » ne pouvait
  pas correspondre.
- **CORRECTIF** : lister **tous** les identifiants possibles dans `Names:`
  (le champ est un OU : DisplayName, GroupName du prefab, nom du prefab), et
  ajouter un **filet déterministe** — ici `PlayfieldEntered` sur l'orbite où
  la station est posée. Un déclencheur de découverte ne doit jamais être le
  seul chemin vers un contenu.
- **Pour connaître le GroupName d'un prefab** : en-tête `.epb`
  (`core/epb_blueprint.read_meta_info(...)["group"]`).

## Réputation : échelle et verrouillage de chapitre (relevé 28/11/2026)

- **Échelle officielle**, donnée en tête de `DefReputation.ecf` :
  Hostile 0-6 000 · Inamical 6 001-12 000 · Neutre 12 001-18 000 · Amical
  18 001-24 000 · Honoré 24 001-30 000. Le joueur **démarre à 20 000** avec
  l'UCH (`Reputation Name: "Human:1"`), 17 500 avec Talon, 16 000 avec
  Trader : un palier ≤ 20 000 ne verrouille donc rien.
- **Verrouiller un chapitre par la réputation** (idiome RE2) :
  `Activatable: ByReputation` **et** `Visibility: ByReputation` +
  `Faction: <nom de Factions.ecf>` + `ReputationLevel: <seuil>`. Sous le
  seuil, le chapitre n'est ni listé ni prenable. Les valeurs du corpus sont
  toujours des frontières de bande (2 000, 6 001, 12 001, 12 500, 18 001).
- **Lire la réputation dans un dialogue** : `GetReputationToLocalPlayer(index)`
  et `AddReputationToLocalPlayer(index, points)` — l'argument est un INDEX
  dans la liste des factions du joueur (`API_GetAllNPCFactionsAsString()`
  pour la parcourir), pas un nom : contrairement au PDA, un dialogue doit
  résoudre l'index avant d'écrire une condition.
- Les récompenses de chapitre savent rendre de la réputation
  (`Type: Reputation` + `Faction:` + `Count:`) sans passer par un dialogue.

## Templates (`Templates.ecf`) : clés, défauts et lecture (relevé 25/11/2026)

Relevé dans le **décompile du moteur** (`RegistryStack` : `LoadTemplates` →
`ParseTemplate`), recoupé avec les 384 templates du scénario et les 382 de la
vanille.

| Clé | Règle moteur |
|---|---|
| `CraftTime` | **obligatoire** — absent ⇒ `Template must have a CraftTime property.` : le chargeur jette, la boucle avorte et **tous les templates suivants sont perdus** (déjà contrôlé par le bilan via `core/engine_loaders.py`) |
| `OutputCount` | entier, défaut **1** |
| `BaseItem` | booléen, défaut **false** |
| `DeconOverride` | énumération, défaut **Standard** (recettes de déconstruction) |
| `Tooltip` | texte libre |
| `Target` | **défaut `LargeC` si la clé est ABSENTE** ; découpée sur les **virgules** ⇒ ensemble de stations |
| `CraftTool` | nom d'**item** (pas un bloc), résolu en identifiant |
| `Inputs` | `item: quantité` ; **quantité négative refusée** (erreur fatale, déjà contrôlée), **`0` ignorée** (la ligne disparaît sans erreur), item inconnu ⇒ `Missing item with name 'X'` |

**`Target: ""` n'est pas une erreur** : l'ensemble des cibles est vide, donc
aucune station ne correspond et la recette n'est fabricable **nulle part**.
C'est l'idiome vanilla des matières premières et objets de déconstruction
(`BaseItem`, `DeconOverride`) — **15 templates dans la vanilla, les mêmes 15
dans Frontier-FR** (`XenoSubstrate`, `RawDiamond`, `MetalPieces`,
`HullDestroyed`, `HullLargeDestroyedBlocks`, `HullSmallDestroyedBlocks`…).
Ne pas « corriger » ces lignes en y mettant une station : la recette
apparaîtrait alors dans le constructeur.

`Target` **absent** ≠ `Target: ""` : absent ⇒ `LargeC` (fabricable chez le grand
constructeur) ; vide ⇒ fabricable nulle part.

### `DeconOverride` : sélecteur de feuille, pas une durée (corrigé 25/11)

**Symptôme** : un objet ayant un template sort du déconstructeur **à
l'identique** (rendement nul) — ou un objet qu'on voulait bloquer reste
déconstruisible.
**Cause** (`SymbolService.CleanActivator`, recoupé avec l'en-tête vanilla de
`Templates.ecf`) : l'objet est décomposé en `Inputs` seulement s'il n'est
pas « feuille ». Est **feuille** un objet dont le template porte
`DeconOverride: Stop` **ou** `BaseItem: true`, **ou** dont tous les inputs
ont un template `BaseItem` (ou n'ont pas de template) ; une feuille est
rendue telle quelle. `DeconOverride: Continue` force la décomposition d'un
niveau de plus. La durée de déconstruction vient de `CraftTime`.
**Correctif** : recette déconstructible dont tous les inputs sont des
BaseItem ⇒ poser `DeconOverride: Continue` (idiome vanilla :
`PlasticSmallBlocks`, `WoodBlocks`) — c'est le cas de tous nos templates de
déconstruction généralisée. Politique Frontier-FR (25/11 soir) : **aucun
`Stop`** — les 125 vanilla (cellules d'énergie) ont été convertis en
`Continue` ; exception assumée : les recettes **gratuites** vanilla
(`RadarSuitT1`, `SurvivalTool`… inputs vides, `Target` constructeur) restent
en feuille — les remplir créerait un exploit (craft gratuit → décon →
lingots). Un template **sans aucun input** est signalisé : avec `Continue`
il produit un temps NaN, en décon pure un rendement nul.

### Templates fantômes : nom d'objet multi-mots tronqué (25/11 soir)

**Symptôme** : « No item/block with name 'X' existing » au chargement des
templates — **fatal** : le chargeur jette et avorte, TOUS les templates
suivants sont perdus (silencieux, un seul log).
**Cause** : les noms d'objets ECF peuvent contenir des espaces
(`Alien_Roots Cover`, forme `{ +Block Name: ...` sans Id). Un parseur qui
coupe au premier espace fabrique un template pour un nom qui n'existe pas.
**Correctif** : capturer le nom jusqu'à la fin de ligne/virgule
(`([^,#\n}]+)` + strip) dans tout outil qui écrit des templates ; le scan
d'hygiène `scan_decon_feuilles` et `tools/_decon_tout.py` (audit « FANTOMES »)
détectent les noms de template sans objet correspondant.

### Objet « feuille » en file du déconstructeur : crash en boucle (25/11 soir)

**Symptôme** : `System.Exception: Deconstructor: no output item` répétée à
chaque tick du device sur le playfield (« Exception on playfield 'X' »),
levée aussi à l'ouverture de la fenêtre (`LoadContext`), jusqu'au crash du
client.
**Cause** (`Plugin.DisableWindow` / `SaveAssembly`) : un objet dont le
calcul de rendement ne produit AUCUNE sortie — `BaseItem: true`, template
sans inputs, ou feuille — casse la file. Les objets **sans template**
(terrain, test) sont eux ignorés silencieusement (`ChangeCommand` = 0).
**Correctif** : ne jamais laisser en file un objet no-output ; config
Frontier : `BaseItem` retiré des 13 objets non-matères (armes, armure,
pots, hoverbikes déco, NPC) — restent volontairement no-output : 29
matières premières, 4 optroniques (R2T), `AssaultRifleChristmas` /
`ShotgunChristmas` (garde anti-exploit 24/11) et 3 recettes gratuites.
Détection : `tools/_decon_simule.py` liste tous les no-output ; récupération
d'une save bloquée : vider l'inventaire du déconstructeur (ou casser/reposer
l'appareil en créatif).

### Boucle de décomposition : crash natif sans message (25/11 soir, ×2)

**Symptôme** : déconstruire UN bloc fait sortir le client sur le bureau,
**sans aucun message d'erreur** (stack overflow de la récursion).
**Cause** : une BOUCLE dans le graphe de décomposition —
`CrushedStone -> RockDust -> CrushedStone` (le template `CrushedStone`
ajouté par la passe familles du 25/11 matin rendait de la `RockDust`, qui
se fabrique depuis `CrushedStone`) et `WoodLogs -> WoodPlanks ->
WoodLogs` ; tant que `RockDust`/les maillons étaient `BaseItem` (feuilles),
la récursion s'arrêtait — le retrait du flag le soir a refermé les boucles.
Deux auto-références NPC (`SecurityGuardZirax`, `ZiraxCommander`) créées
par le même retrait.
**Correctif** : supprimer un template de chaque boucle (l'objet redevient
« sans template » = ignoré silencieusement par le déconstructeur, jamais
crash-capable) — `CrushedStone`, `WoodLogs`, `ZiraxCommander`,
`SecurityGuardZirax` supprimés le 25/11 soir. **Contrôle permanent** :
`scan_decon_cycles` (hygiène, severity **error**) + `tools/_decon_simule.py`
; règle : après TOUTE modification de `BaseItem`/`DeconOverride`/inputs,
relancer la détection de cycles.

### « Did not find a position in space for POI using RadialInfo » : bandes écrites en km (02/12/2026)

**Symptôme** : à la création d'une nouvelle partie, 39 `-ERR- Did not find a
position in space for POI using RadialInfo, switching to random position!
(1)` (150× le 12/11 selon la graine) ; les stations orbitales prévues en
anneau apparaissent à des distances aléatoires.
**Cause** : `DeviceSite.PublishProject` (client 1.20.1) lit `RadialInfo[4]`
et `[5]` comme des UNITÉS (mètres) et tire 100 fois un rayon dans
`[min,max]` ; `CloneActivity` rejette tout point à moins de 200 m d'un POI
déjà posé. Le corpus écrit ces bornes en KILOMÈTRES (`[0,0,0,0,3,5,...]` =
3-5 km) : le rayon tombe à 3-5 m du centre, dans la zone du champ
d'astéroïdes posé en 0,0,0 → 100 échecs, repli aléatoire. Le repli est PRÉVU
(non bloquant) mais l'anneau n'est jamais respecté et le log se remplit.
Agrandir la bande (`_radial_elargir.py`, 25/11) ne corrige rien : c'est
l'échelle qui est fausse.
**Correctif** : multiplier les bornes par 1000 (`3-5` → `3000-5000`,
`1,5-3,5` → `1500-3500`) ; rayon 0-0 (balises à ±10000) intact. Appliqué aux
184 bandes de 68 `space_dynamic.yaml` de Frontier-FR (dev + prod, `.bin`
purgés) : boot du dédié **39 → 0** erreur, 0 autre anomalie, 498 playfields.
**Contrôle** : `scan_radial_band_units` (warning prélaunch : toute bande
< 200 m centrée sur 0,0,0 d'un playfield spatial) + test
`tests/test_launch_check.py::test_radial_band_in_kilometers_is_warning`.

### Fenêtre HTML : NRE sur Back/Forward/Reload (02/12/2026)

**Symptôme** : clic sur une flèche de la fenêtre HTML d'aide →
`NullReferenceException at MenuItemTableConnectionToken.QuoteEmulator`
(`this.webView.WebView.GoForward()`), une fois, sans autre conséquence.
**Cause** : `API_OpenHtmlWindow` (DialogueSystem) crée la fenêtre et attache
les trois boutons ; `CanvasWebViewPrefab.WebView` n'existe qu'après
l'initialisation du navigateur intégré (et redevient null à la fermeture).
Un clic pendant cette fenêtre tire sur un `WebView` null — bug vanilla,
aucun contrôle de nullité. Les pages d'aide du scénario étaient ouvertes
avec `_bShowNavButtons` par défaut (`true`) : boutons inutiles (pages
locales, liens d'ancre/langue sur la page) mais cliquables.
**Correctif** : passer `_bShowNavButtons:false` aux 6 appels
`%SHARED_DATA%` de `Dialogues.ecf` (Console_Aide ×2,
Console_Commerce_Aide ×3, Frontier_Scenario ×1). Les pages vanilla du
corpus désactivent déjà les boutons.

## PDA : vagues au sol, chaîne sans démarrage, portée warp, instances (relevé 29/11/2026)

### Récompense d'item : `Count` <= `StackSize` (02/12/2026)

**Symptôme** : à chaque chargement du PDA, `-WRN- Malformed item reward
specification in chapter '...': count too high` (3 chapitres de contrats à
paliers).
**Cause** : `StreamProviderConnectionToken` valide chaque `RewardData` :
`reward.Count > max stack` de l'item (`ItemsConfig.ecf`, `StackSize` hérité
du `Ref`). `PentaxidCrystal` a une pile de **50** ; les lots donnaient
60/60/120.
**Correctif** : découper en plusieurs entrées ≤ pile (60 → 50 + 10,
120 → 50 + 50 + 20) — totaux conservés. Fait dans le générateur
(`tools/_frontier_pda.py`, `PALIER_LOT`) et dans le PDA livré, dev + prod.
**Contrôle** : `scan_pda_reward_stack` (warning prélaunch : lit la pile
dans l'ItemsConfig du scénario, `Ref` compris) + test
`tests/test_launch_check.py::test_pda_reward_above_stack_is_warning`.

### `SpawnEnemy` : 4 champs
`SpawnEnemy: <n>;<EClass>;<distance m>;<faction>` dans
`OnActivatePlayfieldOps` — forme du corpus vanilla (9 usages, toujours avec
un `SubjectKilled` sur les mêmes classes dans la tâche) :
`'SpawnEnemy: 2; AssaultCyborgDamaged; 50; Warlord'`.
- soldat ou créature AU SOL, à la distance donnée du joueur (corpus : 20 à
  70 m) ; une ligne par classe ;
- la classe donne l'allure, les PV et l'arme ; le 4e champ impose la
  FACTION (un nom de `Factions.ecf`) — un `SoldierHumanMale*` en faction
  `Pirates` est un pirate ;
- le `Names:` du `SubjectKilled` qui compte la vague = les EClass spawnées ;
- lancer le DOUBLE de ce qu'il faut abattre : des tiers (tourelles, PNJ,
  vaisseaux) en tuent une partie et la tâche ne compte que les kills du
  joueur (vécu 29/11 sur une contre-offensive).

### `RewardedChapters` seul : déblocage SANS démarrage
`RewardedChapters` (niveau chapitre) rend un chapitre `WhenRewarded` visible
et prenable. Corpus vanilla : 213 usages, dont 2 seulement accompagnés de
`ActivateChapterOnCompletion` — sans cette dernière clé le chapitre suivant
n'est PAS démarré : le joueur l'active quand il veut. Le premier d'une telle
chaîne doit être `Always`/`Always` (personne ne le débloque).
Controle : `tests/test_frontier_endgame.py::test_offensive_finale_chaine_manuelle`.

### Portée warp : propriétés du BLOC
`WarpDrive` (Id 720, MS) : `RangeAU: 24` (à l'intérieur d'un système),
`RangeLY: 30` (d'un système à l'autre), `CostPerAU: 2`, `CostPerLY: 1`,
`ItemPerAU: PentaxidCrystal`, `RangeKM: 20000` (micro-warp).
`WarpDriveSV` (Id 1435) : `RangeAU: 15`, `RangeLY: 0` (pas d'interstellaire).
`TeleporterBA` : `RangeLY: 0` (« 0 = secteur courant seulement ») ;
`TeleporterBAEpic` : `RangeLY: 300`. Aucun plafond global trouvé dans
`gameoptions.yaml`, `GlobalDefsConfig.ecf`, `GalaxyConfig.ecf` : un système
placé à plus de `RangeLY` unités de tout système joignable est hors de
portée des moteurs standard.

### Instance : un système caché hors galaxie + un bloc `Instance`
Modèle du jeu de base (coupe Hekaton) : un système à part,
```yaml
  - Name: ArkenianRacing
    StarClass: ArkenianRepublic
    HideFromMap: true
    HideFromSearch: true
    Coordinates: [0, 1000, 0] # INSTANCE SYSTEM - Far outside of the galaxy
```
dont le playfield d'instance porte :
```yaml
Instance:
     Time: 5           # minutes avant expulsion
     MaxPlayers: 4
     PortalOpen: 180   # secondes
     Cooldown: 1
     EnterWithEmptyInventory: True
     AllowBlueprints: True
```
- l'entrée se fait par un POI téléporteur (bloc `Portal`, Id 1373,
  `AllowedInBlueprint: false`) : le nom affiché du playfield dans
  `Sectors.yaml` est celui qu'utilise le POI ;
- côté PDA, l'entrée se détecte par `ChapterActivation: PlayfieldEntered`
  avec ce nom (`IceTrack`) ;
- en dialogue, `TeleportThroughJumpgate('Device@Structure:Playfield@System')`
  téléporte le joueur AVEC son vaisseau (exige d'être à bord).

### `playfield.yaml` legacy : une clé inconnue = playfield non chargé (30/11)
Deux formats coexistent et n'ont PAS la même classe : `playfield.yaml`
(ancien, type `PlayfieldYamlData`) et le couple `playfield_static.yaml` /
`playfield_dynamic.yaml` (en espace : `space_dynamic.yaml`). Une clé valide
d'un format n'existe pas dans l'autre.
Vécu 30/11 : `Resources:` (clé de `space_dynamic.yaml`) recopiée dans le
`playfield.yaml` de deux playfields spatiaux. Au boot du dédié :
« Property 'Resources' not found on type 'PlayfieldYamlData' » puis
« Could not load .../Playfields/<Nom>/playfield.yaml: the game will not
start correctly », « Exception: Playfield <Nom> has unknown playfield type
Undefined », et le serveur n'atteint JAMAIS « Server started listening ».
Le lint YAML ne voit rien (la syntaxe est valide) ; le client ne dit rien
tant qu'on ne charge pas le playfield.
Correctif : retirer la clé — un playfield spatial legacy n'a pas de
`Resources:` (les astéroïdes se déclarent dans `space_dynamic.yaml`).
Contrôle : `scan_playfield_legacy_keys` (prélaunch, erreur ; liste des clés
du corpus 1.20, 166 fichiers). Preuve : boot du dédié sur une copie
(`core/dedi_boot_check.py`) — 465 playfields chargés, « listening ».

### POI auxiliaire (`IsAuxPOI`) sans ancre : jamais posé (30/11)
Un POI marqué `IsAuxPOI: True` ne naît pas tout seul : il apparaît **autour
d'un POI qui le cite** dans `AuxiliaryPOIs: [...]`. Sans cette ancre il n'est
**jamais placé, quelle que soit la graine** — et un `NearPoi:` sur son nom
n'a aucun marqueur en jeu, sans un mot au log.
Vécu 30/11 : une cible de chapitre visait un groupe déclaré `IsAuxPOI: True`
+ `SpawnPOINearRange` mais cité par personne ; la mission était donc
impossible dans toutes les parties, alors que le YAML « contenait » la
cible (le bilan prélaunch ne vérifiait que sa présence dans le fichier).
Correctif : viser un groupe réellement posé — vérifiable dans une sauvegarde
en lisant `Playfields/<monde>/ents.dat` (une chaîne par POI : nom, prefab,
groupe) ; sinon le citer dans l'`AuxiliaryPOIs:` d'un POI voisin (exige une
nouvelle partie, le monde n'est généré qu'à la création).
Contrôle : `aux_sans_ancre` dans le garde-fou d'écriture des chapitres de
fin (`tools/_frontier_endgame.py`) — `IsAuxPOI` sans ancre = refus d'écrire.

### Carte galactique : elle travaille en SECTEURS, la sélection décroche au loin (30/11)
`SectorsPerLY: 100000` : 1 AL = 100 000 secteurs (`GalaxyConfig.ecf`), et la
galaxie est bornée par `Radius: "0, 1400"` (affichage : `1500`). Conséquence
mesurée en jeu : un système placé à ~1000 AL du centre est bien chargé
(`Loaded sector file ... with N playfields`) mais un clic sur son icône
produit `Sector (99999980, 0, -100000020) cannot be selected. Ignoring` —
l'erreur de précision du clic (10 à 20 secteurs à cette distance) dépasse la
largeur des portes de warp, qui font **±4 secteurs**. Les systèmes vanilla
sont tous à **≤ 347 AL** du centre (erreur de 1-2 secteurs), c'est la bande
où la carte reste fiable. Autres effets : la carte est un plan **x/z** (le Y
ne déplace pas l'icône — un système à `[x, 900, z]` se dessine comme
`[x, 0, z]`), et au-delà de `Radius` il n'est ni dessiné ni cherchable.
Vécu 30/11 : **« tracer la route » n'est pas une source de vérité** — sur
un système lointain il pose un relais arbitraire (un système à ~200 AL dans
la direction) ou répond « saut hors de portée » alors que la portée du bloc
suffit largement. La commande « Sélectionner » pose la cible réelle
(cap + distance exacts) et c'est elle qui compte pour le saut.

Correctif : placer le système dans la bande des systèmes vanilla.
**La distance ne peut PAS servir de verrou** dans une galaxie
`GalaxyMode: Regions` : `Generating stars=36440` au chargement peuple toute
la galaxie, il y a des étoiles procédurales à quelques AL de n'importe quel
point (mesuré : 12 AL). Un verrou d'accès exige donc un portail à point
d'arrivée, pas une distance.
Autre piège de carte : un playfield **`PlayfieldType: Moon` dans son propre
secteur n'est pas dessiné** — une lune doit être une entrée du secteur de sa
planète, avec un offset.

### Portail : la cible est un appareil sur une structure, pas un playfield (30/11)
Un bloc `Portal` (`Class: Portal`) ne sait pas viser un playfield nu. La
cible est la chaîne `DeviceName@StructureName:PlayfieldName@SolarSystemName`
(doc livrée avec le jeu : `Playfields/+ExampleInstance/playfield_static.yaml`,
où un portail « vers une instance » peut omettre `@Systeme`). Dans un `.epb`,
elle est stockée en trois propriétés : `Entity = DeviceName@StructureName`,
`PF = playfield`, `SS = système` — mesuré sur `BA_Racing_Inst_PortEnter.epb`
(`Entity = StartRace@Start Finish`, `PF = IceTrack`, `SS = ArkenianRacing`).
Vécu 30/11 : un portail construit par le joueur et nommé comme un simple
playfield répond `igmPortalNoTarget` — « Aucune destination de portail
définie » — parce qu'il n'existe **aucun appareil nommé sur une structure
nommée** à l'arrivée. Un système neuf n'en a pas : le portail ne peut donc
pas l'ouvrir.
Correctif retenu : rendre le système **visible** et le placer hors de portée
par la DISTANCE (708-981 AL contre 30-60 AL pour les moteurs standard,
`RangeLY: 2000` pour le moteur dédié), avec les **6 secteurs
`SpaceWarpTarget`** autour du soleil — sans eux le routeur warp crashe
(`scan_sun_warp_targets`). Une sauvegarde existante a sa PROPRE copie de
`Sectors/Sectors.yaml` : c'est elle que le moteur charge, il faut patcher
les deux (scénario + sauvegarde), aucun redémarrage de partie nécessaire.




## Membre d'EGroup d'une classe absente d'EClassConfig : le scenario ne demarre pas (03/12/2026)
Symptome : au lancement du scenario (avant tout choix de playfield), le log
porte `Missing entity class internal id=<n> in group=<G> in entity groups`
puis une exception dans `DialogEditor.OrderVector` ; le jeu ne va pas plus
loin. Un groupe **jamais reference par aucun playfield** suffit a faire
echouer le chargement : `EGroupsConfig.ecf` est lu en entier au demarrage.
Cause : chaque membre d'un EGroup (`Nom: "min, max"`) est resolu en classe
d'entite ; un nom absent du `EClassConfig.ecf` du scenario casse la lecture.
Vecu 03/12 : la passe de realisme (`core/ai_realism.py`, groupe
`faction_groups`) a recopie de RE2-FR `PolarisDronePatrol`
(`Eden_PolarisMiningDrone`, `Eden_PolarisSalvageDrone`) et
`PirateHoverPatrol` (`DroneHoverZiraxLaser`, `DroneHoverZiraxRocket`).
Frontier-FR ne definit **aucune** classe `Eden_*` ni `DroneHover*` : les
groupes venaient d'un scenario qui, lui, les a.
Correctif : remplacer le membre par une classe definie dans le scenario
(Frontier : `DroneSmallPolarisLaser`, `DroneSmallPiratesCannon`) ou retirer
le groupe ET ses references de playfield. Controle permanent :
`scan_egroup_unknown_classes` (prelaunch, erreur) compare tout membre cote
`EGroupsConfig.ecf` aux noms d'`EClassConfig.ecf` ; la passe `faction_groups`
n'ecrit plus un groupe (ni ses references) si ses classes sont absentes.
Lecon : une classe d'entite n'est portable entre scenarios que si le
scenario cible la definit — RE2-FR n'est pas la base commune de Frontier-FR.


## Contenu de passe non resolu dans le scenario : classes et prefabs morts (03/12/2026)
Symptome : aucun au lancement — c'est le piege. Les playfields portent des
`Name:` qui ne correspondent a RIEN : drones spatiaux jamais spawnes,
patrouilleurs jamais poses. Vecu 03/12 sur Frontier-FR : **494 references a
des classes d'entites** et ~200 blocs de patrouilleurs ecrits par les passes
de conflit avec le contenu de RE2-FR :
- `_SPACE_DRONES` citait `DroneSpaceZiraxLaser/Plasma`,
  `DroneSpacePolarisBeamLaser`, `DroneSpaceTraderRailgun` (inexistantes
  dans la vanille, seulement dans RE2-FR) et le repli
  `Eden_SpaceDroneBanditT1` (RE2 uniquement) ;
- `_VESSELS` citait `R2PV_ZiraxCutter01`, `R2OPV_PolarisCutter01`,
  `ROPV_*`, `OPV_ARCBronco` et l'escorte `DroneHoverZiraxLaser` (idem).
Cause : les tables de contenu des passes sont ecrites pour UN scenario ;
aucune ne verifiait son existence dans le scenario cible. Le prelaunch ne
regardait que `Entities:/Names:` et `Prefab:`/`PrefabName:` — pas les
`DroneBaseSetup` (classes) ni les `PlanetVessels` (prefabs).
Correctif :
- tables ramenees aux classes et prefabs de la VANILLE
  (`DroneSpaceZiraxArtillery/Cannon/Rocket`, `...PolarisLaser/LaserBolt`,
  `...TraderPlasma/PlasmaRocket` ; `OPV_ZiraxCorvette3C`,
  `OPV_PolarisCorvetteKF762`, `OPV_KrielAccipiter`, `OPV_FarrGuardian`,
  `OPV_ARCSlayer`...) et repli filtre sur l'`EClassConfig` du scenario
  (`_space_drone_names`) ;
- `_vessel_items` n'ecrit plus un patrouilleur dont le `.epb` manque ;
- controle prelaunch `scan_playfield_spawn_classes` (avertissement) et
  `_check_vessel_prefabs` (avertissement, `PlanetVessels` seulement —
  `SpaceVessels` porte des GROUPES comme `OPVFarr`, pas des prefabs) ;
- les anciens noms sont dans `_RETIRED_VESSELS` : un re-run de la passe les
  retire (`# conflict:auto`), pas d'edition manuelle.
Regle : un nom de contenu ecrit par une passe (classe, prefab, bloc, item,
groupe, faction) doit etre resolu dans le scenario cible, sinon la passe
l'ignore et le dit. Les presets multi-scenarios existent deja
(`template_autogen.py` : liste de candidats avec repli).


## Templates en double pour une meme sortie : « same key » a chaque device (03/12/2026)
Symptome : au demarrage d'une partie (capsule de depart), le log porte
`An item with the same key has already been added. Key: 2048` (puis 8794)
dans `ActivatorSettings.BatchBuildDevice`, appele par
`TemplateSerializer/PackageFactory.createTileEntity` — une exception par
device, le jeu continue mais le device est mal initialise.
Cause : `BatchBuildDevice` construit un dictionnaire `sortie -> template`
PAR STATION (`Target`). Deux Templates qui produisent le MEME objet pour une
station commune levent l'exception. Vecu 03/12 : Frontier-FR portait **40
noms en double** (jusqu'a 5 copies du meme bloc, 126 blocs en trop) : des
recettes importees plusieurs fois a cote des recettes manuelles
(`Licence_Frontier`, cibles reduites).
Correctif : un seul template par sortie et par station. Les variantes de
meme nom pour des stations DISJOINTES restent legitimes. Le fichier a ete
dedoublonne en gardant la PREMIERE occurrence (la recette manuelle de
Daflo), et le prelaunch le verifie desormais :
`scan_template_duplicate_outputs` (erreur) calcule l'ensemble `Target` de
chaque bloc et signale toute intersection. Defaut sans `Target:` = `LargeC` ;
`Target: ""` = aucune station.
Source des doublons (03/12) : le bouton « Generer les recettes » de la
fenetre Prix marche (`core/market_balance.py`, `apply_recipes`) ajoutait sa
recette a chaque clic pour des objets qui avaient DEJA un template, quand
leur recette existante n'etait pas valorisable (ingredient sans prix ->
statut famille/cousin). `plan_recipes` exclut desormais tout objet dont le
template a une cible non vide (« template deja present »), et
`apply_recipes` re-verifie le fichier et ignore un plan perime.

## `ForceAttack` vers une faction non declaree : erreur au demarrage (03/12/2026)
Symptome : `-ERR- Faction.ecf: faction with name 'Eden_Defender' not found`
au lancement du scenario, relation d'attaque ignoree (pas de crash).
Cause : `pass_force_attack` ecrivait `Eden_Defender` (nom de la faction du
joueur dans RE2) comme unique cible des factions exemptees de guerre NPC,
meme dans un scenario qui ne declare pas cette faction (Frontier).
Correctif : la passe ne cite la faction joueur que si elle est declaree
dans le `Factions.ecf` du scenario ; sinon elle retire la ligne
(`Unfriendly: true` porte deja l'hostilite joueur). Controle prelaunch :
`scan_factions_force_attack` (avertissement), qui compare chaque cible des
`ForceAttack:` aux blocs `{ Faction Id: ..., Name: "..." }` du meme
fichier.


## IA : cles et limites verifiees dans le client 1.20 (03/12/2026)
Releve dans les sources decompilees (`src_full2`, classes reelles) ; chaque
cle est lue par le moteur, mais plusieurs sont silenceuses quand elles sont
fausses :
- `AITask-N` : registre `ToolboxOptions` de **53 noms** ; un nom inconnu leve
  « AI class not found! » (entite non initialisee), et la numerotation doit
  etre **contigue** (le parseur s'arrete a la premiere tache absente).
  `AITarget-N` : 6 valeurs (`EntitiesAround`, `DroneDetection`,
  `PlanetVesselDetection`, `OnHurt`, `Entity`, `Entity500m`).
- `AttackableTypes` (TargetSensor) : seuls **9 tokens** sont testes
  (`Animal, Player, HV, SV, CV, PlayerBike, BA, NPCFighter, EnemyDrone`) ;
  `Civilian/Cyborg/Trader/TroopTransport` sont ignores en silence.
- `MovementController` : 4 valeurs (`GroundMovement`, `BigSizeFly`,
  `SmallSizeFly`, `SmallSizeSwim`).
- `AlertSensor` : `FriendAlertRadius`/`FriendAlertProbability` valent **0**
  par defaut (aucune propagation entre allies) — **a laisser a 0** : une
  valeur non nulle est un amplificateur du crash de recyclage des cibles IA
  (section « ArgumentNullException … key », 08/12) ; `AlertFromFriendDeath` 60 ;
  `AlertLevelDrop` 10 ; `NoiseMaxDistance` 50.
- `FearSensor` : `MaxFear` 50, `FearFromFriendDeath` 15 ; `HideSensor`
  `AlertMitigationFactor` 1 ; `BodySensor` faim/soif 0.
- `Hints` : cles **libres** lues par nom dans les arbres (`IsHunting`,
  `IsScavenger`, `AttackWaitAfterAttack`, `AttackMaxCount`,
  `AttackRoarBeforeAttack`, `IsRanged`, `Search*`...) ; `IsScavenger` et
  `IsHunting` ne sont lus que dans `{ Child Hints`.
- `GroupLeaderPriority` est lu mais aucun consommateur n'est visible cote
  client : effet non prouve.
- Vaisseaux : `Mission` n'accepte que `SpacePatrol`, `Freighter`,
  `Immobile` (toute autre valeur — `PlanetPatrol` de la vanille — ne cree
  aucune sous-tache) ; `Probability` defaut 1 ; `PauseTimeOnStart` defaut 0 ;
  `RangePatrolTask.Radius` borne a 0,5 x taille du prefab, `DistToGround`
  minimum 80 ; `AttackCVCircleAround` (propriete, defaut 100).
- `BAIConfig.ecf` : `BehaviorPoolPreload` uniquement, doublons ignores
  (premier gagne) ; un arbre non precharge est charge au premier spawn.
- `BehaviorPoolPreload` sur un chemin **inexistant** : logue `-ERR- Behavior
  does not exists: ...` a chaque chargement de playfield (vecu 04/12 :
  `Behaviors/Activities/AnimalMeleeAttack` ecrit alors que le vrai arbre est
  `Behaviors/Actions/AnimalMeleeAttack`). Le pool est alors ignore ; la
  source des noms valides est la chaine `Behaviors/...` de
  `Client/Empyrion_Data/resources.assets` (`scan_ai_config` la lit, 0,4 s,
  cache processus).
- Prefab : un `.epb` dont l'en-tete `Name` est vide (ex. `BA_EmptyPlane`)
  n'est **pas indexe** comme blueprint -> « Blueprint with filename ... not
  found » et le groupe de POI qui le cite est ignore.
Controles ajoutes : `scan_ai_config` (prelaunch ; erreur pour un nom
inconnu, avertissements pour le reste — dont un arbre `Behaviors/...` absent
de `resources.assets`) et `scan_poi_group_blueprints` (erreur).


## Demontage d'une structure : coordonnees `GetBlock` et offset Y +128 (04/12/2026)
- **Symptome** : un scan `MinPos..MaxPos` d'une structure via
  `IStructure.GetBlock(x, y, z)` ne rend que de l'air (ou rien) alors que la
  structure est pleine.
- **Cause** : `MinPos`/`MaxPos` sont en coordonnees de structure decalees ;
  `GetBlock` attend la couche Y du chunk (0..255). EmpyrionScripting ajoute
  **128** a Y avant chaque lecture (`min.y + 128`, `max.y + 128`) ; les
  dialogues RE2-FR ecrivent deja `GetBlock(3, 129, 7)`.
- **Correctif** : appliquer `+128` sur Y dans la boucle de scan (et garder
  les coordonnees decalees pour `GetBlock`/`ParentBlock.Set`).
- **Limites constatees** : retirer un device multi-blocs = `ParentBlock.Set(0)`
  (pas le bloc enfant) ; laisser le noyau (`Class: Core`) sinon la structure
  s'effondre ; `IContainer.AddItems` renvoie `PrintProcess` (0) meme quand
  l'ajout a lieu -> mesurer le stock avant/apres ; une boite de scan de plus
  de ~2 M de cases fige le client, la refuser.
- **Mise en oeuvre** : `core/console_apps.py` (`_fonc_decon`), page d'aide
  `SharedData/Console_Aide.html`.


## Troupes de debarquement : capteur « BA » seul = defenseur ignore (06/12/2026)
- **Symptome** : un transport de base lache ses soldats ; ils attaquent les
  structures mais le joueur peut passer devant eux, et tuer l'un d'eux ne
  declenche aucune reaction des autres.
- **Cause** : `ZiraxMinigunBaseAttack` / `ZiraxShotgunBaseAttack` remplacent
  le `VisionSensor` du parent par `VisibleSubTypes: "BA"` (bases seulement).
  Le `TargetSensor` herite contient bien `Player`, mais la vision ne le voit
  pas : l'entite ne peut pas acquerir le defenseur comme cible.
- **Correctif** : `VisibleTypes` avec
  `Player,HV,SV,CV,BA,PlayerBike,NPCFighter,EnemyDrone` et `TargetSensor`
  avec `BA` + `Player` ; vitesses du Zirax normal (0.3 / 0.8 / 1.5).
- **Controle** : `scan_base_attack_vision` (prelaunch, warning) + test
  `tests/test_launch_check.py` ; la vision reste BA-only = alerte.


## Attaques de base : pas de fourchette aleatoire par transport (06/12/2026)
- **Symptome** : on veut 2 a 5 transports de troupes par attaque et 5 a 10
  soldats par transport, avec une part de hasard.
- **Cause** : `FactionWarfare.ecf` n'expose pas de `CountMinMax` par
  transport. Le nombre de transports se regle par `OptimalCount`/`MinCount`
  du scenario ; l'effectif d'un transport par `CountLvl1` +
  `CountPerLevel * niveau`. Le seul hasard natif est le prix de la vague
  (`BaseAttack_ScenarioPrice`) et le choix de la variante de scenario.
- **Correctif applique** : variantes `BALevel*`/`BAT*` a 2/3/4/5 transports
  (`MinCount: 2`, `OptimalCount: 5`, `MaxPriceMultiplier: 5`) ; transports
  a 5 soldats au niveau 1, ~10 au niveau 10 (`CountLvl1` 5,
  `CountPerLevel` 0.5 ; 2+3 et 0.25 pour les deux rampes).
- **Limite** : ce n'est pas un tirage uniforme 5-10 par transport ; un vrai
  `Random(5,10)` demanderait un script C#/PDA accroche a l'attaque de base.
- **Contrainte** : `MaxSpawnedEnemies` 60 en solo / 20 en multi ; 5x10
  soldats + drones peut plafonner en multi et peser sur les performances.


## ScenarioGroup sans Scenario : repli Zirax passif (06/12/2026)
- **Symptome** : une attaque est annoncee par une faction (ex.
  Wastelanders) ; le log dit « BA attack: Scenario not found: price 37 for
  faction [Wastelanders] », puis des unites **Zirax** apparaissent et
  restent passives, meme quand on leur tire dessus.
- **Cause** : le `FactionSettings` declare `ScenarioGroup: X` mais aucun
  `Scenario` n'a `IsInGroups: "X"` ; le moteur prend un scenario de repli
  (Zirax) et les unites gardent la faction Zirax, neutre/alliee au joueur.
- **Correctif** : un `TroopTransport<Faction>Small` + 4 variantes
  `BAT1..4` `IsInGroups: "<X>"` par faction manquante ; 18 factions
  concernees (Wastelanders, UCH, Trader, Polaris, etc.).
- **Controle** : `prelaunch`/`scan_warfare` 0 erreur, boot dedie 504.


## Warning `RingAura04` : prefab `DestroyBlocksWeapon` (07/12/2026)
- **Symptome** : chaque tir des troupes de base spamme
  « The referenced script on this Behaviour (Game Object 'RingAura04') is
  missing! » (et une ligne `<null>`).
- **Cause** : le particle `RingAura04` du prefab vanille
  `DestroyBlocksWeaponPrefab` porte un MonoBehaviour dont le script n'est
  pas dans la build. L'item `DestroyBlocksWeapon` (arme anti-blocs des
  soldats de base) utilise ce mesh.
- **Correctif** : remplacer le `Meshfile` de `DestroyBlocksWeapon` par
  `EMPAttackBlocksWeaponPrefab` (propre). La classe `DestroyBlocks` et les
  stats (45, x10 metal, x20 hull) sont conservees ; le prefab fautif n'est
  plus instancie.
- **Limite** : le modele tenu change (arme EMP au lieu de l'arme anti-blocs) ;
  les degats anti-blocs restent ceux de `DestroyBlocks`.


## Overflow `ConditionService` : `FactionSettings` incomplets (07/12/2026)
- **Symptome** : `ba w <scenario> 40` sur une faction ajoutee levait
  `OverflowException: Value was either too large or too small for an
  Int32` dans `ConditionService.BuildTemplate` (`Convert.ToInt32(double)`),
  et `BaseAttack Units:` restait vide.
- **Cause** : les `FactionSettings` des 18 factions sans base attack
  n'avaient pas les enfants `BaseAttack_TargetBaseSuitability`,
  `BaseAttack_TimeBetweenAttacks`, `BaseAttack_ScenarioPrice` ; le service
  calculait un prix/condition avec une valeur manquante (0), d'ou une
  division par zero / `Infinity`, refusee par `Convert.ToInt32`.
- **Correctif 1** : ajouter les trois enfants standard (12001/20, 30/10 h,
  25-40/110-130/200-232, multiplicateur 0.1) aux 18 `FactionSettings`.
- **Deuxieme cause** : `ConditionService.BuildTemplate` fait
  `Convert.ToInt32(Selection.colorInitialized * (float)prix)` ; ce float
  est le `RequestedUnitStrengthMultiplier` du `Child Unit`. Les 72 nouveaux
  scenarios `BAT1..4` ne l'avaient pas -> NaN -> overflow.
- **Correctif 2** : ajouter `RequestedUnitStrengthMultiplier: 1` aux 72
  (`XenuBAT`/`RadosBAT` l'avaient deja) **et aux 16 `BALevel`** Zirax, qui
  ne l'avaient pas non plus (attaque Zirax prix 33 : 1 transport).
- **Controle** : `prelaunch` 0 erreur, boot dedie 504 ; tester
  `ba w WastelandersBAT1 40` (2 transports) et `WastelandersBAT4 80` (5).

## `ba w` debug : overflow client `ConditionService` (07/12/2026)
- **Symptome** : `ba w <scenario> 40` leve encore
  `OverflowException` dans `ConditionService.BuildTemplate` alors que les
  `FactionSettings` et `RequestedUnitStrengthMultiplier` sont corrects.
- **Cause** : `ba w` passe par le chemin **debug client**
  (`DatabaseSettingsConnectionToken` -> `DriveManager`/`FileHelper` ->
  `ConditionService`/`FileConverter`), distinct du **scheduler d'attaque
  serveur**. Le `Selection.colorInitialized` du `FileConverter` n'est pas
  le `RequestedUnitStrengthMultiplier` (champ obfusque, table de chaines
  chiffree).
- **Contournement** : tester une **vraie** attaque (laisser le scheduler
  Wastelanders); le chemin serveur spawn les unites et logue
  `BaseAttack Units:`. Le debug `ba w` peut rester casse (bug client
  vanilla) sans bloquer le gameplay.

## Attaque de base : 1 transport au lieu de 2-5 (07/12/2026)
- **Symptome** : l'attaque reelle spawn 1 transport malgre
  `OptimalCount: 2-5` / `MinCount: 2`.
- **Cause** : le transport `TroopTransport*Small` coutait 16 CP
  (19.98 au niveau 1) ; le prix d'attaque 37 n'en achete qu'un. `MinCount`
  n'est pas une garantie si le budget ne suit pas.
- **Correctif** : `CommandPointsLvl1: 4`, `CommandPointsPerLevel: 1` sur
  les 24 transports small ; 5 transports = 20 CP, dans le prix 37.
- **Revenu en arrière (08/12/2026, 1.1.1)** : ce coût bas amplifiait le
  crash moteur `ArgumentNullException … key` (voir section ci-dessous) ;
  les 24 transports sont revenus au coût vanille `16` / `3.98` avec
  `MinCount: 1` sur leurs 84 scénarios, contrôlé par
  `scan_base_attack_stability`.

## Troupes passives : `HideSensor` du `ZiraxShotgun` (07/12/2026)
- **Symptome** : sur 6 soldats debarques, 4 ne bougent pas (3 fusils a
  pompe + 1).
- **Cause** : `ZiraxShotgun` porte `HideSensor AlertMitigationFactor: 0.6`,
  herite par `ZiraxShotgunBaseAttack` ; les fusils a pompe restent passes.
- **Correctif** : `HideSensor AlertMitigationFactor: 0` sur la variante de
  base + `ViewAngle: 180` sur les capteurs des deux variantes (110 -> 180).
- **Suite (183)** : `HideSensor`/`ViewAngle` ne suffisaient pas ;
  `ZiraxShotgun` porte aussi des `Hints` d'embuscade
  (`AttackApproachTarget: 90`, `AttackRoarBeforeAttack: 1`,
  `AttackWaitAfterAttack: 4`, `FireWeaponDurationMultiplier: 0.1`). Les
  remplacer dans `ZiraxShotgunBaseAttack` par ceux du Zirax normal
  (`AttackApproachTarget: 0`, `AttackOptimalDistance: 20`,
  `AttackWaitAfterAttack: 2`, `AttackMaxCount: 3`, sans roar).
- **Transport qui repart sans déposer** : comportement natif de
  `DroneTroopsTransportBaseAttackSmall` quand le point de dépose est
  bloqué ; le scénario fournit 4 transports, 3 déposent. Pas de donnée à
  corriger.

## Butin : 20 entrées par conteneur et dilution (07/12/2026)
- **Symptôme** : 57 classes de civils partagent un conteneur de 3 entrées
  avec `Count: 1` ; 42 classes de fusiliers en partagent un de 6. Chaque
  kill redonne les mêmes objets, et un tirage peut ne rien donner.
- **Cause** : le moteur boucle sur les index `Name_i`/`Group_i` **0..19**
  (au-delà, la ligne est écrite mais jamais lue) ; `Count` est le nombre
  de tirages, pas une garantie. Enrichir un conteneur **dilue** les
  entrées existantes : un keycard à 0,2 dans 5 entrées ne pèse plus pareil
  dans 18. Les `LootGroup` sont le réservoir (jusqu'à 47 items observés),
  pas les `Name_x`.
- **Correctif** : remplir les index libres avec des `Group_x` (pas
  seulement des `Name_x`), monter `Count` (2-4 selon la famille), garder
  les objets de progression (keycards, rapports) en tête avec un poids
  renforcé, et ajouter une couche rare à poids faible. Ne jamais dépasser
  l'index 19. Contrôle : `scan_loot_references` + `scan_container_slots`.
- **Limite** : la sémantique exacte de `Count`/`param1` (tirage pondéré ou
  probabilité indépendante) n'est pas documentée ; le rendu réel se
  vérifie en jeu, la simulation ne prouve que la table.
- **Groupe commenté = groupe absent** (07/12/2026) : `PistolAmmo` était
  commenté dans `LootGroups.ecf` (`# { +LootGroup Name: PistolAmmo`) mais
  référencé par 6 conteneurs. Le jeu jette au démarrage
  `System.Exception: Missing lootgroup 'PistolAmmo' in container 16`
  (`ConnectionLoader.TestOptions`), avant même de charger le playfield.
  Un scan qui compte les lignes commentées comme des définitions ne voit
  rien : `scan_loot_references` ignore désormais tout ce qui suit `#` et
  un test pytest couvre le cas. Corriger la référence, pas le commentaire.

## Butin des prefabs : `LootList` de bloc et `Count: 1` (07/12/2026)
- **Symptôme** : les cargos, frigos, armoires et caisses tribales des POI
  ne donnent qu'une seule pile, souvent la même.
- **Cause** : un bloc conteneur (`CargoContainerSmall`, `FridgeMS`,
  `TribalBox`, `ScifiContainer1`…) porte `LootList: N` dans
  `BlocksConfig.ecf` ; `N` est l'Id du conteneur dans `Containers.ecf`.
  La plupart sont à `Count: 1` : 19 entrées ne changent rien, un seul
  tirage sort. Le prefab `.epb` n'a pas à être modifié : le moteur lit le
  `LootList` du bloc. 68 (45 567 instances) et 76 (26 870) dominent.
- **Correctif** : `Count: 2` sur les conteneurs pauvres, groupes
  `Frontier_*`/thématiques dans les index libres, remplacement de 3
  entrées dans 68 (plein). Les rares restent à 0,3-0,5 % sur les gros
  volumes (un cargo de fret peut avoir 1 500 conteneurs) et 1-2 % sur les
  petits.
- **Vides volontaires** : 1, 3, 13, 23, 25, 37, 47, 106 (réservoirs
  O2/carburant/pentaxid, attachments drill/saw, AIDroneBay) ne sont pas
  des coffres. 91/93 sont des tables internes Eleon (Progenitor) : ne pas
  les créer.
- **Contrôle** : `scan_loot_references` vérifie chaque `LootList` de
  `BlocksConfig` (conteneur existant, vide non déclaré, `Count: 1` +
  pool pauvre) ; test pytest. Le boot dédié ne voit pas ces références :
  c'est le scan qui fait foi.
- **Limite** : les conteneurs sont remplis au spawn du POI. Un POI déjà
  généré peut garder son ancien contenu ; un POI neuf, un reset de
  playfield ou une nouvelle partie utilise les nouvelles tables.

## POI de faction : `BlueprintFileNames` et variantes (07/12/2026)
- **Symptôme** : une seule base et une seule mine par faction, le même
  prefab sur toutes les planètes ; 2 411 prefabs du scénario ne sont
  listés dans aucun groupe.
- **Cause** : les groupes `Conflict<Faction>Bases`/`Mines` de
  `Prefabs/_PoiGroupsConfig.yaml` ne listent qu'un prefab dans
  `Filters.BlueprintFileNames` ; le jeu tire au hasard dans cette liste.
  `CountMinMax: [1,1]` : la variété ne change pas le nombre de POI.
- **Correctif** : ajouter 2-6 variantes de la même faction dans la liste.
  Prendre des prefabs **petits avec un cœur** (bases 45-2 700 blocs,
  quelques exceptions 5-15 k ; mines 500-12 k), proches des prefabs
  actuels : les gros capitales/villes échouent au placement (« Placing
  FAILED after 2001 max iterations »). Exclure story/quest, joueurs,
  astéroïdes, vaisseaux spatiaux et prefabs de test.
- **Contrôle** : `scan_poi_group_blueprints` vérifie que chaque entrée a
  un `.epb` et un en-tête valide ; prelaunch 0 erreur, boot dédié 504
  playfields, aucune ligne de placement en échec.
- **Limite** : `core/conflict_warfare.py` régénère ces listes avec **un**
  prefab par faction ; une régénération écrase les variantes. Relancer
  `C:/Dev/_frontier_tools/poi_variants.py` après. Les playfields déjà
  générés gardent leurs POI ; un playfield neuf/reset montre les variantes.

## Vaisseaux : `SpaceVessel` groupes, `PlanetVessels` prefabs (07/12/2026)
- **Symptôme** : 17 prefabs pour 456 entrées `PlanetVessels`, 10 noms pour
  37 entrées `SpaceVessel` ; 554 prefabs de vaisseaux ne servent jamais.
- **Cause** : `PlanetVessels > - Name:` attend un **prefab** (le prelaunch
  le vérifie) ; `SpaceVessel > - Name:` accepte un **groupe** ou une
  classe. Les pools sont les `GroupName` d'en-tête des `.epb`
  (`OPVWarlordT3`, `FreighterUCH`, `OPVFarrT3`…). Le générateur
  `core/conflict_warfare.py` écrit un seul prefab par faction.
- **Correctif** : (A) remplacer les groupes `SpaceVessel` à un seul
  membre par des pools de même rôle ; (B) rotation déterministe des
  `PlanetVessels` parmi les prefabs du même groupe/faction (même nombre
  de patrouilleurs) ; (C) pilote `OPVUCHT4` dans `GS_ConflictArid`, le
  contrôle acceptant désormais les groupes ; (D) épaves Immobile
  (`JunkYardSpaceCV`, `CrashedShip`, `Graveyard`) loin des routes.
- **Secteurs vides** : `SpaceEmpty` (59 références dans `Sectors.yaml`)
  n'avait aucune `SpaceVessel` : 0 vaisseau en jeu. Ajout d'un bloc
  `DroneBaseSetup.Fixed > MainDroneBase > SpaceVessel` avec 2 cargos,
  3 patrouilles et 1 épave. Sans ce bloc, remplacer des noms ne crée
  aucun vaisseau dans un secteur vide.
- **Généralisation** : 31 templates `space_dynamic.yaml` supplémentaires
  + `LavaTorched_Orbit` + `GS_Ashon2Orbit` reçoivent un cargo et une
  patrouille Pirates `Probability: 1`. Audit : 91/119 templates
  planétaires avec `Conflict*` (27 Sol sûr, GS_Akua tutoriel), 66/91
  dynamiques avec trafic garanti, 11/13 statiques. Exclus : Sol, warp
  targets, instances Story. Rapport
  `C:/Dev/_frontier_tools/galaxy_conflict_audit.txt`.
- **Schéma `DroneBaseSetup`** : sous un `DroneBaseSetup:` **vide**,
  `SpaceVessels:` doit être un **item de liste** (`- SpaceVessels:`,
  6 espaces) ; sinon YamlDotNet jette `Expected 'SequenceStart', got
  'MappingStart'` et le playfield ne charge pas (vécu `Unrir AF1` au boot
  dédié). Sous un item existant (`- FreeDrones:`), `SpaceVessels:` est
  une clé sœur à 8 espaces. 9 templates corrigés après le boot.
- **Contrôle** : `_check_vessel_prefabs` reçoit `prefabs + groupes` ;
  prelaunch 0 erreur ; boot 504 playfields ; aucune ligne
  `Blueprint ... not found` ni `Placing FAILED`.
- **Limite** : la résolution d'un **groupe** dans `PlanetVessels` n'est
  pas prouvée en jeu (le pilote sert à ça) ; si elle échoue, revenir à
  la rotation de prefabs (B). Les vaisseaux sont posés à la création du
  playfield : les parties existantes gardent leur trafic, un reset/nouvelle
  partie montre les variantes.

## `pf` sur playfield dynamique : crash client (07/12/2026)
- **Symptôme** : après la commande `pf` sur le secteur Dambes
  (`NitrogenIce_Orbit`), écran envahi de couleurs vives (2-3 teintes) et
  console saturée d'erreurs.
- **Cause** : `pf` recharge le playfield courant et cherche
  `Playfields/<nom du secteur>/playfield_debug.yaml`. Les playfields
  **dynamiques** (`space_dynamic.yaml`, ex. `NitrogenIce_Orbit`) n'ont pas
  ce dossier : `Sector for playfield 'Dambes Sector' not found` puis
  `DirectoryNotFoundException`, suivi de **1 636 `ArgumentNullException`**
  dans `NetworkEventArgs.CleanActivator` / `MBS.Update`. Le rendu reste
  cassé après la cascade.
- **Correctif** : ne pas utiliser `pf` sur un playfield dynamique.
  Redémarrer le client et recharger la sauvegarde ; la partie est
  récupérable. Pour voir de nouveaux vaisseaux dans un secteur déjà
  généré, il faut un playfield neuf ou une nouvelle partie — `pf` n'est
  pas un reset fiable.
- **Trafic** : Dambes utilise `NitrogenIce_Orbit`, pas `SpaceEmpty` ; son
  template `space_dynamic.yaml` n'avait que des vaisseaux aléatoires
  (probabilités 0,1-0,8, liés aux territoires). Ajout d'un cargo et d'une
  patrouille pirates `Probability: 1` pour garantir du trafic dans les
  nouvelles orbites NitrogenIce.

## `ArgumentNullException … Parameter name: key` en boucle pendant une attaque de base (08/12/2026)
- **Symptôme** : sur Contact Point Alpha, pendant une attaque de la base du
  joueur, le log client émet **toutes les 100 ms** `-ERR- Exception on
  playfield 'Contact Point Alpha'` +
  `ArgumentNullException: Value cannot be null. Parameter name: key`, pile
  `TextFileListConnectionToken.Update` ← `DialogTypeConnectionToken.Update` ←
  `NodeCollectionConnectionToken.Update` ← `QueueQueue.AllocateSymbol` ←
  `World.UnregisterAddin` ← `MenuSiteConnectionToken.AllocateDockingPane` ;
  la session finit par se fermer. Les lignes
  `BA attack: not attacking as there is an ongoing attack (allowed=1,
  ongoing=10)` qui précèdent sont **informatives** (`-LOG-`), pas la cause.
- **Cause** (prouvée dans le IL du DLL 5232, `ilspycmd -il`) : bug moteur
  dans la tenue des cibles de l'IA. Rien dans le scénario ne la déclenche.
  1. Chaque NPC a un capteur de cibles (`BitmapDictionaryConnectionToken`) :
     une liste de jetons (`ServerResolverConnectionToken`), chacun pointant
     une entité. Les jetons sont recyclés dans un **pool statique commun à
     tous les capteurs** (`GroupTableConnectionToken`).
  2. À chaque scan (3 à 5 s) le capteur remplit une file de retrait par deux
     chemins : `RebuildClient` y met les jetons éloignés de plus de 1,2 × la
     distance de détection, `UpdatePartition` les jetons « propagés » (drapeau
     `firstMessage`, posé par `DeletePage` pour une cible transmise par un
     autre NPC dans `BAISubSelectorSelectTarget`). Un jeton propagé **et**
     éloigné part **deux fois** dans la file.
  3. La vidange (`DeployXmlFile`) ne dédoublonne pas : la seconde passe
     retire de la liste, dispose (`RemoveSymbol` : entité, bloc et capteur
     mis à `null`) et **rend le jeton au pool une seconde fois**.
  4. Le pool resort ensuite ce même objet à deux enregistrements. Quand
     l'un des deux le libère, l'autre capteur garde en liste un jeton disposé.
  5. Le minuteur par cible du comportement de groupe
     (`TextFileListConnectionToken.Update`, tick de **0,1 s** — d'où les
     100 ms du log) fait `Dictionary<entité,float>.ContainsKey(jeton.entité)`
     sans garde sur ce jeton → `ArgumentNullException`, une fois par tick, et
     avorte la mise à jour du playfield à chaque fois. Pile réelle :
     `World.UnregisterAddin` → `QueueQueue.AllocateSymbol` (gestionnaire IA)
     → `NodeCollectionConnectionToken.Update` (AIController) →
     `DialogTypeConnectionToken.Update` (AIBehavior) → minuteur.
  Les noms sont ceux de l'obfuscateur : aucune parenté avec les dialogues.
  Le capteur de vision (`BookmarkLayoutConnectionToken`) teste, lui, le jeton
  nulle : l'état « jeton périmé en liste » est prévu par le moteur.
- **Ce que dit le log** : 7 exceptions en 0,5 s (12:58:10,95 → 12:58:11,45,
  une par tick), une à 12:58:17, sortie propre à 12:58:19 (sauvegarde faite).
  Aucune ligne ne nomme l'entité fautive. Attaques : des troupes
  `ZiraxMinigunBaseAttack`/`ZiraxShotgunBaseAttack` étaient déjà là au
  chargement (9 vagues en cours dans la sauvegarde), nouvelles attaques Zirax
  à 12:22 (prix 29) et Wastelanders à 12:26 (prix 30), `ongoing=10` dès 12:28.
- **Écartés** : le HV « fantôme » vu dans la session et les blocs RE2 de la
  bibliothèque de blueprints n'ont aucun lien. Une vague d'attaque ne finit
  que lorsque toutes ses unités ont disparu (`ConfigTokenConnectionToken`,
  pas de délai) et elle est persistée dans la sauvegarde.
- **Amplificateurs propres au scénario** (deux, tous deux corrigés en
  1.1.1) :
  1. **Cible partagée entre alliés** : `AlertSensor >
     FriendAlertRadius/FriendAlertProbability` (défaut moteur 0, absent de
     la vanille) ouvre un second canal de propagation, en plus de celui codé
     en dur. Frontier 1.1.0 l'avait activé sur 13 entités (`ZiraxMinigun`,
     `TalonGuardian`, Raptors, Crawlers, Cyborgs, Golem…) par la passe
     « réalisme IA » de l'éditeur.
  2. **Densité des attaques** : vanille petit transport 16 points /
     2 soldats, grand 24 / 4-5 ; Frontier 1.1.0 : 24 petits transports à
     **4 points / 5 soldats** (`FactionWarfare.ecf`, `Element Name: Unit`).
     À prix égal (30) : jusqu'à 7 transports et 35 soldats. Chaque NPC de
     plus ajoute un capteur qui scanne et propage.
- **Correctif d'exposition (1.1.1)** : `FriendAlert` retiré des 13 entités
  et levier supprimé de `core/ai_realism.py` ; les 24 petits transports
  passent à 16 points / 3,98 par niveau, et le `MinCount` de leurs 84
  scénarios de raid à 1 — sans ça, « Scenario not found » sous 40. À prix
  30 : 1 transport et 5 soldats. Le canal codé en dur reste, au niveau
  vanille.
- **En cas de crash** : recharger la sauvegarde (tous les objets d'IA sont
  reconstruits) ; tuer tous les attaquants, transports compris, sinon les
  vagues restent. Ne pas confondre avec `pf` sur playfield dynamique
  (section ci-dessus : `DirectoryNotFoundException` d'abord, autre cause).
- **Contrôle** : `scan_base_attack_stability` (`core/config_hygiene.py`) →
  avertissement pour un `FriendAlert` non nul ou un transport d'attaque à
  moins de 12 points (les deux transports Zirax à 1 point sont la valeur
  vanille). Test : `test_base_attack_stability_amplifiers_are_warned`.
  L'état fautif lui-même (jeton vidé dans une liste) est runtime : aucun
  contrôle ne le voit.

## GetStructure(id) rend null sur un vaisseau AMARRE : « Structure non chargee »
- **Symptome** : le transfert rapide listait bien la structure (elle est
  dans les entites du playfield) puis refusait tout transfert vers/elle
  avec « Structure non chargee » ; l'ID était pourtant correct.
- **Cause** : `GetStructure(id)` du dialogue ne resout pas les structures
  AMARREES a une autre (hoverbike, HV sur une BA) — elles sont visibles
  dans `ClientPlayfield.Entities` et via `GetDockedVessels()`, mais la
  resolution par id echoue.
- **Correctif** : ne jamais re-resoudre par id dans une session de
  dialogue : stocker la REFERENCE `IStructure` recue a la construction de
  la liste (`core/console_apps.py`, `_fonc_trsrap` pour le transfert
  rapide par numeros, `Frontier_TransVaisseau(nom)` pour designer un
  vaisseau par son nom dans le transfert manuel `@VAISSEAU:DEST` —
  l'ID n'est pas visible dans le menu P). Test :
  `test_transfert_rapide_trs` (`tests/test_console_apps.py`, assert
  `GetStructure(` absent du noeud).

## Capteur volumetrique : invisible depuis l'API mod (dialogues et mini-mods)
- **Symptome** : impossible de lire un capteur volumetrique depuis le code
  de dialogue (pas de declenchement possible d'un rafraichissement
  d'ecran par capteur).
- **Cause** : l'API mod n'expose AUCUN capteur — zero occurrence
  « sensor » dans la decompilation du ModApi 1.20.1, `DeviceTypeName` ne
  contient que Container/Fridge/HarvestCntr/LCD/Light/Portal/Teleporter/
  AmmoCntr, et `ILight` n'a pas d'etat on/off lisible (le pont circuit
  capteur -> lampe -> lecture est donc indetectable aussi). Un capteur ne
  pilote que des circuits (portes, lampes, leviers) cote jeu.
- **Correctif** : boucle `CallLater` toutes les 10 s (pattern radar auto,
  static guard, tourne hors dialogue) qui rafraichit les ecrans d'outils
  — equivalent sans materiel (`Frontier_AutoEcrans`, menu principal de
  la console d'atelier). Verifie en octets dans
  `C:/Dev/empyrion_game_re/src_modapi/`.

## Reservoirs de structure : FuelTank/OxygenTank/PentaxidTank rendent NULL si le bloc est absent
- **Symptome** : `NullReferenceException at
  DialogueFrontier_AppAtelier.Frontier_StatsAfficher()` en cliquant
  RAFRAICHIR TOUS / STATS du vaisseau (log client
  `Client_261209-181512-84`).
- **Cause** : `IStructure.FuelTank` (idem OxygenTank, PentaxidTank)
  rend **null** quand la structure n'a pas du tout le bloc correspondant
  (vaisseau amarre sans reservoir, BA sans generateur...) — pas 0.
- **Correctif** : ne jamais dererencer un tank directement ; lecteur
  garde `Frontier_TxtTank(IStructureTank t)` (`t != null ? ... :
  'n/a'`) dans `core/console_apps.py` ; controle pytest (aucun acces
  brut `.FuelTank.Content` dans l'ECF genere).

## IStructure.DamageLevel : fraction de blocs DETRUITS (pas les blocs abimes)
- **Symptome** : la ligne « Degats % » de l'ecran STATS reste a 0 alors
  que des blocs de la structure sont touches (PV entames).
- **Cause** : `DamageLevel` est un RATIO global (doc API : « 0 = not
  damaged at all .. 1 = completely damaged » ; IL client 1.20.1 :
  `DamageLevel => A / B` sur l'objet stats de la structure). Un bloc
  seulement abime n'entre pas dans le numerateur — il faut des blocs
  DETRUITS. L'API n'expose pas les PV par bloc (`IBlock.Get` rend
  type/shape/rotation/active), donc « % de blocs abimes » est
  impossible depuis un dialogue.
- **Correctif** : ligne renommee « Detruits % » (`core/console_apps.py`)
  + note d'aide. A valider en jeu par Daflo : detruire un bloc complet
  doit faire monter le % (si meme 0 avec blocs detruits, l'adaptateur
  ne rafraichit pas la valeur et la ligne sera a retirer).

## Troupes de debarquement : elles visent le GENERATEUR, le joueur ensuite
- **Symptome** : apres le depot des soldats, ils ne attaquent pas le
  defenseur ; they cherchent le generateur de la base, et n'engagent le
  joueur qu'accessoirement (il faut passer devant eux plusieurs fois).
- **Ce n'est PAS un bug de scenario** : constate le 10/12/2026 sur une
  configuration **100 % vanille** (`EClassConfig.ecf` identique au jeu,
  diff = 3 alias `Mechanoid*`). Les `Zirax*BaseAttack` sont livres avec un
  `VisionSensor` qui ne voit que `VisibleSubTypes: "BA"` (la base) et
  trois armes dont deux anti-blocs (`DestroyBlocksWeapon`,
  `EMPAttackBlocksWeapon`, classe `EMPAttackBlocks`) : leur mission est de
  detruire la base, pas de chasser le joueur.
- **Ce qui a ete teste sans effet** (et donc inutile) : ajouter `Player`
  aux `VisibleTypes`/`AttackableTypes`, une arme unique, un `AttackType:
  BaseAttack_SoldierWave` (aggrave : transport immobilise, aucun
  largage), retirer les capteurs de groupe de `ZiraxMinigun`, reduire a 2
  soldats par transport (ambauchait seulement la mobilite). **A retenir** :
  le largage de transports de troupes est pilote par le moteur ; la classe
  larguee (meme un `ZiraxMinigun` de POI) devient un sapeur.
- **Ce qui marche a la place** : les troupes de garnison (NPC des POI)
  attaquent normalement ; une vague hostile dediee au joueur se fait par
  un scenario `AttackType: PlayerAttack` (idiome vanille `DarkFaction01`),
  jamais teste ici.

## `AttackType: PlayerAttack` : refusé par la commande `ba w` (moteur)
- **Symptome** : `ba w <scenario> <prix>` sur un scenario
  `AttackType: PlayerAttack` affiche les unites generees
  (`BaseAttack Units: ZiraxMinigun SoldierSurvZirax Level:1/5/5/5`) puis
  `Attack Spawned`, mais **rien n'apparait en jeu**.
- **Cause** : le moteur refuse explicitement cette combinaison :
  `Player attack called in SpawnUnitsForAttack, it should not be called
  here`. `PlayerAttack` releve d'un ordonnanceur distinct (idiome
  DarkFaction), pas du systeme d'attaque de base — donc **aucun test
  manuel en console n'est possible** pour ce type.
- **Consequence pratique** : un scenario `PlayerAttack` correctement forme
  reste dormant ; c'est le moteur qui decide de le declencher (comme les
  zombies DarkFaction). Le controle prelaunch le signale
  (« groupe PlayerAttack absent des ScenarioGroup ») — et signale
  **aussi** le scenario vanilla `DarkFaction01`, donc ce n'est pas une
  preuve d'erreur.
- **Logique d'attaque cote binaire** : introuvable dans le client
  (`Empyrion.exe`, `Assembly-CSharp*.dll` : 0 occurrence de
  `SpawnUnitsForAttack`) — elle vit cote serveur.


## Dialogues : les textes sont des CLES resolues par langue via Dialogues.csv

- **SYMPTOME** : changer la langue du jeu ne traduit pas les consoles —
  titres, textes et options restent dans la langue d'ecriture du scenario
  (chez nous : francais) pour tous les joueurs.
- **CAUSE** : les textes de dialogue etaient en LITTERAL dans
  `Dialogues.ecf`. Le mecanisme du jeu (prouve 13/12 dans la vanille) :
  `Dialogues.ecf` reference des CLES (`df_dlg_xxx`) resolues par langue
  via `Content/Configuration/Dialogues.csv` (colonnes English, Deutsch,
  Francais, Russian...). Les expressions `{Player.Credit}` et
  `{Frontier_*}` sont evaluees APRES la resolution (la vanille embarque
  `{PlayerName}` dans ses valeurs).
- **CORRECTIF** : les regenerateurs (console_apps, console_traders) posent
  des cles `fa_*`/`fc_*` (gabarits FR/EN/DE/RU dans
  `core/dialogues_i18n.py`) et ecrivent les lignes CSV. Contrôle :
  `scan_dialogues_localisation` (prelaunch, erreur si une cle est absente
  ou si une des 4 langues est vide).
- **PIEGES** : (a) un gabarit COURT termine par un placeholder avale les
  valeurs longues qui finissent pareil (com_inv_titre vs la facture
  entiere) — le matcheur garde donc le PLUS LONG gabarit qui matche ;
  (b) le `
` des valeurs ECF est un backslash-n LITTERAL (2 caracteres),
  pas un saut de ligne reel ; (c) les noms de marchands (NPCName) restent
  litteraux : ce sont des noms propres.

- **Pas de stat « dégâts » dans les status effects (13/12)** — un sérum
  « +X % dégâts » est impossible.
  - **SYMPTÔME** : demande de sérum +dégâts 15 min ; aucune clé du
    fichier ne permet de l'écrire, et une clé inventée serait ignorée
    sans erreur.
  - **CAUSE** : les childs `Modify` ne connaissent que 7 stats (health,
    food, oxygen, stamina, speedmodifier, radiation, temperature —
    en-tête documenté de StatusEffects.ecf vanille 1.20 ; le corpus RE2
    n'en utilise aucune autre). Les dégâts d'arme vivent dans
    ItemsConfig/DamageMultiplierConfig, pas dans les buffs.
  - **CORRECTIF** : remplacer par ce que les stats savent faire — santé
    max via `ModifyMaxValue` + `NumberOperationType: Factor` (la barre
    est agrandie ET remplie à l'emploi), vitesse via
    `Stat: speedmodifier` + `SetValue` + `Type: speedmodifier`
    (seule stat où SetValue est fiable, doc vanille), régén via
    `Amount`/`Rate` sur health. Contrôles : `scan_status_effect_references`
    (prelaunch, avertissement) attrape toute référence à un effet non
    défini (Buff consommé, cure Debuff, OnExpired, Mutex, Requires,
    Evolves, Actions: buff()/debuff()) — donnée ignorée silencieusement
    sinon ; `scan_status_effect_modify_contract` (erreur) le crash
    ci-dessous.

- **La clé des childs Modify est `ModifyMaxValue`, pas `MaxModify`
  (13/12, crash au lancement)**.
  - **SYMPTOME** : au lancement, « System.Exception: Modify must have a
    ModifyMaxValue or Value property! » dans OptionsResolver.JoinDrive,
    puis « Unknown temp effect » pour TOUS les effets définis après le
    bloc fautif (lecture avortée).
  - **CAUSE** : l'en-tête documenté de StatusEffects.ecf nomme la clé
    « MaxModify » — c'est un nom de doc, pas une clé ECF. Le resolveur
    cherche `ModifyMaxValue` (ou `Value`). Deuxième mensonge de la doc :
    l'enum est `Flat` (absolu) ou `Factor` (multiplicateur), pas « Float »
    — le corpus RE2 n'utilise que Flat, la doc cite Factor dans ses
    exemples (-500 +Flat, -1 +Factor).
  - **CORRECTIF** : `ModifyMaxValue: 1.25` + `NumberOperationType:
    Factor` = santé max +25 % (barre agrandie ET remplie). Contrôle :
    `scan_status_effect_modify_contract` (prelaunch, erreur) — child
    Modify sans Amount/SetValue/ModifyMaxValue/Value = le crash exact
    ci-dessus, attrapé avant lancement.


## Cultures (PlantGrowing) : trois contraintes qui ne sont pas dans le bloc

Verifie le 13/12/2026 (client 1.20, config vanilla + chargement reel).

- **La lumiere est obligatoire, et ce n'est pas une cle de config.**
  - **SYMPTOME** : une culture placee dans un local ferme et non eclaire
    reste a son stade ; le panneau du bloc affiche « la plante ne pousse
    pas : lumiere ».
  - **CAUSE** : le tick commun des plantes (classe de base de TOUS les
    blocs `PlantGrowing`) cherche dans la couche **3x3 directement
    au-dessus** de la plante un bloc emetteur de lumiere **allume**. Aucun
    bloc vanilla ne declare `LightLevelGrow` / `LightLevelStay` : les
    seuils sont ceux du code.
  - **CORRECTIF** : eclairer la parcelle — une lampe de plafond couvre
    jusqu'a 9 plants (elle doit etre dans la cellule au-dessus, pas 5
    blocs plus haut). Les cles `LightLevelGrow`/`LightLevelStay` a 0
    exempteraient une culture (jamais utilisees par la vanille, a tester).
    Le meme tick borne aussi une valeur numerique autour de la plante a
    `15..35` (temperature) : trop chaud ou trop froid bloque aussi.
- **La fertilite vient du MATERIAU du bloc support, pas du bloc.**
  - **SYMPTOME** : une culture exigeant `FertileLevel: 15` meurt a la pose
    partout, y compris sur une parcelle dediee, si le materiau n'est pas
    declare.
  - **CAUSE** : le jeu lit `fertile_level` de la matiere du bloc SOUS la
    plante (`MaterialConfig.ecf`) : `fertile` = 10 (le seul bloc qui le
    porte est `GrowingPot`), `fertilelow` = 4, dirt/sand = 2, grass/stone
    = 1 ; les cultures vanilla demandent 3-5. Un materiau dedie
    (`hydro`, 20) est donc le seul verrou propre pour une parcelle endgame.
  - **CORRECTIF** : declarer la matiere dans le `MaterialConfig` du
    scenario et garder `FertileLevel` <= son `fertile_level`. Contrôle :
    `scan_plant_chain` (prelaunch, avertissement).
- **La croissance ne tourne que playfield charge.**
  - **SYMPTOME** : une culture « 2 h » ne mûrit jamais si le joueur quitte
    la planete entre deux sessions.
  - **CAUSE** : `GrowthRate` est en minutes, mais l'horloge du jeu est le
    compteur de ticks du playfield (20 Hz), remis a zero a chaque
    chargement ; la progression est un compteur entier par bloc, sauvegarde
    avec le playfield. Le client ne tient qu'UN playfield : passer en
    orbite decharge la planete et fige tout.
  - **CORRECTIF** : exprimer les cycles en **temps de jeu passe sur la
    planete de la base** (45-60 min pour un retour a la base), jamais en
    heures reelles. Aucun dispositif de recolte automatique n'existe : la
    recolte est manuelle, une interaction par plant.

## Bloc place dans l'arbre technologique sans Template

- **SYMPTOME** : « No template found for <Bloc> » puis NRE
  `ConfigTree.FormatMenu` — l'arbre technologique ne se charge plus.
- **CAUSE** : un bloc qui porte `TechTreeNames` + `UnlockLevel` mais qu'aucun
  Template du scenario ne produit n'a pas de recette : l'arbre ne sait pas
  le dessiner (vecu 13/12 sur `Frontier_BacHydro`, oublie avant le premier
  passage prelaunch).
- **CORRECTIF** : donner au bloc un `+Template Name: <Bloc>` (ou le masquer
  avec `TechTreeNames: Hidden`). Attrape par le prelaunch, controle
  `engine (arbre technologique)`.
- A NOTER : la plage d'Ids 0-255 est reservee au TERRAIN par le header
  officiel, mais le scenario porte deja des blocs non-terrain en 136-145
  (consoles Frontier, trophees) qui fonctionnent en jeu depuis des
  semaines. Les nouveaux blocs evitent la plage par prudence
  (`Frontier_BacHydro` et cultures en 783-789).

## Bloc de la baie hydroponique : deux regles du chargeur (13/12)

- **Un materiau de RE2 n'existe pas chez nous.**
  - **SYMPTOME** : prelaunch en erreur, « Block 783 references a not existing
    material 'Device' » — le bloc est rejete au chargement.
  - **CAUSE** : le modele de baies de RE2 (`Eden_Hydroponics*`) porte
    `Material: Device`, un materiau defini par le `MaterialConfig` de RE2,
    pas par la vanille. Copier le bloc sans sa matiere casse le chargement.
  - **CORRECTIF** : `Material: metallight` (celui des consoles Frontier) ou
    toute matiere du `MaterialConfig` charge. Attrape par le prelaunch,
    controle `engine (chargeur blocs)`.
- **Dans l'arbre, le niveau de l'enfant doit depasser celui du parent.**
  - **SYMPTOME** : avertissement « Item unlock level of higher tier <= lower
    tier » ; le noeud enfant peut ne pas se deverrouiller.
  - **CAUSE** : `TechTreeParent` + `UnlockLevel` egaux (25/25) : l'arbre
    suppose un palier superieur pour l'enfant (paliers 1/3/5/7/10/12/15/20/25,
    au-dela parent+1).
  - **CORRECTIF** : parent 20 (`Frontier_BaieVide`), enfants 25
    (`Frontier_BaieXeno`, `Frontier_BaieSpore`).

## Baie hydro de RE2 : le mecanisme, et ce qu'on ne peut pas emprunter

- **Mecanisme** (lu dans `C:/Dev/RE2-FR`, blocs `Eden_Hydroponics*`) : la
  baie EST la culture. `Eden_HydroponicsEmpty` (deco, 3x1x3) sert
  d'ingredient et d'etat d'echec ; `Eden_HydroponicsGrain`
  (`Class: PlantGrowing`, `FertileLevel: 3`, `OnDeath: Empty`) pousse vers
  `...GrainGrown` (`Class: CropsGrown`, `OnHarvest: Grain`, `OnDeath: Empty`).
  Recettes : baie vide = 9 GrowingPot + fibre/ventilo/engrais/metal/verre ;
  baie ensemencee = 1 baie vide + 9 WaterJug + 9 OxygenBottleLarge +
  **9 blocs de graines vanilla** (`CornStage1`). `EnergyIn: 20`,
  `CPUIn: 25`, `Voxelize: false`.
- **Ce qu'on ne peut pas prendre** : les modeles
  (`@eden_blockmodels/Eden_Hydroponics2*`) sont dans un **bundle DLC** absent
  de l'installation de base (`Content/Bundles` ne contient que `models` et
  `models2`). Il faut donc nos propres prefabs : `BaieBuilder.cs`
  (Unity 2022.3.62f2, `-executeMethod BaieBuilder.Build`) construit une cuve
  1x2x1 en verre (Standard transparent) avec la plante dedans, et reconstruit
  `frontier_blockmodels` en conservant les prefabs existants.
- **Regle d'origine** : une cuve 1x2x1 va de **Y -0,5 a 1,5**, centree en X
  et Z sur la cellule racine (mesure sur `FuelTankMSLarge`), collider
  `center (0, 0.5, 0)` `size (1, 2, 1)`.

## Culture : la lumiere est lue AU-DESSUS DE LA CELLULE RACINE

- **SYMPTOME** (vecu 13/12, baies hydroponiques) : une lampe de culture
  posee au plafond, juste au-dessus du bloc, et le jeu repond quand meme
  « les plantes ne peuvent pas pousser car il n'y a pas assez de lumiere ».
- **CAUSE** : le controle de lumiere du tick des plantes balaie la couche
  3x3 **au-dessus de la cellule racine du bloc** (`pos + (i, +1, j)`). Pour
  un bloc de **2 cellules de haut** (`SizeInBlocks: "1,2,1"`), cette couche
  est la MOITIE SUPERIEURE DU BLOC LUI-MEME : aucune lampe de plafond ne
  peut la satisfaire, quel que soit l'emplacement.
- **CORRECTIF** : un bloc de culture doit tenir sur **1 cellule de haut**
  (`1,1,1`) pour que la cellule au-dessus soit libre — c'est la geometrie
  des baies Eden de RE2 (`3,1,3`). Autre issue : `LightLevelGrow: 0` +
  `LightLevelStay: 0` sur le bloc (exempte de lumiere, a tester).

## Bloc multi-cellules : `SizeInBlocks` se lit X,Y,Z (13/12)

- **SYMPTOME** (vecu 13/12, baies hydroponiques) : la baie devait reserver
  3x3 au sol et 1 de haut ; en jeu le **cage bleu de pose est une dalle
  verticale** (3 de haut, 1 de profond) et une rotation couche le fantome.
- **CAUSE** : la cle se lit **X,Y,Z**. `"3,3,1"` = 3 de large, **3 de haut**,
  1 de profond. Une empreinte 3x3 d'un bloc de haut est `"3,1,3"`.
- **CORRECTIF** : la hauteur va en deuxieme. Controle `scan_plant_chain`,
  code `dalle` (avertissement) : culture de plus d'un de haut avec un seul
  de large ou de profond. Les plantes vanilla volumineuses (`3,2,3`,
  `2,2,2`, `1,3,1`) ne sont pas touchees.
- **Ou tombe le modele** (verifie contre le chargement reel du jeu : prefabs
  vanilla `Ramp3x3x1` et generateur de gravite 2x2x2) : le moteur pose le
  **pivot du prefab au centre de sa cellule racine**, cellule du bas.
  Taille impaire en X/Z : c'est la cellule centrale de l'emprise, un modele
  centree sur son pivot tombe au centre (rampe 3x3x1 : maillage X -1,5..1,5).
  Taille paire : la cellule racine est un coin de l'emprise, le modele
  vanilla est decale de -0,5 sur son pivot.

## Cylindre Unity : la tranche enroule TOUTE la texture ; il est plein (13/12)

- **SYMPTOME** : plaque de la console + marque Frontier posees sur le
  disque bas d'une cuve — rendu noir laque avec trainees orange, aucune
  marque lisible ; la terre du fond de culture reste invisible (disque blanc
  epais).
- **CAUSE** : sur le cylindre de `GameObject.CreatePrimitive(Cylinder)` la
  tranche mappe la texture ENTIERE autour (ici 6,16 unites de tour sur 0,24
  de haut) et les faces rondes la reprennent en projection : une marque
  devient une trainee. Et le cylindre est PLEIN : un « anneau » fait ainsi
  recouvre le disque qu'il est cense entourer.
- **CORRECTIF** (`BaieBuilder.cs`) : maillage derive **une seule fois**
  (`MaillageBande` — un asset recree par prefab laisse des references
  mortes) ou les triangles non plans en Y — la tranche — recoivent u = angle,
  v = hauteur ; la texture est une bande (1024x256) tournant autour. La terre
  depasse l'anneau de 0,03. Les sommets de la tranche sont a la meme hauteur
  que ceux des faces rondes : les reconnaitre par les triangles, pas par `y`.
- **Limite vecue ensuite** : du TEXTE sur une bande circulaire est flou (peu
  de pixels par marque) — voir la section suivante.

## Texture de texte : trois causes de flou (13/12)

- **SYMPTOME** : le wordmark FRONTIER pose 4 fois autour de la tranche du
  socle est « legerement flou » en jeu.
- **CAUSE** : (1) **sous-echantillonnage** — 2048 px pour un tour de 6,16
  unites laissent 209 px de large a un wordmark vu ~390 px a l'ecran ;
  (2) texture **comprimee par blocs** (DXT1 par defaut) : les bords des
  lettres s'abiment ; (3) **pas d'anisotropie** (`anisoLevel` 1) sur une
  surface vue en biais.
- **CORRECTIF** (`BaieBuilder.cs`) : le texte sur une **plaque dediee face
  au regard** (1024x256 pour 0,90x0,225 unite), debout sur le couvercle — a
  plat, elle ne se lirait qu'a la verticale ; `TextureImporter` :
  `textureCompression = Uncompressed`, `anisoLevel = 8` ; lettres
  redessinees par sur-echantillonnage x8 + seuil
  (`baie_textures.py : wordmark`). Verifie dans le bundle :
  `tex_baie_plaque` = RGB24, aniso 8.

## `Place: Free` : rotation libre, l'orientation posee n'est pas celle de l'apercu (13/12)

- **SYMPTOME** (vecu 13/12, baies hydroponiques) : le fantome montre la
  plaque FRONTIER face au joueur ; une fois posee, la baie a pivote d'un
  quart de tour — pour une baie et pas pour une autre, alors que config et
  modeles sont identiques (verifie : transforms des prefabs egaux).
- **CAUSE** : `Place: Free`. Documentation du BlocksConfig vanilla :
  « device is previewed like it is set up in unity. All axis rotation
  possible » — l'orientation du bloc pose depend de l'etat de rotation au
  moment de la pose, pas seulement de l'apercu. Le mode avait aussi permis
  un fantome couche (rotation autour d'un axe horizontal).
- **CORRECTIF** : `Place: NoRotation` (« device cannot be rotated ») sur un
  bloc qui n'a pas a tourner : fantome = bloc pose, toujours l'orientation
  du prefab. Les trois modes documentes : `NoRotation`, `Face` (se colle a
  la surface visee, rotation autour de X seulement), `Free` ; sans `Place:`,
  alignement et orientation automatiques.
- Un bloc deja pose garde son octet de rotation : le recuperer et le repos
  pour le remettre droit.

## Cultures : `GrowthRate` est par STADE, `GrowthTimeInfo` est la somme (13/12)

- **SYMPTOME** (vecu 13/12, baies hydroponiques) : l'infobulle de la baie
  annonce 45 min (`GrowthTimeInfo: 45`) ; la pousse reelle dure 15 min.
- **CAUSE** : le delai que le tick pose avant le stade suivant vaut
  `GrowthRate x 20 ticks x 60 s` — une minute par unite, PAR STADE. La v1
  faisait 45 = 15 + 30 sur deux stades ; reduire la baie a un seul stade en
  gardant `GrowthRate: 15` a raccourci le cycle sans toucher l'infobulle.
- **CORRECTIF** : un stade dure `GrowthRate` minutes ; `GrowthTimeInfo` est
  la somme des `GrowthRate` de la chaine (convention vanilla : ble 20 + 20
  affiche 40, mais 30 + 40 affiche 70). Contrôle : `scan_plant_chain`, code
  `growthinfo` (prelaunch, avertissement), blocs AJOUTES seulement — la
  vanille a ses propres ecarts (ElderberryStage1 : 74 affiche pour 34).

## Culture : aucun etat d'alerte, seule la mort est visible (15/12)

- **CONSTAT** (source décompilée, classe de base des blocs `PlantGrowing`) :
  le tick exige lumière 3×3 au-dessus, température 15-35, fertilité du
  matériau en dessous, énergie ; **l'O2 n'entre pas en compte**. En cas
  d'échec, la **mort est programmée** (`OnDeath`), pas immédiate : le
  bloc passe à `OnDeath` et c'est tout.
- **CONSÉQUENCE** : impossible de faire clignoter un bloc « pendant »
  qu'il manque quelque chose ; seul l'état d'échec (`OnDeath`) est
  visible. Une baie sans énergie reste dans son état de pousse.
- **CORRECTIF possible** : shader d'émission modulée par `_Time`
  (`Frontier/BaieClignotant`, surface Standard) sur le bloc d'échec —
  utilisé pour les lampes de `Frontier_BaieVide`.

## Materiau PBR dans un bundle Unity : trois regles (14/12)

- **Un PNG de normale importe en COULEUR rend plat.** L'importeur doit
  etre passe en `TextureImporterType.NormalMap` AVANT le build
  (`imp.textureType = ...; imp.SaveAndReimport()`). Sinon le shader lit
  la normale comme une image et la surface reste lisse.
- **Une carte metallic ecrase le reglage `_Metallic`.** Avec
  `_MetallicGlossMap`, le slider est ignore : le facteur doit etre cuit
  dans le canal R. Et un metal PUR (R=1) n'a pas de composante diffuse :
  sans reflection probe ni ciel (apercu hors jeu, base peu eclairee) il
  sort NOIR. Facteurs de jeu : acier 0,35, peinture 0,15, pierre 0,05.
- **Smoothness = 1 - roughness**, dans le canal ALPHA de la carte
  metallic ; Poliigon/ambientCG livrent les cartes separees : les
  assembler une fois pour toutes (script `textures_pbr.py`).

## Scintillement d'un modele de bloc : deux faces dans le meme plan (14/12)

- **SYMPTOME** (vecu en jeu, baie hydroponique) : la baie scintille par
  plaques entieres (moire), surtout sur les anneaux decoratifs.
- **CAUSE** : z-fighting. Deux surfaces COPLANAIRES et visibles depuis le
  meme cote se disputent le tampon de profondeur. C'est le cas de tout
  anneau rapporte dont le rayon interieur egale le rayon de la coque, ou
  dont la face superieure est au meme z qu'une autre piece.
- **CORRECTIF** : regle unique — un decor depasse d'au moins 6 mm (rayon
  ou z) ou bien il est ENTERRE (invisible). Les finitions de la meme
  matiere deviennent des GRADINS du profil, pas des anneaux rapportes.
  Controle : rendre le prefab en jeu ou en apercu et chercher la moire ;
  les faces arriere-arriere (deux faces au meme plan, normales opposees)
  sont inoffensives car l'une est cullee.

## Modele de bloc fait dans Blender : trois pieges mesures (14/12)

- **SYMPTOME** (vecu 14/12, baie hydroponique) : (a) un modele exporte
  depuis Blender arrive a 24 858 sommets pour un bloc ; (b) une piece
  n'apparait pas (plaque noire, on voit a travers) ; (c) le texte d'une
  texture se lit a l'envers.
- **CAUSE** : (a) un chanfrein (`bmesh.ops.bevel`) applique APRES coup sur
  un volume de revolution bevel TOUTES les aretes, y compris les
  facettes du tour (48 segments x 14 points = explosion) ; (b) le sens
  des faces ne concorde plus avec les normales ecrites des qu'une
  transformation de repere change la chiralite — Unity cule alors la
  face et on voit l'interieur ; (c) l'importeur OBJ de Unity 2022
  n'inverse PAS X (contrairement a ce qu'on suppose en venant d'UnityPy).
- **CORRECTIF** : (a) placer les chanfreins DANS le profil (deux points
  rapproches) et ne beveler que les boites ; (b) controler a l'export que
  la normale geometrique (methode de Newell, robuste sur un quad non
  plan) concorde avec la SOMME des normales de coin, et retourner la face
  sinon ; (c) ecrire l'OBJ directement au repere Unity (x, z, -y) SANS
  pre-miroir. Verifications : `C:/Dev/_frontier_tools/baie_blender.py`
  (`blender --background --factory-startup --python baie_blender.py`,
  `-- --rendu` pour un apercu EEVEE). Densite de reference des blocs
  vanilla : 2 200-6 000 sommets.

## Prefab de bundle : un materiau recree sous un nom pris EFFACE le precedent (13/12)

- **SYMPTOME** (vecu 13/12, baies hydroponiques) : la tige du ble ne se
  dessine pas dans la cuve (apercu Unity comme en jeu) ; le build Unity
  reussit, aucun log au chargement du jeu.
- **CAUSE** : deux materiaux construits sous le MEME NOM (`BaiePlante_..._Stem`,
  teintes differentes). `AssetDatabase.CreateAsset` supprime l'asset
  existant avant d'ecrire : le prefab deja construit garde un pointeur
  NUL a la place du materiau efface. Le controle par prefab (au moment
  de sa construction) ne voit rien — l'effacement vient APRES.
- **CORRECTIF** : nommer chaque materiau par (texture, teinte, mode
  alpha) — deux touches differentes ne partagent jamais de nom — et
  controler les prefabs ECRITS en fin de build. Lecture du bundle :
  rendus actifs seulement (un maillage de collision au rendu coupe, ex.
  `Turbine_ColliderMesh` du GeneratorMST3, garde un emplacement vide
  legitime). Contrôle : `scan_bundle_prefab_materials` (prelaunch,
  avertissement ; UnityPy optionnel, bundles du jeu jamais ouverts).

## Spawner de prefab : la tile entity NBT `Ents` ecrase le `SpawnClass` du bloc (14/12)

- **SYMPTOME** : apres avoir change le `SpawnClass` des blocs spawners
  (`EntitySpawner1` / `EntitySpawnerPlateThin` remplaces par des blocs
  `Frontier_SpawnerAlienMonster`), les POI Kriel spawnees ne contenaient
  toujours que les anciennes creatures (AlienAssassinGrey dit « Soldat »,
  AlienAssassinRed dit « Assassin », Hexapod, etc.).
- **CAUSE** : dans un `.epb`, chaque bloc spawner porte une tile entity
  NBT dans le flux `_tail` (`Cnt` entier, `Ents` liste de classes separees
  par des virgules, `Pos`, etc.). Au spawn, `MethodEditor` lit `Ents` et
  choisit une classe dedans ; le `SpawnClass` du bloc n'est qu'un repli
  quand aucune tile entity n'existe. Ces tile entities existent aussi sur
  des blocs ESD auto-ID (ex. 4754/4764) et ne correspondent donc pas
  toujours aux seuls blocs `EntitySpawner*`.
- **CORRECTIF** : patcher les `Ents` dans le flux NBT `_tail` des `.epb`
  (reconstruire le NBT a l'identique en ne changeant que la string `Ents`,
  puis `bp._tail = ...; bp.save(backup=False)`), pas seulement les IDs de
  blocs. Verifier ensuite par parsing NBT que tous les `Ents` visent la
  classe voulue. Pour le scenario Frontier, 515 `Ents` de 19 prefabs Kriel
  ont ete reecrits en `AlienMonster`.

## Prefab d'entite custom : hitboxes obligatoires + attaque bouclee (14/12)

- **SYMPTOME** : un AlienMonster (prefab de bundle custom) s'affiche et
  marche, mais leve les bras et se fige en attaque ; impossible a tuer
  (les tirs ne font rien).
- **CAUSE** : (1) l'etat Animator `Attack` pointait sur `JumpStart`
  (0,4 s, non boucle) : la derniere image est tenue pendant tout
  `IsAttack`. (2) Le prefab custom n'avait aucun collider de hitbox : le
  jeu detecte les impacts sur des colliders des os, layer 26
  `EntityCollision`, tags `E_BP_Body` / `E_BP_Head`, avec un composant
  `XRefE` (Assembly-CSharp) qui remonte l'entite via le `MBS_E` de la
  racine (le prefab vanilla en porte sur Spine3, Upperarm/Forearm G/D et
  Head). Sans eux, `RegisterControl` ne retrouve pas l'entite.
- **CORRECTIF** : (1) clip d'attaque boucle (`loopTime`) qui joue
  `JumpStart` aller/retour sur le haut du corps, jambes/root sur Idle2.
  (2) ajouter sur les os les capsules/sphere + layer 26 + tags du jeu ;
  dans le projet Unity, aligner `ProjectSettings/TagManager.asset` sur
  les tags/layers du jeu (E_BP_Body = 20005, E_BP_Head = 20006) et creer
  un stub `XRefE.cs` dans Assembly-CSharp (memes champs serialises
  `RootTransformOverride`, `rootTransformInternal`) pour que le bundle
  serialise le MonoScript `XRefE / Assembly-CSharp`.

## 1.21 : IContainer.SetContent refuse aux scripts de dialogue (+ write gate)

- **SYMPTOME** : depuis 1.21, un dialogue dont un script appelle
  `IContainer.SetContent` ne compile plus : « Script rejected by the ...
  security policy ... 'Eleon.Modding.IContainer.SetContent' is not part of
  the scripting API » -> l'etat et les etats connectes sont rejetes (console
  vide / fonctions muettes).
- **CAUSE** : la 1.21 introduit une politique de securite sur les scripts de
  dialogue/terminaux/missions. `IContainer.AddItems` est redirige
  automatiquement par le moteur vers `API_AddItemsCompat` (write gate +
  journal de recompense) ; `SetContent` est refuse (aucune redirection) ;
  `RemoveItems` reste autorise (compare l'id brut de la pile, celui de
  `GetContent`). Les ecritures (`AddItem`, `RemoveItem`, `AddItems`,
  `MoveItems`, `SetLPCredit`, `OpenTraderWindow`, `OpenHtmlWindow`...) sont
  ignorees hors dialogue actif (callbacks `CallLater`, dialogues de fond,
  callback client update). Aussi refuses : `LockStructureDevice`,
  `GetPathFor`, `BeginInvoke`/`EndInvoke`, et les namespaces `System.IO`,
  `System.Net`, `System.Reflection`, `System.Diagnostics`,
  `System.Threading`, `System.Runtime.InteropServices`.
- **CORRECTIF** : retirer `SetContent` des scripts ; pour un retrait, utiliser
  `IContainer.RemoveItems` avec l'id brut d'une pile lu par `GetContent` et
  mesurer le retrait par difference de stock ; `AddItems` reste utilisable
  (redirige par le moteur). Verifier
  `DialogueSystem.Instance.IsRunning()` avant toute ecriture differee et ne
  plus compter sur une boucle `CallLater` de fond : les ecritures hors
  dialogue actif sont ignorees sur 1.21.
- **CONTROLE** : `scan_dialogue_script_security` (config_hygiene +
  launch_check, erreur) sur les champs script de `Dialogues.ecf`.
- **NOTE 1.21** : la validation serveur des recompenses de dialogue
  (`DialogueRewards`) journalise les recompenses dont le nom n'apparait pas
  dans le texte du dialogue (comportement partage avec la vanille) ; pas de
  blocage cote client.

## Output de dialogue : le texte localise est une chaine interpolee C#

- **SYMPTOME** : `error CS0103: The name 'X' does not exist in the current
  context` au chargement d'un etat, alors que `Dialogues.ecf` ne contient
  aucune reference `X`.
- **CAUSE** : le moteur resout la cle `Output:` via `Dialogues.csv` AVANT de
  compiler, puis l'injecte dans `return $"...";` : chaque `{Nom}` du texte
  localise est une expression C# compilee. Un gabarit de traduction qui fige
  ou perd un placeholder fait echouer tout l'arbre compile.
- **CORRECTIF** : verifier les sorties resolues apres localisation (chaque
  placeholder attendu present, cles distinctes par variante) et regenerer
  les dialogues ; la fusion CSV doit relire par enregistrements (les champs
  traduits peuvent contenir des sauts de ligne) et citer les sauts de ligne.
- **CONTROLE** : tests de localisation des gabarits (slots repetes, cles
  distinctes) et relecture CSV par enregistrements.
