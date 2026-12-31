# Plan par jalons

| Jalon | Branche | Contenu | IDs |
|---|---|---|---|
| 0. Mise en place | (branche de mise en place) | Docs, squelette front/back/base, CI | APP-01 à 04 |
| 1. Cours interactifs | `milestone/cours-interactifs` | Fournisseurs IA, génération de cours, blocs de base, progression | APP-05, IA-*, CRS-*, BLK-01 à 07 |
| 2. Simulations et 3D | `milestone/simulations-3d` | Scènes 3D, simulations, mini-jeux en bac à sable | BLK-08 à 10 |
| 3. Documents et chat | `milestone/documents-chat` | Import, RAG, chatbot avec sources | DOC-* |
| 4. Déploiement | `milestone/deploiement` | nginx + Cloudflare, script d'installation interactif | DEP-* |
| 5. Comptes | `milestone/comptes` | Inscription ouverte, données par compte, clés d'IA de chacun chiffrées, intégration au nginx du serveur | ACC-*, DEP-05 |
| 6. Fournisseurs d'IA | `milestone/fournisseurs-ia` | Chaque compte configure ses IA dans l'app : abonnement Claude (admin), clé Claude, Gemini, OpenAI, Mistral, OpenRouter, Ollama via tunnel, service compatible OpenAI | AIP-* |
| 7. Niveaux et tests | `milestone/niveaux-tests` | Plage de niveaux (débutant → expert), tests de module et examen final, génération complète en arrière-plan avec suivi | LVL-*, TST-*, GEN-* |
| 8. Partage et publication | `milestone/partage-publication` | Partage par lien ou compte, catalogue public (cours complets seulement, sujets personnels refusés), recherche d'un cours existant avant création | SHR-*, PUB-* |
| 9. Images publiées | `milestone/images-registre` | La CI publie les images sur le registre ; le serveur télécharge la version voulue (`update.sh v0.2.0`) | DEP-07 |
| 10. Papiers scientifiques | `milestone/papiers-scientifiques` | Vrais papiers (Semantic Scholar, arXiv) : lectures par leçon, suggestions du tuteur, cours appuyés sur des papiers | PAP-* |
| 11. Niveaux séparés | `milestone/niveaux-separes` | Débutant → expert par défaut en parties séparées, génération par niveau, résumé express d'un niveau | NIV-* |
| 12. Cadrage du cours | `milestone/cadrage` | Discussion facultative avant la création pour préciser le sujet, résumé transmis au plan | CAD-* |
| 13. IA par rôle | `milestone/ia-roles` | Plusieurs connexions et modèles par fournisseur ; IA principale (plan), IA économique (leçons simples), IA de revue (problèmes, suggestions, idées d'exercices, réécriture) | AIP-07 à 12 |
| Coûts des IA | `milestone/couts-ia` | Jetons et coût de chaque appel par fournisseur, modèle, cours, niveau et usage ; page Coûts ; estimation avant création ; tarifs saisis | CST-* |
| Refonte de l'interface | `milestone/refonte-ui` | Style « Carnet lumineux » des maquettes M00-M17 : système visuel, chemin ondulé, accueil, connexion, création, leçon | UI-01 à 07 |
| Profil d'apprenant | `milestone/profil-apprenant` | Suggestions relues par l'IA avec confiance par domaine, mémoire globale et par compte reprise dans les générations, leçon adaptée à soi, assistant global, page Profil | PRF-* |
| Culture générale | (branche de fil) | Quiz façon QuipoQuiz : banque commune écrite par l'IA, thèmes et niveaux, sujet précis, défi du jour, à revoir, « en faire un cours » | CUL-* |
| Salons de quiz | (branche de fil) | Pseudo, salons par code, lien ou invitation, partie en direct, classement | SAL-*, ACC-07 |
| Amis et classements | (branche de fil) | Demandes d'ami par pseudo, classements entre amis par activité et par période | AMI-* |
| Prêter une IA | (branche de fil) | Clé API prêtée à un ami avec une limite par mois, base commune des contenus écrits à plusieurs | AIP-19 à AIP-21 |
| Cours à plusieurs auteurs | (branche de fil) | Co-auteurs invités par pseudo, IA de chacun à tour de rôle avec une limite, leçons d'avance, séances de révision partagées | COA-* |
| Administration | (branche de fil) | Comptes, blocage du partage, suspension, suppression, cours partagés, signalements, inscriptions, journal | ADM-* |
| Mécaniques d'apprentissage | `milestone/mecaniques-apprentissage` | XP, série, objectif du jour, badges, maîtrise par notion, carnet d'erreurs, récompenses de fin d'étape ; puis carte du savoir et branches du chemin | MEC-* |
| Cartes de mémorisation | (branche de thread) | Cartes recto-verso d'un cours écrites par l'IA ou à la main, répétition espacée, séance (M10) | MEM-* |

Ensuite, à planifier : aide à la révision et planning (REV-*), paiement et instances à la demande (PAY-01 détaillé en PAY-02 à 05, INS-*, GPU-*, conception dans `docs/INSTANCES-PAYANTES.md`, à valider), modes Explorer et S'informer, réinitialisation du mot de passe par e-mail.

À la fin de chaque jalon : notes de version, PR `dev` → `main` préparée ; Timothe fusionne (merge commit) et pose le tag.
