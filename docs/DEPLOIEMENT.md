# Déployer Cursus sur un serveur

Cursus tourne sur un serveur Linux (VPS, par exemple OVH) avec Docker. nginx reçoit tout le
trafic HTTPS et le répartit : `/api/` vers l'API FastAPI, le reste vers le site Next.js.
Cloudflare est devant (DNS proxifié) et chiffre jusqu'au serveur avec un certificat d'origine.
La base PostgreSQL, l'API et le site ne sont pas exposés directement.

```
Navigateur ── HTTPS ──> Cloudflare ── HTTPS (certificat d'origine) ──> nginx :443
                                                                     ├─ /api/ → backend :8000 → db
                                                                     └─ /     → frontend :3000
```

## 1. Une fois, chez Cloudflare

1. **DNS** : un enregistrement `A` (et `AAAA` si le serveur a une IPv6) pour ton sous-domaine,
   pointant vers l'IP du serveur, **proxifié** (nuage orange).
2. **SSL/TLS > Vue d'ensemble** : mode **Full (strict)**.
3. **SSL/TLS > Serveur d'origine > Créer un certificat** : garder RSA, ajouter ton domaine,
   valider. Copier le certificat et la clé privée dans deux fichiers sur le serveur, par exemple
   `/etc/ssl/cloudflare/cursus.pem` et `/etc/ssl/cloudflare/cursus.key`
   (`chmod 600` sur la clé). La clé n'est affichée qu'une fois.

## 2. Sur le serveur

Prérequis : Docker avec le plugin `docker compose`, `git`, `openssl`, ports 80 et 443 ouverts.

```bash
git clone https://github.com/TimotheSandt/Cursus.git && cd Cursus
./deploy/install.sh
```

Le script demande :

| Question | Exemple | Ce qu'il en fait |
|---|---|---|
| Adresse du site | `cursus.mondomaine.fr` (une URL complète marche aussi) | remplace `__DOMAIN__` dans la config nginx, règle l'URL de l'API du site et le CORS |
| Chemin du certificat | `/etc/ssl/cloudflare/cursus.pem` | vérifie qu'il est lisible, valide, et qu'il va avec la clé |
| Chemin de la clé privée | `/etc/ssl/cloudflare/cursus.key` | monté en lecture seule dans nginx |
| Réserver l'accès à Cloudflare | `oui` (défaut) | nginx coupe toute connexion qui ne vient pas d'une IP Cloudflare : impossible de contourner Cloudflare (pare-feu, limites) en visant l'IP du serveur |
| Identifiant / mot de passe | `timothe` | accès au site protégé (voir plus bas) |
| Fournisseur IA, token Claude, clé Gemini | sortie de `claude setup-token` | écrits dans `backend/.env` |

Puis il construit les images, démarre les conteneurs et vérifie que l'API répond, et, si l'accès
est réservé à Cloudflare, qu'une requête directe au serveur est bien coupée. Le mot de passe de la base est généré une fois et gardé dans `deploy/.env`.

Fichiers générés (non versionnés) : `deploy/.env`, `backend/.env`, `deploy/nginx/cursus.conf`,
`deploy/nginx/cloudflare-*.inc`, `deploy/nginx/htpasswd`.

### Sans questions (automatisation)

```bash
CURSUS_DOMAIN=cursus.mondomaine.fr \
SSL_CERT_PATH=/etc/ssl/cloudflare/cursus.pem SSL_KEY_PATH=/etc/ssl/cloudflare/cursus.key \
CLOUDFLARE_ONLY=oui CURSUS_USER=timothe CURSUS_PASSWORD='…' CLAUDE_CODE_OAUTH_TOKEN='…' \
./deploy/install.sh --non-interactive
```

`--no-start` écrit seulement la configuration. `HTTP_PORT` et `HTTPS_PORT` changent les ports du serveur (80 et 443 par défaut).

## Mettre à jour

```bash
git pull && ./deploy/install.sh     # Entrée à chaque question pour garder les réponses
```

Les migrations de la base sont appliquées au démarrage de l'API.

## Commandes utiles

```bash
DC="docker compose --env-file deploy/.env -f compose.prod.yaml"
$DC ps                 # état des conteneurs
$DC logs -f backend    # journaux de l'API
$DC exec backend .venv/bin/python -m scripts.seed_demo   # cours de démonstration
$DC down               # arrêt (les données restent dans le volume db-data)
```

## Pourquoi un mot de passe

L'app appelle Claude avec ton abonnement : les règles d'Anthropic réservent ce token à ton
usage personnel. nginx demande donc un identifiant et un mot de passe (authentification HTTP
basique, chiffrée par HTTPS) avant toute page ou appel d'API. Pour ouvrir l'app à d'autres
personnes, il faudra des comptes dans l'app et une clé API Anthropic à la place du token.

nginx ne limite pas finement les essais de mot de passe : sa limite de débit (20 requêtes/s par
visiteur) évite surtout les abus. La vraie protection est un **mot de passe long et aléatoire**
(par exemple `openssl rand -base64 24`), plus, si tu veux, une règle de limitation de débit
dans Cloudflare (Sécurité > WAF > Règles de limitation de débit) ou Cloudflare Access.

Alternative possible : Cloudflare Access (Zero Trust) devant le domaine ; dans ce cas la
protection nginx peut rester en double sécurité.
