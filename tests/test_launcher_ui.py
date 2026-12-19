"""Exercise the real SDL launcher renderer without a desktop session."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('renderer', type=Path)
parser.add_argument('--font', type=Path, default=ROOT/'game/modern-ui/Book.ttf')
parser.add_argument('--background', type=Path, default=ROOT/'tools/launcher/assets/background.png')
args = parser.parse_args()
with tempfile.TemporaryDirectory(prefix='renaissance-ui-test-') as directory:
    state = Path(directory)/'state.txt'
    for language, offer, status, play, auto in (
        ('fr', 0, 'Téléchargement de v2.0.2 · 64 %', 'Jouer sans mise à jour', 'Lancer le jeu automatiquement'),
        ('en', 0, 'Downloading v2.0.2 · 64%', 'Play without updating', 'Launch the game automatically'),
        ('fr', 20, 'Installation facultative : choisissez une option.', 'Continuer sans installer', 'Installer'),
        ('es', 21, 'Instalación opcional. Elige una opción.', 'Continuar sin instalar', 'Instalar'),
        ('en', 23, 'Optional installation: choose an option.', 'Continue without installing', 'Install'),
    ):
        locale = {'en': 0, 'fr': 1, 'es': 2}[language]
        state.write_text(f'64 true true true {offer} 0 0 0 {locale}\n'+status+'\nVersion: 2.0.1\nRELEASE NOTES · v2.0.2\n'+play+'\n'+auto+'\n'
                         + ('Portraits personnalisés, compétences et antécédents. A long release note wraps across the panel.\n'*25), encoding='utf-8')
        subprocess.run([str(args.renderer.resolve()), str(state), str(args.background.resolve()),
                        str(args.font.resolve()), '--check-render'], check=True,
                       env=dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_VIDEO_DRIVER='dummy', SDL_RENDER_DRIVER='software'))
        print('PASS:', language, 'launcher rendering')
    for language, action in enumerate(("Install", "Installer", "Actualizar")):
        state.write_text(f'100 false true true 0 2 0 0 {language}\nReady\nVersion 2.5.0\n{action}\nPlay\nLaunch automatically\n'
                         '3 / 3    Español    ·    Activo: es (auto)\nInstalado 1.0.0 · Disponible 1.1.0\n'
                         'Para importar, coloca el ZIP en modern-ui/language-packs/', encoding='utf-8')
        subprocess.run([str(args.renderer.resolve()), str(state), str(args.background.resolve()),
                        str(args.font.resolve()), '--check-render'], check=True,
                       env=dict(os.environ, SDL_VIDEO_DRIVER='dummy', SDL_RENDER_DRIVER='software'))
    for language, label, status in (
        (0, 'Email for replies (optional)', '10–2000 characters. Message and version sent to the developer.'),
        (1, 'E-mail pour la réponse (facultatif)', '10–2000 caractères. Message et version envoyés au développeur.'),
        (2, 'Correo para respuestas (opcional)', 'De 10 a 2000 caracteres. Se enviarán el mensaje y la versión al desarrollador.'),
        (0, 'Пошта для відповіді (необов’язково)', 'Введіть дійсну адресу електронної пошти або залиште поле порожнім.'),
    ):
        state.write_text(f'100 false true true 0 1 1 0 {language}\nReady\nVersion: 2.2.0\nFeedbacks\nPlay\nLaunch automatically\n'
                         f'{status}\n{label}', encoding='utf-8')
        output = subprocess.check_output(
            [str(args.renderer.resolve()), str(state), str(args.background.resolve()),
             str(args.font.resolve()), '--check-feedback'],
            env=dict(os.environ, SDL_VIDEO_DRIVER='dummy', SDL_RENDER_DRIVER='software'),
            text=True,
        )
        message = 'feedback:' + 'Test: café\nLine two'.encode().hex()
        assert output.splitlines()[:-1] == [message, message + ':' + b'me+test@example.org'.hex()], output
        print('PASS: optional email, keyboard and pointer input, held submit', label)
    def glyph_frame(label):
        # Exercise button centering, status centering and word wrapping in notes.
        state.write_text(f'100 false true true 0 0 0 0 0\n{label}\nVersion 2.5.0\nNotes\n{label}\nAutomatic\n{label} {label}\n', encoding='utf-8')
        output = subprocess.check_output(
            [str(args.renderer.resolve()), str(state), str(args.background.resolve()),
             str(args.font.resolve()), '--check-render'],
            env=dict(os.environ, SDL_VIDEO_DRIVER='dummy', SDL_RENDER_DRIVER='software'),
            text=True,
        )
        pixels, advance = output.strip().rsplit(', status width ', 1)
        return pixels, float(advance)

    fallback = glyph_frame('?')
    for letter in 'ČčĎďĚěŇňŘřŠšŤťŮůŽžĄąĆćĘęŁłŃńŚśŹźŻżſ':
        assert glyph_frame(letter)[0] != fallback[0], f'{letter} rendered as the fallback glyph'
    assert glyph_frame('ƀ') == fallback  # The first code point beyond Latin Extended-A.
    for word, missing in (('Čeština', '?e?tina'), ('Łódź', '?ód?')):
        frame, width = glyph_frame(word)
        missing_frame, missing_width = glyph_frame(missing)
        assert frame != missing_frame, (word, 'paint')
        assert width != missing_width, (word, 'measure')

    picker_state = state.with_suffix('.txt.language')

    def language_caption_frame(label):
        state.write_text('100 false true true 0 0 0 0 0\nReady\nVersion 2.6.2\nNews\nPlay\nAutomatic\nNotes',
                         encoding='utf-8')
        picker_state.write_text(f'1 0\nGame language: {label}\n\nCancel', encoding='utf-8')
        return subprocess.check_output(
            [str(args.renderer.resolve()), str(state), str(args.background.resolve()),
             str(args.font.resolve()), '--check-render'],
            env=dict(os.environ, SDL_VIDEO_DRIVER='dummy', SDL_RENDER_DRIVER='software'),
        )

    for label, missing in (('Čeština', '?e?tina'), ('Łódź', '?ód?')):
        assert language_caption_frame(label) != language_caption_frame(missing), label
    picker_state.unlink()
    print('PASS: Czech/Polish Latin Extended-A measures and paints in the Game language caption')

    for letter in 'ЯяЁёҐґЄєІіЇї':
        assert glyph_frame(letter)[0] != fallback[0], f'{letter} rendered as the fallback glyph'
    assert glyph_frame('🐈') == fallback
    for word in ('Русский', 'Українська'):
        frame, width = glyph_frame(word)
        missing_frame, missing_width = glyph_frame('?' * len(word))
        assert frame != missing_frame, (word, 'paint')
        assert width != missing_width, (word, 'measure')
    print('PASS: Russian and Ukrainian glyphs measure and paint, and unsupported text falls back')
    state.write_text(
        '100 false true true 0 3 0 0 0\nReady\nVersion 2.5.2\nChoose game language\nPlay\nLaunch automatically\n'
        'pick:local:auto\tAutomatic\npick:local:off\tDisabled\npick:download:ru\tРусский · Download & select\n'
        'pick:local:uk\t* Українська\nlanguage\tManage languages…',
        encoding='utf-8',
    )
    state.with_suffix('.txt.language').write_text(
        '1 0\nGame language: Українська\n\nCancel', encoding='utf-8',
    )
    output = subprocess.check_output(
        [str(args.renderer.resolve()), str(state), str(args.background.resolve()),
         str(args.font.resolve()), '--check-picker'],
        env=dict(os.environ, SDL_VIDEO_DRIVER='dummy', SDL_RENDER_DRIVER='software'),
        text=True,
    )
    assert output.splitlines()[1:] == ['game-language', 'pick:local:uk', 'pick:download:ru', 'close-picker', 'cancel-picker'], output
    print('PASS: game language dropdown keyboard choice, pointer choice, dismissal and held activation')
