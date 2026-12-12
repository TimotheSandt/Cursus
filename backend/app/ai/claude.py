"""Claude via le Claude Agent SDK.

Deux authentifications :
- token d'abonnement (`claude setup-token`) : usage personnel de son titulaire uniquement
  (règles d'Anthropic), donc proposé au seul administrateur, pour son propre compte ;
- clé API Anthropic : celle du compte qui fait la requête.
"""

from typing import Any

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

from app.ai.base import AIError


class ClaudeProvider:
    name = "claude"

    def __init__(
        self, model: str, *, oauth_token: str | None = None, api_key: str | None = None
    ) -> None:
        if bool(oauth_token) == bool(api_key):
            raise ValueError("Donner soit un token d'abonnement, soit une clé API.")
        self._model = model
        # Le SDK fusionne os.environ dans l'environnement du processus Claude Code : on vide
        # explicitement l'autre moyen d'authentification pour qu'une clé d'utilisateur ne
        # retombe jamais sur le token du serveur, et inversement.
        self._env = {
            "CLAUDE_CODE_OAUTH_TOKEN": oauth_token or "",
            "ANTHROPIC_API_KEY": api_key or "",
        }

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        options = ClaudeAgentOptions(
            system_prompt=system,
            model=self._model,
            tools=[],
            setting_sources=[],
            output_format={"type": "json_schema", "schema": schema},
            env=self._env,
        )
        result: ResultMessage | None = None
        try:
            async for message in query(prompt=prompt, options=options):
                if isinstance(message, ResultMessage):
                    result = message
        except Exception as exc:  # le SDK lève des erreurs variées (processus, réseau, auth)
            raise AIError(f"Claude : échec de l'appel ({exc})") from exc
        if result is None or result.is_error:
            detail = (result.errors or result.result) if result else "aucune réponse"
            raise AIError(f"Claude : erreur ({detail})")
        if result.structured_output is None:
            raise AIError("Claude : pas de sortie structurée")
        return result.structured_output
