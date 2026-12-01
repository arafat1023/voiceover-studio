#!/usr/bin/env node
// Styled render of a narrated demo project.
//
//   node styled/render.mjs projects/<name>                 -> projects/<name>/video-styled.mp4
//   node styled/render.mjs projects/<name> --out demo.mp4
//   node styled/render.mjs projects/<name> --frames 300-420  (preview a range)
//   node styled/render.mjs projects/<name> --still 450      (one PNG frame)
//   node styled/render.mjs projects/<name> --prepare-only    (then: cd styled && pnpm studio)
//
// It reads the same files as studio.build: project.json, pitch.md, cues.json, narration/ (from
// studio.narrate), shots/ and cards/ (only process-map and other non-title cards are used; the
// title and closing cards are drawn here). Run studio.narrate first.
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..');
const PUB = path.join(HERE, 'public', 'project');

const args = process.argv.slice(2);
const flag = (name) => {
	const i = args.indexOf(name);
	return i >= 0 ? args[i + 1] : undefined;
};
const projectArg = args.find((a, i) => !a.startsWith('--') && !['--out', '--frames', '--still'].includes(args[i - 1]));
if (!projectArg) {
	console.error('usage: node styled/render.mjs projects/<name> [--out file.mp4] [--frames a-b] [--still N] [--prepare-only]');
	process.exit(2);
}
const project = path.resolve(process.cwd(), projectArg);
const read = (p) => JSON.parse(fs.readFileSync(p, 'utf8'));
const cfg = read(path.join(project, 'project.json'));

const probe = (file, entries) =>
	execFileSync('ffprobe', ['-v', 'error', '-show_entries', entries, '-of', 'csv=p=0', file], {encoding: 'utf8'}).trim();

// ----- copy inputs into public/project ---------------------------------------------------------
fs.rmSync(PUB, {recursive: true, force: true});
fs.mkdirSync(PUB, {recursive: true});

const narration = path.join(project, 'narration');
const timingsFile = path.join(narration, 'timings.json');
if (!fs.existsSync(timingsFile)) {
	console.error(`${timingsFile} is missing: run studio.narrate first`);
	process.exit(1);
}
const timings = read(timingsFile);
const durations = {};
for (const n of Object.keys(timings)) {
	const wav = path.join(narration, `scene-${String(n).padStart(2, '0')}.wav`);
	fs.copyFileSync(wav, path.join(PUB, path.basename(wav)));
	durations[n] = Number(probe(wav, 'format=duration'));
}

const shots = {};
const addImages = (dir, prefix) => {
	if (!fs.existsSync(dir)) return;
	for (const file of fs.readdirSync(dir)) {
		const ext = path.extname(file).toLowerCase();
		if (!['.png', '.jpg', '.jpeg'].includes(ext)) continue;
		const name = prefix + path.basename(file, path.extname(file));
		const dest = `${prefix.replace('/', '-')}${file}`;
		fs.copyFileSync(path.join(dir, file), path.join(PUB, dest));
		const [w, h] = probe(path.join(dir, file), 'stream=width,height').split(',').map(Number);
		shots[name] = {file: dest, w, h};
	}
};
addImages(path.join(project, 'shots'), '');
addImages(path.join(project, 'cards'), 'card/');

// Chapter labels come from the pitch's "### Scene N: Title" headings.
const chapters = {};
const pitch = path.join(project, cfg.pitch ?? 'pitch.md');
if (fs.existsSync(pitch)) {
	for (const m of fs.readFileSync(pitch, 'utf8').matchAll(/^###\s*Scene\s+(\d+)\s*:\s*(.+?)\s*$/gm)) chapters[m[1]] = m[2];
}

const video = cfg.video ?? {};
const styled = cfg.styled ?? {};
fs.writeFileSync(path.join(PUB, 'timings.json'), JSON.stringify(timings));
fs.copyFileSync(path.join(project, cfg.cues ?? 'cues.json'), path.join(PUB, 'cues.json'));
fs.writeFileSync(
	path.join(PUB, 'meta.json'),
	JSON.stringify(
		{
			language: cfg.language ?? 'bn',
			cards: cfg.cards ?? {},
			credit: cfg.credit ?? null,
			lead: video.lead ?? 0.5,
			tail: video.tail ?? 0.9,
			lastHold: video.last_hold ?? 1.5,
			crop: styled.crop ?? null,
			kicker: styled.kicker ?? (cfg.language === 'en' ? 'Product demo' : 'প্রোডাক্ট ডেমো'),
			chapters: styled.chapters ?? true,
			durations,
			shots,
			chapterTitles: chapters,
		},
		null,
		1,
	),
);
console.log(`prepared ${Object.keys(timings).length} scenes, ${Object.keys(shots).length} images from ${path.relative(ROOT, project)}`);
if (args.includes('--prepare-only')) process.exit(0);

// ----- render ----------------------------------------------------------------------------------
const remotion = path.join(HERE, 'node_modules', '.bin', 'remotion');
if (!fs.existsSync(remotion)) {
	console.error('Remotion is not installed: cd styled && pnpm install');
	process.exit(1);
}
const still = flag('--still');
const out = path.resolve(
	process.cwd(),
	flag('--out') ?? path.join(project, still ? `styled-frame-${still}.png` : 'video-styled.mp4'),
);
const cmd = still
	? ['still', 'DemoSaaS', out, `--frame=${still}`]
	: ['render', 'DemoSaaS', out, ...(flag('--frames') ? [`--frames=${flag('--frames')}`] : [])];
execFileSync(remotion, [...cmd, '--log=error'], {cwd: HERE, stdio: 'inherit'});
console.log(`wrote ${path.relative(process.cwd(), out)}`);
