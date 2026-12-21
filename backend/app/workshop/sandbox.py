"""Lance un outil de l'atelier dans un processus jetable et isolé.

- processus Python séparé (`-I` : ni PYTHONPATH, ni dossier courant, ni site utilisateur),
  qui ne charge que `runner.py` et Pillow ;
- environnement vide, dossier temporaire vide supprimé à la fin ;
- limites : mémoire, temps de calcul, taille des fichiers ; pas de limite du nombre de
  processus (RLIMIT_NPROC compte tous ceux du compte qui fait tourner le serveur), mais
  l'outil tourne dans son propre groupe, tué en entier à la fin (enfants compris) ;
- sans réseau quand le noyau le permet (`unshare -rn`, nouvel espace réseau vide) ;
- arrêté au bout de TIMEOUT secondes.

L'IA ne fait que choisir un outil prévu et ses paramètres : aucun code écrit par l'IA n'est
exécuté.
"""

import asyncio
import base64
import json
import os
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.ai.base import Image

RUNNER = Path(__file__).with_name("runner.py")
TIMEOUT = 20.0
MEMORY_BYTES = 768 * 1024 * 1024
CPU_SECONDS = 15
MAX_OUTPUT = 8_000_000

_no_network: bool | None = None


class SandboxError(Exception):
    """L'outil n'a pas pu tourner (délai dépassé, sortie illisible)."""


@dataclass(frozen=True)
class ToolResult:
    text: str
    image: Image | None


def _limits() -> None:  # pragma: no cover - exécuté dans le processus enfant
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    resource.setrlimit(resource.RLIMIT_CPU, (CPU_SECONDS, CPU_SECONDS))
    resource.setrlimit(resource.RLIMIT_FSIZE, (10_000_000, 10_000_000))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def network_isolation() -> bool:
    """Le noyau permet-il un espace réseau vide (unshare -rn) ? Vérifié une fois."""
    global _no_network
    if _no_network is None:
        unshare = shutil.which("unshare")
        _no_network = False
        if unshare:
            try:
                done = subprocess.run(
                    [unshare, "-rn", "true"], capture_output=True, timeout=5, check=False
                )
                _no_network = done.returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                _no_network = False
    return _no_network


def command(runner: Path = RUNNER) -> list[str]:
    base = [sys.executable, "-I", str(runner)]
    if network_isolation():
        return ["unshare", "-rn", *base]
    return base


def _kill_group(pid: int) -> None:
    """Tue le groupe de l'outil : rien ne lui survit, même un processus qu'il aurait lancé."""
    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


async def run_isolated(runner: Path, payload: bytes, label: str) -> bytes:
    """Lance `runner` (un fichier Python autonome) dans un processus jetable et isolé, lui
    passe `payload` sur l'entrée standard et renvoie sa sortie (SandboxError si trop long)."""
    with tempfile.TemporaryDirectory(prefix="cursus-atelier-") as workdir:
        process = await asyncio.create_subprocess_exec(
            *command(runner),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            cwd=workdir,
            env={},
            preexec_fn=_limits,
            start_new_session=True,
        )
        try:
            out, _ = await asyncio.wait_for(process.communicate(payload), TIMEOUT)
        except TimeoutError as exc:
            _kill_group(process.pid)
            await process.wait()
            raise SandboxError(f"Outil « {label} » trop long (plus de {TIMEOUT:g} s)") from exc
        finally:
            _kill_group(process.pid)
    return out


async def run_tool(tool: str, args: dict[str, Any], image: Image) -> ToolResult:
    payload = json.dumps({"tool": tool, "args": args, "image": image.b64()}).encode()
    out = await run_isolated(RUNNER, payload, tool)
    if len(out) > MAX_OUTPUT:
        raise SandboxError("Sortie de l'outil trop grande")
    try:
        body = json.loads(out)
        text = str(body["text"])[:2000]
        raw = body.get("image")
    except (ValueError, KeyError, TypeError) as exc:
        raise SandboxError(f"Outil « {tool} » : sortie illisible") from exc
    result = Image(base64.b64decode(raw), "image/jpeg") if isinstance(raw, str) else None
    return ToolResult(text, result)
