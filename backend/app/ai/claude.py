"""Claude via le Claude Agent SDK, authentifié par le token d'abonnement (`claude setup-token`).

Usage personnel uniquement : les règles d'Anthropic interdisent de faire passer les requêtes
d'autres utilisateurs par un abonnement. Pour un usage multi-utilisateurs, passer à une clé API.
"""

from typing import Any

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

from app.ai.base import AIError


class ClaudeProvider:
    name = "claude"

    def __init__(self, oauth_token: str, model: str) -> None:
        self._token = oauth_token
        self._model = model

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        options = ClaudeAgentOptions(
            system_prompt=system,
            model=self._model,
            tools=[],
            setting_sources=[],
            output_format={"type": "json_schema", "schema": schema},
            # Le SDK hérite déjà de os.environ ; on n'ajoute que le token.
            env={"CLAUDE_CODE_OAUTH_TOKEN": self._token},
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
