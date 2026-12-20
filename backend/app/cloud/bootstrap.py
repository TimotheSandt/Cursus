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

# Calcul en parallèle sur instance GPU (INS-07) : paquets installés par pip, en root, avant
# que le réseau ne soit coupé pour le script.
GPU_PACKAGES = {
    "torch": "torch",
    "cupy": "cupy-cuda12x",
    "numba": "numba",
}
# Installation des paquets GPU et démarrage d'une instance GPU (minutes, au plus).
GPU_SETUP_MINUTES = 15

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
    *,
    script_url: str,
    inputs_url: str | None,
    result_url: str,
    minutes: int,
    packages: list[str],
    gpu: bool = False,
) -> str:
    """Script de démarrage d'une instance de script ; `gpu` : instance GPU (pilotes NVIDIA
    attendus dans l'image, paquets GPU par pip)."""
    apt = " ".join(PACKAGES[p] for p in packages if p in PACKAGES)
    pip = " ".join(GPU_PACKAGES[p] for p in packages if gpu and p in GPU_PACKAGES)
    margin = 600 + (GPU_SETUP_MINUTES * 60 if gpu else 0)
    q = shlex.quote
    lines = [
        "#!/bin/bash",
        "set -u",
        "exec > /var/log/cursus-job.log 2>&1",
        # Journal et données de cloud-init (qui contiennent les liens présignés) : root seul.
        "chmod 600 /var/log/cursus-job.log",
        "chmod -R go-rwx /var/lib/cloud /var/log/cloud-init*.log 2>/dev/null || true",
        # Arrêt forcé quoi qu'il arrive (le ramasse-miettes de Cursus supprime aussi l'instance).
        f"( sleep {minutes * 60 + margin}; poweroff -f ) &",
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
            f"apt-get update -q && apt-get install -y -q {apt} "
            "|| { fail 'paquets non installés'; finish; }",
        ]
    if gpu:
        lines += ["nvidia-smi >/dev/null || { fail 'aucun GPU visible'; finish; }"]
    if pip:
        lines += [
            "export DEBIAN_FRONTEND=noninteractive",
            "command -v pip3 >/dev/null || apt-get install -y -q python3-pip "
            "|| { fail 'pip non installé'; finish; }",
            f"pip3 install -q --break-system-packages {pip} "
            "|| { fail 'paquets GPU non installés'; finish; }",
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
        # Métadonnées du cloud : interdites à tout autre utilisateur que root.
        "iptables -A OUTPUT -d 169.254.169.254 -m owner ! --uid-owner 0 -j REJECT",
        "chown -R runner /work/in /work/out && chmod 755 /work && chmod 644 /work/script.py",
        f"cd /work && timeout {minutes}m runuser -u runner -- python3 /work/script.py "
        "> /work/stdout 2> /work/stderr; echo $? > /work/exit",
        # Aucun processus du script ne survit à la fin (il ne verra pas le résultat).
        "pkill -9 -u runner || true",
        # Attendre que les processus aient disparu (10 s au plus) avant de lire /work/out.
        "for _ in $(seq 1 50); do pgrep -u runner >/dev/null || break; sleep 0.2; done",
        "finish",
    ]
    return "\n".join(lines) + "\n"


def gpu_user_data(
    *, model: str, served_name: str, api_key: str, hours: int, hf_token: str | None
) -> str:
    """Session GPU : vLLM (API compatible OpenAI, protégée par une clé) derrière Caddy, qui
    obtient un certificat HTTPS pour <ip>.sslip.io. Pilotes NVIDIA attendus dans l'image ;
    Docker et le kit NVIDIA pour conteneurs sont installés s'ils manquent. Arrêt forcé à la
    fin de la durée réservée (Cursus supprime aussi l'instance)."""
    q = shlex.quote
    env = f"-e HF_TOKEN={q(hf_token)} " if hf_token else ""
    lines = [
        "#!/bin/bash",
        "set -eu",
        "exec > /var/log/cursus-gpu.log 2>&1",
        f"( sleep {hours * 3600 + 900}; poweroff -f ) &",
        "nvidia-smi -L",
        "if ! command -v docker >/dev/null; then curl -fsSL https://get.docker.com | sh; fi",
        "if ! command -v nvidia-ctk >/dev/null; then",
        "  curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey"
        " | gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg",
        "  curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/"
        "nvidia-container-toolkit.list | sed 's#deb https://#deb [signed-by=/usr/share/"
        "keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' "
        "> /etc/apt/sources.list.d/nvidia-container-toolkit.list",
        "  apt-get update -q && apt-get install -y -q nvidia-container-toolkit",
        "  nvidia-ctk runtime configure --runtime=docker && systemctl restart docker",
        "fi",
        "GPUS=$(nvidia-smi -L | wc -l)",
        "IP=$(ip -4 route get 1.1.1.1 | awk '{for(i=1;i<=NF;i++) if($i==\"src\") print $(i+1)}')",
        'HOST="$(echo "$IP" | tr . -).sslip.io"',
        "docker run -d --name vllm --restart unless-stopped --gpus all --network host "
        f"--ipc=host -v /root/hf:/root/.cache/huggingface {env}vllm/vllm-openai:latest "
        f"--model {q(model)} --served-model-name {q(served_name)} --api-key {q(api_key)} "
        '--host 127.0.0.1 --port 8000 --tensor-parallel-size "$GPUS"',
        "docker run -d --name caddy --restart unless-stopped --network host caddy:2 "
        'caddy reverse-proxy --from "$HOST" --to 127.0.0.1:8000',
    ]
    return "\n".join(lines) + "\n"
