"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import {
  DIFFICULTY_LABELS,
  difficultyLabel,
  rightAnswerText,
  THEME_INFO,
  type TriviaQuestion,
} from "@/lib/culture";
import { notifyLearning } from "@/lib/learning";
import { byRank, medal, type Room, roomTitle, winnerText, writingText } from "@/lib/rooms";
import { playCorrect, playFanfare, playFinish } from "@/lib/sounds";
import { useRoom } from "@/lib/useRoom";
import { ErrorBox } from "./ErrorBox";
import { HumanTag } from "./HumanTag";
import { InvitePanel } from "./InvitePanel";
import { RoomAI } from "./RoomAI";
import { RoomSettingsForm } from "./RoomSettingsForm";
import { TriviaExplanation } from "./TriviaExplanation";

type Send = (request: Promise<Room>) => Promise<boolean>;

/** Un salon : l'attente, la partie en direct, le classement. */
export function RoomView() {
  const { code } = useParams<{ code: string }>();
  return <Live key={code} code={code} />;
}

function Live({ code }: { code: string }) {
  const router = useRouter();
  const { live, refused, offline, error, send, restart } = useRoom(code);
  const [joinError, setJoinError] = useState<string | null>(null);
  useRoomSounds(live?.room ?? null);

  if (refused) {
    return (
      <section className="card grid justify-items-start gap-4">
        <h1 className="text-3xl font-bold">
          {refused.status === 403 ? "On t'attend dans ce salon" : "Salon introuvable"}
        </h1>
        {refused.status === 403 ? (
          <>
            <p>Entre pour jouer avec les autres : les mêmes questions, au même moment.</p>
            <button
              type="button"
              className="btn btn-rust"
              onClick={() =>
                api
                  .joinRoom(code)
                  .then(restart, (e: unknown) => setJoinError(e instanceof Error ? e.message : String(e)))
              }
            >
              Rejoindre le salon
            </button>
            {joinError && <ErrorBox message={joinError} />}
          </>
        ) : (
          <p>{refused.message}</p>
        )}
        <Link href="/salons" className="btn btn-ghost btn-sm">
          Tous les salons
        </Link>
      </section>
    );
  }
  if (!live) return <p className="text-zinc-500">Chargement…</p>;
  const { room, deadline } = live;
  const leave = () => {
    api.leaveRoom(room.code).finally(() => router.push("/salons"));
  };

  return (
    <>
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="grid gap-1">
          <p className="eyebrow">Salon de {room.host}</p>
          <h1 className="text-3xl font-bold">{roomTitle(room)}</h1>
        </div>
        <button type="button" className="btn btn-ghost btn-sm" onClick={leave}>
          Quitter le salon
        </button>
      </header>
      {offline && (
        <p className="panel-ko" role="status">
          Connexion perdue : nouvel essai…
        </p>
      )}
      {error && <ErrorBox message={error} />}
      <HostAway room={room} send={send} />
      {room.status === "running" ? (
        <Game room={room} deadline={deadline} send={send} />
      ) : (
        <Waiting room={room} send={send} />
      )}
    </>
  );
}

/** Sans son hôte, rien ne commence ni n'avance : un autre joueur peut prendre sa place. */
function HostAway({ room, send }: { room: Room; send: Send }) {
  if (room.is_host || room.players.some((p) => p.is_host && p.present)) return null;
  return (
    <div className="panel-ko flex flex-wrap items-center justify-between gap-3" role="status">
      <p>{room.host} est absent, et c&apos;est l&apos;hôte du salon.</p>
      <button type="button" className="btn btn-sm" onClick={() => void send(api.hostRoom(room.code))}>
        Devenir l&apos;hôte
      </button>
    </div>
  );
}

/** Sons de la partie, et XP de la barre du haut rafraîchis à la fin. */
function useRoomSounds(room: Room | null) {
  const right = room?.phase === "reveal" && room.question?.correct === true;
  const xp = room?.xp ?? null;
  const won = room?.players.some((p) => p.is_me && p.rank === 1 && p.score > 0) ?? false;
  const number = room?.number ?? 0;
  useEffect(() => {
    if (right) playCorrect(number);
  }, [right, number]);
  useEffect(() => {
    if (xp === null) return;
    notifyLearning();
    if (won) playFanfare();
    else playFinish();
  }, [xp, won]);
}

// --- Avant et après une partie ---------------------------------------------------------------

function Waiting({ room, send }: { room: Room; send: Send }) {
  const preparing = room.status === "preparing" || room.status === "writing";
  const prepared = room.status === "prepared";
  const here = room.players.filter((p) => p.present).length;
  return (
    <>
      {room.status === "finished" && <Podium room={room} />}
      {room.error && <ErrorBox message={room.error} />}
      {preparing && (
        <p className="panel-ok" role="status">
          <strong>Questions en préparation…</strong> {writingText(room)}
        </p>
      )}
      {prepared && (
        <div className="panel-ok flex flex-wrap items-center justify-between gap-3" role="status">
          <p>
            <strong>Les questions sont prêtes !</strong>{" "}
            {room.is_host
              ? here < 2
                ? "Attends qu'un autre joueur soit là."
                : "Commence quand tout le monde est là."
              : `${room.host} va commencer la partie.`}
          </p>
          {room.is_host && (
            <button
              type="button"
              className="btn btn-rust"
              disabled={here < 2}
              onClick={() => void send(api.beginRoom(room.code))}
            >
              Commencer la partie
            </button>
          )}
        </div>
      )}
      <div className="grid gap-4 md:grid-cols-2 md:items-start">
        <div className="grid gap-4">
          {room.status !== "finished" && (
            <section className="card grid gap-3" aria-labelledby="joueurs">
              <h2 id="joueurs" className="text-xl font-bold">
                Dans le salon ({room.players.length})
              </h2>
              <ul className="flex flex-wrap gap-2">
                {room.players.map((p) => (
                  <li key={p.user_id} className={`tag ${p.present ? "tag-moss" : "opacity-60"}`}>
                    {p.is_host && <span title="Hôte">👑 </span>}
                    {p.username}
                    {p.is_me && " (toi)"}
                    {!p.present && " · absent"}
                  </li>
                ))}
              </ul>
            </section>
          )}
          <section className="card grid gap-4" aria-label="Partie">
            {room.is_host && !preparing ? (
              <>
                <RoomSettingsForm value={room} onChange={(s) => void send(api.configureRoom(room.code, s))} />
                {!prepared && (
                  <button
                    type="button"
                    className="btn btn-rust w-fit"
                    disabled={here < 2}
                    onClick={() => void send(api.startRoom(room.code))}
                  >
                    {room.status === "finished" ? "Rejouer" : "Lancer la partie"}
                  </button>
                )}
                {!prepared && here < 2 && (
                  <p className="text-sm text-zinc-500">Il faut être au moins deux dans le salon.</p>
                )}
              </>
            ) : (
              <p>
                {room.question_count} questions · {roomTitle(room)} · {difficultyLabel(room.difficulty)} ·{" "}
                {room.seconds} s par question.
                {!preparing && !prepared && ` ${room.host} lance la partie quand tout le monde est là.`}
              </p>
            )}
          </section>
        </div>
        <div className="grid gap-4">
          {room.shared_ai && <RoomAI room={room} send={send} />}
          <InvitePanel room={room} />
        </div>
      </div>
    </>
  );
}

function Podium({ room }: { room: Room }) {
  const players = byRank(room.players);
  return (
    <section className="card pop grid gap-4" aria-labelledby="classement">
      <p className="eyebrow">Partie terminée</p>
      <h2 id="classement" className="celebrate-title text-3xl font-bold">
        {winnerText(room.players)}
      </h2>
      <ol className="grid gap-2">
        {players.map((p) => (
          <li
            key={p.user_id}
            className={`flex items-center gap-3 rounded-xl px-4 py-2.5 ${p.is_me ? "bg-[var(--soft)]" : ""}`}
          >
            <span className="w-8 text-center text-xl">{medal(p.rank)}</span>
            <span className="min-w-0 flex-1 truncate font-bold">
              {p.username}
              {p.is_me && " (toi)"}
            </span>
            {p.playing ? (
              <>
                <span className="text-sm text-zinc-500">
                  {p.correct}/{room.total}
                </span>
                <span className="font-display text-xl font-bold">{p.score}</span>
              </>
            ) : (
              <span className="text-sm text-zinc-500">à la prochaine partie</span>
            )}
          </li>
        ))}
      </ol>
      <div className="flex flex-wrap items-center gap-3">
        {room.xp !== null && <span className="tag tag-sun">+{room.xp} XP</span>}
        {room.quiz_id !== null && (
          <Link href={`/culture/partie/${room.quiz_id}`} className="btn btn-ghost btn-sm">
            Revoir les questions
          </Link>
        )}
        {room.writer && (
          <span className="text-sm text-zinc-500">
            L&apos;IA de {room.writer} a écrit des questions pour cette partie
          </span>
        )}
      </div>
    </section>
  );
}

// --- La partie en direct ---------------------------------------------------------------------

function Game({ room, deadline, send }: { room: Room; deadline: number | null; send: Send }) {
  const me = room.players.find((p) => p.is_me);
  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_260px] lg:items-start">
      <div className="grid gap-4">
        {me && !me.playing && (
          <p className="panel-ok" role="status">
            La partie a commencé sans toi : tu la regardes, et tu joueras à la prochaine.
          </p>
        )}
        {room.phase === "ready" || !room.question ? (
          <section className="card grid justify-items-center gap-3 py-12 text-center">
            <p className="text-xl font-bold">Prêts ?</p>
            <Countdown key="ready" deadline={deadline} total={room.phase_ms} big />
          </section>
        ) : (
          <Question
            key={room.question.id}
            room={room}
            question={room.question}
            deadline={deadline}
            canPlay={me?.playing ?? false}
            send={send}
          />
        )}
      </div>
      <Scores room={room} />
    </div>
  );
}

/** Temps restant : un nombre et une barre qui se vide. Remonté (`key`) à chaque phase. */
function Countdown({
  deadline,
  total,
  big = false,
}: {
  deadline: number | null;
  total: number | null;
  big?: boolean;
}) {
  // L'échéance de la première lecture fait foi : la barre ne saute pas à chaque relecture.
  const [end] = useState(deadline);
  const [left, setLeft] = useState(total ?? 0);
  useEffect(() => {
    if (end === null) return;
    const tick = () => setLeft(Math.max(0, end - performance.now()));
    const first = setTimeout(tick, 0);
    const timer = setInterval(tick, 200);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [end]);
  const seconds = Math.ceil(left / 1000);
  if (big)
    return (
      <p key={seconds} className="celebrate-title font-display text-7xl font-bold" role="timer">
        {seconds}
      </p>
    );
  const urgent = seconds <= 5;
  return (
    <div className="flex items-center gap-3" role="timer" aria-label={`${seconds} secondes restantes`}>
      <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-700">
        <div
          className={`h-full rounded-full transition-[width] duration-200 ease-linear ${urgent ? "bg-red-500" : "bg-amber-400"}`}
          style={{ width: `${total ? (100 * left) / total : 0}%` }}
        />
      </div>
      <span className={`w-8 text-right font-mono font-bold ${urgent ? "text-red-600" : ""}`}>{seconds}</span>
    </div>
  );
}

function Question({
  room,
  question: q,
  deadline,
  canPlay,
  send,
}: {
  room: Room;
  question: TriviaQuestion;
  deadline: number | null;
  canPlay: boolean;
  send: Send;
}) {
  // Choix cliqué, montré tout de suite ; oublié si le serveur le refuse. Les clics partent l'un
  // après l'autre : le dernier est toujours celui que le serveur garde.
  const [picked, setPicked] = useState<number | null>(null);
  const reveal = room.phase === "reveal";
  const choice = reveal ? q.choice : (picked ?? q.choice);
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const validated = room.players.some((p) => p.is_me && p.answered);
  const [validating, setValidating] = useState(false);
  const locked = reveal || validated || validating || !canPlay;
  const theme = THEME_INFO[q.theme];
  const waiting = room.players.filter((p) => p.playing && p.present && !p.answered).length;

  const answer = (i: number, validate: boolean) => {
    setPicked(i);
    if (validate) setValidating(true);
    queue.current = queue.current.then(() =>
      send(api.answerRoom(room.code, q.id, i, validate)).then((ok) => {
        if (!ok) setPicked(null);
        if (validate) setValidating(false);
      }),
    );
  };

  return (
    <>
      <section className="card grid gap-5">
        <div className="flex flex-wrap items-center gap-2 text-sm text-zinc-500">
          <span>
            Question {room.number} sur {room.total}
          </span>
          {theme && (
            <span className="tag">
              {theme.icon} {theme.label}
            </span>
          )}
          <span className="tag">{DIFFICULTY_LABELS[q.difficulty] ?? ""}</span>
          {q.human && <HumanTag />}
        </div>
        {!reveal && <Countdown key={room.number} deadline={deadline} total={room.phase_ms} />}
        <p className="font-display text-2xl leading-snug font-bold sm:text-3xl">{q.question}</p>
        <div className={`grid gap-3 ${q.kind === "vrai_faux" ? "grid-cols-2" : "sm:grid-cols-2"}`}>
          {q.order.map((i) => {
            let style = "border-zinc-300 enabled:hover:border-indigo-500 dark:border-zinc-700";
            if (reveal) {
              if (i === q.correct_index) style = "border-emerald-500 bg-emerald-50 dark:bg-emerald-950";
              else if (i === choice) style = "border-red-500 bg-red-50 dark:bg-red-950";
              else style = "border-zinc-200 opacity-60 dark:border-zinc-800";
            } else if (i === choice) style = "border-indigo-500 bg-indigo-50 dark:bg-indigo-950";
            else if (locked) style = "border-zinc-200 opacity-60 dark:border-zinc-800";
            const pickers = reveal ? room.players.filter((p) => p.last_choice === i) : [];
            return (
              <button
                key={i}
                type="button"
                disabled={locked}
                aria-pressed={choice === i}
                onClick={() => answer(i, false)}
                className={`grid content-start gap-1 rounded-2xl border-2 px-5 py-4 text-left text-lg font-bold transition ${style}`}
              >
                {q.choices[i]}
                {pickers.length > 0 && (
                  <span className="text-sm font-semibold text-zinc-600 dark:text-zinc-300">
                    {pickers.map((p) => (p.is_me ? "toi" : p.username)).join(", ")}
                  </span>
                )}
              </button>
            );
          })}
        </div>
        {!reveal && canPlay && !validated && (
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              className="btn btn-rust"
              disabled={choice === null || locked}
              onClick={() => choice !== null && answer(choice, true)}
            >
              Valider ma réponse
            </button>
            <p className="min-w-0 flex-1 basis-56 text-sm text-zinc-500">
              {choice === null
                ? "Choisis une réponse, puis valide-la."
                : "Tu peux encore changer. Sans validation, ton choix compte à la fin du temps, avec moins de points."}
            </p>
          </div>
        )}
        {!reveal && validated && (
          <p className="text-sm text-zinc-500" role="status">
            Réponse validée. {waiting > 0 && `On attend encore ${waiting} joueur${waiting > 1 ? "s" : ""}…`}
          </p>
        )}
      </section>
      {reveal && <Reveal room={room} question={q} canPlay={canPlay} send={send} deadline={deadline} />}
    </>
  );
}

function Reveal({
  room,
  question: q,
  canPlay,
  deadline,
  send,
}: {
  room: Room;
  question: TriviaQuestion;
  canPlay: boolean;
  deadline: number | null;
  send: Send;
}) {
  const points = room.players.find((p) => p.is_me)?.last_points ?? 0;
  const right = rightAnswerText(q);
  let title = `La bonne réponse : ${right}.`;
  if (q.correct) title = `Bonne réponse, +${points} : ${right}.`;
  else if (canPlay) title = `${q.choice === null ? "Temps écoulé" : "Raté"} : ${right}.`;
  return (
    <section className={`pop grid gap-3 ${q.correct || !canPlay ? "panel-ok" : "panel-ko"}`} role="status">
      <p className="text-lg font-bold">{title}</p>
      {q.explanation && <TriviaExplanation text={q.explanation} highlight={q.highlight} />}
      {room.phase_ms !== null ? (
        <Countdown key={`r${room.number}`} deadline={deadline} total={room.phase_ms} />
      ) : (
        !room.is_host && <p className="text-sm">{room.host} passe à la suite quand vous êtes prêts.</p>
      )}
      {room.is_host && (
        <button
          type="button"
          className="btn btn-sm w-fit"
          onClick={() => void send(api.nextInRoom(room.code, room.number))}
        >
          {room.number < room.total ? "Suivante →" : "Voir le classement"}
        </button>
      )}
    </section>
  );
}

/** Classement en direct ; pendant une question, qui a déjà répondu (pas s'il a juste). */
function Scores({ room }: { room: Room }) {
  return (
    <aside className="card grid content-start gap-2 p-4" aria-label="Classement">
      <p className="eyebrow">Classement</p>
      <ol className="grid gap-1">
        {byRank(room.players).map((p) => (
          <li
            key={p.user_id}
            className={`flex items-center gap-2 rounded-lg px-2 py-1.5 ${p.is_me ? "bg-[var(--soft)]" : ""} ${p.present ? "" : "opacity-50"}`}
          >
            <span className="w-7 text-center text-sm">{p.playing ? `${p.rank}.` : "👀"}</span>
            <span className="min-w-0 flex-1 truncate font-semibold">{p.username}</span>
            {room.phase === "question" && p.answered && (
              <span role="img" aria-label="a répondu">
                ✋
              </span>
            )}
            {p.last_points ? (
              <span className="pop text-sm font-bold text-emerald-700 dark:text-emerald-400">
                +{p.last_points}
              </span>
            ) : null}
            {p.playing && <span className="font-mono font-bold">{p.score}</span>}
          </li>
        ))}
      </ol>
    </aside>
  );
}
