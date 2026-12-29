# Cursus mobile

App Android et iPhone de Cursus (Expo, React Native, TypeScript). Elle parle à la même API que le
site : il faut un serveur Cursus (le tien, ou `uvicorn` en local) et un compte créé sur le site.

## Essayer sur ton téléphone

1. Installe **Expo Go** (Play Store ou App Store).
2. Sur l'ordinateur :
   ```bash
   cd mobile
   npm ci
   npx expo start
   ```
3. Scanne le QR code (appareil photo sur iPhone, Expo Go sur Android).
4. Dans l'app : adresse du serveur (ex. `cursus.exemple.fr`), e-mail et mot de passe.

En local, le téléphone et l'ordinateur doivent être sur le même Wi-Fi ; l'adresse du serveur est
alors celle de l'ordinateur, par exemple `http://192.168.1.20:8000` (API lancée avec
`uv run uvicorn app.main:app --host 0.0.0.0`).

Aperçu dans le navigateur : `npx expo start --web` (ajouter `http://localhost:8081` à
`CORS_ORIGINS` de l'API).

## Ce que fait l'app

- Connexion par jeton (`POST /api/auth/token`), gardé dans le trousseau du téléphone.
- Accueil : série, XP, objectif du jour, cours à reprendre, révisions.
- Mes cours, page d'un cours (niveaux, modules, étapes), leçons, tests et examens.
- Révisions : cartes de mémorisation (séance recto-verso).

Les blocs riches (graphiques, schémas, 3D, simulations, mini-jeux), la création de cours et les
réglages restent sur le site pour l'instant : voir `docs/FEATURES.md` (MOB-*) et `docs/GAPS.md`.

## Code

- `src/app/` : un fichier par écran (expo-router).
- `src/components/` : interface, lecteur de leçon, blocs.
- `src/lib/` : client de l'API, session, fonctions pures testées (`*.test.ts`).
- `@shared/*` : fonctions pures et types du site (`frontend/src/lib`), importés tels quels.

```bash
npm test && npm run lint && npm run typecheck && npm run format:check
npx expo export --platform android   # paquet JS Android
```
