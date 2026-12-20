"""Script de démarrage (cloud-init) de l'instance jetable.

Ordre : arrêt forcé programmé ; paquets autorisés ; téléchargement du script et des fichiers
par liens présignés ; **réseau coupé pour l'utilisateur qui lance le script** (ni Internet, ni
métadonnées du cloud, ni le VPS) ; exécution avec limite de temps ; envoi du résultat par un
lien présigné ; extinction. Sans pare-feu disponible, le script n'est pas lancé.
"""

import shlex

# Paquets que l'IA peut demander : nom proposé → paquet Ubuntu.
PACKAGES = {
    "numpy": "python3-numpy",
    "scipy": "python3-scipy",
    "pandas": "python3-pandas",
    "matplotlib": "python3-matplotlib",
    "pillow": "python3-pil",
    "sympy": "python3-sympy",
    "networkx": "python3-networkx",
    "opencv": "python3-opencv",
    "scikit-image": "python3-skimage",
    "scikit-learn": "python3-sklearn",
}

_RESULT = r"""
import base64, json, os
def read(path, limit=100_000):
    try:
        with open(path, "rb") as f:
            return f.read(limit).decode("utf-8", "replace")
    except OSError:
        return ""
files = {}
total = 0
for name in sorted(os.listdir("/work/out"))[:20]:
    path = os.path.join("/work/out", name)
    if os.path.isfile(path) and os.path.getsize(path) <= 2_000_000 and total < 8_000_000:
        with open(path, "rb") as f:
            data = f.read()
        total += len(data)
        files[name] = base64.b64encode(data).decode()
try:
    code = int(read("/work/exit").strip() or "-1")
except ValueError:
    code = -1
error = read("/work/error")
json.dump({"exit_code": code, "stdout": read("/work/stdout"), "stderr": read("/work/stderr"),
           "error": error, "files": files}, open("/work/result.json", "w"))
"""


def user_data(
    *, script_url: str, inputs_url: str | None, result_url: str, minutes: int, packages: list[str]
) -> str:
    apt = " ".join(PACKAGES[p] for p in packages if p in PACKAGES)
    q = shlex.quote
    lines = [
        "#!/bin/bash",
        "set -u",
        "exec > /var/log/cursus-job.log 2>&1",
        # Arrêt forcé quoi qu'il arrive (le ramasse-miettes de Cursus supprime aussi l'instance).
        f"( sleep {minutes * 60 + 600}; poweroff -f ) &",
        "mkdir -p /work/in /work/out",
        'fail() { echo "$1" > /work/error; echo -1 > /work/exit; }',
        "finish() {",
        "  python3 - <<'PY'",
        _RESULT.strip(),
        "PY",
        f"  curl -fsS --retry 3 -X PUT --upload-file /work/result.json {q(result_url)}",
        "  poweroff",
        "  exit 0",
        "}",
    ]
    if apt:
        lines += [
            "export DEBIAN_FRONTEND=noninteractive",
            f"apt-get update -q && apt-get install -y -q {apt} || fail 'paquets non installés'",
        ]
    lines += [
        f"curl -fsS --retry 3 -o /work/script.py {q(script_url)} "
        "|| { fail 'script non reçu'; finish; }",
    ]
    if inputs_url:
        lines += [
            f"curl -fsS --retry 3 -o /work/inputs.tar.gz {q(inputs_url)} "
            "|| { fail 'fichiers non reçus'; finish; }",
            "tar -xzf /work/inputs.tar.gz -C /work/in || { fail 'fichiers illisibles'; finish; }",
        ]
    lines += [
        "useradd -M -s /usr/sbin/nologin runner || true",
        "command -v iptables >/dev/null || { fail 'pare-feu absent : script non lancé'; finish; }",
        "iptables -A OUTPUT -m owner --uid-owner runner -j REJECT "
        "|| { fail 'réseau non coupé : script non lancé'; finish; }",
        "ip6tables -A OUTPUT -m owner --uid-owner runner -j REJECT || true",
        "chown -R runner /work/in /work/out && chmod 755 /work && chmod 644 /work/script.py",
        f"cd /work && timeout {minutes}m runuser -u runner -- python3 /work/script.py "
        "> /work/stdout 2> /work/stderr; echo $? > /work/exit",
        "finish",
    ]
    return "\n".join(lines) + "\n"
