// Miroir de backend/app/courses/blocks.py (source de vérité).

export type TextBlock = { type: "text"; markdown: string };
export type MathBlock = { type: "math"; latex: string; caption?: string | null };
export type PlotParam = {
  name: string;
  label: string;
  min: number;
  max: number;
  step: number;
  default: number;
};
export type FunctionPlotBlock = {
  type: "function_plot";
  title: string;
  curves: { expr: string; label: string }[];
  x_min: number;
  x_max: number;
  y_min?: number | null;
  y_max?: number | null;
  params: PlotParam[];
  caption: string;
};
export type QuizBlock = {
  type: "quiz";
  question: string;
  choices: string[];
  correct_index: number;
  explanation: string;
};
export type OrderingBlock = { type: "ordering"; prompt: string; items: string[]; explanation: string };
export type NumericBlock = {
  type: "numeric";
  prompt: string;
  answer: number;
  tolerance: number;
  unit?: string | null;
  explanation: string;
};
export type FillBlankBlock = {
  type: "fill_blank";
  prompt: string;
  answers: string[];
  explanation: string;
};
/** Vraie image libre (Wikimedia Commons), trouvée et décrite par le serveur. */
export type ImageSpec = {
  query: string;
  alt: string;
  url?: string | null;
  page_url?: string | null;
  author?: string | null;
  license?: string | null;
  license_url?: string | null;
  width?: number | null;
  height?: number | null;
  seen?: string | null;
};
export type ImageBlock = { type: "image"; image: ImageSpec; caption: string };

/** Question à réponse ouverte, corrigée par l'IA du compte (voir `api.gradeOpenAnswer`). */
export type OpenAnswerBlock = {
  type: "open_answer";
  prompt: string;
  expected: string[];
  method: string;
  model_answer: string;
  image?: ImageSpec | null;
  /** Pourquoi une préparation approfondie (atelier) aiderait ; null sinon. */
  deep_work?: string | null;
};
export type DiagramBlock = { type: "diagram"; mermaid: string; caption?: string | null };

export type SceneObject = {
  shape: "box" | "sphere" | "cylinder" | "cone" | "torus" | "plane" | "arrow";
  position: string[];
  rotation: string[];
  scale: string[];
  color: string;
  label?: string | null;
  opacity: number;
};
/** Vraie surface en relief y = f(x, z), dessinée avec une maille. */
export type SceneSurface = {
  expr: string;
  x_min: number;
  x_max: number;
  z_min: number;
  z_max: number;
  color_low: string;
  color_high: string;
  label?: string | null;
  opacity: number;
};
export type Scene3DBlock = {
  type: "scene3d";
  title: string;
  objects: SceneObject[];
  /** Absent des scènes écrites avant les surfaces. */
  surfaces?: SceneSurface[];
  params: PlotParam[];
  animate: boolean;
  camera: number[];
  caption: string;
};
export type SimVariable = { name: string; label: string; initial: string; derivative: string };
export type SimulationBlock = {
  type: "simulation";
  title: string;
  variables: SimVariable[];
  params: PlotParam[];
  duration: number;
  plot: string[];
  trajectory?: string[] | null;
  caption: string;
};
export type SandboxBlock = {
  type: "sandbox";
  title: string;
  html: string;
  height: number;
  is_exercise: boolean;
  instructions: string;
};

export type Block =
  | TextBlock
  | MathBlock
  | FunctionPlotBlock
  | QuizBlock
  | OrderingBlock
  | NumericBlock
  | FillBlankBlock
  | OpenAnswerBlock
  | ImageBlock
  | DiagramBlock
  | Scene3DBlock
  | SimulationBlock
  | SandboxBlock;

export const EXERCISE_TYPES = new Set<Block["type"]>([
  "quiz",
  "ordering",
  "numeric",
  "fill_blank",
  "open_answer",
]);

export function isExercise(block: Block): boolean {
  return EXERCISE_TYPES.has(block.type) || (block.type === "sandbox" && block.is_exercise);
}

export function defaultParams(params: PlotParam[]): Record<string, number> {
  return Object.fromEntries(params.map((p) => [p.name, p.default]));
}
