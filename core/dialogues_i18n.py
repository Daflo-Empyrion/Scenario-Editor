"""Textes de dialogue des consoles Frontier, localises FR/EN/DE/RU.

Mecanisme jeu (prouve 13/12) : `Dialogues.ecf` reference des CLES, resolues
par langue du jeu via `Content/Configuration/Dialogues.csv` (colonnes
English/Deutsch/Francais/Russian). La vanille fait pareil (df_dlg_*), et
les {expr} (Player.Credit, Frontier_*) sont evalues APRES la resolution
(la vanille embarque {PlayerName} dans ses valeurs).

Politique de traduction : la prose est traduite ; les identifiants que le
joueur tape ou voit (TRI_, ECRAN_*, POWER_*, DEMANTELER, TR_*, cr) restent
tels quels, dans toutes les langues.

`cle()` renvoie la cle ECF et enregistre la ligne CSV ; les gabarits a
slots utilisent %(nom)s (jamais .format : les {expr} du jeu resteraient
interpretes). Les % litteraux des gabarits a slots se doublent (%%).

FICHIER TENU A LA MAIN (traductions du 13/12) ; la regeneration des pages
d'aide et des dialogues le consomme.
"""
from __future__ import annotations

import hashlib

# id -> (FR, EN, DE, RU). Prefixes d'id : app_ (atelier), com_ (commerce).
T: dict[str, tuple[str, str, str, str]] = {
    # ------------------------------------------------ atelier : communs
    "app_npc": (
        "Console d'atelier", "Workshop console", "Werkstatt-Konsole",
        "Консоль мастерской"),
    "app_retour": ("Retour", "Back", "Zurück", "Назад"),
    "app_aide_out": (
        "Ouverture de l'aide — patientez quelques secondes.",
        "Opening the help — wait a few seconds.",
        "Hilfe wird geöffnet — einige Sekunden geduldig bleiben.",
        "Открытие справки — подождите несколько секунд."),
    # ------------------------------------------------ atelier : hub
    "app_hub_out": (
        "Atelier : liez vos blocs par leur NOM. Le tri ventile par "
        "sous-categorie (voir LISTER). RAFRAÎCHIR TOUS refait tous les "
        "ecrans ; AUTO les refait (5 s).",
        "Workshop : bind your blocks by their NAME. Sorting fans out into "
        "sub-categories (see LIST). REFRESH ALL redoes every screen ; AUTO "
        "redoes them (5 s).",
        "Werkstatt : verknüpfen Sie Ihre Blöcke über ihren NAMEN. Die "
        "Sortierung verteilt in Unterkategorien (siehe LIST). REFRESH ALL "
        "erneuert alle Bildschirme ; AUTO erneuert sie (5 s).",
        "Мастерская : привяжите блоки по их ИМЕНИ. Сортировка раскладывает "
        "по подкатегориям (см. СПИСОК). REFRESH ALL обновляет все экраны ; "
        "АВТО обновляет их (5 с)."),
    "app_opt_refresh": (
        "RAFRAÎCHIR TOUS les écrans", "REFRESH ALL screens",
        "ALLE Bildschirme aktualisieren", "ОБНОВИТЬ ВСЕ экраны"),
    "app_opt_trier": (
        "TRIER le coffre TRI", "SORT the TRI chest",
        "TRI-Truhe sortieren", "ОТСОРТИРОВАТЬ сундук TRI"),
    "app_opt_sonder": (
        "SONDER un container (par nom)", "PROBE a container (by name)",
        "Container abfragen (nach Name)", "ЗАПРОС контейнера (по имени)"),
    "app_opt_prefix": (
        "CHANGER le prefix de tri", "CHANGE the sorting prefix",
        "Sortier-Präfix ändern", "СМЕНИТЬ префикс сортировки"),
    "app_opt_lister": (
        "LISTER les coffres de tri", "LIST the sorting chests",
        "Sortier-Truhen auflisten", "СПИСОК сундуков сортировки"),
    "app_opt_apprendre": (
        "APPRENDRE mes rangements", "LEARN my storage",
        "Meine Ordnung lernen", "ЗАПОМНИТЬ мою раскладку"),
    "app_opt_aide": ("AIDE", "HELP", "HILFE", "СПРАВКА"),
    "app_opt_appro": (
        "APPROVISIONNER les coffres de craft", "SUPPLY the craft chests",
        "Craft-Truhen versorgen", "СНАБДИТЬ сундуки крафта"),
    "app_opt_demonter": (
        "DEMONTER une structure (noyau DEMANTELER)",
        "DISMANTLE a structure (core DEMANTELER)",
        "Struktur zerlegen (Kern DEMANTELER)",
        "РАЗОБРАТЬ структуру (ядро DEMANTELER)"),
    "app_opt_outils": (
        "OUTILS RAPIDES (transfert, stats, radar)",
        "QUICK TOOLS (transfer, stats, radar)",
        "SCHNELLWERKZEUGE (Transfer, Stats, Radar)",
        "БЫСТРЫЕ ИНСТРУМЕНТЫ (перенос, стат., радар)"),
    "app_opt_quitter": ("Quitter", "Quit", "Beenden", "Выход"),
    # ------------------------------------------------ atelier : apprendre
    "app_apprendre_out": (
        "Apprentissage : rangez les objets dans les bons coffres TRI_*, "
        "puis APPRENDRE memorise vos choix.",
        "Learning : put items into the right TRI_* chests, then LEARN "
        "memorizes your choices.",
        "Lernen : legen Sie die Items in die richtigen TRI_*-Truhen, dann "
        "merkt LEARN Ihre Entscheidungen.",
        "Обучение : разложите предметы по нужным сундукам TRI_*, затем "
        "ЗАПОМНИТЬ сохранит ваш выбор."),
    "app_opt_oublier": (
        "OUBLIER la memoire", "FORGET the memory",
        "Gedächtnis vergessen", "ЗАБЫТЬ запомненное"),
    # ------------------------------------------------ atelier : appro
    "app_appro_out": (
        "Maintient a niveau les containers APPRO_<Item>, ou un coffre APPRO "
        "memorise (plusieurs items).",
        "Keeps APPRO_<Item> containers topped up, or one memorized APPRO "
        "chest (several items).",
        "Hält APPRO_<Item>-Container auf Bestand, oder einen gemerkten "
        "APPRO-Behälter (mehrere Items).",
        "Пополняет контейнеры APPRO_<Item> или один запомненный сундук "
        "APPRO (несколько предметов)."),
    "app_opt_approvisionner": ("APPROVISIONNER", "SUPPLY", "VERSORGEN",
                               "СНАБДИТЬ"),
    "app_opt_demarrer": (
        "DEMARRER l auto (toutes les 5 min)", "START auto (every 5 min)",
        "Auto starten (alle 5 Min.)", "ПУСК авто (каждые 5 мин)"),
    "app_opt_arreter": ("ARRETER l auto", "STOP auto", "Auto stoppen",
                        "СТОП авто"),
    "app_opt_mem_tous": (
        "MEMORISER TOUS les coffres APPRO", "MEMORIZE ALL APPRO chests",
        "ALLE APPRO-Truhen merken", "ЗАПОМНИТЬ ВСЕ сундуки APPRO"),
    "app_opt_mem_un": (
        "MEMORISER UN coffre APPRO (par nom)",
        "MEMORIZE ONE APPRO chest (by name)",
        "EINE APPRO-Truhe merken (nach Name)",
        "ЗАПОМНИТЬ один сундук APPRO (по имени)"),
    "app_appromem_out": (
        "Remplissez un coffre a la main (plusieurs items et quantites), "
        "nommez-le APPRO, puis tapez son nom : ce contenu deviendra la "
        "cible, rechargee depuis les coffres TRI.",
        "Fill a chest by hand (several items and amounts), name it APPRO, "
        "then type its name : this content becomes the target, refilled "
        "from the TRI chests.",
        "Füllen Sie eine Truhe von Hand (mehrere Items und Mengen), "
        "benennen Sie sie APPRO und tippen Sie ihren Namen : dieser Inhalt "
        "wird zum Ziel, aus den TRI-Truhen nachgefüllt.",
        "Наполните сундук вручную (несколько предметов и количеств), "
        "назовите его APPRO и введите имя : это содержимое станет целью, "
        "пополняемой из сундуков TRI."),
    "app_opt_mem_contenu": (
        "MEMORISER ce contenu", "MEMORIZE this content",
        "Diesen Inhalt merken", "ЗАПОМНИТЬ это содержимое"),
    # ------------------------------------------------ atelier : prefix/sonde
    "app_pref_out": ("Tapez le nouveau prefixe ; vide = TRI.",
                     "Type the new prefix ; empty = TRI.",
                     "Neues Präfix tippen ; leer = TRI.",
                     "Введите новый префикс ; пусто = TRI."),
    "app_opt_appliquer": ("APPLIQUER", "APPLY", "ANWENDEN", "ПРИМЕНИТЬ"),
    "app_sonder_out": ("Tapez le nom du container à afficher.",
                       "Type the name of the container to display.",
                       "Namen des anzuzeigenden Containers tippen.",
                       "Введите имя контейнера для показа."),
    "app_opt_afficher": ("AFFICHER", "DISPLAY", "ANZEIGEN", "ПОКАЗАТЬ"),
    "app_triok_out": ("Tri effectué.", "Sorting done.", "Sortierung erledigt.",
                      "Сортировка выполнена."),
    # ------------------------------------------------ atelier : decon
    "app_decon_out": (
        "Demontage : noyau renomme DEMANTELER, coffres DECON (DECON_1, "
        "DECON_A...) sur cette structure. Le demontage prend ~10 s et les "
        "blocs disparaissent progressivement ; le noyau reste en place. "
        "Resultat sur les ecrans ECRAN_DECON et le journal.",
        "Dismantling : core renamed DEMANTELER, DECON chests (DECON_1, "
        "DECON_A...) on this structure. Dismantling takes ~10 s and blocks "
        "vanish progressively ; the core stays. Result on the ECRAN_DECON "
        "screens and the log.",
        "Zerlegung : Kern umbenannt DEMANTELER, DECON-Truhen (DECON_1, "
        "DECON_A...) auf dieser Struktur. Die Zerlegung dauert ~10 s, die "
        "Blöcke verschwinden allmählich ; der Kern bleibt. Ergebnis auf "
        "den ECRAN_DECON-Bildschirmen und im Protokoll.",
        "Разборка : ядро переименовано DEMANTELER, сундуки DECON (DECON_1, "
        "DECON_A...) на этой структуре. Разборка занимает ~10 с, блоки "
        "исчезают постепенно ; ядро остаётся. Результат на экранах "
        "ECRAN_DECON и в журнале."),
    "app_opt_decon_blocs": (
        "DEMONTER en BLOCS (100 %)", "DISMANTLE into BLOCKS (100 %)",
        "In BLÖCKE zerlegen (100 %)", "РАЗОБРАТЬ в БЛОКИ (100 %)"),
    "app_opt_decon_ress": (
        "DEMONTER en RESSOURCES (100 %)", "DISMANTLE into RESOURCES (100 %)",
        "In RESSOURCEN zerlegen (100 %)", "РАЗОБРАТЬ в РЕСУРСЫ (100 %)"),
    # ------------------------------------------------ atelier : outils
    "app_outils_out": (
        "Outils rapides. Transfert = SOURCE>DEST (ou SOURCE>#ID:DEST). "
        "Stats sur ECRAN_STATS, radar sur ECRAN_RADAR, resultats sur "
        "ECRAN_LOG.",
        "Quick tools. Transfer = SOURCE>DEST (or SOURCE>#ID:DEST). Stats "
        "on ECRAN_STATS, radar on ECRAN_RADAR, results on ECRAN_LOG.",
        "Schnellwerkzeuge. Transfer = SOURCE>DEST (oder SOURCE>#ID:DEST). "
        "Stats auf ECRAN_STATS, Radar auf ECRAN_RADAR, Ergebnisse auf "
        "ECRAN_LOG.",
        "Быстрые инструменты. Перенос = SOURCE>DEST (или SOURCE>#ID:DEST). "
        "Статистика на ECRAN_STATS, радар на ECRAN_RADAR, результаты на "
        "ECRAN_LOG."),
    "app_opt_transferer_c": (
        "TRANSFERER un container", "TRANSFER a container",
        "Container übertragen", "ПЕРЕНЕСТИ контейнер"),
    "app_opt_stats": (
        "STATS du vaisseau", "VESSEL stats", "Schiff-Stats",
        "СТАТИСТИКА корабля"),
    "app_opt_radar": ("RADAR", "RADAR", "RADAR", "РАДАР"),
    "app_opt_ambiance": (
        "AMBIANCE (lumieres / POWER_)", "AMBIANCE (lights / POWER_)",
        "AMBIENTE (Lichter / POWER_)", "АТМОСФЕРА (свет / POWER_)"),
    "app_opt_vider": (
        "VIDER les containers TRASH", "EMPTY TRASH containers",
        "MÜLL-Container leeren", "ОЧИСТИТЬ мусорные контейнеры"),
    "app_opt_tr_rapide": (
        "TRANSFERT RAPIDE TR_* (numerote, ecran ECRAN_TRANSFERT)",
        "QUICK TRANSFER TR_* (numbered, ECRAN_TRANSFERT screen)",
        "SCHNELL-TRANSFER TR_* (nummeriert, Bildschirm ECRAN_TRANSFERT)",
        "БЫСТРЫЙ ПЕРЕНОС TR_* (нумерованный, экран ECRAN_TRANSFERT)"),
    "app_opt_prime": (
        "PRIME DES ARCHIVES (100 000 000 cr)",
        "ARCHIVES BONUS (100,000,000 cr)",
        "ARCHIV-PRÄMIE (100.000.000 cr)",
        "ПРЕМИЯ АРХИВОВ (100 000 000 cr)"),
    "app_opt_auto_ecrans": (
        "AUTO écrans (10 s)", "AUTO screens (10 s)",
        "AUTO-Bildschirme (10 s)", "АВТО экраны (10 с)"),
    "app_opt_stop_auto": (
        "STOP AUTO écrans", "STOP AUTO screens",
        "STOPP AUTO-Bildschirme", "СТОП АВТО экраны"),
    "app_prime_out": (
        "Prime des archives : 100 000 000 crédits, versee UNE seule fois "
        "par joueur, avec le Badge des archives ou le Memorial de la Terre "
        "en inventaire. Rien n'est consomme.",
        "Archives bonus : 100,000,000 credits, paid ONCE per player, with "
        "the Earth Archives Badge or the Memorial of Earth in inventory. "
        "Nothing is consumed.",
        "Archiv-Prämie : 100.000.000 Credits, nur EINMAL pro Spieler, mit "
        "dem Archiv-Abzeichen oder dem Denkmal der Erde im Inventar. "
        "Nichts wird verbraucht.",
        "Премия архивов : 100 000 000 кредитов, выплачивается ОДИН раз на "
        "игрока, при Знаке архивов или Мемориале Земли в инвентаре. Ничего "
        "не расходуется."),
    # ------------------------------------------------ atelier : transfert
    "app_transfert_out": (
        "Tapez SOURCE>DEST : deux coffres de CETTE structure. Ou "
        "SOURCE>@VAISSEAU:DEST pour un coffre du vaisseau nomme (menu P, "
        "amarre ou charge autour) ; un meme nom de coffre peut exister sur "
        "deux structures sans conflit.",
        "Type SOURCE>DEST : two chests of THIS structure. Or "
        "SOURCE>@VESSEL:DEST for a chest of the named vessel (P menu, "
        "docked or loaded around) ; the same chest name can exist on two "
        "structures without conflict.",
        "Tippen Sie SOURCE>DEST : zwei Truhen dieser Struktur. Oder "
        "SOURCE>@SCHIFF:DEST für eine Truhe des genannten Schiffs "
        "(P-Menü, angedockt oder geladen) ; derselbe Truhename darf auf "
        "zwei Strukturen ohne Konflikt existieren.",
        "Введите SOURCE>DEST : два сундука ЭТОЙ структуры. Или "
        "SOURCE>@КОРАБЛЬ:DEST для сундука названного корабля (меню P, "
        "пришвартован или загружен рядом) ; одно имя сундука может быть "
        "на двух структурах без конфликта."),
    "app_opt_transferer": ("TRANSFERER", "TRANSFER", "ÜBERTRAGEN",
                           "ПЕРЕНЕСТИ"),
    "app_opt_refaire": (
        "REFAIRE le dernier transfert", "REDO the last transfer",
        "Letzten Transfer wiederholen", "ПОВТОРИТЬ последний перенос"),
    # ------------------------------------------------ atelier : rapide
    "app_rapide_out": (
        "Transfert rapide : la liste des structures avec des coffres TR_* "
        "(structures chargees, 10 km) est sur l'ecran ECRAN_TRANSFERT, "
        "rafraichie a chaque action.",
        "Quick transfer : the list of structures with TR_* chests (loaded "
        "structures, 10 km) is on the ECRAN_TRANSFERT screen, refreshed at "
        "every action.",
        "Schnell-Transfer : die Liste der Strukturen mit TR_*-Truhen "
        "(geladene Strukturen, 10 km) ist auf dem Bildschirm "
        "ECRAN_TRANSFERT, aktualisiert bei jeder Aktion.",
        "Быстрый перенос : список структур с сундуками TR_* (загруженные "
        "структуры, 10 км) на экране ECRAN_TRANSFERT, обновляется при "
        "каждом действии."),
    "app_opt_valider_t": (
        "VALIDER un transfert (1-3)", "VALIDATE a transfer (1-3)",
        "Transfer bestätigen (1-3)", "ПОДТВЕРДИТЬ перенос (1-3)"),
    "app_opt_rafraichir": (
        "RAFRAICHIR (efface le rapport)", "REFRESH (clears the report)",
        "AKTUALISIEREN (löscht den Bericht)", "ОБНОВИТЬ (стирает отчёт)"),
    "app_valider_out": (
        "Tapez le numero SOURCE, un tiret, puis le numero DESTINATION "
        "(ex. 1-3 ; 1>3 marche aussi). Tous les TR_* de la source vont "
        "dans les TR_* de la destination.",
        "Type the SOURCE number, a dash, then the DESTINATION number "
        "(e.g. 1-3 ; 1>3 works too). All TR_* of the source go into the "
        "TR_* of the destination.",
        "Tippen Sie die SOURCE-Nummer, einen Bindestrich, dann die "
        "DESTINATION-Nummer (z. B. 1-3 ; 1>3 geht auch). Alle TR_* der "
        "Quelle gehen in die TR_* des Ziels.",
        "Введите номер SOURCE, дефис, затем номер DESTINATION (напр. "
        "1-3 ; 1>3 тоже работает). Все TR_* источника уходят в TR_* "
        "назначения."),
    "app_opt_valider": ("VALIDER", "VALIDATE", "BESTÄTIGEN", "ПОДТВЕРДИТЬ"),
    # ------------------------------------------------ atelier : radar
    "app_radar_out": (
        "Radar des entites chargees, ecran ECRAN_RADAR. Rayon 100 a 50000 "
        "m ; AUTO toutes les 10 s.",
        "Radar of loaded entities, ECRAN_RADAR screen. Radius 100 to "
        "50000 m ; AUTO every 10 s.",
        "Radar der geladenen Objekte, Bildschirm ECRAN_RADAR. Radius 100 "
        "bis 50000 m ; AUTO alle 10 s.",
        "Радар загруженных объектов, экран ECRAN_RADAR. Радиус от 100 до "
        "50000 м ; АВТО каждые 10 с."),
    "app_opt_scanner": ("SCANNER", "SCAN", "SCANNEN", "СКАН"),
    "app_opt_auto10": ("AUTO (10 s)", "AUTO (10 s)", "AUTO (10 s)",
                       "АВТО (10 с)"),
    "app_opt_stopauto": ("STOP AUTO", "STOP AUTO", "STOPP AUTO",
                         "СТОП АВТО"),
    # ------------------------------------------------ atelier : ambiance
    "app_ambiance_out": (
        "Lumieres de la structure ; devices dont le nom commence par "
        "POWER_ uniquement.",
        "Structure lights ; devices whose name starts with POWER_ only.",
        "Lichter der Struktur ; nur Geräte, deren Name mit POWER_ beginnt.",
        "Свет структуры ; только устройства, чьё имя начинается с POWER_."),
    "app_opt_lum_blanches": (
        "LUMIERES BLANCHES", "WHITE LIGHTS", "WEISSE LICHTER",
        "БЕЛЫЙ СВЕТ"),
    "app_opt_lum_rouges": ("LUMIERES ROUGES", "RED LIGHTS", "ROTE LICHTER",
                           "КРАСНЫЙ СВЕТ"),
    "app_opt_lum_vertes": ("LUMIERES VERTES", "GREEN LIGHTS",
                           "GRÜNE LICHTER", "ЗЕЛЁНЫЙ СВЕТ"),
    "app_opt_clignotant": (
        "CLIGNOTANT ROUGE", "RED BLINKER", "ROTES BLINKLICHT",
        "КРАСНОЕ МИГАНИЕ"),
    "app_opt_stop_clig": (
        "STOP CLIGNOTEMENT", "STOP BLINKING", "BLINKEN STOPPEN",
        "СТОП МИГАНИЕ"),
    "app_opt_tout_eteindre": ("TOUT ETEINDRE", "ALL OFF", "ALLES AUS",
                              "ВСЁ ВЫКЛЮЧИТЬ"),
    "app_opt_tout_allumer": ("TOUT ALLUMER", "ALL ON", "ALLES AN",
                             "ВСЁ ВКЛЮЧИТЬ"),
    "app_opt_activer_power": (
        "ACTIVER POWER_*", "ACTIVATE POWER_*", "POWER_* AKTIVIEREN",
        "ВКЛЮЧИТЬ POWER_*"),
    "app_opt_desactiver_power": (
        "DESACTIVER POWER_*", "DEACTIVATE POWER_*", "POWER_* DEAKTIVIEREN",
        "ВЫКЛЮЧИТЬ POWER_*"),
    # ------------------------------------------------ commerce : communs
    "com_npc": ("Borne commerçante", "Trader terminal",
                "Händlenterminal", "Торговый терминал"),
    "com_hub_out": (
        "Console commerçante personnelle. Activez un commerçant avec sa "
        "licence (achetée chez lui), puis accédez à sa boutique. Première "
        "ouverture de la session : patientez quelques secondes "
        "(compilation).",
        "Personal trader console. Activate a trader with his license "
        "(bought from him), then open his shop. First opening of the "
        "session : wait a few seconds (compilation).",
        "Persönliche Händlerkonsole. Aktivieren Sie einen Händler mit "
        "seiner Lizenz (bei ihm gekauft), dann öffnen Sie seinen Laden. "
        "Erste Öffnung der Sitzung : einige Sekunden geduldig bleiben "
        "(Kompilierung).",
        "Личный торговый терминал. Активируйте торговца его лицензией "
        "(купленной у него), затем откройте его лавку. Первое открытие за "
        "сессию : подождите несколько секунд (компиляция)."),
    "com_page_out": ("Page %(p)s/%(n)s", "Page %(p)s/%(n)s",
                     "Seite %(p)s/%(n)s", "Страница %(p)s/%(n)s"),
    "com_prive_npc": ("Marchand privé UCH", "UCH private trader",
                      "UCH-Privathändler", "Частный торговец UCH"),
    "com_prive_out": (
        "Réservé aux Honorés de l'UCH. Votre crédit : {Player.Credit} cr. "
        "Le marchand ne fait pas de crédit.",
        "Reserved for UCH Honorables. Your credit : {Player.Credit} cr. "
        "The trader gives no credit.",
        "Reserviert für UCH-Ehrenwerte. Ihr Credit : {Player.Credit} cr. "
        "Der Händler gibt keinen Kredit.",
        "Только для Достопочтенных UCH. Ваш кредит : {Player.Credit} cr. "
        "Торговец в кредит не торгует."),
    "com_prive_item": (
        "%(name)s ×%(qty)s — %(px)s cr", "%(name)s ×%(qty)s — %(px)s cr",
        "%(name)s ×%(qty)s — %(px)s cr", "%(name)s ×%(qty)s — %(px)s cr"),
    "com_activer_out": (
        "Activer le commerçant %(t)s ? Votre licence de %(prix)s cr sera "
        "consommée (définitif).",
        "Activate trader %(t)s ? Your license of %(prix)s cr will be "
        "consumed (permanent).",
        "Händler %(t)s aktivieren ? Ihre Lizenz von %(prix)s cr wird "
        "verbraucht (endgültig).",
        "Активировать торговца %(t)s ? Ваша лицензия %(prix)s cr будет "
        "израсходована (окончательно)."),
    "com_confirmer": ("Confirmer l'activation", "Confirm activation",
                      "Aktivierung bestätigen", "Подтвердить активацию"),
    "com_annuler": ("Annuler", "Cancel", "Abbrechen", "Отмена"),
    "com_shop_out": (
        "Commerçant %(t)s. Achetez son catalogue ou vendez-lui vos "
        "marchandises.",
        "Trader %(t)s. Buy his catalog or sell him your goods.",
        "Händler %(t)s. Kaufen Sie sein Angebot oder verkaufen Sie ihm "
        "Ihre Waren.",
        "Торговец %(t)s. Покупайте его каталог или продавайте ему свои "
        "товары."),
    "com_opt_acheter": (
        "ACHETER (son catalogue)", "BUY (his catalog)",
        "KAUFEN (sein Angebot)", "КУПИТЬ (его каталог)"),
    "com_opt_vendre": (
        "VENDRE (ce qu'il recherche)", "SELL (what he is looking for)",
        "VERKAUFEN (was er sucht)", "ПРОДАТЬ (что он ищет)"),
    "com_retour_hub": ("Retour au hub", "Back to hub", "Zurück zum Hub",
                       "Назад к хабу"),
    "com_wait_out": (
        "Réapprovisionnement en cours — le commerçant complète son stock. "
        "Revenez plus tard.",
        "Restocking in progress — the trader is filling his stock. Come "
        "back later.",
        "Nachfüllen läuft — der Händler füllt seinen Bestand auf. Kommen "
        "Sie später wieder.",
        "Пополнение идёт — торговец наполняет свой запас. Вернитесь позже."),
    "com_nm_buy": (
        "Crédits ou approvisionnement insuffisants. Le commerçant "
        "réapprovisionne périodiquement.",
        "Insufficient credits or supply. The trader restocks periodically.",
        "Zu wenig Credits oder Versorgung. Der Händler füllt periodisch "
        "auf.",
        "Недостаточно кредитов или снабжения. Торговец пополняется "
        "периодически."),
    "com_nm_sell": ("Stock insuffisant.", "Insufficient stock.",
                    "Zu wenig Bestand.", "Недостаточно запаса."),
    "com_lbl_achat": ("ACHAT", "BUY", "KAUF", "ПОКУПКА"),
    "com_lbl_vente": ("VENTE", "SELL", "VERKAUF", "ПРОДАЖА"),
    "com_page_t": (
        "%(t)s — %(lbl)s (page %(p)s/%(n)s)",
        "%(t)s — %(lbl)s (page %(p)s/%(n)s)",
        "%(t)s — %(lbl)s (Seite %(p)s/%(n)s)",
        "%(t)s — %(lbl)s (страница %(p)s/%(n)s)"),
    "com_item_opt": (
        "%(dn)s — %(px)s cr", "%(dn)s — %(px)s cr",
        "%(dn)s — %(px)s cr", "%(dn)s — %(px)s cr"),
    "com_item_out_buy": (
        "%(dn)s — %(px)s cr l'unité (%(lbl)s). Disponible : %(dispo)s. "
        "Crédit : {Player.Credit} cr. Dernier achat : {Frontier_DA%(tag)s} "
        "cr",
        "%(dn)s — %(px)s cr each (%(lbl)s). Available : %(dispo)s. Credit "
        ": {Player.Credit} cr. Last purchase : {Frontier_DA%(tag)s} cr",
        "%(dn)s — %(px)s cr pro Stück (%(lbl)s). Verfügbar : %(dispo)s. "
        "Credit : {Player.Credit} cr. Letzter Kauf : {Frontier_DA%(tag)s} "
        "cr",
        "%(dn)s — %(px)s cr за штуку (%(lbl)s). Доступно : %(dispo)s. "
        "Кредит : {Player.Credit} cr. Последняя покупка : "
        "{Frontier_DA%(tag)s} cr"),
    "com_item_out_sell": (
        "%(dn)s — %(px)s cr l'unité (%(lbl)s). Disponible : %(dispo)s "
        "restant(s). Crédit : {Player.Credit} cr. Dernier gain : "
        "{Frontier_DV%(tag)s} cr",
        "%(dn)s — %(px)s cr each (%(lbl)s). Available : %(dispo)s left. "
        "Credit : {Player.Credit} cr. Last gain : {Frontier_DV%(tag)s} cr",
        "%(dn)s — %(px)s cr pro Stück (%(lbl)s). Verfügbar : %(dispo)s\n"
        "übrig. Credit : {Player.Credit} cr. Letzter Erlös : "
        "{Frontier_DV%(tag)s} cr",
        "%(dn)s — %(px)s cr за штуку (%(lbl)s). Доступно : %(dispo)s "
        "осталось. Кредит : {Player.Credit} cr. Последняя выручка : "
        "{Frontier_DV%(tag)s} cr"),
    "com_item_out_q": (
        "%(dn)s — %(px)s cr l'unité. Tapez la quantité (%(lbl)s).",
        "%(dn)s — %(px)s cr each. Type the amount (%(lbl)s).",
        "%(dn)s — %(px)s cr pro Stück. Menge tippen (%(lbl)s).",
        "%(dn)s — %(px)s cr за штуку. Введите количество (%(lbl)s)."),
    "com_input_qte": ("Quantité :", "Amount :", "Menge :", "Количество :"),
    "com_saisir": ("SAISIR la quantité", "TYPE the amount",
                   "MENGE EINGEBEN", "ВВЕСТИ количество"),
    "com_xmax_buy": ("×MAX — stock, budget et crédit",
                     "×MAX — stock, budget and credit",
                     "×MAX — Bestand, Budget und Credit",
                     "×МАКС — запас, бюджет и кредит"),
    "com_xmax_sell": ("×MAX — stock et budget", "×MAX — stock and budget",
                      "×MAX — Bestand und Budget",
                      "×МАКС — запас и бюджет"),
    "com_retour_page": ("Retour à la page %(p)s", "Back to page %(p)s",
                        "Zurück zu Seite %(p)s", "Назад к странице %(p)s"),
    "com_valider_qte": ("VALIDER la quantité", "VALIDATE the amount",
                        "MENGE BESTÄTIGEN", "ПОДТВЕРДИТЬ количество"),
    "com_page_suivante": ("Page suivante", "Next page", "Nächste Seite",
                          "Далее"),
    "com_retour_menu": ("Retour au menu du commerçant",
                        "Back to the trader's menu",
                        "Zurück zum Händlermenü",
                        "Назад к меню торговца"),
    "com_inv_page_suiv": (
        "Page suivante (%(p)s/12)", "Next page (%(p)s/12)",
        "Nächste Seite (%(p)s/12)", "Далее (%(p)s/12)"),
    "com_container_out": (
        "Vend tout le contenu de votre container nommé « VENTE » (dans "
        "cette base) — uniquement ce que vos commerçants activés achètent "
        "; le reste y reste.",
        "Sells the whole content of your container named « VENTE » (in "
        "this base) — only what your activated traders buy ; the rest "
        "stays there.",
        "Verkauft den gesamten Inhalt Ihres Containers « VENTE » (in "
        "dieser Basis) — nur was Ihre aktivierten Händler kaufen ; der "
        "Rest bleibt dort.",
        "Продаёт всё содержимое вашего контейнера « VENTE » (в этой базе) "
        "— только то, что покупают ваши активированные торговцы ; остальное "
        "остаётся там."),
    "com_vendre_now": ("VENDRE maintenant", "SELL now", "JETZT VERKAUFEN",
                       "ПРОДАТЬ сейчас"),
    "com_restant": (" restant(s)", " left", " übrig", " осталось"),
    "com_invoice_p1": (
        "<b>FACTURE FRONTIER</b> — {Frontier_DV%(tag)s} cr\\n%(entete)s\\n"
        "%(sep)s\\n{Frontier_F1%(tag)s}%(sep)s\\n<b>TOTAL VENTES : "
        "{Frontier_DV%(tag)s} cr</b> — solde : {Player.Credit} cr",
        "<b>FRONTIER INVOICE</b> — {Frontier_DV%(tag)s} cr\\n%(entete)s\\n"
        "%(sep)s\\n{Frontier_F1%(tag)s}%(sep)s\\n<b>TOTAL SALES : "
        "{Frontier_DV%(tag)s} cr</b> — balance : {Player.Credit} cr",
        "<b>FRONTIER-RECHNUNG</b> — {Frontier_DV%(tag)s} cr\\n%(entete)s\\n"
        "%(sep)s\\n{Frontier_F1%(tag)s}%(sep)s\\n<b>GESAMTVERKAUF : "
        "{Frontier_DV%(tag)s} cr</b> — Guthaben : {Player.Credit} cr",
        "<b>СЧЁТ FRONTIER</b> — {Frontier_DV%(tag)s} cr\\n%(entete)s\\n"
        "%(sep)s\\n{Frontier_F1%(tag)s}%(sep)s\\n<b>ВСЕГО ПРОДАНО : "
        "{Frontier_DV%(tag)s} cr</b> — баланс : {Player.Credit} cr"),
    "com_page_prec": ("Page précédente", "Previous page", "Vorige Seite",
                      "Предыдущая страница"),
    "com_boutique": (
        "%(t)s — boutique", "%(t)s — shop", "%(t)s — Laden",
        "%(t)s — лавка"),
    "com_activer_opt": (
        "%(t)s — ACTIVER", "%(t)s — ACTIVATE", "%(t)s — AKTIVIEREN",
        "%(t)s — АКТИВИРОВАТЬ"),
    "com_opt_boutiques": ("Mes boutiques actives", "My active shops",
                          "Meine aktiven Läden", "Мои активные лавки"),
    "com_opt_activer_lic": (
        "Activer un commerçant (1 licence)",
        "Activate a trader (1 license)",
        "Einen Händler aktivieren (1 Lizenz)",
        "Активировать торговца (1 лицензия)"),
    "com_prive_npc_honore": (
        "Marchand privé UCH (Honoré)", "UCH private trader (Honorable)",
        "UCH-Privathändler (Ehrenwert)",
        "Частный торговец UCH (Достопочтенный)"),
    "com_opt_aide_guide": (
        "AIDE (guide de la console)", "HELP (console guide)",
        "HILFE (Anleitung der Konsole)", "СПРАВКА (руководство консоли)"),
    "com_aide_out2": (
        "Ouverture de l'aide — patientez quelques secondes si la page "
        "reste blanche (premier lancement de la session).",
        "Opening the help — wait a few seconds if the page stays blank "
        "(first opening of the session).",
        "Hilfe wird geöffnet — einige Sekunden geduldig bleiben, falls die "
        "Seite leer bleibt (erste Öffnung der Sitzung).",
        "Открытие справки — подождите несколько секунд, если страница "
        "осталась пустой (первое открытие за сессию)."),
    "com_opt_vendre_container": (
        "VENDRE le container « VENTE »",
        "SELL the « VENTE » container",
        "Den Container « VENTE » verkaufen",
        "ПРОДАТЬ контейнер « VENTE »"),
    # ------------------------------------------------ atelier : saisies
    "app_input_appro": ("Nom du coffre APPRO :", "APPRO chest name :",
                        "Name der APPRO-Truhe :", "Имя сундука APPRO :"),
    "app_input_prefix": ("Nouveau prefix de tri :", "New sorting prefix :",
                         "Neues Sortier-Präfix :",
                         "Новый префикс сортировки :"),
    "app_input_sonder": ("Nom du container a sonder :",
                         "Name of the container to probe :",
                         "Name des abzufragenden Containers :",
                         "Имя запрашиваемого контейнера :"),
    "app_input_transfert": ("SOURCE>DEST :", "SOURCE>DEST :", "SOURCE>DEST :",
                            "SOURCE>DEST :"),
    "app_input_rapide": ("SOURCE-DESTINATION (ex. 1-3) :",
                         "SOURCE-DESTINATION (e.g. 1-3) :",
                         "QUELLE-ZIEL (z. B. 1-3) :",
                         "ИСТОЧНИК-НАЗНАЧЕНИЕ (напр. 1-3) :"),
    "app_input_radar": ("Rayon en metres (defaut 5000) :",
                        "Radius in meters (default 5000) :",
                        "Radius in Metern (Standard 5000) :",
                        "Радиус в метрах (по умолчанию 5000) :"),
    "com_invoice_pn": (
        "FACTURE FRONTIER — page %(p)s/12\\n%(entete)s\\n%(sep)s\\n"
        "{Frontier_F%(p)s%(tag)s}%(sep)s\\n<b>TOTAL VENTES : "
        "{Frontier_DV%(tag)s} cr</b> — solde : {Player.Credit} cr",
        "FRONTIER INVOICE — page %(p)s/12\\n%(entete)s\\n%(sep)s\\n"
        "{Frontier_F%(p)s%(tag)s}%(sep)s\\n<b>TOTAL SALES : "
        "{Frontier_DV%(tag)s} cr</b> — balance : {Player.Credit} cr",
        "FRONTIER-RECHNUNG — Seite %(p)s/12\\n%(entete)s\\n%(sep)s\\n"
        "{Frontier_F%(p)s%(tag)s}%(sep)s\\n<b>GESAMTVERKAUF : "
        "{Frontier_DV%(tag)s} cr</b> — Guthaben : {Player.Credit} cr",
        "СЧЁТ FRONTIER — страница %(p)s/12\\n%(entete)s\\n%(sep)s\\n"
        "{Frontier_F%(p)s%(tag)s}%(sep)s\\n<b>ВСЕГО ПРОДАНО : "
        "{Frontier_DV%(tag)s} cr</b> — баланс : {Player.Credit} cr"),
}

LANGS = ("EN", "DE", "RU")


def quatre(id_: str) -> dict:
    """{lang: texte} du gabarit T[id_], pour les slots traduits par langue."""
    fr, en, de, ru = T[id_]
    return {"FR": fr, "EN": en, "DE": de, "RU": ru}


# En-tete de facture par langue (meme calage ljust/rjust que console_traders).
ENTETE = {}
for _lg, (_m, _i, _q, _p, _t) in {
    "FR": ("MARCHAND", "ITEM", "QTE", "PU", "TOTAL"),
    "EN": ("TRADER", "ITEM", "QTY", "UNIT", "TOTAL"),
    "DE": ("HÄNDLER", "ITEM", "ANZ", "EP", "SUMME"),
    "RU": ("ТОРГОВЕЦ", "ТОВАР", "КОЛ", "ШТ", "ИТОГО"),
}.items():
    ENTETE[_lg] = (_m.ljust(26) + _i.ljust(22) + _q.rjust(8) + _p.rjust(8)
                   + _t.rjust(11))

_rows: dict[str, tuple[str, str, str, str]] = {}


def reset() -> None:
    """Vide les lignes accumulees (debut de regeneration)."""
    _rows.clear()


def _slug(fr: str) -> str:
    return hashlib.md5(fr.encode("utf-8")).hexdigest()[:10]


def _rendre(id_: str, slots: dict) -> tuple[str, str, str, str]:
    """(FR, EN, DE, RU) du gabarit avec les slots appliques ; un slot dont
    la valeur est un dict {lang: texte} prend la version de chaque langue."""
    def applique(m: str, lg: str) -> str:
        if not slots:
            return m
        vals = {k: (v[lg] if isinstance(v, dict) else v)
                for k, v in slots.items()}
        return m % vals

    t4 = T[id_]
    return tuple(applique(m, lg) for m, lg in
                 zip(t4, ("FR", "EN", "DE", "RU")))


def cle(id_: str, **slots) -> str:
    """Cle ECF stable du texte T[id_]. Les instances du meme gabarit dont
    les valeurs produisent le meme texte FR partagent la cle."""
    fr, en, de, ru = _rendre(id_, slots)
    prefixe = "fa_" if id_.startswith("app_") else "fc_"
    k = prefixe + id_ + ("_" + _slug(fr) if slots else "")
    _rows[k] = (fr, en, de, ru)
    return k


def lignes_csv() -> list[tuple[str, str, str, str, str]]:
    """(cle, en, de, fr, ru) triees, pour l'ecriture de Dialogues.csv."""
    return [(k, v[1], v[2], v[0], v[3]) for k, v in sorted(_rows.items())]


# --------------------------------------------------------------- passe ECF
import re as _re

_CHAMP = _re.compile(r'(NPCName|Output|Option_\d+|Input): "([^"\n]*)"')
_GABARITS: list | None = None

# slots traduits par une table inverse : nom de slot -> {texte FR: 4 langues}
_SLOT_TBL: dict[str, dict[str, dict[str, str]]] = {
    "lbl": {fr: {"FR": fr, "EN": en, "DE": de, "RU": ru}
            for fr, en, de, ru in
            (T["com_lbl_achat"], T["com_lbl_vente"])},
    "entete": {ENTETE["FR"]: ENTETE},
}


def _gabarits() -> list:
    """Regex ancree de chaque gabarit a slots : un groupe g<N> par
    placeholder (un meme slot peut revenir plusieurs fois), les plus
    longs d'abord pour eviter les prefixes masques."""
    global _GABARITS
    if _GABARITS is None:
        _GABARITS = []
        for id_, quad in sorted(T.items(), key=lambda x: -len(x[1][0])):
            fr = quad[0]
            if "%(" not in fr:
                continue
            morceaux, noms = [], []
            for p in _re.split(r"(%\([a-z_]+\)s)", fr):
                if p.startswith("%("):
                    noms.append(p[2:-2])
                    morceaux.append(f"(?P<g{len(noms) - 1}>.*?)")
                else:
                    morceaux.append(_re.escape(p))
            _GABARITS.append((_re.compile("^" + "".join(morceaux) + "$",
                                          _re.S), id_, noms))
    return _GABARITS


def localiser(texte: str, noms: dict | None = None) -> str:
    """Remplace, dans les valeurs QUOTEES des champs de dialogue, chaque
    texte FR connu par sa cle ECF : textes statiques de T et gabarits a
    slots. `noms` = {nom affiche FR: {lang: nom traduit}} pour le slot
    dn (noms d'items). Les cles deja posees (sans quotes) ne matchent
    pas : passe idempotente. Enregistre une ligne CSV par cle posee."""
    reset()
    inverse: dict[str, str] = {}
    for id_, quad in T.items():
        if "%(" not in quad[0]:
            inverse[quad[0]] = cle(id_)

    def remp(m: "_re.Match") -> str:
        val = m.group(2)
        if val in inverse:
            return f"{m.group(1)}: {inverse[val]}"
        # le PLUS LONG gabarit qui matche gagne (un gabarit court termine
        # par un placeholder et pourrait avaler une valeur longue)
        candidats = []
        for motif, id_, noms_g in _gabarits():
            mm = motif.match(val)
            if mm:
                candidats.append((len(T[id_][0]), motif, id_, noms_g, mm))
        if candidats:
            _, motif, id_, noms_g, mm = max(candidats)
            slots: dict = dict(zip(noms_g, mm.groups()))
            tbl = _SLOT_TBL.get("dn")
            if noms and slots.get("dn") in noms:
                slots["dn"] = noms[slots["dn"]]
            for nom, t2 in _SLOT_TBL.items():
                if slots.get(nom) in t2:
                    slots[nom] = t2[slots[nom]]
            fr, en, de, ru = _rendre(id_, slots)
            k = ("fa_" if id_.startswith("app_") else "fc_") + id_ \
                + "_" + _slug(fr)
            _rows[k] = (fr, en, de, ru)
            return f"{m.group(1)}: {k}"
        return m.group(0)

    return _CHAMP.sub(remp, texte)


def _champ_csv(v: str) -> str:
    if v == "" or "," in v or '"' in v:
        return '"' + v.replace('"', '""') + '"'
    return v


# Libelles UI des pages d'aide (segments <b>) -> traduction par langue.
# Les menus de console ETANT localises (Dialogues.csv), l'aide affiche le
# meme libelle que le menu ; les formes abregees de l'aide ont leur propre
# ligne. Chaine affichee par le C# en jeu (Dernier : ...) : reste FR.
LABELS_AIDE: dict[str, tuple[str, str, str]] = {
    "RAFRAÎCHIR TOUS les écrans": ("REFRESH ALL screens",
                                   "ALLE Bildschirme aktualisieren",
                                   "ОБНОВИТЬ ВСЕ экраны"),
    "RAFRAÎCHIR / relancer l'écran": ("REFRESH / restart the screen",
                                      "Bildschirm aktualisieren/neu starten",
                                      "ОБНОВИТЬ / перезапустить экран"),
    "TRIER le coffre TRI": ("SORT the TRI chest", "TRI-Truhe sortieren",
                            "ОТСОРТИРОВАТЬ сундук TRI"),
    "SONDER un container (par nom)": ("PROBE a container (by name)",
                                      "Container abfragen (nach Name)",
                                      "ЗАПРОС контейнера (по имени)"),
    "CHANGER le préfixe de tri": ("CHANGE the sorting prefix",
                                  "Sortier-Präfix ändern",
                                  "СМЕНИТЬ префикс сортировки"),
    "APPRENDRE mes rangements": ("LEARN my storage", "Meine Ordnung lernen",
                                 "ЗАПОМНИТЬ мою раскладку"),
    "APPRENDRE": ("LEARN", "LERNEN", "ЗАПОМНИТЬ"),
    "AIDE": ("HELP", "HILFE", "СПРАВКА"),
    "APPROVISIONNER les coffres de craft": ("SUPPLY the craft chests",
                                            "Craft-Truhen versorgen",
                                            "СНАБДИТЬ сундуки крафта"),
    "APPROVISIONNER": ("SUPPLY", "VERSORGEN", "СНАБДИТЬ"),
    "DÉMONTER une structure": ("DISMANTLE a structure",
                               "Struktur zerlegen",
                               "РАЗОБРАТЬ структуру"),
    "BLOCS": ("BLOCKS", "BLÖCKE", "БЛОКИ"),
    "RESSOURCES": ("RESOURCES", "RESSOURCEN", "РЕСУРСЫ"),
    "OUTILS RAPIDES": ("QUICK TOOLS", "SCHNELLWERKZEUGE",
                       "БЫСТРЫЕ ИНСТРУМЕНТЫ"),
    "OUBLIER la mémoire": ("FORGET the memory", "Gedächtnis vergessen",
                           "ЗАБЫТЬ запомненное"),
    "MEMORISER ce contenu": ("MEMORIZE this content", "Diesen Inhalt merken",
                             "ЗАПОМНИТЬ это содержимое"),
    "MÉMORISER TOUS les coffres APPRO": ("MEMORIZE ALL APPRO chests",
                              "ALLE APPRO-Truhen merken",
                              "ЗАПОМНИТЬ ВСЕ сундуки APPRO"),
    "MÉMORISER UN coffre APPRO (par nom)": (
        "MEMORIZE ONE APPRO chest (by name)",
        "EINE APPRO-Truhe merken (nach Name)",
        "ЗАПОМНИТЬ один сундук APPRO (по имени)"),
    "DÉMARRER l'auto": ("START auto", "Auto starten", "ПУСК авто"),
    "ARRÊTER l'auto": ("STOP auto", "Auto stoppen", "СТОП авто"),
    "TRANSFERER un container": ("TRANSFER a container",
                                "Container übertragen",
                                "ПЕРЕНЕСТИ контейнер"),
    "TRANSFÉRER un container": ("TRANSFER a container",
                                "Container übertragen",
                                "ПЕРЕНЕСТИ контейнер"),
    "TRANSFERT RAPIDE TR_*": ("QUICK TRANSFER TR_*",
                              "SCHNELL-TRANSFER TR_*",
                              "БЫСТРЫЙ ПЕРЕНОС TR_*"),
    "REFAIRE le dernier transfert": ("REDO the last transfer",
                                     "Letzten Transfer wiederholen",
                                     "ПОВТОРИТЬ последний перенос"),
    "VALIDER un transfert (1-3)": ("VALIDATE a transfer (1-3)",
                                   "Transfer bestätigen (1-3)",
                                   "ПОДТВЕРДИТЬ перенос (1-3)"),
    "VALIDER": ("VALIDATE", "BESTÄTIGEN", "ПОДТВЕРДИТЬ"),
    "RAFRAICHIR": ("REFRESH", "AKTUALISIEREN", "ОБНОВИТЬ"),
    "SCANNER": ("SCAN", "SCANNEN", "СКАН"),
    "AUTO (10 s)": ("AUTO (10 s)", "AUTO (10 s)", "АВТО (10 с)"),
    "STOP AUTO": ("STOP AUTO", "STOPP AUTO", "СТОП АВТО"),
    "AUTO écrans (10 s)": ("AUTO screens (10 s)", "AUTO-Bildschirme (10 s)",
                           "АВТО экраны (10 с)"),
    "STOP AUTO écrans": ("STOP AUTO screens", "STOPP AUTO-Bildschirme",
                         "СТОП АВТО экраны"),
    "VIDER les containers TRASH": ("EMPTY TRASH containers",
                                   "MÜLL-Container leeren",
                                   "ОЧИСТИТЬ мусорные контейнеры"),
    "STATS du vaisseau": ("VESSEL stats", "Schiff-Stats",
                          "СТАТИСТИКА корабля"),
    "RADAR": ("RADAR", "RADAR", "РАДАР"),
    "Lumières": ("Lights", "Lichter", "Свет"),
    "Devices": ("Devices", "Devices", "Devices"),
    "Mes boutiques actives": ("My active shops", "Meine aktiven Läden",
                              "Мои активные лавки"),
    "Activer un commerçant (1 licence)": ("Activate a trader (1 license)",
                                          "Einen Händler aktivieren (1 Lizenz)",
                                          "Активировать торговца (1 лицензия)"),
    "ACHETER": ("BUY", "KAUF", "ПОКУПКА"),
    "VENDRE": ("SELL", "VERKAUF", "ПРОДАЖА"),
    "VENDRE le container « VENTE »": ("SELL the « VENTE » container",
                                      "Den Container « VENTE » verkaufen",
                                      "ПРОДАТЬ контейнер « VENTE »"),
    "FACTURE": ("INVOICE", "RECHNUNG", "СЧЁТ"),
    "TOTAL VENTES": ("TOTAL SALES", "GESAMTVERKAUF", "ВСЕГО ПРОДАНО"),
    "console d'atelier": ("workshop console", "Werkstatt-Konsole",
                          "консоль мастерской"),
}

def traduire_labels(html: str, lang: str) -> str:
    """Remplace les libelles UI francais des pages d'aide par leur version
    dans la langue du jeu (meme libelle que le menu localise). Le
    remplacement tolere les retours a la ligne du HTML (espaces réduits)."""
    if lang == "FR":
        return html
    idx = {"EN": 0, "DE": 1, "RU": 2}[lang]
    for fr in sorted(LABELS_AIDE, key=len, reverse=True):
        t = LABELS_AIDE[fr][idx]
        motif = r"\s+".join(_re.escape(m) for m in fr.split(" "))
        html = _re.sub(motif, t.replace("\\", "\\\\"), html)
    return html


def fichier(ecf, csv, noms: dict | None = None) -> int:
    """Passe complete : localise les valeurs quotees du Dialogues.ecf
    donne (en place) puis fusionne les lignes dans le Dialogues.csv.
    Retourne le nombre de lignes CSV a nous."""
    from pathlib import Path
    ecf = Path(ecf)
    texte = ecf.read_bytes().decode("utf-8-sig", errors="replace")
    nouveau = localiser(texte, noms)
    if nouveau != texte:
        eol = "\r\n" if b"\r\n" in ecf.read_bytes()[:2048] else "\n"
        ecf.write_bytes(nouveau.encode("utf-8"))
        if eol == "\r\n":
            ecf.write_bytes(ecf.read_bytes().replace(b"\n", b"\r\n"))
    return ecrire_csv(csv)


def ecrire_csv(chemin) -> int:
    """Fusionne nos lignes dans Content/Configuration/Dialogues.csv et
    retourne le nombre de lignes a nous. Les autres lignes du fichier
    (vanille, RE2) sont conservees telles quelles."""
    from pathlib import Path
    chemin = Path(chemin)
    if chemin.is_file():
        brut = chemin.read_bytes()
        eol = "\r\n" if b"\r\n" in brut[:2048] else "\n"
        texte = brut.decode("utf-8-sig", errors="replace")
    else:
        eol = "\r\n"
        texte = ""
    lignes = texte.splitlines()
    entete = ('KEY,English,Deutsch,Français,Italiano,Spanish,'
              'Portuguese (Euro),Portuguese (Brazil),Polish,Russian,'
              'Japanese,Chinese (simplified),Chinese (traditional),Korean,'
              'Turkish,Greek,Dutch,Vietnamese')
    nos = {k for k, *_ in lignes_csv()}
    corps: list[str] = []
    for i, ln in enumerate(lignes):
        k = ln.split(",")[0].strip().strip('"')
        if i == 0 and k == "KEY":
            continue                      # entete existante remise au propre
        if k in nos:
            continue                      # notre ligne : regeneree plus bas
        corps.append(ln)
    n_ajoutees = 0
    for k, en, de, fr, ru in lignes_csv():
        vals = [k, en, de, fr, "", "", "", "", "", ru, "", "", "", "", "",
                "", "", ""]
        corps.append(",".join(_champ_csv(v) for v in vals))
        n_ajoutees += 1
    sortie = entete + eol + eol.join(corps) + eol
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(sortie.encode("utf-8"))
    return n_ajoutees
