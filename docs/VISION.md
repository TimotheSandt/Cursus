# Vision et périmètre

Cursus est une application web où l'on apprend n'importe quel sujet avec des cours **ludiques et interactifs**, dans l'esprit de Brilliant.org ou Tinkercad : on manipule, on teste, on voit le résultat, plutôt que de lire.

## Ce que fait l'app
- On choisit un sujet (ou on part de ses documents) : le parcours part toujours des bases et va jusqu'au niveau expert, en se séparant en plusieurs chemins si le sujet s'y prête.
- L'IA construit un parcours en modules et leçons, avec des tests de module et un examen final ; le cours peut être généré en entier d'un coup.
- Un cours se partage par lien ou avec des comptes ; un cours complet sur un sujet général peut être publié dans un catalogue public (jamais un sujet sur une personne ou avec des infos personnelles). Avant de créer, l'app propose un cours public existant sur le même sujet.
- Chaque leçon alterne explications courtes et éléments interactifs : graphiques à curseurs, quiz variés, simulations, modèles 3D manipulables, mini-jeux.
- La progression est enregistrée.
- Un espace « Culture G » propose des quiz courts façon QuipoQuiz (vrai ou faux, explication après chaque réponse, défi du jour) ; un sujet qui plaît devient un cours.
- Plus tard : chatbot pour approfondir, sources citées, modes Explorer et S'informer (voir specs d'origine).

## Utilisateurs
Ouvert à tous avec un compte (Timothe est administrateur). Paiement éventuel plus tard.

## IA
- Ouvert à tous avec un compte ; chacun utilise ses propres clés API (Anthropic, Gemini).
- Claude via l'abonnement de Timothe (token `claude setup-token`, Agent SDK) : réservé à son compte administrateur (usage personnel uniquement).
- Choix du fournisseur dans les réglages de chaque compte.

## Hors périmètre pour l'instant
GPU à la demande, application mobile, marketplace, vidéo/audio générés.
