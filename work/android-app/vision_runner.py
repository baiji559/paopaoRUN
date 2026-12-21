import json, re, subprocess, threading, queue, time
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps
from campus_vision import components, passed_markers


def ad_close_button(image):
    """Find the grey X of the observed startup-ad overlay near the screen edge."""
    scale = image.width / 900
    frame = image.convert('RGB').resize((900, round(image.height / scale)))
    pixels = np.asarray(frame, dtype=np.float32)
    grey = pixels.mean(axis=2)
    left, top = 810, round(frame.height * .08)
    region = grey[top:round(frame.height * .85), left:894]
    size = 13
    if min(region.shape) < size:
        return None
    y, x = np.mgrid[:size, :size]
    diagonal = (x == y) | (x + y == size - 1)
    template = diagonal.astype(np.float32)
    template -= template.mean()
    template /= np.linalg.norm(template)
    windows = np.lib.stride_tricks.sliding_window_view(region, (size, size))
    mean = windows.mean(axis=(-1, -2))
    variance = np.maximum((windows * windows).mean(axis=(-1, -2)) - mean * mean, 0)
    score = np.einsum('ijxy,xy->ij', windows, template) / (np.sqrt(variance) * size + 1e-6)
    bright = windows[..., diagonal].mean(axis=-1)
    dark = windows[..., ~diagonal].mean(axis=-1)
    score[(bright < 80) | (dark > 100) | (bright - dark < 40)] = -1
    row, column = np.unravel_index(np.argmax(score), score.shape)
    if score[row, column] < .60:
        return None
    glyph = pixels[top + row:top + row + size, left + column:left + column + size][diagonal]
    if np.ptp(glyph, axis=1).mean() > 12:
        return None
    return ((left + column + size // 2) * scale, (top + row + size // 2) * scale)


def target_pin(image):
    a = np.asarray(image.convert('RGB'))
    h, w = a.shape[:2]
    r, g, b = [a[:, :, i] for i in range(3)]
    yellow = (r > 230) & (g > 175) & (b < 90)
    yellow[:int(h * .04)] = False
    yellow[int(h * .85):] = False
    green = (r < 80) & (g > 135) & (b > 70) & (b < 205)
    scale = w / 900
    found = []
    for box, area, xs, ys in components(yellow):
        l, t, rr, bb = box
        ww = rr - l
        hh = bb - t
        if 18 * scale <= ww <= 90 * scale and 25 * scale <= hh <= 115 * scale and area >= 90 * scale * scale and np.count_nonzero(green[t:bb, l:rr]) > 30 * scale * scale:
            found.append({'x': (l + rr - 1) / 2, 'y': bb - 1, 'bounds': box})
    if len(found) > 1:
        raise RuntimeError('地图出现多个目标点，已停止识别。')
    return found[0] if found else None


def pin_crop(image, pin, path):
    scale = image.width / 900
    x = pin['x']
    y = pin['y']
    box = (
        max(0, int(x - 145 * scale)),
        max(0, int(y - 163 * scale)),
        min(image.width, int(x + 150 * scale)),
        max(1, int(y - 53 * scale)),
    )
    crop = ImageOps.invert(ImageOps.grayscale(image.crop(box))).point(lambda v: 0 if v < 110 else 255)
    crop = crop.resize((crop.width * 4, crop.height * 4), Image.Resampling.LANCZOS).convert('RGB')
    crop.save(path)


class OCR:
    def __init__(self, script):
        self.script = str(script)
        self.lock = threading.Lock()
        self.proc = None
        self.output = queue.Queue()
        self.reader = None
        self._warm = False
        self._closed = False
        self._spawn()

    def _spawn(self):
        self._kill_proc()
        self.output = queue.Queue()
        self.proc = subprocess.Popen(
            ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', self.script],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding='utf8',
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        self._warm = False
        self._closed = False
        proc = self.proc
        out_queue = self.output

        def collect():
            try:
                for line in proc.stdout:
                    out_queue.put(line)
            except (OSError, ValueError):
                pass
            out_queue.put('')

        self.reader = threading.Thread(target=collect, daemon=True)
        self.reader.start()

    def _kill_proc(self):
        proc = self.proc
        self.proc = None
        self._warm = False
        if proc is not None:
            try:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=2)
            except OSError:
                pass
            for pipe in (proc.stdin, proc.stdout):
                if pipe is not None:
                    try:
                        pipe.close()
                    except OSError:
                        pass
        if self.reader is not None and self.reader is not threading.current_thread():
            try:
                self.reader.join(timeout=1)
            except RuntimeError:
                pass
        self.reader = None

    def ping(self):
        with self.lock:
            if self._closed or self.proc is None or self.proc.poll() is not None:
                self._spawn()
            try:
                self.proc.stdin.write(json.dumps({'ping': True}) + '\n')
                self.proc.stdin.flush()
                line = self.output.get(timeout=30).strip().lstrip('\ufeff')
            except queue.Empty:
                self._kill_proc()
                raise RuntimeError('中文识别超时，已停止本次控制。')
            except (BrokenPipeError, OSError):
                self._kill_proc()
                raise RuntimeError('文字识别组件已退出。')
            if not line:
                self._kill_proc()
                raise RuntimeError('文字识别组件已退出。')
            try:
                result = json.loads(line)
            except ValueError:
                self._kill_proc()
                raise RuntimeError('文字识别组件已退出。')
            if not result.get('ok'):
                raise RuntimeError(result.get('error', '文字识别失败'))
            self._warm = True
            return result

    def read(self, path):
        payload = json.dumps({'file': str(Path(path).resolve())}) + '\n'
        with self.lock:
            last_error = None
            for attempt in range(2):
                if self._closed or self.proc is None or self.proc.poll() is not None:
                    self._spawn()
                timeout = 15 if (attempt == 0 and self._warm) else 30
                try:
                    self.proc.stdin.write(payload)
                    self.proc.stdin.flush()
                    line = self.output.get(timeout=timeout).strip().lstrip('\ufeff')
                except queue.Empty:
                    last_error = RuntimeError('中文识别超时，已停止本次控制。')
                    if attempt == 0:
                        self._spawn()
                        continue
                    self._kill_proc()
                    raise last_error
                except (BrokenPipeError, OSError):
                    last_error = RuntimeError('文字识别组件已退出。')
                    if attempt == 0:
                        self._spawn()
                        continue
                    self._kill_proc()
                    raise last_error
                if not line:
                    last_error = RuntimeError('文字识别组件已退出。')
                    if attempt == 0:
                        self._spawn()
                        continue
                    self._kill_proc()
                    raise last_error
                try:
                    result = json.loads(line)
                except ValueError:
                    last_error = RuntimeError('文字识别组件输出异常。')
                    if attempt == 0:
                        self._spawn()
                        continue
                    self._kill_proc()
                    raise last_error
                if not result.get('ok'):
                    raise RuntimeError(result.get('error', '文字识别失败'))
                self._warm = True
                return result
            raise last_error or RuntimeError('中文识别超时，已停止本次控制。')

    def close(self):
        with self.lock:
            self._closed = True
            self._kill_proc()


def checkpoint_label(text, profile=None):
    normalized = (
        re.sub(r'\s+', '', text)
        .replace('操埸', '操场')
        .replace('操揚', '操场')
        .replace('操场l', '操场1')
        .replace('操场I', '操场1')
    )
    address = re.sub(
        r'下[一ー]个点(?:位)?[:：]?(?:[1-5]号点)?|(?:固定点|考核点|普通点)[:：]?',
        '',
        normalized,
    )
    if profile is not None:
        approved = set(profile.get('checkpoint_catalog', {})) | set(profile.get('checkpoints', {}))
        aliases = profile.get('checkpoint_aliases', {})
        terms = [(name, name) for name in approved]
        terms.extend((alias, name) for alias, name in aliases.items() if name in approved)
        found = set()
        for term, name in terms:
            if re.fullmatch(r'[1-5]号点', term):
                # A numbered address must be the whole address after its heading.
                # This excludes both the task ordinal and the suffix of 西3号点.
                if address != normalized and address == term:
                    found.add(name)
            else:
                boundary = r'(?!\d)' if term[-1:].isdigit() else ''
                if re.search(re.escape(term) + boundary, address):
                    found.add(name)
        if found:
            return next(iter(found)) if len(found) == 1 else None
        if profile.get('campus_id') == 'shmcvc-north':
            return None
    names = set(re.findall(r'(?:西[1-5]号点|操场[1-5])(?!\d)', normalized))
    if len(names) == 1:
        return next(iter(names))
    if names:
        return None
    # The first number is the sequence, not the location's name. Require a separate address.
    remainder = re.sub(r'下[一ー]个点位[:：]?[1-5]号点', '', normalized)
    remainder = re.sub(r'^(?:固定点|考核点|普通点)', '', remainder)
    if remainder != normalized and re.fullmatch(r'[1-5]号点', remainder):
        return remainder
    return None


def checkpoint_name(text, profile):
    name = checkpoint_label(text, profile)
    return name if name in profile['checkpoints'] else None


def info_windows(image):
    a = np.asarray(image.convert('RGB'))
    h, w = a.shape[:2]
    scale = w / 900
    dark = np.max(a, axis=2) < 105
    dark[:int(h * .065)] = False
    dark[int(h * .83):] = False
    found = []
    for bounds, area, xs, ys in components(dark):
        l, t, r, b = bounds
        ww = r - l
        hh = b - t
        if 35 * scale <= ww <= 440 * scale and 38 * scale <= hh <= 170 * scale and area > 1000 * scale * scale and area / (ww * hh) > .45:
            patch = a[t:b, l:r].astype(np.int16)
            dark_pixels = patch[np.max(patch, axis=2) < 105]
            # Target labels have a neutral, uniform dark background. Video-ad
            # thumbnails can form a similar outline but contain coloured pixels.
            if np.mean(np.ptp(dark_pixels, axis=1) < 12) < .85:
                continue
            _, counts = np.unique(dark_pixels, axis=0, return_counts=True)
            if counts.max() / len(dark_pixels) < .5:
                continue
            found.append(bounds)
    return found


def normalized_window_label(window):
    # Isolate the second text row inside the reviewed target popup only.
    image = window.convert('L')
    w,h = image.size
    if w < 16 or h < 16:
        return None
    a = np.asarray(image.crop((4, h//2, w-4, h-3))) > 128
    ys,xs = np.nonzero(a)
    if len(xs) < 12:
        return None
    left,right,top,bottom=int(xs.min()),int(xs.max())+1,int(ys.min()),int(ys.max())+1
    ratio=(right-left)/max(1,bottom-top)
    mask=Image.fromarray((a[top:bottom,left:right]*255).astype('uint8'))
    return np.asarray(mask.resize((64,24),Image.Resampling.NEAREST)) > 128, ratio


def window_template_name(window, profile):
    candidate=normalized_window_label(window)
    if candidate is None:
        return None
    mask,ratio=candidate
    matches=[]
    for name,item in profile.get('checkpoint_label_templates',{}).items():
        if name not in profile.get('checkpoint_catalog',{}):
            continue
        if not .85 <= ratio/item['aspect'] <= 1.15:
            continue
        template=np.array([[char=='1' for char in row] for row in item['rows']])
        score=np.count_nonzero(template&mask)/max(1,np.count_nonzero(template|mask))
        if score >= .92:
            matches.append(name)
    return matches[0] if len(matches)==1 else None


def read_info_window(image, ocr, profile, folder, passed, windows=None):
    values = []
    for bounds in (info_windows(image) if windows is None else windows):
        if bounds[0] <= 0 or bounds[2] >= image.width:
            continue
        path = Path(folder) / ('window-' + str(time.monotonic_ns()) + '.png')
        crop = ImageOps.invert(ImageOps.grayscale(image.crop(bounds)))
        crop = crop.resize((crop.width * 4, crop.height * 4), Image.Resampling.LANCZOS).convert('RGB')
        crop.save(path)
        result = ocr.read(path)
        text = result['text']
        if not checkpoint_label(text, profile):
            template_name=window_template_name(image.crop(bounds),profile)
            if template_name:
                text += '\n' + template_name
        # Small source frames can lose their second line. Retry only this same
        # target window, with padding and a larger original-color rendition.
        if not checkpoint_label(text, profile) and profile.get('campus_id') == 'shmcvc-north':
            source = image.crop(bounds).convert('RGB')
            large = Image.new('RGB', (source.width * 6 + 80, source.height * 6 + 80), 'white')
            large.paste(source.resize((source.width * 6, source.height * 6), Image.Resampling.LANCZOS), (40, 40))
            retry = path.with_name(path.stem + '-large.png')
            large.save(retry)
            candidate = ocr.read(retry)['text']
            if checkpoint_label(candidate, profile):
                text = candidate
            else:
                line = ImageOps.invert(ImageOps.grayscale(source.crop((0, source.height // 2, source.width, source.height))))
                line = line.resize((line.width * 8, line.height * 8), Image.Resampling.LANCZOS).convert('RGB')
                padded = Image.new('RGB', (line.width + 100, line.height + 100), 'white')
                padded.paste(line, (50, 50))
                retry = path.with_name(path.stem + '-label.png')
                padded.save(retry)
                label_text = ocr.read(retry)['text']
                if checkpoint_label(label_text, profile):
                    text = text + '\n' + label_text
        compact = re.sub(r'\s+', '', text)
        # Require the target-specific heading; bare names from map labels are not targets.
        if not any(header in compact for header in ('下一个点位', '下一个点', '固定点', '考核点', '普通点')):
            continue
        label = checkpoint_label(text, profile)
        if not label:
            continue
        ordinal = re.search(r'下[一ー]个点位[:：]?([1-5])号点', compact)
        count = max(passed, int(ordinal[1]) - 1) if ordinal else passed
        value = {
            'name': label if label in profile['checkpoints'] else None,
            'observed_name': label,
            'all_passed': False,
            'passed': count,
            'ocr_text': text,
            'reason': 'known' if label in profile['checkpoints'] else 'unsupported_checkpoint',
            'read_from': 'info_window',
            'window_bounds': bounds,
        }
        path.with_suffix('.json').write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf8')
        values.append(value)
    if len(values) > 1:
        raise RuntimeError('地图出现多个可读目标信息窗，已停止识别。')
    return values[0] if values else None


def read_checkpoint(image, ocr, profile, folder):
    pin = target_pin(image)
    passed = min(len(passed_markers(image)), profile.get('required_checkpoints', 5))
    if pin is None:
        windows = info_windows(image)
        window = read_info_window(image, ocr, profile, folder, passed, windows)
        return window if window else {
            'name': None,
            'observed_name': None,
            'all_passed': passed >= profile.get('required_checkpoints', 5) and not windows,
            'passed': passed,
            'reason': 'target_window_unreadable' if windows else 'target_not_visible',
        }
    path = Path(folder) / ('point-' + str(time.monotonic_ns()) + '.png')
    pin_crop(image, pin, path)
    result = ocr.read(path)
    text = result['text']
    label = checkpoint_label(text, profile)
    name = checkpoint_name(text, profile)
    normalized = re.sub(r'\s+', '', text)
    ordinal = re.search(r'下[一ー]个点位[:：]?([1-5])号点', normalized)
    if label and ordinal:
        passed = max(passed, int(ordinal[1]) - 1)
    value = {
        'name': name,
        'observed_name': label,
        'all_passed': False,
        'passed': passed,
        'ocr_text': text,
        'reason': 'known' if name else ('unsupported_checkpoint' if label else 'ocr_unclear'),
    }
    path.with_suffix('.json').write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf8')
    if not label:
        window = read_info_window(image, ocr, profile, folder, passed)
        if window:
            return window
    return value


def recover_viewport(m, ocr, profile, folder, context, wait, check_cancel):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    # Only translate the map. Never move GPS, change zoom or guess a clipped name.
    offsets = [(-280, 0), (280, 0), (0, -250), (-280, -250), (280, -250), (0, 250)]
    w, h = m.screen_size() if hasattr(m, 'screen_size') else (900, 1600)
    sx, sy = w / 900.0, h / 1600.0
    loc_x, loc_y = int(round(846 * sx)), int(round(1324 * sy))
    pan_x, pan_y = int(round(450 * sx)), int(round(650 * sy))
    for index, (dx, dy) in enumerate(offsets):
        check_cancel()
        context()
        m.adb('shell', 'input', 'tap', str(loc_x), str(loc_y))
        wait(.35)
        m.adb(
            'shell',
            'input',
            'swipe',
            str(pan_x),
            str(pan_y),
            str(int(round(pan_x + dx * sx))),
            str(int(round(pan_y + dy * sy))),
            '500',
        )
        frame = m.screenshot(folder / ('viewport-' + str(index) + '.png'))
        if frame.size != (w, h):
            w, h = frame.size
            sx, sy = w / 900.0, h / 1600.0
            loc_x, loc_y = int(round(846 * sx)), int(round(1324 * sy))
            pan_x, pan_y = int(round(450 * sx)), int(round(650 * sy))
        windows = info_windows(frame)
        if any(box[0] <= 0 or box[2] >= frame.width for box in windows):
            continue
        value = read_checkpoint(frame, ocr, profile, folder)
        if value.get('observed_name') or value.get('all_passed'):
            return value
    if hasattr(m, 'zoom_out'):
        for z in (1, 2):
            check_cancel()
            context()
            if z == 1:
                m.adb('shell', 'input', 'tap', str(loc_x), str(loc_y))
                wait(.35)
                check_cancel()
                context()
            m.zoom_out(require_prep=False, delay=1.2)
            frame = m.screenshot(folder / f'viewport-zoom-{z}.png')
            if frame.size != (w, h):
                w, h = frame.size
                sx, sy = w / 900.0, h / 1600.0
                loc_x, loc_y = int(round(846 * sx)), int(round(1324 * sy))
                pan_x, pan_y = int(round(450 * sx)), int(round(650 * sy))
            windows = info_windows(frame)
            if any(box[0] <= 0 or box[2] >= frame.width for box in windows):
                continue
            value = read_checkpoint(frame, ocr, profile, folder)
            if value.get('observed_name') or value.get('all_passed'):
                return value
    raise RuntimeError('调整地图后仍无法完整读取目标点位，记录保持暂停。')
