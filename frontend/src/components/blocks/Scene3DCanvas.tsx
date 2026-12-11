"use client";

import { OrbitControls } from "@react-three/drei";
import { Canvas, useFrame } from "@react-three/fiber";
import { useLayoutEffect, useMemo, useRef } from "react";
import { DoubleSide, FrontSide, type Group, Vector3 } from "three";
import type { SceneObject } from "@/lib/blocks";
import { evalNumber } from "@/lib/expr";

type Props = {
  objects: SceneObject[];
  values: Record<string, number>;
  animate: boolean;
  playing: boolean;
  camera: number[];
};

type Vec = [number, number, number];

function vec(exprs: string[], scope: Record<string, number>, fallback: number): Vec {
  const out = exprs.map((e) => evalNumber(e, scope)).map((v) => (Number.isFinite(v) ? v : fallback));
  return [out[0], out[1], out[2]];
}

function Geometry({ shape }: { shape: SceneObject["shape"] }) {
  switch (shape) {
    case "box":
      return <boxGeometry args={[1, 1, 1]} />;
    case "sphere":
      return <sphereGeometry args={[0.5, 32, 32]} />;
    case "cylinder":
      return <cylinderGeometry args={[0.5, 0.5, 1, 32]} />;
    case "cone":
      return <coneGeometry args={[0.5, 1, 32]} />;
    case "torus":
      return <torusGeometry args={[0.5, 0.15, 16, 48]} />;
    case "plane":
      return <planeGeometry args={[1, 1]} />;
    default:
      return null;
  }
}

/**
 * Un objet de la scène. Ses transformations sont des expressions des paramètres et de t ;
 * elles sont recalculées à chaque image (les refs évitent de re-rendre React à 60 i/s).
 */
function Item({
  object,
  values,
  valuesRef,
  timeRef,
  register,
}: {
  object: SceneObject;
  values: Record<string, number>;
  valuesRef: React.RefObject<Record<string, number>>;
  timeRef: React.RefObject<number>;
  register: (group: Group | null) => void;
}) {
  const outer = useRef<Group>(null);
  const inner = useRef<Group>(null);
  // Transformations initiales (t = 0) : pas d'objet à l'origine avant la première image.
  const initial = useMemo(() => {
    const scope = { ...values, t: 0 };
    return {
      position: vec(object.position, scope, 0),
      rotation: vec(object.rotation, scope, 0),
      scale: vec(object.scale, scope, 1),
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- seulement au montage : useFrame prend le relais
  }, [object]);

  useFrame(() => {
    const scope = { ...valuesRef.current, t: timeRef.current };
    const scale = vec(object.scale, scope, 1);
    outer.current?.position.set(...vec(object.position, scope, 0));
    outer.current?.rotation.set(...vec(object.rotation, scope, 0));
    inner.current?.scale.set(...scale);
  });

  const material = (
    <meshStandardMaterial
      color={object.color}
      transparent={object.opacity < 1}
      opacity={object.opacity}
      side={object.shape === "plane" ? DoubleSide : FrontSide}
    />
  );
  return (
    <group
      ref={(g) => {
        outer.current = g;
        register(g);
      }}
      position={initial.position}
      rotation={initial.rotation}
    >
      <group ref={inner} scale={initial.scale}>
        {object.shape === "arrow" ? (
          // Flèche de longueur 1 le long de +y : tige + pointe.
          <>
            <mesh position={[0, 0.4, 0]}>
              <cylinderGeometry args={[0.04, 0.04, 0.8, 16]} />
              {material}
            </mesh>
            <mesh position={[0, 0.9, 0]}>
              <coneGeometry args={[0.1, 0.2, 16]} />
              {material}
            </mesh>
          </>
        ) : (
          <mesh>
            <Geometry shape={object.shape} />
            {material}
          </mesh>
        )}
      </group>
    </group>
  );
}

/**
 * Étiquettes HTML posées par-dessus le canvas : à chaque image, on projette la position
 * de chaque objet (un peu au-dessus de lui) en coordonnées écran.
 */
function LabelProjector({
  objects,
  groups,
  labels,
}: {
  objects: SceneObject[];
  groups: React.RefObject<(Group | null)[]>;
  labels: React.RefObject<(HTMLSpanElement | null)[]>;
}) {
  const point = new Vector3();
  useFrame(({ camera, size }) => {
    objects.forEach((object, i) => {
      const group = groups.current[i];
      const el = labels.current[i];
      if (!object.label || !group || !el) return;
      const inner = group.children[0];
      group.getWorldPosition(point);
      point.y += Math.abs(inner?.scale.y ?? 1) * 0.6 + 0.15;
      point.project(camera);
      const visible = point.z < 1 && Math.abs(point.x) <= 1.1 && Math.abs(point.y) <= 1.1;
      el.style.display = visible ? "block" : "none";
      el.style.transform = `translate(-50%, -100%) translate(${((point.x + 1) / 2) * size.width}px, ${((1 - point.y) / 2) * size.height}px)`;
    });
  });
  return null;
}

function Clock({ running, timeRef }: { running: boolean; timeRef: React.RefObject<number> }) {
  useFrame((_, delta) => {
    if (running) timeRef.current += delta;
  });
  return null;
}

export default function Scene3DCanvas({ objects, values, animate, playing, camera }: Props) {
  const timeRef = useRef(0);
  const valuesRef = useRef(values);
  // Avant la prochaine image (pas d'image de retard après un mouvement de curseur).
  useLayoutEffect(() => {
    valuesRef.current = values;
  }, [values]);

  const groups = useRef<(Group | null)[]>([]);
  const labels = useRef<(HTMLSpanElement | null)[]>([]);

  return (
    <div className="relative h-full w-full">
      <Canvas camera={{ position: [camera[0], camera[1], camera[2]], fov: 50 }} dpr={[1, 2]}>
        <ambientLight intensity={0.6} />
        <directionalLight position={[5, 10, 7]} intensity={1.2} />
        <gridHelper args={[20, 20, "#a1a1aa", "#e4e4e7"]} />
        <Clock running={animate && playing} timeRef={timeRef} />
        {objects.map((o, i) => (
          <Item
            key={i}
            object={o}
            values={values}
            valuesRef={valuesRef}
            timeRef={timeRef}
            register={(g) => {
              groups.current[i] = g;
            }}
          />
        ))}
        <LabelProjector objects={objects} groups={groups} labels={labels} />
        <OrbitControls makeDefault enableDamping />
      </Canvas>
      <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden>
        {objects.map((o, i) =>
          o.label ? (
            <span
              key={i}
              ref={(el) => {
                labels.current[i] = el;
              }}
              className="absolute left-0 top-0 whitespace-nowrap rounded bg-white/85 px-1.5 py-0.5 text-xs text-zinc-900 shadow"
              style={{ display: "none" }}
            >
              {o.label}
            </span>
          ) : null,
        )}
      </div>
    </div>
  );
}
