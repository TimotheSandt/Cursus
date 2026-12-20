# Questions ouvertes

- **Q3. Cours public déjà existant** : l'app le propose avant de générer, mais on peut quand même créer le sien. Choix appliqué en attendant confirmation.
- **Q5. Lien de partage** : compris comme « toute personne qui a le lien **et un compte** » (sa progression est enregistrée). Une lecture sans compte est possible plus tard si besoin.
- **Q4. Révision et planning** : rangés après le jalon 8 (REV-*), à préciser plus tard.
- **Q8. Papiers scientifiques** (2026-12-17, d'abord numérotée Q6 par erreur) : seuls les résumés (abstracts) servent à écrire les cours, pas le texte complet des PDF (lecture de PDF possible plus tard). Les papiers sont en général en anglais ; l'IA les présente en français. Choix appliqué en attendant confirmation.

- **Q10. Culture générale** (2026-12-19) : choix faits seul, à valider (détail dans `docs/CULTURE.md`) : questions communes à tous les comptes (écrites par l'IA de celui qui en manque) ; parties de 10 questions sans chrono ; niveau par thème ; défi du jour commun ; XP comptés dans la série ; « Culture G » ajoutée comme 5e entrée de la navigation principale (au lieu de 4).
- **Q11. XP par niveau** (2026-12-19) : Timothe a demandé « de ×0,25 à ×2 (pour expert) ». Valeurs intermédiaires choisies seul : intermédiaire ×0,5, avancé ×1 (doublé à chaque niveau ; l'avancé devient le barème de base). L'XP déjà gagné n'est pas recalculé.

- **Q12. Avancer dans l'ordre, sauter par les tests** (2026-12-19, NIV-04 à 06) : choix faits seul, à valider : « voir le résumé » = ouvrir le résumé express (sa fiche s'affiche), sans devoir réussir son petit test ; une section dont toutes les étapes sont faites est franchie même si son test est raté (comme avant) ; les niveaux s'ouvrent l'un après l'autre (examen ou résumé express réussi), les chapitres « pour aller plus loin » restent libres ; le résumé express réussi valide toujours le niveau (NIV-03 gardé) ; l'auteur peut faire écrire ses leçons à l'avance (seul l'examen attend d'être ouvert).

- **Q15 à Q18. Instances à la demande payantes** (2026-12-20, détail dans `docs/INSTANCES-PAYANTES.md`) : à valider par Timothe avant tout code qui facture ou crée une ressource réelle.
  - **Q15. Prix** : solde prépayé, recharges de 10/20/50 €, marge d'au moins ~65 à 75 % sur le coût HT d'OVH (frais Paddle + cotisations micro-entreprise sur le chiffre d'affaires + TVA d'OVH non récupérée) ; remboursement du solde non utilisé à décider.
  - **Q16. Légal** : micro-entreprise française (Timothe revient vivre en France), activité BIC « prestations de services commerciales » à confirmer ; avis d'un comptable avant `live`.
  - **Q17. Scripts libres** : projet Public Cloud OVH séparé, instance sans accès au VPS, entrée et sortie par Object Storage, ramasse-miettes et plafond mensuel global.
  - **Q18. Admin et staging** : admin jamais facturé (usage noté « pris en charge par l'admin ») ; staging en `sandbox` avec crédit de test et faux fournisseur OVH par défaut.
  - **Plus tard (Timothe, 2026-12-20)** : entreprise et paiement mis de côté ; options payantes réservées à l'administrateur en attendant ; marge retenue pour plus tard : 85 % en micro-entreprise ; idée d'abonnement aux cours publiés avec part reversée aux auteurs (section 7 de la conception).

## Réglées

- **Q13. Grosse IA open source** (réglée le 2026-12-20 par Timothe) : préparer les deux, AI Endpoints d'OVH (au jeton) d'abord tant qu'il y a peu d'élèves, session GPU réservée ensuite.
- **Q14. Prestataire de paiement** (réglée le 2026-12-20 par Timothe) : Paddle, vendeur officiel qui gère les taxes de chaque pays.

- **Q9. Réorienter et publier** (réglée le 2026-12-19 par Timothe) : réorienter refait le cours, mais l'IA qui le réécrit garde les parties qui servent encore (CAD-04) ; la progression hors de ces parties est effacée (l'XP reste) ; « complété par l'auteur » = chaque leçon, test et examen fait, de chaque branche, sans obligation de réussite (résumés express non comptés) ; un cours publié ne se réoriente pas.
- **Q6. Profil d'apprenant** (réglée le 2026-12-18 par Timothe, choix validés tels quels) : (a) une suggestion est relue par l'IA de revue de celui qui l'envoie (à défaut, son IA principale) ; (b) confiance = historique des verdicts sur le contenu, par domaine, sans effet sur la pédagogie ; (c) une suggestion pédagogique jugée générale entre dans la mémoire commune sans condition de confiance ; une correction de contenu y entre seulement venant d'un compte fiable (≥ 3 relues, confiance ≥ 0,7 dans le domaine) ; (d) les cours d'un auteur sont écrits avec SA mémoire, même s'il les partage : chaque lecteur peut ensuite « adapter pour lui » ; (e) l'administrateur voit et nettoie la mémoire commune.
- **Q7. IA par rôle** (réglée le 2026-12-18 par Timothe) : l'IA économique a une plage « de tel niveau à tel niveau » ; en plus, l'IA principale peut lui confier des modules plus avancés qu'elle juge simples, jamais au niveau expert (sauf si l'expert est dans la plage), et ce choix se désactive. La revue envoie son rapport à l'IA qui a écrit la leçon, qui applique les remarques qu'elle juge justes ; nombre d'allers-retours réglable (0 à 5) et relecture désactivable. Paramètres avancés à la création d'un cours (IA et modèles par rôle, plage, délégation, relecture) qui remplacent les réglages du compte pour ce cours.
- **Q2. Niveaux** (2026-12-17) : chaque cours va de débutant à expert par défaut (plage réductible), en niveaux séparés, chacun complet avec son examen ; résumé express pour valider vite un niveau ; « Générer tout ce niveau » sur un niveau et « Générer le cours entier » sur le cours (Timothe).

- **Q1. Revuo** : configuré sur le dépôt par Timothe ; il relit chaque PR, on lit sa revue avec `gh api`.
