"""Give each published café illustration a URL derived from its contents."""
from functools import lru_cache
from hashlib import sha256
import re


IMAGE_SUFFIXES = {'.webp', '.svg'}
REFERENCE = re.compile(r"""(?<=["'(])/?(assets/[\w.-]+\.(?:webp|svg))(?=["')])""", re.ASCII)
LONG_CACHE = 'public, max-age=31536000, immutable'


def file_signature(path):
    info = path.stat()
    return info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


@lru_cache(maxsize=256)
def image_version(path, signature):
    return sha256(path.read_bytes()).hexdigest()


def version_urls(public, text):
    def replace(match):
        image = (public / match[1]).resolve()
        if image.parent != public / 'assets' or not image.is_file():
            return match[0]
        return match[0] + '?v=' + image_version(image, file_signature(image))

    return REFERENCE.sub(replace, text)


@lru_cache(maxsize=128)
def source_with_artwork(path, signature):
    # Keep large school directories and other unrelated scripts on the streaming path.
    text = path.read_text(encoding='utf-8')
    if 'assets/' in text and REFERENCE.search(text):
        return text
    return None


def image_response(resource, env, mime):
    data = resource.read_bytes()
    version = sha256(data).hexdigest()
    etag = '"' + version + '"'
    policy = LONG_CACHE if env.get('QUERY_STRING') == 'v=' + version else 'no-cache'
    headers = [('Cache-Control', policy), ('ETag', etag)]
    validators = env.get('HTTP_IF_NONE_MATCH', '').split(',')
    if any(tag.strip().removeprefix('W/') in ('*', etag) for tag in validators):
        return 304, headers, []
    headers.extend([('Content-Type', mime), ('Content-Length', str(len(data)))])
    return 200, headers, [data] if env['REQUEST_METHOD'] == 'GET' else []
