"""Exercise the real SDL launcher renderer without a desktop session."""
import argparse
import os
import re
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
                         + ('Portraits personnalisés, compétences et antécédents. A long release note wraps across the panel.\n'*25), encoding='utf-8', newline='\n')
        subprocess.run([str(args.renderer.resolve()), str(state), str(args.background.resolve()),
                        str(args.font.resolve()), '--check-render'], check=True,
                       env=dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_VIDEO_DRIVER='dummy', SDL_RENDER_DRIVER='software'))
        print('PASS:', language, 'launcher rendering')
    for language, action in enumerate(("Install", "Installer", "Actualizar")):
        state.write_text(f'100 false true true 0 2 0 0 {language}\nReady\nVersion 2.5.0\n{action}\nPlay\nLaunch automatically\n'
                         '3 / 3    Español    ·    Activo: es (auto)\nInstalado 1.0.0 · Disponible 1.1.0\n'
                         'Para importar, coloca el ZIP en modern-ui/language-packs/', encoding='utf-8', newline='\n')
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
                         f'{status}\n{label}', encoding='utf-8', newline='\n')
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
        state.write_text(f'100 false true true 0 0 0 0 0\n{label}\nVersion 2.5.0\nNotes\n{label}\nAutomatic\n{label} {label}\n', encoding='utf-8', newline='\n')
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

    picker_state.write_text('1 0\nGame language: English\n\nCancel', encoding='utf-8', newline='\n')
    for mode in (0, 1, 2):
        state.write_text(f'100 false true true 0 {mode} 1 0 0\nReady\nVersion 2.6.4\nNews\nPlay\nAutomatic\nNotes\nEmail',
                         encoding='utf-8', newline='\n')
        output = subprocess.check_output(
            [str(args.renderer.resolve()), str(state), str(args.background.resolve()),
             str(args.font.resolve()), '--check-discord'],
            env=dict(os.environ, SDL_VIDEO_DRIVER='dummy', SDL_RENDER_DRIVER='software'),
            text=True,
        )
        assert output.splitlines()[:-1] == ['discord', 'discord', 'game-language', 'discord'], output
    print('PASS: Discord click, keyboard activation, held keys and tab order on all tabs')

    def language_caption_frame(label):
        state.write_text('100 false true true 0 0 0 0 0\nReady\nVersion 2.6.2\nNews\nPlay\nAutomatic\nNotes',
                         encoding='utf-8', newline='\n')
        picker_state.write_text(f'1 0\nGame language: {label}\n\nCancel', encoding='utf-8', newline='\n')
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
        'pick:local:off\tEnglish\tOriginal edition\npick:info:es\tEspañol\tUnavailable\n'
        'pick:download:ru\tРусский\tDownload\npick:local:uk\t* Українська\tSelected\n'
        'pick:info:fr\tFrançais\tUnavailable\nlanguage\tManage languages…\t',
        encoding='utf-8', newline='\n',
    )
    state.with_suffix('.txt.language').write_text(
        '1 0\nGame language: Українська\n\nCancel', encoding='utf-8', newline='\n',
    )
    output = subprocess.check_output(
        [str(args.renderer.resolve()), str(state), str(args.background.resolve()),
         str(args.font.resolve()), '--check-picker'],
        env=dict(os.environ, SDL_VIDEO_DRIVER='dummy', SDL_RENDER_DRIVER='software'),
        text=True,
    )
    assert output.splitlines()[1:] == ['game-language', 'pick:local:uk', 'pick:download:ru', 'pick:info:fr', 'close-picker', 'cancel-picker'], output
    print('PASS: game language dropdown keyboard choice, pointer choice, dismissal and held activation')

    state.write_text(
        '100 false true true 0 3 0 0 0\nReady\nVersion 2.6.4\nChoose game language\nPlay\nLaunch automatically\n'
        'pick:local:off\tEnglish\tOriginal edition\npick:info:ru\tРусский\tUnavailable\n'
        'pick:download:es\tEspañol\tDownload\npick:local:auto\t* Spanish (existing installation)\tSelected\n'
        'pick:info:fr\tFrançais\tUnavailable\nlanguage\tManage languages…\t',
        encoding='utf-8', newline='\n',
    )
    state.with_suffix('.txt.language').write_text('1 0\nGame language: Español\n\nCancel', encoding='utf-8', newline='\n')
    output = subprocess.check_output(
        [str(args.renderer.resolve()), str(state), str(args.background.resolve()),
         str(args.font.resolve()), '--check-picker'],
        env=dict(os.environ, SDL_VIDEO_DRIVER='dummy', SDL_RENDER_DRIVER='software'),
        text=True,
    )
    assert output.splitlines()[1:] == [
        'game-language', 'pick:local:auto', 'pick:download:es', 'pick:info:fr', 'close-picker', 'cancel-picker',
    ], output
    print('PASS: local legacy Spanish and managed download send distinct commands')

    def picker_row_pixels(name, status):
        assert len(name.encode('utf-8')) <= 100
        state.write_text(
            '100 false true true 0 3 0 0 0\nReady\nVersion 2.6.3\nChoose game language\nPlay\n'
            f'Launch automatically\npick:download:ru\t{name}\t{status}',
            encoding='utf-8', newline='\n',
        )
        output = subprocess.check_output(
            [str(args.renderer.resolve()), str(state), str(args.background.resolve()),
             str(args.font.resolve()), '--check-picker-layout'],
            env=dict(os.environ, SDL_VIDEO_DRIVER='dummy', SDL_RENDER_DRIVER='software'),
            text=True,
        )
        frame, protected_state = re.search(r'rendered \(([0-9a-f]+)\).*picker state ([0-9a-f]+)', output).groups()
        return frame, protected_state

    short, short_state = picker_row_pixels('Русский', 'Download')
    long, long_state = picker_row_pixels('Щ' * 49, 'Download')
    _, changed_state = picker_row_pixels('Щ' * 49, 'Unavailable')
    assert short != long, 'Long name must still draw (truncated to its own space)'
    assert short_state == long_state, 'Long name must not change any status pixel'
    assert long_state != changed_state, 'Different statuses must stay visible with a long name'
    print('PASS: long UTF-8 catalogue name cannot clip, overlap, or hide the picker action')

    # Captions and the dynamic action/status lines are sent in one generation.
    # Keep the latter byte-identical across RU/UK to test label-only switches.
    fixed_labels = ['News', 'Feedbacks', 'Remove', 'Refresh',
                    'Older releases on GitHub', 'Send', 'Privacy', 'You like it? Star it on GitHub!']
    labels = {
        'ru': ['Новости', 'Отклики', 'Удалить', 'Обновить список',
               'Прежние выпуски', 'Отправить', 'Личные данные', 'Поставить звезду'],
        'uk': ['Новини', 'Відгуки', 'Видалити', 'Оновити список',
               'Попередні випуски', 'Надіслати', 'Особисті дані', 'Поставити зірку'],
    }
    realizations = {}

    def scene(mode, code=0, suffix=''):
        return (f'100 false true true 0 {mode} 1 0 {code}{suffix}\nГотово\nVersion 2.5.2\n'
                'Вибрати\nГрати\nAutomatic\nAn ordinary line\nAnd its continuation.')

    def extension(captions):
        return '\tlabels-v1\t' + '\t'.join(captions)

    def store_scene(name, data):
        file = Path(directory)/(name + '.txt')
        file.write_text(data, encoding='utf-8', newline='\n')
        realizations[name] = file

    shown = {0: [0, 1, 4], 1: [0, 1, 5, 6, 7], 2: [0, 1, 2, 3]}
    for mode, visible in shown.items():
        store_scene(f'legacy-{mode}', scene(mode))
        store_scene(f'en-{mode}', scene(mode, suffix=extension(fixed_labels)))
        for locale, captions in labels.items():
            store_scene(f'{locale}-{mode}', scene(mode, suffix=extension(captions)))
            for index in visible:
                alternatives = captions.copy()
                alternatives[index] = fixed_labels[index]
                store_scene(f'{locale}-{mode}-{index}', scene(mode, suffix=extension(alternatives)))

    store_scene('empty-uk', scene(2, suffix=extension([''] + labels['uk'][1:])))
    store_scene('expected-empty-uk', scene(2, suffix=extension([fixed_labels[0]] + labels['uk'][1:])))
    store_scene('future', scene(2, suffix=extension(labels['uk']).replace('labels-v1', 'labels-v2')))
    store_scene('partial', scene(2, suffix=extension(labels['uk'][:-1])))
    store_scene('excess', scene(2, suffix=extension(labels['uk'] + ['Extra'])))
    store_scene('legacy-es', scene(2, code=2))
    store_scene('partial-es', scene(2, code=2, suffix=extension(labels['uk'][:-1])))
    store_scene('truncated-state', '100 false true true 0 2 1 0 0\tlabels-v1\tOnly one line')

    def check_frames_sequence(names):
        files = [str(realizations[n]) for n in names]
        output = subprocess.check_output(
            [str(args.renderer.resolve()), files[0], str(args.background.resolve()), str(args.font.resolve()),
             '--check-label-states', *files[1:]], text=True,
            env=dict(os.environ, SDL_VIDEO_DRIVER='dummy', SDL_RENDER_DRIVER='software'),
        )
        lines = output.splitlines()
        assert len(lines) == len(files), output
        return lines

    # The Rust producer sends byte ranges over the final UTF-8 field. A
    # renderer must discard a malformed range and leave non-news panels alone.
    for mask in (1, 2, 5, 8, 16, 32, 65):
        store_scene(f'style-{mask}', scene(0, suffix=f'|md1:0,11,{mask};'))
    store_scene('style-bad', scene(0, suffix='|md1:0,4,1;3,1000000000,5;'))
    store_scene('style-pack', scene(2, suffix='|md1:0,4,1;'))
    store_scene('style-localized', scene(0, suffix='|md1:0,11,1;' + extension(labels['uk'])))
    order = list(realizations)
    # Reject invalid whole state without using pointers into the discarded buffer.
    order.remove('truncated-state')
    order.insert(order.index('uk-2') + 1, 'truncated-state')
    pixels = dict(zip(order, check_frames_sequence(order)))
    assert len({pixels[f'style-{m}'] for m in (1, 2, 5, 8, 16, 32, 65)} | {pixels['legacy-0']}) == 8
    assert pixels['style-bad'] == pixels['legacy-0']
    assert pixels['style-pack'] == pixels['legacy-2']
    assert pixels['style-localized'] not in (pixels['uk-0'], pixels['style-1'])
    print('PASS: Markdown styles, plain fallback, localized tabs and unchanged pack instructions')
    for mode, visible in shown.items():
        assert pixels[f'en-{mode}'] == pixels[f'legacy-{mode}']
        assert pixels[f'ru-{mode}'] != pixels[f'uk-{mode}']
        for locale in labels:
            assert pixels[f'{locale}-{mode}'] != pixels[f'legacy-{mode}']
            for index in visible:
                assert pixels[f'{locale}-{mode}-{index}'] != pixels[f'{locale}-{mode}'], (locale, mode, index)

    assert pixels['truncated-state'] == pixels['uk-2']
    assert pixels['empty-uk'] == pixels['expected-empty-uk']
    assert pixels['legacy-es'] == pixels['partial-es'] != pixels['legacy-2']
    for fallback in ('future', 'partial', 'excess'):
        assert pixels[fallback] == pixels['legacy-2']
    switched = check_frames_sequence(['legacy-2', 'ru-2', 'uk-2', 'legacy-2', 'ru-2', 'future'])
    assert switched == [pixels[n] for n in ('legacy-2', 'ru-2', 'uk-2', 'legacy-2', 'ru-2', 'legacy-2')]
    print('PASS: all stock captions paint in RU/UK; one-process switches, legacy and incomplete metadata')

    # This regular translation measures 152.89 logical pixels in the shipped
    # font, just over the 150 px Privacy control. No characters may be clipped.
    long_labels = fixed_labels.copy()
    long_labels[6] = 'Условия приватности'
    store_scene('long-privacy', scene(1, suffix=extension(long_labels)))
    files = [str(realizations[n]) for n in ('legacy-1', 'long-privacy')]
    output = subprocess.check_output(
        [str(args.renderer.resolve()), files[0], str(args.background.resolve()), str(args.font.resolve()),
         '--check-label-fit', files[1]], text=True,
        env=dict(os.environ, SDL_VIDEO_DRIVER='dummy', SDL_RENDER_DRIVER='software'),
    ).splitlines()
    assert len(output) == 2, output
    pattern = r'privacy ([\d.]+) fitted ([\d.]+) guard ([a-f0-9]+)$'
    stock, translated = (re.search(pattern, line).groups() for line in output)
    assert stock[0] == stock[1], stock
    assert 150 < float(translated[0]) < 160, translated
    assert 130 < float(translated[1]) <= 138, translated
    assert stock[2] == translated[2], output  # real readbacks: borders and neighbors are unchanged
    assert output[0].split('),')[0] != output[1].split('),')[0], output
    print('PASS: long Cyrillic Privacy caption fits; button border, neighbors and click target stay intact')

    def enlarged(last_line):
        state.write_text(scene(0, suffix='|md1:0,11,5;') + '\n' + 'Long ' * 950 + '\n' + last_line,
                         encoding='utf-8', newline='\n')
        result = subprocess.run(
            [str(args.renderer.resolve()), str(state), str(args.background.resolve()),
             str(args.font.resolve()), '--check-resize'],
            env=dict(os.environ, SDL_VIDEO_DRIVER='dummy', SDL_RENDER_DRIVER='software'),
            text=True, capture_output=True, check=True,
        )
        assert result.stdout.splitlines()[0] == 'play', result.stdout
        assert 'rows 6 -> 20, width 736 -> 1186, same text pixels' in result.stderr, result.stderr
        return result.stdout

    assert enlarged('Last line') != enlarged('Dernière ligne')
    print('PASS: 6 to 20 lines at fixed text size, fixed ratio, Play and scrollbar after resizing')
