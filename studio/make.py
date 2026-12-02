"""Make the whole video in one command: narrate, cards, check the cues, build.

    .venv/bin/python -m studio.make projects/<name>              # -> project.json "output"
    .venv/bin/python -m studio.make projects/<name> --styled     # the Remotion render (docs/STYLED.md)
    .venv/bin/python -m studio.make projects/<name> --force      # redo cards and the video even if unchanged

Each step runs only when its inputs changed since the last make:
    narrate  always runs, but speaks only phrases whose text, voice or settings changed (the take
             cache in narration/takes/), and loads no model when nothing did
    cards    when project.json, assets/ or shots/ changed (skipped if the project has no cards)
    build    when anything the video is made from changed, or the video is missing
What each step last saw is kept in work/make-state.json.
"""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from studio.config import STUDIO_ROOT, Project


def fingerprint(paths: list[Path]) -> str:
    """One hash over the names and bytes of these files and of every file under these folders."""
    digest = hashlib.sha256()
    for path in paths:
        files = sorted(p for p in path.rglob('*') if p.is_file()) if path.is_dir() else [path]
        for file in files:
            if file.exists() and not file.name.startswith('.'):
                name = file.relative_to(path.parent) if path.is_dir() else file.name
                digest.update(str(name).encode() + b'\0' + file.read_bytes() + b'\0')
    return digest.hexdigest()


class State:
    def __init__(self, project: Project, force: bool):
        self.path = project.work / 'make-state.json'
        self.force = force
        self.data = {} if force or not self.path.exists() else json.loads(self.path.read_text(encoding='utf-8'))

    def unchanged(self, step: str, key: str) -> bool:
        return not self.force and self.data.get(step) == key

    def done(self, step: str, key: str) -> None:
        self.data[step] = key
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=2), encoding='utf-8')


def video_inputs(project: Project, styled: bool) -> list[Path]:
    inputs = [project.root / 'project.json', project.cues, project.narration / 'timings.json',
              project.narration / 'captions.json', *sorted(project.narration.glob('scene-*.wav')),
              project.cards, project.shots, project.root / 'assets']
    if styled:  # scene titles come from pitch.md, and the render code itself can change
        inputs += [project.pitch, STUDIO_ROOT / 'styled' / 'src']
    else:
        inputs.append(STUDIO_ROOT / 'studio' / 'build.py')
    return inputs


def make(project: Project, styled: bool = False, out: Path | None = None, force: bool = False,
         fresh: bool = False) -> Path:
    from studio.build import Builder
    from studio.cards import has_cards, make_cards
    from studio.narrate import narrate

    state = State(project, force)
    print('== narrate')
    narrate(project, fresh=fresh)

    if has_cards(project):
        key = fingerprint([project.root / 'project.json', project.root / 'assets', project.shots,
                           STUDIO_ROOT / 'studio' / 'cards.py'])
        if state.unchanged('cards', key) and project.cards.exists():
            print('== cards: unchanged')
        else:
            print('== cards')
            make_cards(project)
            state.done('cards', key)

    print('== check cues')
    builder = Builder(project)
    cues = json.loads(project.cues.read_text(encoding='utf-8'))
    timings = json.loads((project.narration / 'timings.json').read_text(encoding='utf-8'))
    problems = builder.check(cues, {int(k): v for k, v in timings.items()})
    if problems:
        raise SystemExit('cue phrases not found in the narration (fix cues.json or pitch.md):\n  '
                         + '\n  '.join(problems))

    step = 'styled' if styled else 'build'
    target = out or (project.root / 'video-styled.mp4' if styled else project.output)
    key = fingerprint(video_inputs(project, styled)) + str(target)
    if state.unchanged(step, key) and target.exists():
        print(f'== {step}: unchanged, {target} is up to date')
        return target
    print(f'== {step}')
    if styled:
        subprocess.run(['node', str(STUDIO_ROOT / 'styled' / 'render.mjs'), str(project.root), '--out', str(target)],
                       check=True)
    else:
        builder.build(target)
    state.done(step, key)
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description='Narrate, draw cards and build the video, redoing only what changed.')
    parser.add_argument('project')
    parser.add_argument('--styled', action='store_true', help='render with Remotion (styled/) instead of ffmpeg')
    parser.add_argument('--out', help='output file (default: project.json output, or video-styled.mp4 with --styled)')
    parser.add_argument('--force', action='store_true', help='redo cards and the video even if nothing changed')
    parser.add_argument('--fresh', action='store_true', help='also speak every phrase again (ignore cached takes)')
    args = parser.parse_args()
    out = Path(args.out).expanduser().resolve() if args.out else None
    make(Project.load(args.project), args.styled, out, args.force or args.fresh, args.fresh)


if __name__ == '__main__':
    main()
