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
export type DiagramBlock = { type: "diagram"; mermaid: string; caption?: string | null };

export type Block =
  | TextBlock
  | MathBlock
  | FunctionPlotBlock
  | QuizBlock
  | OrderingBlock
  | NumericBlock
  | FillBlankBlock
  | DiagramBlock;

export const EXERCISE_TYPES = new Set<Block["type"]>(["quiz", "ordering", "numeric", "fill_blank"]);

export function isExercise(block: Block): boolean {
  return EXERCISE_TYPES.has(block.type);
}
