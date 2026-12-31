"use client";

import { OrbitControls } from "@react-three/drei";
import { Canvas, useFrame } from "@react-three/fiber";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  BackSide,
  BufferAttribute,
  BufferGeometry,
  Color,
  DoubleSide,
  DynamicDrawUsage,
  FrontSide,
  type Group,
  Vector3,
} from "three";
import type { SceneObject, SceneSurface } from "@/lib/blocks";
import { evalNumber } from "@/lib/expr";
import { frameSurfaces, type LabelBox, surfaceMesh, usesTime, visibleLabels } from "@/lib/scene";

type Props = {
  objects: SceneObject[];
  surfaces: SceneSurface[];
  values: Record<string, number>;
  animate: boolean;
  playing: boolean;
  camera: number[];
  /** Étiquettes affichées sur la scène. */
  labelled: boolean;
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

/** Vraie surface en relief y = f(x, z) : maille colorée selon la hauteur, avec son quadrillage. */
function Surface({
  surface,
  values,
  timeRef,
}: {
  surface: SceneSurface;
  values: Record<string, number>;
  timeRef: React.RefObject<number>;
}) {
  const { mesh, grid } = useMemo(() => ({ mesh: new BufferGeometry(), grid: new BufferGeometry() }), []);
  useEffect(
    () => () => {
      mesh.dispose();
      grid.dispose();
    },
    [mesh, grid],
  );
  const animated = useMemo(() => usesTime(surface.expr), [surface.expr]);
  const drawnAt = useRef<number | null>(null);

  const draw = (t: number) => {
    const built = surfaceMesh(surface, { ...values, t });
    const low = new Color(surface.color_low);
    const high = new Color(surface.color_high);
    const colors = new Float32Array(built.levels.length * 3);
    const mixed = new Color();
    built.levels.forEach((level, i) => mixed.lerpColors(low, high, level).toArray(colors, i * 3));
    const position = new BufferAttribute(built.positions, 3).setUsage(DynamicDrawUsage);
    mesh.setAttribute("position", position);
    mesh.setAttribute("color", new BufferAttribute(colors, 3).setUsage(DynamicDrawUsage));
    mesh.setIndex(built.triangles);
    mesh.computeVertexNormals();
    mesh.computeBoundingSphere();
    grid.setAttribute("position", position);
    grid.setIndex(built.lines);
    grid.computeBoundingSphere();
    drawnAt.current = t;
  };

  useLayoutEffect(() => {
    draw(timeRef.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- redessinée quand la surface ou un curseur change
  }, [surface, values]);
  useFrame(() => {
    if (animated && drawnAt.current !== timeRef.current) draw(timeRef.current);
  });

  return (
    <>
      {/* Dessus plein ; dessous translucide, pour voir dans une cuvette à travers sa paroi. */}
      {[FrontSide, BackSide].map((side) => {
        const through = side === BackSide;
        const opacity = through ? surface.opacity * 0.3 : surface.opacity;
        return (
          <mesh key={side} geometry={mesh} renderOrder={through ? 1 : 0}>
            {/* Reculée d'un rien : le quadrillage reste net par-dessus. */}
            <meshStandardMaterial
              vertexColors
              side={side}
              transparent={opacity < 1}
              opacity={opacity}
              depthWrite={!through}
              roughness={0.75}
              polygonOffset
              polygonOffsetFactor={1}
              polygonOffsetUnits={1}
            />
          </mesh>
        );
      })}
      <lineSegments geometry={grid}>
        <lineBasicMaterial color="#18181b" transparent opacity={0.28} />
      </lineSegments>
    </>
  );
}

/**
 * Étiquettes HTML posées par-dessus le canvas : à chaque image, on projette la position
 * de chaque objet (un peu au-dessus de lui) en coordonnées écran. Deux étiquettes ne se
 * recouvrent jamais : la plus proche de la caméra l'emporte (la légende les donne toutes).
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
    const boxes = objects.map((object, i): LabelBox | null => {
      const group = groups.current[i];
      const el = labels.current[i];
      if (!object.label || !group || !el) return null;
      const inner = group.children[0];
      group.getWorldPosition(point);
      point.y += Math.abs(inner?.scale.y ?? 1) * 0.6 + 0.15;
      const depth = point.distanceTo(camera.position);
      point.project(camera);
      if (point.z >= 1 || Math.abs(point.x) > 1.1 || Math.abs(point.y) > 1.1) return null;
      const x = ((point.x + 1) / 2) * size.width;
      const y = ((1 - point.y) / 2) * size.height;
      return { x, y, width: el.offsetWidth, height: el.offsetHeight, depth };
    });
    visibleLabels(boxes).forEach((visible, i) => {
      const el = labels.current[i];
      const box = boxes[i];
      if (!el) return;
      el.style.visibility = visible ? "visible" : "hidden";
      if (box) el.style.transform = `translate(-50%, -100%) translate(${box.x}px, ${box.y}px)`;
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

export default function Scene3DCanvas({
  objects,
  surfaces,
  values,
  animate,
  playing,
  camera,
  labelled,
}: Props) {
  const timeRef = useRef(0);
  const valuesRef = useRef(values);
  // Avant la prochaine image (pas d'image de retard après un mouvement de curseur).
  useLayoutEffect(() => {
    valuesRef.current = values;
  }, [values]);

  // Cadrage de départ seulement : un curseur ne fait pas sauter la vue choisie par l'élève.
  const [frame] = useState(() => frameSurfaces(surfaces, { ...values, t: 0 }, camera));
  const groups = useRef<(Group | null)[]>([]);
  const labels = useRef<(HTMLSpanElement | null)[]>([]);

  return (
    <div className="relative h-full w-full">
      <Canvas camera={{ position: frame.position, fov: 50 }} dpr={[1, 2]}>
        <ambientLight intensity={0.6} />
        <directionalLight position={[5, 10, 7]} intensity={1.2} />
        <gridHelper args={[20, 20, "#a1a1aa", "#e4e4e7"]} />
        <Clock running={animate && playing} timeRef={timeRef} />
        {surfaces.map((s, i) => (
          <Surface key={i} surface={s} values={values} timeRef={timeRef} />
        ))}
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
        {labelled && <LabelProjector objects={objects} groups={groups} labels={labels} />}
        <OrbitControls target={frame.target} makeDefault enableDamping />
      </Canvas>
      <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden>
        {objects.map((o, i) =>
          labelled && o.label ? (
            <span
              key={i}
              ref={(el) => {
                labels.current[i] = el;
              }}
              className="absolute left-0 top-0 max-w-36 truncate rounded bg-white/75 px-1 text-[11px] leading-4 text-zinc-900"
              style={{ visibility: "hidden" }}
            >
              {o.label}
            </span>
          ) : null,
        )}
      </div>
    </div>
  );
}
