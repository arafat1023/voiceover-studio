// Turns the prepared project (public/project/, written by render.mjs) into a timeline. The timing
// rules mirror studio/build.py, so a cue lights up at the same moment in both renderers.
import timings from '../public/project/timings.json';
import cues from '../public/project/cues.json';
import metaJson from '../public/project/meta.json';

export const FPS = 30;
const SHOT_EARLY = 0.3;
const BOX_EARLY = 0.12;

export type Box = [number, number, number, number];
export type Word = {text: string; start: number; end: number};
export type Phrase = {text: string; start: number; end: number; words: Word[]};
export type BoxEvent = {box: Box; start: number; end: number};
export type Segment = {shot: string; start: number; end: number; boxes: BoxEvent[]};
export type Scene = {
	number: number;
	from: number; // seconds into the whole video
	seconds: number;
	audio: string;
	phrases: Phrase[]; // times relative to the scene start (lead included)
	segments: Segment[];
	chapter?: string;
};
export type Meta = {
	language: string;
	cards: Record<string, {heading: string; subtitle: string}>;
	credit: string | null;
	lead: number;
	tail: number;
	lastHold: number;
	crop: Box | null;
	kicker: string;
	chapters: boolean;
	durations: Record<string, number>;
	shots: Record<string, {file: string; w: number; h: number}>;
	chapterTitles: Record<string, string>;
};
export const META = metaJson as unknown as Meta;

type Cue = {at: string | null; shot?: string; box?: Box; clear?: boolean};
type RawPhrase = {text: string; start: number; end: number};

// Per-word times are estimated from character position inside each phrase, the same
// approximation build.py uses for highlight anchors.
const splitWords = (p: RawPhrase, offset: number): Word[] => {
	const words: Word[] = [];
	const re = /\S+/g;
	let m: RegExpExecArray | null;
	const len = Math.max(p.text.length, 1);
	const span = p.end - p.start;
	while ((m = re.exec(p.text))) {
		words.push({
			text: m[0],
			start: offset + p.start + (m.index / len) * span,
			end: offset + p.start + ((m.index + m[0].length) / len) * span,
		});
	}
	return words;
};

const anchorTime = (phrases: RawPhrase[], anchor: string, after: [number, number]): [number, [number, number]] => {
	const [startPhrase, startChar] = after;
	for (let i = startPhrase; i < phrases.length; i++) {
		const pos = phrases[i].text.indexOf(anchor, i === startPhrase ? startChar : 0);
		if (pos >= 0) {
			const p = phrases[i];
			return [p.start + (pos / Math.max(p.text.length, 1)) * (p.end - p.start), [i, pos + 1]];
		}
	}
	throw new Error(`cue phrase not found in narration: ${anchor}`);
};

const buildScenes = (): Scene[] => {
	const {lead, tail, lastHold} = META;
	const numbers = Object.keys(timings).map(Number).sort((a, b) => a - b);
	const last = numbers[numbers.length - 1];
	let cursor = 0;
	return numbers.map((n) => {
		const raw = (timings as Record<string, RawPhrase[]>)[n];
		const seconds = lead + META.durations[n] + tail + (n === last ? lastHold : 0);
		const sceneCues = (cues as unknown as Record<string, Cue[]>)[n] ?? [];

		let after: [number, number] = [0, 0];
		const timed = sceneCues.map((c) => {
			if (c.at === null) return {...c, time: 0};
			const [t, next] = anchorTime(raw, c.at, after);
			after = next;
			return {...c, time: lead + t};
		});

		const segments: Segment[] = [];
		for (const c of timed) {
			if (c.shot) {
				const start = c.at === null ? 0 : Math.max(c.time - SHOT_EARLY, 0);
				if (segments.length) segments[segments.length - 1].end = start;
				segments.push({shot: c.shot, start, end: seconds, boxes: []});
			}
			const seg = segments[segments.length - 1];
			if (!seg) continue;
			const boxStart = Math.max(c.time - BOX_EARLY, seg.start);
			const open = seg.boxes[seg.boxes.length - 1];
			if ((c.box || c.clear) && open && open.end === Infinity) open.end = boxStart;
			if (c.box) seg.boxes.push({box: c.box, start: boxStart, end: Infinity});
		}
		for (const seg of segments) for (const b of seg.boxes) if (b.end === Infinity) b.end = seg.end;

		// A chapter chip on screen scenes only: cards already carry their own heading.
		const firstShot = segments[0]?.shot ?? '';
		const chapter = META.chapters && !firstShot.startsWith('card/') ? META.chapterTitles[n] : undefined;

		const scene: Scene = {
			number: n,
			from: cursor,
			seconds,
			audio: `project/scene-${String(n).padStart(2, '0')}.wav`,
			phrases: raw.map((p) => ({text: p.text, start: lead + p.start, end: lead + p.end, words: splitWords(p, lead)})),
			segments,
			chapter,
		};
		cursor += seconds;
		return scene;
	});
};

export const SCENES = buildScenes();
export const f = (sec: number) => Math.round(sec * FPS);
export const TOTAL_FRAMES = SCENES.reduce((s, x) => s + f(x.seconds), 0);
