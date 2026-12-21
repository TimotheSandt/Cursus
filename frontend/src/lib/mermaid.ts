/**
 * Corrige les fautes fréquentes des IA dans le code Mermaid avant le rendu.
 *
 * Mermaid ne connaît pas l'échappement `\"` dans un texte entre guillemets : il faut l'entité
 * `#quot;`. Un `\"` n'est jamais valide en Mermaid, le remplacer ne change donc aucun
 * diagramme correct.
 */
export function repairMermaid(src: string): string {
  return src.replace(/\\"/g, "#quot;");
}
