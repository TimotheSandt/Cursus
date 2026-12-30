"use client";

import type { Block } from "@/lib/blocks";
import type { OnAnswered } from "./Feedback";
import { DiagramView } from "./DiagramView";
import { FillBlankBlockView } from "./FillBlankBlockView";
import { FunctionPlotView } from "./FunctionPlotView";
import { MathBlockView } from "./MathBlockView";
import { RealImage } from "./RealImage";
import { NumericBlockView } from "./NumericBlockView";
import { OpenAnswerBlockView } from "./OpenAnswerBlockView";
import { OrderingBlockView } from "./OrderingBlockView";
import { QuizBlockView } from "./QuizBlockView";
import { SandboxView } from "./SandboxView";
import { Scene3DView } from "./Scene3DView";
import { SimulationView } from "./SimulationView";
import { TextBlockView } from "./TextBlockView";

export function BlockView({
  block,
  onAnswered,
  choiceOrder,
}: {
  block: Block;
  onAnswered: OnAnswered;
  /** Ordre des choix d'un QCM parmi d'autres (voir quizOrders). */
  choiceOrder?: number[];
}) {
  switch (block.type) {
    case "text":
      return <TextBlockView block={block} />;
    case "math":
      return <MathBlockView block={block} />;
    case "function_plot":
      return <FunctionPlotView block={block} />;
    case "diagram":
      return <DiagramView block={block} />;
    case "quiz":
      return <QuizBlockView block={block} onAnswered={onAnswered} order={choiceOrder} />;
    case "ordering":
      return <OrderingBlockView block={block} onAnswered={onAnswered} />;
    case "numeric":
      return <NumericBlockView block={block} onAnswered={onAnswered} />;
    case "fill_blank":
      return <FillBlankBlockView block={block} onAnswered={onAnswered} />;
    case "image":
      return <RealImage image={block.image} caption={block.caption} />;
    case "open_answer":
      return <OpenAnswerBlockView block={block} onAnswered={onAnswered} />;
    case "scene3d":
      return <Scene3DView block={block} />;
    case "simulation":
      return <SimulationView block={block} />;
    case "sandbox":
      return <SandboxView block={block} onAnswered={onAnswered} />;
    default:
      return <p className="text-sm text-amber-600">Bloc non pris en charge.</p>;
  }
}
