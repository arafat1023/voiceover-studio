// Style 1: "Clean SaaS". Same inputs as voiceover-studio's ffmpeg build, rendered with motion:
// floating window stage, camera that eases onto each highlight, spotlight highlights,
// word-by-word captions, kinetic title and closing cards, chapter chips and a progress bar.
import React from 'react';
import {
	AbsoluteFill,
	Audio,
	Img,
	Sequence,
	interpolate,
	spring,
	staticFile,
	useCurrentFrame,
	useVideoConfig,
	Easing,
} from 'remotion';
import {loadFont} from '@remotion/google-fonts/Inter';
import {loadFont as loadMono} from '@remotion/google-fonts/JetBrainsMono';
import {loadFont as loadHind} from '@remotion/google-fonts/HindSiliguri';
import {FPS, META, SCENES, f, type Scene, type Segment, type Phrase, type Box} from './timeline';

const {fontFamily: inter} = loadFont('normal', {weights: ['400', '500', '600', '700', '800', '900'], subsets: ['latin']});
const {fontFamily: mono} = loadMono('normal', {weights: ['500', '700'], subsets: ['latin']});
const BANGLA = META.language === 'bn';
const hind = BANGLA ? loadHind('normal', {weights: ['500', '600', '700'], subsets: ['bengali', 'latin']}).fontFamily : '';
const fontFamily = BANGLA ? `${hind}, ${inter}` : inter;
// Per-letter animation breaks Bangla conjuncts and shaping, so non-ASCII text animates per word.
const isAscii = (text: string) => /^[\x00-\x7F]*$/.test(text);

const C = {
	bg0: '#060b18',
	bg1: '#0b1630',
	accent: '#7c9cff',
	accent2: '#4fe3c1',
	warm: '#ff8a5b',
	text: '#f4f7ff',
	muted: 'rgba(214,224,255,0.45)',
};
const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
const W = 1920;
const H = 1080;

// ----- background ------------------------------------------------------------------------------
const Backdrop: React.FC = () => {
	const frame = useCurrentFrame();
	const blob = (x: number, y: number, color: string, speed: number, size: number, phase = 0) => (
		<div
			style={{
				position: 'absolute',
				left: x + Math.sin(frame / speed + phase) * 160,
				top: y + Math.cos(frame / (speed * 1.4) + phase) * 110,
				width: size,
				height: size,
				borderRadius: '50%',
				background: color,
				filter: 'blur(160px)',
				opacity: 0.55,
			}}
		/>
	);
	return (
		<AbsoluteFill style={{background: `radial-gradient(120% 90% at 50% 0%, ${C.bg1} 0%, ${C.bg0} 70%)`, overflow: 'hidden'}}>
			{blob(-200, -250, '#3b4bd8', 90, 900)}
			{blob(1250, 450, '#0fa39a', 110, 800, 2)}
			{blob(600, 700, '#6d3bd8', 130, 700, 4)}
			<AbsoluteFill
				style={{
					backgroundImage:
						'linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px)',
					backgroundSize: '64px 64px',
					maskImage: 'radial-gradient(70% 60% at 50% 40%, black, transparent)',
					WebkitMaskImage: 'radial-gradient(70% 60% at 50% 40%, black, transparent)',
				}}
			/>
		</AbsoluteFill>
	);
};

// ----- scene in/out ----------------------------------------------------------------------------
const SceneShell: React.FC<{frames: number; children: React.ReactNode}> = ({frames, children}) => {
	const frame = useCurrentFrame();
	const {fps} = useVideoConfig();
	const enter = spring({frame, fps, config: {damping: 200}, durationInFrames: 18});
	const exit = interpolate(frame, [frames - 9, frames], [0, 1], clamp);
	const blur = (1 - enter) * 14 + exit * 14;
	return (
		<AbsoluteFill
			style={{
				opacity: Math.min(enter, 1 - exit),
				transform: `scale(${0.965 + enter * 0.035 + exit * 0.04})`,
				filter: `blur(${blur}px)`,
			}}
		>
			{children}
		</AbsoluteFill>
	);
};

// ----- kinetic cards ---------------------------------------------------------------------------
const Rise: React.FC<{delay: number; children: React.ReactNode; style?: React.CSSProperties}> = ({delay, children, style}) => {
	const frame = useCurrentFrame();
	const {fps} = useVideoConfig();
	const p = spring({frame: frame - delay, fps, config: {damping: 18, mass: 0.7}});
	return (
		<span
			style={{
				display: 'inline-block',
				opacity: interpolate(p, [0, 1], [0, 1], clamp),
				transform: `translateY(${(1 - p) * 60}px)`,
				filter: `blur(${(1 - p) * 10}px)`,
				...style,
			}}
		>
			{children}
		</span>
	);
};

const TitleCard: React.FC<{heading: string; subtitle: string; kicker: string}> = ({heading, subtitle, kicker}) => {
	const frame = useCurrentFrame();
	const {fps} = useVideoConfig();
	const words = subtitle.split(' ');
	const line = spring({frame: frame - 14, fps, config: {damping: 200}, durationInFrames: 30});
	const shimmer = interpolate(frame, [0, 120], [-30, 130]);
	return (
		<AbsoluteFill style={{alignItems: 'center', justifyContent: 'center', fontFamily, color: C.text, padding: 160}}>
			<Rise delay={0}>
				<div
					style={{
						fontSize: 26,
						fontWeight: 600,
						letterSpacing: isAscii(kicker) ? 4 : 0,
						textTransform: isAscii(kicker) ? 'uppercase' : 'none',
						color: C.accent2,
						padding: '10px 22px',
						borderRadius: 999,
						border: `1px solid rgba(79,227,193,0.35)`,
						background: 'rgba(79,227,193,0.08)',
					}}
				>
					{kicker}
				</div>
			</Rise>
			<div style={{height: 36}} />
			<div style={{fontSize: 150, fontWeight: 900, letterSpacing: isAscii(heading) ? -6 : 0, lineHeight: 1.15, textAlign: 'center'}}>
				{(isAscii(heading) ? heading.split('') : heading.split(' ').map((w, i, a) => (i < a.length - 1 ? `${w}\u00a0` : w))).map((ch, i) => (
					<Rise key={i} delay={4 + i * (isAscii(heading) ? 1.4 : 5)}>
						<span
							style={{
								backgroundImage: `linear-gradient(100deg, #ffffff 0%, #ffffff ${shimmer - 20}%, ${C.accent} ${shimmer}%, #ffffff ${shimmer + 20}%, #ffffff 100%)`,
								backgroundSize: `${heading.length * 100}% 100%`,
								backgroundPosition: `${(i / Math.max(heading.length - 1, 1)) * 100}% 0`,
								WebkitBackgroundClip: 'text',
								color: 'transparent',
							}}
						>
							{ch}
						</span>
					</Rise>
				))}
			</div>
			<div
				style={{
					width: 420 * line,
					height: 5,
					borderRadius: 4,
					margin: '40px 0 36px',
					background: `linear-gradient(90deg, ${C.accent}, ${C.accent2})`,
					boxShadow: `0 0 30px ${C.accent}`,
				}}
			/>
			<div style={{fontSize: 46, fontWeight: 500, color: 'rgba(230,236,255,0.82)', textAlign: 'center', maxWidth: 1300, lineHeight: 1.3}}>
				{words.map((w, i) => (
					<Rise key={i} delay={22 + i * 2.2}>
						<span style={{marginRight: 14}}>{w}</span>
					</Rise>
				))}
			</div>
		</AbsoluteFill>
	);
};

const ClosingCard: React.FC<{heading: string; subtitle: string; credit: string | null}> = ({heading, subtitle, credit}) => {
	const frame = useCurrentFrame();
	const {fps} = useVideoConfig();
	const pill = spring({frame: frame - 20, fps, config: {damping: 14}});
	const glow = 0.5 + Math.sin(frame / 10) * 0.25;
	return (
		<AbsoluteFill style={{alignItems: 'center', justifyContent: 'center', fontFamily, color: C.text}}>
			<div style={{fontSize: 120, fontWeight: 900, letterSpacing: -4, textAlign: 'center'}}>
				{heading.split(' ').map((w, i) => (
					<Rise key={i} delay={i * 4}>
						<span style={{marginRight: 30}}>{w}</span>
					</Rise>
				))}
			</div>
			<div
				style={{
					marginTop: 56,
					transform: `scale(${pill})`,
					opacity: pill,
					fontFamily: mono,
					fontSize: 40,
					fontWeight: 700,
					padding: '24px 44px',
					borderRadius: 999,
					color: '#0a1020',
					background: `linear-gradient(90deg, ${C.accent}, ${C.accent2})`,
					boxShadow: `0 20px 80px rgba(124,156,255,${glow})`,
				}}
			>
				{subtitle}
			</div>
			{credit ? <div style={{marginTop: 34, fontSize: 24, color: 'rgba(214,224,255,0.55)', opacity: pill}}>{credit}</div> : null}
		</AbsoluteFill>
	);
};

// ----- screenshot stage with camera and highlights ---------------------------------------------
// The stage is the area a screenshot occupies; it depends on each shot's size and the crop.
const MAX_W = 1600;
const MAX_H = 790;
const TOP = 104;
type Geo = {crop: Box; srcW: number; srcH: number; scale: number; w: number; h: number; x: number; y: number};
const geometry = (shot: string): Geo => {
	const info = META.shots[shot];
	const srcW = info?.w ?? 1920;
	const srcH = info?.h ?? 1080;
	const crop: Box = META.crop ?? [0, 0, srcW, srcH];
	const scale = Math.min(MAX_W / crop[2], MAX_H / crop[3]);
	const w = crop[2] * scale;
	const h = crop[3] * scale;
	return {crop, srcW, srcH, scale, w, h, x: (W - w) / 2, y: TOP + (MAX_H - h) / 2};
};
const toStage = (g: Geo, box: Box) => [(box[0] - g.crop[0]) * g.scale, (box[1] - g.crop[1]) * g.scale, box[2] * g.scale, box[3] * g.scale];

type Cam = {z: number; px: number; py: number};

const camFor = (g: Geo, box: Box): Cam => {
	const [x, y, w, h] = toStage(g, box);
	const z = Math.max(1, Math.min(1.42, (g.w * 0.86) / w, (g.h * 0.62) / h));
	return {z, px: x + w / 2, py: y + h / 2};
};

const useCamera = (g: Geo, seg: Segment, localSec: number): Cam => {
	const {fps} = useVideoConfig();
	const rest: Cam = {z: 1, px: g.w / 2, py: g.h / 2};
	const keys: {t: number; cam: Cam}[] = [{t: 0, cam: rest}];
	for (const b of seg.boxes) {
		keys.push({t: b.start - seg.start, cam: camFor(g, b.box)});
		const next = seg.boxes.find((o) => o.start === b.end);
		if (!next && b.end < seg.end - 0.05) keys.push({t: b.end - seg.start, cam: rest});
	}
	let cam = rest;
	for (let i = 1; i < keys.length; i++) {
		const k = keys[i];
		if (localSec < k.t) break;
		const p = spring({frame: (localSec - k.t) * fps, fps, config: {damping: 200, mass: 1.2}, durationInFrames: 34});
		cam = {z: cam.z + (k.cam.z - cam.z) * p, px: cam.px + (k.cam.px - cam.px) * p, py: cam.py + (k.cam.py - cam.py) * p};
	}
	return cam;
};

const Highlight: React.FC<{g: Geo; box: Box; localIn: number; localOut: number; t: number}> = ({g, box, localIn, localOut, t}) => {
	const {fps} = useVideoConfig();
	const p = spring({frame: (t - localIn) * fps, fps, config: {damping: 16, mass: 0.6}});
	const out = interpolate(t, [localOut - 0.2, localOut], [1, 0], clamp);
	const o = Math.min(interpolate(p, [0, 0.6], [0, 1], clamp), out);
	const pad = 10;
	const [x, y, w, h] = toStage(g, box);
	const sweep = interpolate(t - localIn, [0.15, 0.85], [-30, 130], {...clamp, easing: Easing.inOut(Easing.cubic)});
	return (
		<>
			<div
				style={{
					position: 'absolute',
					left: x - pad,
					top: y - pad,
					width: w + pad * 2,
					height: h + pad * 2,
					borderRadius: 16,
					boxShadow: `0 0 0 3000px rgba(4,8,20,${0.5 * o})`,
				}}
			/>
			<div
				style={{
					position: 'absolute',
					left: x - pad,
					top: y - pad,
					width: w + pad * 2,
					height: h + pad * 2,
					borderRadius: 16,
					opacity: o,
					transform: `scale(${1.06 - 0.06 * p})`,
					border: `3px solid ${C.accent}`,
					boxShadow: `0 0 0 1px rgba(255,255,255,0.15) inset, 0 0 40px rgba(124,156,255,0.55), 0 0 120px rgba(124,156,255,0.25)`,
					background: `linear-gradient(105deg, transparent ${sweep - 12}%, rgba(255,255,255,0.10) ${sweep}%, transparent ${sweep + 12}%)`,
				}}
			/>
		</>
	);
};

const ShotStage: React.FC<{seg: Segment}> = ({seg}) => {
	const frame = useCurrentFrame();
	const t = frame / FPS; // seconds since this segment started
	const g = geometry(seg.shot);
	const cam = useCamera(g, seg, t);
	const z = cam.z * (1 + t * 0.004);
	// Keep the camera's focus point (stage-local px,py) pinned to the stage centre on screen.
	const X = g.w / 2 - cam.px * z;
	const Y = g.h / 2 - cam.py * z;
	const file = META.shots[seg.shot]?.file ?? `${seg.shot}.png`;
	return (
		<AbsoluteFill>
			<div
				style={{
					position: 'absolute',
					left: g.x,
					top: g.y,
					width: g.w,
					height: g.h,
					transformOrigin: '0 0',
					transform: `translate(${X}px, ${Y}px) scale(${z})`,
				}}
			>
				<div
					style={{
						position: 'absolute',
						inset: 0,
						borderRadius: 18,
						overflow: 'hidden',
						boxShadow: '0 50px 120px rgba(0,0,0,0.55), 0 0 0 1px rgba(255,255,255,0.08)',
					}}
				>
					<Img
						src={staticFile(`project/${file}`)}
						style={{position: 'absolute', left: -g.crop[0] * g.scale, top: -g.crop[1] * g.scale, width: g.srcW * g.scale, height: g.srcH * g.scale}}
					/>
				</div>
				{seg.boxes.map((b, i) => (
					<Highlight key={i} g={g} box={b.box} localIn={b.start - seg.start} localOut={b.end - seg.start} t={t} />
				))}
			</div>
		</AbsoluteFill>
	);
};

// Any other card from studio.cards (process maps and the like), shown full frame.
const ImageCard: React.FC<{shot: string}> = ({shot}) => {
	const file = META.shots[shot]?.file;
	if (!file) throw new Error(`card not found: ${shot} (run studio.cards)`);
	return <Img src={staticFile(`project/${file}`)} style={{width: W, height: H, objectFit: 'contain'}} />;
};

// ----- captions --------------------------------------------------------------------------------
const MAX_WORDS = 6;
const Captions: React.FC<{phrases: Phrase[]}> = ({phrases}) => {
	const frame = useCurrentFrame();
	const t = frame / FPS;
	const chunks = phrases.flatMap((p) => {
		const out = [];
		const n = Math.ceil(p.words.length / MAX_WORDS);
		const size = Math.ceil(p.words.length / n);
		for (let i = 0; i < p.words.length; i += size) out.push(p.words.slice(i, i + size));
		return out;
	});
	const idx = chunks.findIndex((c, i) => t >= c[0].start - 0.05 && t < (chunks[i + 1]?.[0].start ?? c[c.length - 1].end + 0.6));
	if (idx < 0) return null;
	const chunk = chunks[idx];
	const enter = interpolate(t, [chunk[0].start - 0.05, chunk[0].start + 0.15], [0, 1], clamp);
	return (
		<AbsoluteFill style={{justifyContent: 'flex-end', alignItems: 'center', paddingBottom: 46}}>
			<div
				style={{
					fontFamily,
					fontSize: 44,
					fontWeight: 700,
					letterSpacing: -0.5,
					padding: '16px 30px',
					borderRadius: 20,
					background: 'rgba(8,12,28,0.72)',
					border: '1px solid rgba(255,255,255,0.08)',
					backdropFilter: 'blur(12px)',
					boxShadow: '0 20px 60px rgba(0,0,0,0.4)',
					opacity: enter,
					transform: `translateY(${(1 - enter) * 18}px)`,
				}}
			>
				{chunk.map((w, i) => {
					const active = t >= w.start && t < w.end + 0.05;
					const spoken = t >= w.end;
					const pop = interpolate(t, [w.start, w.start + 0.12], [0, 1], clamp);
					return (
						<span
							key={i}
							style={{
								display: 'inline-block',
								marginRight: i === chunk.length - 1 ? 0 : 14,
								color: active ? C.accent2 : spoken ? C.text : C.muted,
								transform: `translateY(${active ? -3 * pop : 0}px) scale(${active ? 1 + 0.06 * pop : 1})`,
								textShadow: active ? `0 0 24px rgba(79,227,193,0.6)` : 'none',
							}}
						>
							{w.text}
						</span>
					);
				})}
			</div>
		</AbsoluteFill>
	);
};

// ----- chrome: chapter chip and progress -------------------------------------------------------
const Chapter: React.FC<{label: string; step: number}> = ({label, step}) => {
	const frame = useCurrentFrame();
	const {fps} = useVideoConfig();
	const p = spring({frame: frame - 6, fps, config: {damping: 18}});
	return (
		<div
			style={{
				position: 'absolute',
				left: 160,
				top: 30,
				display: 'flex',
				alignItems: 'center',
				gap: 14,
				fontFamily,
				opacity: p,
				transform: `translateX(${(1 - p) * -40}px)`,
			}}
		>
			<div
				style={{
					fontFamily: mono,
					fontSize: 20,
					fontWeight: 700,
					color: '#0a1020',
					background: C.accent2,
					borderRadius: 8,
					padding: '4px 10px',
				}}
			>
				{String(step).padStart(2, '0')}
			</div>
			<div style={{fontSize: 28, fontWeight: 700, color: C.text, letterSpacing: -0.3}}>{label}</div>
		</div>
	);
};

const Progress: React.FC = () => {
	const frame = useCurrentFrame();
	const {durationInFrames} = useVideoConfig();
	return (
		<div style={{position: 'absolute', left: 0, top: 0, height: 4, width: (frame / durationInFrames) * W, background: `linear-gradient(90deg, ${C.accent}, ${C.accent2})`}} />
	);
};

// ----- composition -----------------------------------------------------------------------------
const SceneView: React.FC<{scene: Scene; step: number}> = ({scene, step}) => {
	const frames = f(scene.seconds);
	const cards = META.cards;
	return (
		<SceneShell frames={frames}>
			{scene.segments.map((seg, i) => {
				const from = f(seg.start);
				const dur = Math.max(f(seg.end) - from, 1);
				let body: React.ReactNode;
				if (seg.shot === 'card/title' && cards.title) body = <TitleCard {...cards.title} kicker={META.kicker} />;
				else if (seg.shot === 'card/closing' && cards.closing) body = <ClosingCard {...cards.closing} credit={META.credit} />;
				else if (seg.shot.startsWith('card/')) body = <ImageCard shot={seg.shot} />;
				else body = <ShotStage seg={seg} />;
				return (
					<Sequence key={i} from={from} durationInFrames={dur} layout="none">
						<AbsoluteFill>{body}</AbsoluteFill>
					</Sequence>
				);
			})}
			{scene.chapter ? <Chapter label={scene.chapter} step={step} /> : null}
			<Captions phrases={scene.phrases} />
		</SceneShell>
	);
};

export const DemoSaaS: React.FC = () => {
	let step = 0;
	let from = 0; // whole frames, so scene boundaries never drift from the composition length
	return (
		<AbsoluteFill style={{background: C.bg0}}>
			<Backdrop />
			{SCENES.map((s) => {
				if (s.chapter) step += 1;
				const start = from;
				from += f(s.seconds);
				return (
					<Sequence key={s.number} from={start} durationInFrames={f(s.seconds)}>
						<Audio src={staticFile(s.audio)} />
						<SceneView scene={s} step={step} />
					</Sequence>
				);
			})}
			<Progress />
		</AbsoluteFill>
	);
};

