# Vision et périmètre

Cursus est une application web où l'on apprend n'importe quel sujet avec des cours **ludiques et interactifs**, dans l'esprit de Brilliant.org ou Tinkercad : on manipule, on teste, on voit le résultat, plutôt que de lire.

## Ce que fait l'app
- On choisit un sujet (ou plus tard on importe ses cours) et un niveau.
- L'IA construit un parcours en modules et leçons, du débutant à l'avancé.
- Chaque leçon alterne explications courtes et éléments interactifs : graphiques à curseurs, quiz variés, simulations, modèles 3D manipulables, mini-jeux.
- La progression est enregistrée.
- Plus tard : chatbot pour approfondir, sources citées, modes Explorer et S'informer (voir specs d'origine).

## Utilisateur
Timothe, en usage personnel, sur son ordinateur. Pas de comptes multiples au début.

## IA
- Ouvert à tous avec un compte ; chacun utilise ses propres clés API (Anthropic, Gemini).
- Claude via l'abonnement de Timothe (token `claude setup-token`, Agent SDK) : réservé à son compte administrateur (usage personnel uniquement).
- Choix du fournisseur dans les réglages de chaque compte.

## Hors périmètre pour l'instant
GPU à la demande, application mobile, marketplace, vidéo/audio générés.
