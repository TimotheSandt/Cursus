# Instances à la demande payantes : conception (à valider)

État : sans paiement ni entreprise pour l'instant (Timothe, 2026-12-20), les options sont **réservées à l'administrateur** et codées : connexion OVH AI Endpoints (GPU-01), instances jetables pour les scripts (INS-01 à 04), session GPU (GPU-02) devenue un fournisseur d'IA (GPU-03), instances demandées par l'IA avec validation (INS-06). Tout est sur la branche `milestone/ovh`, hors de `dev`, jusqu'à la validation de Timothe (après la v0.4.0). Paiement (PAY-*), solde et branchement à l'atelier (INS-05) restent à faire. Aucun code qui facture ou crée une ressource
réelle avant la validation de Timothe (questions Q15 à Q18 dans `QUESTIONS.md` ; Q13 et Q14 réglées).
Prix vérifiés en ligne le 2026-12-20 (sources en bas de page).

## 1. Ce que demande Timothe (2026-12-20)

- **Scripts libres de l'IA** (suite de l'atelier, EXO-*) : quand les outils fixes ne suffisent
  pas, l'IA écrit et lance son propre script **sur une instance OVH créée pour l'occasion puis
  détruite**, jamais sur le VPS.
- **Grosse IA open source performante** sur une instance GPU OVH.
- Précisions (2026-12-20, 01:03 à Toronto) : **les IA créent elles-mêmes ces instances** et
  demandent la validation de l'utilisateur, sauf s'il a choisi la validation automatique
  (INS-06, avec un montant maximal par instance) ; la session GPU est **un fournisseur d'IA**
  dans Réglages : le modèle avec sa taille, le GPU choisi dans une courte liste que
  l'administrateur autorise (ou choisi automatiquement selon la taille), le prix à l'heure et
  le temps de mise en marche (téléchargement) affichés (GPU-03).
- Précision (2026-12-20, 11:47 à Toronto) : les demandes de l'IA concernent surtout les
  **instances CPU** (scripts). La session GPU d'un modèle se lance **directement par
  l'utilisateur**, jamais par une IA. Une IA peut quand même demander une instance GPU pour un
  **calcul en parallèle** (plus rare), avec la même validation (INS-07).
- **Paiement** : l'élève paie le prix coûtant plus une petite marge.
- **Administrateur** : ne paie jamais dans l'app (c'est déjà lui qui paie OVH).
- **Staging** : on teste sans vrai paiement.
- Savoir comment **toucher l'argent en prod** et **ce qu'il faut faire légalement**.

## 2. Ce que coûte OVH (Public Cloud, prix hors taxes)

Facturation à la seconde, une minute minimum, comptée à partir de l'état ACTIVE (le démarrage
BUILD n'est pas facturé). Une instance arrêtée reste facturée : il faut la **supprimer**.
La consommation du mois est prélevée le 1er du mois suivant (Timothe avance l'argent ; d'où le
prépaiement côté élève, section 4).

| Instance | Matériel | €/h HT | CA$/h HT |
|---|---|---|---|
| d2-4 | 2 vCPU, 4 Go | 0,021 | 0,033 |
| b3-8 | 2 vCPU, 8 Go | 0,051 | 0,082 |
| l4-90 | 1 × L4 24 Go | 0,75 | 1,20 |
| l40s-90 | 1 × L40S 48 Go | 1,40 | 2,20 |
| h100-380 | 1 × H100 80 Go | 2,80 | 4,05 |
| h100-1520 | 4 × H100 (320 Go) | 11,20 | 16,19 |
| h200-1920 | 8 × H200 (1128 Go) | 42,00 | 67,20 |

(€ HT = prix TTC allemand ÷ 1,19.) Les nouveaux comptes ont des **quotas** par région qui
dépendent de l'ancienneté et des factures passées : les GPU peuvent demander une hausse de
quota au support avant de servir.

### Ordres de grandeur

- **Script libre** (b3-8, ~2 min de démarrage + 10 min de travail) : environ **0,01 € HT**.
  Les frais de paiement (au moins 0,30 $ par paiement) coûtent bien plus que le calcul : on ne
  peut pas faire payer chaque script séparément, il faut un **solde prépayé**.
- **Grosse IA sur GPU à soi** :
  - `gpt-oss-120b` tient sur 1 × H100 : 2,80 €/h, plus ~10 min de démarrage facturées
    (télécharger ~65 Go de poids, les charger).
  - Un très gros modèle (Qwen3.5-397B, DeepSeek-V4.1 748B) demande 4 à 8 GPU : 11 à 42 €/h, et
    20 à 40 min de démarrage pour charger des centaines de Go (estimation) : **15 à 30 € avant
    la première réponse**.
- **La même IA via OVH AI Endpoints** (OVH fait tourner le modèle, on paie au jeton, API
  compatible OpenAI) : `gpt-oss-120b` 0,09 $ / 0,47 $ par million de jetons (entrée / sortie),
  Qwen3.5-397B 0,71 $ / 4,25 $, DeepSeek-V4.1-Flash 0,31 $ / 1,25 $.
  Un cours complet (~300 k jetons lus, ~150 k écrits) coûte **~0,10 $ avec gpt-oss-120b et
  ~0,85 $ avec Qwen3.5-397B**, sans attente de démarrage.
  Une H100 à soi ne devient rentable qu'au-delà de ~7 millions de jetons écrits par heure en
  continu, ce qu'un élève n'atteint jamais.

**Poids gardés en permanence chez OVH** (question de Timothe) : Object Storage « High
Performance » à 0,027 $ CA/Go/mois HT, soit ~11 $ CA/mois pour ~400 Go (Qwen3.5-397B en FP8,
estimation) et ~1,8 $ CA/mois pour gpt-oss-120b (~65 Go). Le Block Storage rapide coûte ~5 fois
plus (0,128 $ CA/Go/mois) et lit moins vite en parallèle. Le démarrage tomberait à ~10-15 min
(copie dans la région + chargement en mémoire GPU + préparation du serveur, estimation), soit
~7 à 11 € par lancement sur 8 × H200 au lieu de 14 à 28 €. L'heure de GPU (42 €) reste le gros
du coût : une session d'1 h vaut ~60 cours complets sur AI Endpoints. Rentable seulement si
beaucoup d'élèves partagent la même session (créneaux communs).

**Choix (Q13, Timothe le 2026-12-20)** : préparer les deux, en commençant par **AI Endpoints** tant qu'il y a peu d'élèves. La « grosse IA open source » passe d'abord par **AI Endpoints** (facturée
au jeton, avec marge), pas par une instance GPU. L'instance GPU à la demande reste possible
plus tard pour un modèle absent du catalogue, en mode « session réservée » (on loue 1 h, le
prix du démarrage est annoncé).
Remarque : un élève peut déjà utiliser AI Endpoints avec sa propre clé (« Autre service
compatible OpenAI »). Le service payant ajoute : pas de clé à créer, paiement en crédits Cursus.

## 3. Scripts libres sur instance jetable : déroulé et sécurité

1. L'IA propose un script ; l'app affiche **durée et coût estimés** (comme l'atelier) ; l'élève
   accepte. Le montant maximal est **réservé** sur son solde.
2. Cursus crée l'instance par l'API OVH dans un **projet Public Cloud séparé** (pas celui du
   VPS), à partir d'une image préparée (Python + bibliothèques courantes : démarrage rapide, pas
   de `pip install` sur Internet).
3. Le script et les fichiers d'entrée arrivent par des **liens temporaires** de l'Object Storage
   OVH (S3) ; le résultat repart par un lien d'envoi temporaire. **L'instance ne contacte jamais
   le VPS** et ne porte aucun secret de Cursus.
4. Pare-feu (groupe de sécurité) : **rien en entrée** ; en sortie seulement les adresses du point
   d'accès Object Storage de la région ; accès aux métadonnées cloud (169.254.169.254) bloqué.
   Un pare-feu filtre par adresse, pas par conteneur : le script pourrait écrire dans un autre
   conteneur S3 de la même région. On limite donc la casse : liens présignés limités à un
   chemin unique par tâche, aucune clé S3 sur l'instance, et **seules les données strictement
   nécessaires** sont envoyées (risque assumé pour celles-là, dit à l'élève avant l'accord).
5. Limite de temps dure dans l'instance (`timeout`) + suppression par Cursus à la fin.
6. **Ramasse-miettes** côté serveur, chaque minute : supprime toute instance Cursus plus vieille
   que sa limite, même si la tâche a planté. Plafonds : instances simultanées (par compte et au
   total), dépense mensuelle totale ; au-delà, le service se met en pause et l'admin est prévenu.
7. Le coût réel (secondes × prix × marge) est débité ; le reste de la réserve est rendu.
   Chaque réserve porte une clé d'idempotence liée à la tâche et se termine dans un seul état
   (débitée ou libérée), en transaction ; une relance ne débite pas deux fois. Le
   ramasse-miettes liquide aussi la réserve d'une tâche plantée (temps écoulé jusqu'à la
   suppression). Deux tâches simultanées ne peuvent pas réserver plus que le solde (verrou sur
   le compte pendant la réserve).
8. Le résultat est une **donnée** (fichiers, texte) relue avant d'entrer dans un exercice, jamais
   du code exécuté sur le VPS (règle du projet).

Clé API OVH dédiée, limitée à `/cloud/project/<projet>/*`, dans `.env` (secret serveur, comme
`SECRET_KEY`), jamais visible des comptes.

## 4. Paiement

### Modèle : un solde prépayé

- L'élève **recharge** son solde (10, 20 ou 50 €) ; chaque usage est débité au réel.
- Prix affiché = coût OVH × (1 + marge). La marge doit couvrir les frais de Paddle **et les
  cotisations de la micro-entreprise, calculées sur le chiffre d'affaires** (voir plus bas) :
  30 % ne suffit pas : il faut **au moins ~65 à 75 %** selon le montant des recharges (Q15).
- Journal des mouvements (recharge, réserve, débit, remboursement) en base ; le solde est la
  somme du journal, jamais un nombre modifié à la main.
- Remboursement du solde non utilisé : à décider (Q15) ; Paddle impose une politique de
  remboursement publiée.
- Aucune donnée de carte ne passe par Cursus : page de paiement hébergée par Paddle, qui
  prévient Cursus par un webhook signé (traitement idempotent).

### Prestataire : Paddle (Q14, choisi par Timothe le 2026-12-20)

Paddle est le **vendeur officiel** (« merchant of record ») : c'est lui qui vend à l'élève,
applique et reverse la TVA de chaque pays, fait les factures et gère les contestations. Timothe
vend à Paddle et reçoit un virement. Frais : 5 % + 0,50 $ par paiement (~1 € sur une recharge de
10 €, ~3 € sur 50 €), d'où des recharges de 10 € au minimum.

| Prestataire | Frais | Taxes | Sur une recharge de 10 |
|---|---|---|---|
| **Paddle (choisi)** | 5 % + 0,50 $ | Paddle s'en charge | ~1,00 |
| Stripe seul | ~1,5 % + 0,25 € (carte UE, compte français) | À ta charge (TVA de chaque pays au-delà de 10 000 € de ventes dans l'UE hors France) | ~0,40 |
| Stripe Managed Payments | +3,5 % en plus de Stripe | Stripe s'en charge | ~0,75 |

### Toucher l'argent en prod

Paddle verse les ventes (moins frais et taxes) sur un **compte bancaire** (en France, un
compte dédié à l'activité devient obligatoire après deux années de suite au-delà de 10 000 € de
chiffre d'affaires). À l'inscription chez Paddle : identité, numéro SIRET, compte bancaire,
site en ligne avec conditions de vente, politique de remboursement et contact ; Paddle vérifie
le site avant d'ouvrir les paiements réels.

### Ce qu'il faut faire légalement (France ; à faire confirmer par un comptable)

Timothe est au Canada pour l'instant mais revient vivre en France : la structure sera
française.

- **Statut** : **micro-entreprise** (entreprise individuelle au régime micro), créée en ligne
  et gratuitement sur le guichet unique de l'INPI. Plafond : 83 600 € de chiffre d'affaires
  par an pour les services (2026-2028).
- **Nature de l'activité** (Q16) : vente d'un service en ligne, sans doute « prestations de
  services commerciales » (BIC) ; à confirmer à l'inscription.
- **Cotisations sociales** sur le **chiffre d'affaires**, pas sur le bénéfice : 21,2 % en BIC,
  25,6 % en BNC (taux 2026). Les factures d'OVH **ne se déduisent pas** au régime micro.
- **Impôt sur le revenu** : chiffre d'affaires moins un abattement forfaitaire (50 % en BIC
  services), ou versement libératoire sur option.
- **TVA** : franchise en base jusqu'à 37 500 € de services par an (la baisse à 25 000 € a été
  abandonnée) : pas de TVA facturée, mais celle payée à OVH (20 %) n'est pas récupérée.
  Comme Paddle vend aux élèves, Timothe vend à une société (Paddle), ce qui simplifie la TVA ;
  à faire confirmer.
- **CFE** (taxe locale des entreprises) à partir de la 2e année.
- **Documents** : conditions générales de vente et d'utilisation, politique de remboursement,
  mentions légales, politique de confidentialité (RGPD).
- **Calcul de la marge minimale** (micro, BIC) : sur 100 € encaissés, ~10 € de frais Paddle
  et 21,2 € de cotisations ; il reste ~69 € pour payer OVH **TTC** (le HT × 1,2). Il faut donc
  un prix ≥ ~1,75 × le coût HT d'OVH pour ne pas perdre d'argent, avant impôt. Une
  entreprise au **régime réel** (EI au réel ou SASU) déduit ses coûts et récupère la TVA, mais
  coûte un comptable : à envisager si le volume grandit.

## 5. Administrateur et staging

- `PAYMENTS_MODE` dans `.env` : `off` (rien de payant visible), `sandbox` (bac à sable du
  prestataire, cartes de test, aucun vrai argent) ou `live`.
- **Administrateur** : jamais de paiement ; ses usages sont créés directement et notés
  « pris en charge par l'admin » dans le journal (pour voir les coûts), sans solde.
- **Staging** : `PAYMENTS_MODE=sandbox`, plus un bouton admin « Ajouter du crédit de test ». Le
  fournisseur de cloud est un **faux fournisseur** par défaut (aucune instance réelle) ; le vrai
  OVH s'active avec un plafond mensuel bas (5 € par exemple).
- Tests automatiques : faux fournisseur OVH et faux prestataire de paiement, webhooks signés
  rejoués.

## 6. Découpage proposé (après validation)

Jalon `milestone/instances-payantes`, dans cet ordre :

1. **PAY-02 à 05** (détaillent PAY-01 « Options de paiement ») : solde, journal, réserve/débit, admin exempté, mode sandbox, prestataire.
2. **INS-01 à 05** : fournisseur OVH (et faux), image préparée, ramasse-miettes, plafonds,
   branchement à l'atelier (exécuteur « instance OVH » à côté des outils fixes).
3. **GPU-01** : connexion `ovh_ai_endpoints` avec la clé du compte faite ; reste la version payée en crédits Cursus, sans clé.
4. **GPU-02** (plus tard, si besoin) : session GPU réservée pour un modèle hors catalogue.

Prérequis côté Timothe : projet Public Cloud OVH séparé, clé API limitée, compte chez le
prestataire choisi (sandbox d'abord), et les points légaux ci-dessus avant `live`.

## 7. Idée pour plus tard : abonnement aux cours publiés (Timothe, 2026-12-20)

Petit abonnement, vraiment pas cher, qui ouvre tous les cours publiés ; une partie revient aux
auteurs qui ont payé l'IA pour les écrire. **Gardé pour plus tard, rien de codé.** À creuser :

- **Prix et partage** : montant mensuel, part reversée (fixe ou selon l'usage : leçons faites,
  temps passé, élèves distincts), seuil minimal avant versement.
- **Paddle encaisse l'abonnement**, mais ne verse pas d'argent à des tiers : reverser aux
  auteurs demande un autre outil (Stripe Connect…) ou un paiement **en crédits Cursus**
  (bien plus simple : ni versement, ni déclaration pour l'auteur).
- **Légal** : une plateforme qui verse de l'argent à des vendeurs doit les déclarer chaque
  année au fisc (DAC7) ; les auteurs touchent un revenu à déclarer ; conditions d'auteur
  (droits sur le contenu, retrait d'un cours).
- **Qualité** : quels cours entrent dans l'abonnement (relus, complets), signalements, cours
  gratuits qui restent gratuits (partage par lien).
- **Micro-entreprise** : nouvelle activité à ajouter, dans les mêmes plafonds.

## 8. Idée pour plus tard : publicités (Timothe, 2026-12-20)

**Gardé pour plus tard, rien de codé.** Pistes d'intégration :

- **Jamais pendant une leçon, un test ou un examen** : seulement entre deux (fin de leçon,
  retour à l'accueil), pour ne pas casser la concentration.
- **Pubs récompensées sur mobile** (l'élève choisit de regarder : bonus d'XP, gel de série,
  crédit d'IA).
- **Un emplacement discret** sur l'accueil ou le catalogue des cours publiés.
- **Aucune pub pour les abonnés** (section 7) ni pour l'administrateur.
- À creuser : **consentement RGPD** (bannière avec outil de consentement certifié pour l'UE,
  pubs non personnalisées sans accord), **élèves mineurs** (pas de pub ciblée), régies
  (AdSense sur le web, AdMob sur mobile), catégories de pubs filtrées, revenu faible tant que
  l'audience est petite, nouvelle activité de la micro-entreprise.

## Sources

- Prix OVH : https://www.ovhcloud.com/fr-ca/public-cloud/prices/ (CA$ HT) et
  https://www.ovhcloud.com/de/public-cloud/prices/ (€ TTC)
- Facturation OVH : https://docs.ovhcloud.com/fr/guides/public-cloud/cross-functional/analyze-billing
  et https://docs.ovhcloud.com/en/guides/public-cloud/cross-functional/compute-essential-information
- AI Endpoints : https://www.ovhcloud.com/en/public-cloud/ai-endpoints/catalog/
- Stripe France : https://stripe.com/fr/payments/pricing ; Stripe Canada : https://stripe.com/en-ca/payments/pricing ; Managed Payments :
  https://stripe.com/en-ca/managed-payments/pricing
- Paddle / Lemon Squeezy : https://dodopayments.com/blogs/paddle-vs-lemon-squeezy/ (site d'un
  concurrent, à recouper sur https://www.paddle.com)
- Micro-entreprise 2026 (plafonds, franchise de TVA) : https://www.lecoindesentrepreneurs.fr/changements-micro-entrepreneur-2026/
- Cotisations 2026 : https://www.lecoindesentrepreneurs.fr/taux-cotisations-sociales-2026-micro-entrepreneur/
