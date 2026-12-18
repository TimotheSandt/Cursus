"use client";

import {
  closestCenter,
  DndContext,
  type DragEndEvent,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
} from "@dnd-kit/core";
import {
  arrayMove,
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { useState } from "react";
import { checkOrdering, shuffleDeterministic } from "@/lib/answers";
import type { OrderingBlock } from "@/lib/blocks";
import { buttonClass, Feedback, type ExerciseProps } from "./Feedback";
import { Markdown } from "./Markdown";

function Item({
  id,
  index,
  total,
  disabled,
  status,
  onMove,
}: {
  id: string;
  index: number;
  total: number;
  disabled: boolean;
  status: "idle" | "ok" | "wrong";
  onMove: (from: number, to: number) => void;
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({
    id,
    disabled,
  });
  const border =
    status === "ok"
      ? "border-emerald-500"
      : status === "wrong"
        ? "border-amber-500"
        : "border-zinc-300 dark:border-zinc-700";
  return (
    <li
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      className={`flex items-center gap-2 rounded-lg border-2 bg-white px-3 py-2 dark:bg-zinc-900 ${border} ${isDragging ? "z-10 shadow-lg" : ""}`}
    >
      <span
        {...attributes}
        {...listeners}
        className={`select-none text-zinc-400 ${disabled ? "" : "cursor-grab"}`}
        aria-label="Déplacer"
      >
        ⠿
      </span>
      <span className="flex-1">{id}</span>
      {!disabled && (
        <span className="flex gap-1">
          <button
            type="button"
            aria-label="Monter"
            disabled={index === 0}
            onClick={() => onMove(index, index - 1)}
            className="px-1 disabled:opacity-30"
          >
            ▲
          </button>
          <button
            type="button"
            aria-label="Descendre"
            disabled={index === total - 1}
            onClick={() => onMove(index, index + 1)}
            className="px-1 disabled:opacity-30"
          >
            ▼
          </button>
        </span>
      )}
    </li>
  );
}

export function OrderingBlockView({ block, onAnswered }: ExerciseProps<OrderingBlock>) {
  const [order, setOrder] = useState(() => shuffleDeterministic(block.items, block.prompt));
  const [checked, setChecked] = useState(false);
  const sensors = useSensors(
    useSensor(PointerSensor),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );
  const correct = checkOrdering(order, block.items);
  const move = (from: number, to: number) => setOrder((o) => arrayMove(o, from, to));

  const onDragEnd = ({ active, over }: DragEndEvent) => {
    if (over && active.id !== over.id) {
      move(order.indexOf(String(active.id)), order.indexOf(String(over.id)));
    }
  };

  return (
    <div>
      <Markdown>{block.prompt}</Markdown>
      <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={onDragEnd}>
        <SortableContext items={order} strategy={verticalListSortingStrategy}>
          <ol className="mt-3 grid gap-2">
            {order.map((item, i) => (
              <Item
                key={item}
                id={item}
                index={i}
                total={order.length}
                disabled={checked}
                status={!checked ? "idle" : item === block.items[i] ? "ok" : "wrong"}
                onMove={move}
              />
            ))}
          </ol>
        </SortableContext>
      </DndContext>
      {!checked ? (
        <button
          type="button"
          className={`${buttonClass} mt-3`}
          onClick={() => {
            setChecked(true);
            onAnswered(correct, order.join(" → "));
          }}
        >
          Vérifier
        </button>
      ) : (
        <Feedback
          correct={correct}
          explanation={`${correct ? "" : `Bon ordre : ${block.items.map((it, i) => `${i + 1}. ${it}`).join(" · ")}\n\n`}${block.explanation}`}
        />
      )}
    </div>
  );
}
