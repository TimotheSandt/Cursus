# Culture générale (CUL-*)

Demande de Timothe (2026-12-19) : « un truc pour la culture G », en s'inspirant de QuipoQuiz.
Ce document décrit ce qui a été choisi et pourquoi. Les choix faits sans lui sont rappelés
dans `QUESTIONS.md` (Q10).

## Ce qu'on garde de QuipoQuiz
QuipoQuiz (Québec) propose des quiz courts sur des sujets précis (« Les océans », « Les
samouraïs »…) : 10 questions, beaucoup de **vrai ou faux**, et après chaque réponse une
**explication** (« le saviez-vous ? ») et la part des joueurs qui ont bien répondu. On apprend
surtout par l'explication, pas par la question.

Cursus reprend ces quatre idées et ajoute ce qu'il sait déjà faire : XP et série, révision des
erreurs, et « en faire un cours » quand un sujet donne envie d'aller plus loin.

## Ce que voit l'élève (`/culture`)
- **Défi du jour** : 10 questions de tous les thèmes, de plus en plus difficiles, les mêmes pour tous les comptes ce
  jour-là. Une seule partie compte ; à la fin, le score moyen du jour et la part des joueurs
  battus.
- **Thèmes** (10) : Histoire, Géographie, Sciences, Nature et animaux, Arts et littérature,
  Cinéma et séries, Musique, Sport, Société et économie, Langue française ; plus « Mélange ».
  Chaque thème a un niveau propre (facile, moyen, difficile).
- **Sujets populaires** (CUL-16) : les sujets précis les plus joués aujourd'hui, puis ces 30
  derniers jours (voir plus bas), au-dessus des thèmes généraux, qui restent tels quels.
- **Un sujet précis** : l'élève tape « Les volcans » ou « La Rome antique » ; l'IA classe le
  sujet dans un thème et écrit les questions. Un sujet sur une personne privée ou avec des
  informations personnelles est refusé (les questions sont communes à tous les comptes).
  Son nom est corrigé, et un sujet déjà en banque sous un autre nom est réutilisé (CUL-18).
- **Chercher un sujet** (CUL-21) : en tapant, les sujets existants s'affichent ; « Voir tous les sujets » donne la liste complète, à plat.
- **Quiz prêts** : sujets qui ont assez de questions (pas d'IA), selon la règle « Qui voit quoi »
  plus bas ; chacun y voit aussi les siens.
- **À revoir** : les questions ratées reviennent le lendemain, puis 3 jours plus tard ;
  justes deux fois de suite, elles sont acquises (mêmes règles que le carnet d'erreurs).

## Une partie
- 10 questions, une à la fois, **sans chrono** (règle des mécaniques : rien ne presse, rien ne
  punit). Surtout des QCM à 4 choix qui varient ce qui est demandé (date, lieu, personne,
  œuvre, nombre…) ; 3 vrai ou faux par lot de 12 (4 au plus), jamais une affirmation vraie
  chargée de détails précis (elle se devine), au moins un « Vrai » et un « Faux » : les faux
  sont des pièges plausibles (un élément changé : un autre lac pour « le plus profond »).
  « Le saviez-vous ? » n'est jamais répété dans l'explication (CUL-11).
- L'ordre des choix est décidé par le serveur (`mcq.display_orders`) : place de la bonne réponse
  tirée au sort et équilibrée sur la partie, la même pour tous les joueurs d'un salon.
- Après chaque réponse : juste ou faux, la bonne réponse, l'explication, « X % des joueurs ont
  trouvé (N réponses) » (première réponse de chaque compte), et deux liens : **Signaler une
  erreur** et **En faire un cours** (ouvre la création de cours sur un sujet plus large que
  la question mais spécialisé : capitale du Canada → « Les capitales du monde et leur
  histoire » ; bosse du chameau → « Les stratégies de survie des animaux en milieu extrême ») ;
  gardé précis quand la question fait déjà un bon cours (Miles Davis → « Miles Davis et le jazz
  modal »), avec jusqu'à 2 autres cours à une autre échelle (« L'histoire du jazz »).
  Ces cours sont proposés en petit et grisés sous le bouton « Suivante », chacun avec une
  étoile qui garde le sujet pour plus tard (CRS-12).
- La réponse est corrigée par le serveur : la bonne réponse n'est envoyée qu'après coup.
- Fin de partie : score, XP gagnés (avec la série et l'objectif du jour), changement de niveau
  du thème, et pour le défi la comparaison avec les autres joueurs.

## Difficulté (CUL-23, CUL-24)
Demandée au moment de lancer un quiz (thème, mélange, sujet précis, « Nouvelle partie ») :
- **À mon niveau** (thèmes seulement, proposée d'office) : suit le niveau par thème, plus bas.
- **De plus en plus difficile** (d'office ailleurs) : 3 faciles, puis 4 moyennes, puis 3 difficiles.
- **Facile, Moyen ou Difficile** : la même du début à la fin.

Le défi du jour est toujours de plus en plus difficile. À difficulté égale, les questions que les
joueurs trouvent le plus souvent passent d'abord (`rules.rising_order`). Une question garde la
difficulté qu'elle a dans la partie (`levels`) : facile sur un film, elle est moyenne dans
« Cinéma et séries » et s'affiche ainsi.
- **Ce qui manque** (`rules.to_write`) : quand une difficulté manque dans la banque, l'IA écrit un
  lot de cette difficulté-là, 2 lots au plus pour 10 questions. Si elle échoue et que la banque
  suffit, la partie se joue quand même. Sans IA, une difficulté choisie qui manque est dite, et
  l'élève en choisit une autre ; après l'écriture, les plus proches complètent.

## Niveau par thème
Trois niveaux de difficulté (1 facile, 2 moyen, 3 difficile), un par thème et par compte,
facile au départ. Une partie d'un thème à son niveau N contient 6 questions de niveau N, 2 de
niveau N−1 et 2 de niveau N+1 (au plus près quand il en manque). À la fin d'une partie de
thème jouée « à mon niveau » : 8/10 ou plus fait monter d'un niveau, 4/10 ou moins fait
descendre. Une partie de thème à la difficulté choisie, le mélange, le défi, les sujets précis et les révisions ne changent pas le niveau.

## XP
- Partie terminée : 5 XP, plus 2 XP par bonne réponse, plus 5 XP sans faute.
- Défi du jour : 10 XP de plus.
- Les XP comptent dans la série et l'objectif du jour (comme les cours). Deux badges :
  « Curieux » (une partie terminée) et « Encyclopédie » (200 questions différentes trouvées : une révision juste ne compte pas deux fois).

## Questions : d'où elles viennent
- **Banque commune** : chaque question écrite par l'IA est gardée et resservie à tous les
  comptes. On ne relance l'IA que s'il manque des questions jamais vues par l'élève.
  Coût : un appel pour 12 questions, payé par le compte qui en a besoin (son IA économique,
  sinon sa principale), visible sur la page Coûts (usage « culture »).
- **Format** : blocs JSON validés (thème, difficulté, vrai/faux ou QCM, choix, bonne réponse,
  explication, sujet de cours à proposer). Doublons écartés par le texte normalisé de la
  question.
- **Vérification** (CUL-10) : avant d'entrer dans la banque, chaque lot est vérifié par l'IA
  de revue du compte, sinon par l'IA qui écrit, dans un autre appel. La vérification ne voit
  pas la bonne réponse enregistrée : elle répond elle-même à chaque question et dit quel choix
  l'explication démontre. Une question n'est gardée que si les trois concordent et que le fait
  est sûr. Un vrai ou faux dont l'explication commence par la réponse inverse (« Faux : … »
  pour une affirmation marquée vraie) est écarté sans appel. Si la vérification échoue, rien
  n'entre dans la banque (erreur de l'IA montrée à l'élève). Coût : un appel de plus par lot.
- **Clarté de l'explication** (CUL-17) : la même vérification dit si un élève comprend dès la
  première phrase pourquoi la réponse est juste. Sinon (elle parle d'ultrasons puis
  d'infrasons sans dire ce qui est faux), elle la réécrit avec les mêmes faits, et la nouvelle
  version est vérifiée à son tour, une seule fois ; encore confuse, la question est écartée.
  Elle désigne aussi le passage qui montre la réponse (`highlight`), surligné à l'écran ; un
  passage absent de l'explication est remplacé par la première phrase. Coût : un appel de plus
  seulement si une explication est réécrite. Les questions en banque avant CUL-17 repassent une
  fois par la vérification.
- **Pas de question en double** (CUL-27, `twins.py`), règle de Timothe : deux questions quasi
  identiques, une seule est gardée ; la même chose à deviner sous une autre forme (vrai ou faux,
  puis QCM), les deux sont gardées, **jamais dans la même partie**.
  - La vérification donne 2 à 5 **tags** à chaque question. L'IA ne la compare qu'à celles qui ont
    un tag commun ou presque les mêmes mots (10 au plus par question, toutes difficultés, tous
    sujets, et le reste du lot). Vaut pour toutes les entrées : partie, banque, contribution, salon,
    rédaction. Coût : un petit appel par lot, aucun s'il n'y a pas de voisine ; si l'IA échoue, les
    mots décident.
  - Celles qui vont ensemble portent le même `fact`. Toute partie (défi, révision et salon compris)
    les écarte, ainsi que celles qui disent la même chose avec les mêmes mots, sans IA. S'il en
    manque, l'IA écrit un lot ; sans IA, la partie est refusée plutôt que répétitive.
  - Questions d'avant : la règle de mots s'applique tout de suite. Au démarrage, les quasi identiques
    sont **mises de côté** (état `double`, la plus jouée reste), jamais effacées ; l'administrateur
    les voit comme « retirées » et peut les remettre. L'IA leur donne des tags quand elle les relit.
- **Questions d'avant la vérification** : marquées « non vérifiées » ; elles sont vérifiées
  au moment d'être servies (partie, défi du jour, À revoir) par l'IA du compte qui joue.
  Fausses, elles sont retirées pour tous et remplacées. Sans IA, seules les contradictions
  évidentes sont retirées.
- **Préparation en arrière-plan** (CUL-14, `jobs.py`) : écrire puis vérifier un lot peut durer
  plus que les 100 s permises par Cloudflare (erreur 524). `POST /quizzes` attend 5 s : la
  partie prête est renvoyée (201), sinon une préparation (202) que la page suit avec
  `GET /preparations/{id}`. Une seule à la fois par compte, arrêtée après 15 minutes, gardée en
  mémoire (perdue si le backend redémarre).
- **Remplir la banque** (CUL-15, `bank.py`) : « Ajouter des questions » sur la page Culture G,
  pour tout compte qui a une IA (sauf partage bloqué par l'administrateur : ces questions vont
  à tous). Tous les thèmes, un thème, ou un sujet précis ; 12, 24, 48 ou
  le nombre voulu (CUL-20, de 12 à 10 000), avec le coût estimé et une confirmation à partir de
  1 $. L'écriture s'arrête après 2 lots de suite sans question nouvelle, pour ne pas payer pour
  rien. Pour un sujet précis (`similar.py`), un premier
  appel compare le sujet à ceux de la banque : le même sujet autrement dit est complété au lieu
  d'en ouvrir un autre. Un second relit les questions des sujets proches et celles qui
  contiennent les mots du sujet (80 au plus), et garde celles qui conviennent. Elles servent
  alors aux deux sujets sans être copiées (`trivia_question_subjects`). L'IA n'écrit que ce qui
  manque, par lots vérifiés comme les autres. En arrière-plan, un seul à la fois par compte,
  arrêtable : les lots déjà enregistrés restent.
- **Signalements** : une question signalée disparaît tout de suite pour celui qui la signale ;
  à 2 signalements de comptes différents (ou 1 de l'administrateur), elle est retirée pour tout
  le monde.
- Les textes de l'élève (sujet, raison d'un signalement) sont passés à l'IA comme des
  données, jamais comme des consignes.

## Sujets et rangement (CUL-18, CUL-19)
Tout est dans `subjects.py`. **Les questions ne changent jamais** : elles gardent le sujet sous
lequel elles ont été écrites, et tout est réuni à la lecture.
- **Nom** : la première fois qu'un nom est tapé (partie, salon, banque), l'IA du compte le corrige
  sans en changer le sens. Si un sujet veut dire la même chose, c'est lui qui sert et l'IA n'écrit
  que ce qui manque. Le nom tapé est retenu : le retaper ne redemande rien à l'IA.
- **Rangement** : dans la même réponse, l'IA place le sujet sous un thème ou sous un sujet plus
  large (« Cinéma et séries » › « Star Wars » › un film), sur 5 niveaux au plus. Elle peut créer
  un sujet plus large qui en réunit deux, ranger ceux d'avant, et déplacer 5 sujets au plus.
  Chaque déplacement est noté et l'administrateur peut l'annuler. Un sujet que l'administrateur
  a placé est **fixé** : l'IA n'y touche plus.
- **Tirage** : une partie sur un thème ou un sujet prend environ 80 % de ses questions à ce
  niveau, 15 % juste en dessous, 3 %, puis de moins en moins (`rules.depth_weight`). C'est
  indicatif : tiré au sort question par question, et un niveau vide laisse sa part aux autres.
  Une question d'un sous-sujet n'y vient que facile ou moyenne, et chaque sous-sujet passe à son
  tour. Le défi du jour ne prend que des questions générales.
- **Les joueurs ne savent rien de ces niveaux** : ni l'API ni les pages ne les montrent hors de
  l'espace admin.

## Qui voit quoi
Tous les sujets sont visibles par tous, **sauf ceux que l'IA juge personnels** (petit village,
école, employeur, famille…), vus seulement par ceux qui les ont demandés et par l'administrateur,
et jamais tirés dans une autre partie. Un sujet d'avant le rangement, pas encore jugé, garde
l'ancienne règle (fini par 2 comptes) jusqu'à ce que l'IA le range.

## Contribution de chacun (CUL-22)
Même quand la banque suffit, l'IA d'un compte écrit un lot de 12 questions neuves de temps
en temps (`contribute.py`). La fréquence dépend de deux choses : le compte (on compte ses parties
depuis ses dernières questions écrites, donc qui joue beaucoup contribue plus) et la banque (un
lot toutes les 5 parties jusqu'à 200 questions générales, 10 à 400, 50 au plus à partir de 2 000). Le thème le moins rempli d'abord.
- **Quand il manque des questions** pour la partie demandée, ce n'est pas une contribution : l'IA en
  écrit toujours, tout de suite, même case décochée.
- En arrière-plan, après le lancement d'une partie par le titulaire de l'IA : rien n'est retardé.
- Jamais avec une IA prêtée par un ami, ni pour un compte sans IA ou au partage bloqué.
- Annoncé en une phrase, sans chiffres (demande de Timothe), sur la page Culture G, où une case
  le coupe ; dépense sur la page Coûts.
- Écrit par l'IA économique du compte, sinon la principale ; vérifié par son IA de revue, sinon
  par celle qui écrit.
- 6 h au moins entre deux essais, pour ne pas insister sur une IA en panne.

## Espace admin (ADM-09)
Onglet « Culture G » : l'arbre des sujets, toutes les questions avec leurs réponses, la recherche.
L'administrateur renomme, range, marque personnel, sépare deux noms réunis, retire une question,
annule un déplacement de l'IA. **Vérifier l'organisation** (`review.py`) : son IA relit le
rangement (400 sujets au plus, coût affiché avant) et propose ; rien ne change sans son accord.

**Questions retirées et tags** (CUL-30) : au-dessus des questions, « En service » et « Retirées des
parties », avec leur nombre, même à zéro. Une question retirée comme double montre celle qui a été
gardée ; « La remettre » la remet en jeu. Chaque question montre ses tags ; la recherche les lit
aussi. **Leur donner des tags** (`tagging.py`) : l'IA de l'administrateur en donne aux questions
en service qui n'en ont pas, par lots de 40, coût affiché avant. Chaque lot est gardé : après une
panne, le bouton reprend le reste. Il ne retire rien.

**Chercher les doubles** (CUL-31, `doubles.py`) : son IA compare entre elles les questions déjà en
banque, avec les mêmes règles que pour une question nouvelle. Celles sans tags en reçoivent d'abord.
Chaque question jamais comparée (`compared`) l'est à ses 10 voisines les plus proches au plus, par
lots de 8 ; sans voisine, aucun appel : le coût affiché est un maximum. Quasi identiques, la plus
jouée reste. Deux questions ne vont ensemble que si elles demandent le **même fait** : le même domaine, le
même métier ou la même tournure ne suffit pas (Gaudí et Pei, Mozart et Vivaldi). L'IA doit nommer ce
fait ; et deux QCM dont les réponses n'ont rien en commun sont écartés sous 80 % de confiance
(`twins.likely`, aussi pour les questions nouvelles). Une paire déjà jugée n'est pas redemandée, et une question remise en jeu le reste.
L'avancement affiché porte sur toute la banque (« 397 questions sur 522 déjà comparées », CUL-35) : une
recherche ne reprend que celles jamais comparées, chacune face à ses voisines de toute la banque.

**IA trop lente ou en panne** (CUL-32, `lots.py`, pour les tags et les doubles) : chaque IA a 3 minutes
par appel. Trop lente, elle est relancée là où elle s'est arrêtée, avec un lot deux fois plus petit ;
si elle l'est encore, l'IA suivante de la liste du compte prend le relais jusqu'à la fin du travail.
Une autre panne passe tout de suite à l'IA suivante, puis est retentée après 20 s. Deux relances au
plus par lot, et 2 + un lot sur dix pour tout le travail : elles sont comptées dans le coût affiché.

Ajout de questions, préparation d'une partie, rédaction, salons et contribution (CUL-33) ne se coupent
pas en lots plus petits : chaque IA a 5 minutes par appel, puis la suivante prend le relais. Si
aucune ne répond à temps, l'appel est refait une fois ; pas pour la contribution, ni pour une partie
de salon à plusieurs IA (le contributeur suivant prend la suite). Vérifier l'organisation : 9 minutes
par IA. Tout s'arrête après 20 minutes.

L'IA donne sa **confiance** (0 à 100) pour chaque paire. Réglage « Agir sans me demander » (90 % au
départ, de « Toujours » à « Jamais ») : à partir de ce niveau, c'est fait d'office ; en dessous,
rien ne change et la paire attend dans « À décider » (`pairs.py`, table `trivia_twins`) : retirer
l'une ou l'autre, garder les deux mais jamais ensemble, ou garder les deux sans lien. Le réglage vaut
pour les recherches suivantes ; « Jamais » arrête aussi la mise de côté au démarrage. Les questions
nouvelles ne sont pas concernées : quasi identiques, elles n'entrent pas dans la banque.
Les paires sont montrées par **groupes** : A et B, B et C, A et C se décident ensemble (6 questions au
plus). Retirer A fait disparaître ses paires ; B et C, si l'IA ne les avait pas jugées, restent à décider
avec la plus basse des deux confiances (`pairs.pass_on`). Remettre A fait revenir ses paires. Au
démarrage, les paires en attente que `twins.likely` refuse sont écartées, sans IA.
Une question retirée se remet en jeu ou se **supprime définitivement**, après confirmation. Jamais
jouée, elle est effacée ; déjà jouée, elle n'est plus montrée ni remise en jeu, mais reste lisible
dans les anciennes parties (`deleted`).

## Défi du jour
Choisi à la première demande du jour (jour local du compte qui le demande) : 10 questions
actives de thèmes variés, surtout de niveau moyen, celles qui ont le moins servi en premier.
S'il n'y a pas assez de questions, un lot « mélange » est écrit par l'IA de ce compte. Un
compte qui a déjà vu une question du défi peut la retrouver : c'est accepté.
Un défi préparé par un rédacteur passe avant ce tirage (voir plus bas).

## Rédaction (CUL-25, CUL-26, ADM-10)
Page `/culture/redaction`, pour l'administrateur et les comptes à qui il donne le rôle « Rédacteur
de quiz » (Administration, onglet Comptes). Le rôle n'ouvre rien d'autre. Un compte dont le partage
est bloqué ne peut plus s'en servir, car ces questions vont à tous.

**Prochain défi.** Celui de demain, au jour local du rédacteur. Il tire 10 questions, les range,
en retire, en remplace, en cherche dans la banque, en écrit, ou en demande à l'IA (jusqu'à 12, sur un
sujet précis ou non ; elles entrent dans la banque, il choisit lesquelles vont dans le défi).
- Rien de préparé : tirage automatique, comme avant. Incomplet : complété depuis la banque.
- Figé dès qu'un joueur le commence ; la page propose alors le jour suivant. Le jour change plus tôt
  à l'est : à Toronto, un joueur en France peut commencer à 18 h la veille.
- En attendant, ses questions ne sortent pas dans les autres parties, sauf s'il en reste trop peu.
- Qui a vu les réponses en préparant (`trivia_daily.seen_by`) joue hors classement, et garde ses XP.

**Questions écrites à la main.** Toujours vérifiées à l'aveugle avant d'être enregistrées, par l'IA
du rédacteur, qui paie. Refusée, une question n'est pas enregistrée : la raison s'affiche et le
brouillon reste. Personne ne peut passer outre. Sans IA, on peut seulement choisir dans la banque.
Modifier une question déjà jouée en crée une nouvelle, pour garder les réponses passées justes.

**Catégorie** (CUL-29). Un seul champ cherche dans les thèmes généraux et dans les sujets précis de
la banque (`GET /editor/categories`), sous tous leurs noms et même mal tapés ; les sujets personnels
n'y sont jamais. Rien ne convient : « Créer ». La nouvelle catégorie est un sujet précis comme les
autres : à l'enregistrement, l'IA corrige son nom, la reconnaît si elle existe déjà autrement dit,
la range, et la question prend le thème où elle est rangée. Les 10 thèmes généraux restent fixes.
La catégorie se choisit à la création ; ensuite, seul le thème général se modifie (le sujet d'une
question n'est jamais réécrit).

**« Écrite par un humain »** (`trivia_questions.human`), montrée aux joueurs, aussi en salon :
- gardée si l'IA a seulement vérifié, corrigé les fautes ou rendu l'explication plus claire ;
  « Corriger les fautes » est refusé si le texte change trop (`fix_typos`) ;
- enlevée si l'IA a rempli ce qui manquait (choix, explication) ;
- jamais donnée à une question de l'IA retouchée à la main.

## Sujets populaires (CUL-16)
Compte les parties **finies** sur un sujet précis, seul ou en salon (`popular.py`).
- **Classement** : le plus de comptes différents, puis le plus de parties. Rejouer seul ne
  suffit pas.
- **Au moins 2 comptes** : un sujet joué par un seul compte n'est jamais dit populaire. La page
  ne dit ni qui a joué, ni combien.
- **Aujourd'hui** : jour local de l'élève. **Ces 30 derniers jours** : glissants, pour ne pas
  repartir de zéro le 1er ; un sujet déjà montré « aujourd'hui » n'y est pas répété.
- **Peu de parties** : des idées choisies d'avance (`IDEAS`, dans un ordre qui change chaque
  jour, le même pour tous) complètent jusqu'à 6 sujets, sous « À essayer aujourd'hui ».
- « Prêt à jouer » : assez de questions jamais vues. Sinon l'IA du compte en écrit ; sans IA,
  seuls les sujets prêts sont montrés.

## Côté code
- `backend/app/culture/` : `themes.py` (thèmes), `subjects.py` (noms et rangement),
  `similar.py` (sujets proches), `twins.py` (questions en double), `bank.py` (remplir), `contribute.py`, `review.py`, `popular.py`,
  `editor.py`, `editor_routes.py` (rédaction), `search.py`,
  `rules.py` (règles pures : composition,
  niveau, XP, rang), `generate.py` (IA : écriture et relecture d'un lot), `jobs.py` (préparation en arrière-plan),
  `service.py` (banque,
  parties, réponses, défi, révisions, signalements), `routes.py` (`/api/culture`).
- Tables : `trivia_questions`, `trivia_quizzes`, `trivia_answers`, `trivia_progress`,
  `trivia_reviews`, `trivia_reports`, `trivia_daily`, `trivia_question_subjects`,
  `trivia_subjects` (sujets rangés et autres noms), `trivia_subject_moves` (déplacements de l'IA).
- Frontend : `/culture` (`CultureView`), `/culture/partie/[id]` (`TriviaPlayer`),
  `lib/culture.ts`. Entrée « Culture G » dans la navigation principale ; « En faire un cours »
  ouvre `/nouveau?sujet=…`.

## Pas fait (voir `GAPS.md`)
- Duel en direct entre deux comptes (QuizUp) : demande du temps réel, pas utile à un seul
  utilisateur.
- Images dans les questions (drapeaux, tableaux) : les questions restent en texte.

## Notes d'intérêt (CUL-13)
Après chaque réponse : « 🤩 Intéressant », « 😐 Moyen », « 🥱 Pas intéressant » (re-cliquer retire la note).
- **À revoir** : une question « pas intéressante » n'y revient plus (elle y retourne si la note change) ; les « intéressantes » passent d'abord.
- **Prochaines parties** : parmi les questions jamais vues, celles des thèmes et sujets de cours qui plaisent d'abord, celles qui ne plaisent pas en dernier (le défi du jour, commun à tous, n'en tient pas compte).
- **Écriture** : l'IA reçoit les sujets aimés et pas aimés du compte (comme des données) pour écrire plutôt dans ce qui plaît.
- **Relire** (CUL-28) : `/culture/interessantes` (`InterestingQuestions`, `GET /api/culture/questions/interesting`) liste les questions « intéressantes » avec leur réponse et leur explication, les dernières notées d'abord ; recherche et filtre par thème. Une question mise de côté comme double y reste ; une question retirée de la banque aussi, avec un avertissement. Notée avant d'y répondre, elle n'apparaît qu'une fois la réponse connue.
- **Page Culture G** : « Tu aimes » ou « Peu pour toi » sur un thème d'après ses notes.

## Salons (SAL-*)
Un quiz en direct entre amis (`/salons`), avec les questions de la banque commune.
- **Entrer** : par un code de 6 caractères, un lien (`/salons/CODE`) ou une invitation par pseudo.
  12 joueurs au plus, 2 au moins pour jouer. L'hôte règle et lance ; s'il part, la main passe
  à un autre. Qui arrive pendant une partie la regarde et joue la suivante.
- **Questions** : de 3 à 30, au choix de l'hôte (SAL-10 ; 10 d'office), jamais vues par aucun des
  joueurs. L'IA **de l'hôte** en écrit s'il en manque, en plusieurs lots pour une longue partie ;
  sans IA, ou si elle échoue, celles que le moins de joueurs ont vues complètent.
- **Difficulté** (SAL-10) : de plus en plus difficile (d'office), facile, moyen ou difficile. Dans
  une difficulté choisie, une question déjà vue passe avant une nouvelle d'une autre difficulté.
- **Participatif** (SAL-06, au choix de l'hôte) : les IA des joueurs qui cochent « Mon IA
  participe » écrivent à tour de rôle, la moins servie d'abord. L'hôte participe d'office en
  activant l'option, et peut se retirer. Un lot de questions compte pour un tour ; si une IA
  échoue, la suivante prend le relais sans que le tour compte. Chacun peut fixer une limite en
  dollars pour ce salon ; partir retire l'accord. Servent les IA du joueur et celles qu'un ami lui
  prête : la dépense compte alors aussi dans la limite du prêt, et c'est l'ami qui paie. Une IA
  refusée dit pourquoi (tarif inconnu, prêt en pause, limite atteinte…). Un abonnement Claude n'écrit que ce que son titulaire lance lui-même : en
  hôte, ou avec « Écrire ma part maintenant » avant la partie. Personne d'accord : pas d'écriture,
  la banque commune seulement.
- **L'hôte mène** (SAL-07) : si préparer les questions a pris plus de 3 s (une IA a écrit), rien
  ne part tout seul, l'hôte clique sur « Commencer la partie ». Après la bonne réponse, la suite
  vient au bout de 5, 10, 20 ou 30 s, ou seulement quand l'hôte la lance ; il peut toujours
  passer plus tôt. Hôte absent depuis 10 s : un autre joueur peut prendre sa place.
- **Valider** (SAL-08) : on choisit, on change autant qu'on veut, puis on valide, définitivement.
  À la fin du temps, le choix en cours est validé d'office.
- **Revenir au salon** (SAL-09) : sur les autres pages, une bulle en bas à gauche ramène au salon
  tant que quelqu'un y est passé depuis moins de 10 minutes.
- **Chrono** : 10, 20 ou 30 s par question. C'est la seule exception à la règle « sans chrono » :
  on se mesure aux autres, et un joueur ne doit pas pouvoir bloquer la partie. La question se
  ferme dès que tous les présents ont validé.
- **Points** : 100 par bonne réponse, plus jusqu'à 50 selon la vitesse (entiers les 2 premières
  secondes, puis de moins en moins). La vitesse est la moyenne entre le moment du clic sur la
  réponse gardée et celui de sa validation, à l'heure du serveur : cliquer vite au hasard puis
  valider à la fin ne donne que la moitié du bonus. Une erreur ne retire rien.
- **Pas de fuite** : pendant une question, on voit qui a validé, pas quoi ni s'il a juste.
- **XP** : ceux d'une partie normale, plus 5 au premier s'ils sont au moins deux à avoir joué.
  Le salon ne change pas le niveau par thème. Les erreurs vont dans « À revoir ».
- Un salon sans activité est effacé après 24 h ; une invitation disparaît après 2 h.
