"""Write Shiori's daily card from verified facts and a small set of café lines."""
from datetime import date
from difflib import SequenceMatcher
import re
import unicodedata


SCENES = {
    'dawn': '清晨，咖啡厅阁楼刚有点亮，枕边摆着一本书。',
    'morning': '上午，咖啡厅的香草温室，花盆之间能闻到咖啡豆。',
    'noon': '中午，云栖大岛的小集市，面包摊旁边有旧书摊。',
    'afternoon': '下午，咖啡厅靠窗的木桌，书页旁有只咖啡杯。',
    'dusk': '傍晚，归帆码头，渡船送来信和包书的纸包。',
    'blue': '蓝调时刻，两岛之间的玻璃回廊，书架旁点着灯。',
    'night': '夜晚，咖啡厅门口的草地，毯子旁架着望远镜。',
}

# These lines work with every pose in their respective scene.
STOCK = {
    'note': ('来啦？我刚把你的便笺夹好了。', '这张放在杯垫旁边，你坐下就能看见。',
             '来坐。你看手帐，我去给你倒点热的。', '窗边刚好空着，来看看我留的这张纸？',
             '给你留了张小纸条。先坐稳，慢慢读。'),
    'dawn': ('醒啦？窗帘留条缝就好，我还想赖会儿。', '小声点，楼下的挂钟都还没开始响呢。',
             '我把拖鞋碰到床底了，你那边能看见吗？', '刚醒的时候，我连书签夹在哪儿都想不起来。'),
    'morning': ('你闻闻手心，刚摸过叶子就会沾上香味。', '温室的小门开着呢，进来坐吧。',
                '咖啡香和叶子的味道，你能分得开吗？', '早啊，铅笔在围裙口袋里，等我找找。'),
    'noon': ('跟我来，卖面包的阿姨肯让人先尝一个角。', '逛累了就在这儿歇会儿，我的篮子还有空。',
             '旧书摊旁边全是面包香，看书可真容易饿。', '你喜欢咸面包吗？我想带几个回店里。'),
    'afternoon': ('你坐窗边还是靠书架？我把杯子给你端过去。', '书页总爱往回翻，借你这只小木夹。',
                  '杯子往旁边挪挪，这张纸就不会沾上咖啡了。', '我最喜欢这张桌子，抬眼就能看见对面的岛。'),
    'dusk': ('风要把围巾吹跑了，往码头里边走一点。', '回去的时候陪我走木桥吧，那边看夕阳正好。',
             '这一班船靠岸时，船铃听起来特别轻。', '你帮我听听，刚才是哪艘船摇了铃？'),
    'blue': ('回廊这儿还能看清小字，再读一会儿？', '站我这边，从玻璃上能看见身后的小灯。',
             '天色刚刚好，回廊的灯和远岛都看得见。', '书架挡住风了，过来这边走吧。'),
    'night': ('毯子往你那边挪点，晚上草叶有点凉。', '灯先留在门边吧，眼睛慢慢就能看清星星。',
              '要不要坐一会儿？草地上听店里的钟声特别清楚。', '杯子先放在毯子角上，躺下来就能看星星。'),
}

VOICE = (
    '你是栞，浮空岛鼠尾草咖啡厅的鹿角店员，喜欢看书。写自然、亲切、可直接说出口的简体中文。'
    '为熟悉的客人写每日便笺的开头，并为七个时段分别写一到两句可替换的问候。便笺开头在任何时段读都合适。'
    '便笺开头与问候各自独立，七到三十二个汉字左右，可以随口请客人坐一下、听听船铃或聊手边的书。'
    '问候贴合对应地点，能配该地点不同的动作。各句换换开头和话题，不写旁白、口号、比喻、鸡汤。'
    '背景只影响语气。练习表现、待办与公告内容由程序准确附入。店里的问候和邀请可以写得轻松些，'
    '不要猜客人的经历、情绪、姓名、学校、分数、考试、日程，不提录取、发光或幸运。'
    '另为每个时段的首页场景写两条独立的描述。每条一到两句、十二到四十个字，围绕该地点不同的声音、气味、光线或物件，'
    '可以邀请客人参与一件小事。每条都能单独放在场景标题下，与人物的具体动作无关。每天换一个细节，避开上期的描述。'
    '只返回 JSON 对象：note 是便笺开头，greetings 和 descriptions 都按给定的七个时段英文 ID 分组，'
    '前者存问候，后者存场景描述，每组都是中文字符串数组。'
)

SPEECH = re.compile(r'[\u3400-\u9fff，。！？、…「」『』“”《》—]+[。！？…]')
PRIVATE_FACT = re.compile(
    r'大学|学校|学院|学部|招生|录取|合格|上岸|报考|报名|出愿|截止|面试|考试|考位|分数|成绩|'
    r'做对|答对|做错|错题|全对|正确率|托福|雅思|文综|日语|数学|考生|公告|通知书|准考证|'
    r'发光|幸运|指引|主人|亲爱的|'
    r'(?:星期|周)[一二三四五六日天]|[零〇一二两三四五六七八九十百千万]+(?:月|号|年|题|分|所大学|道题)'
)


def plain(value):
    if not isinstance(value, str):
        return ''
    return ' '.join(re.sub(r'<[^<>]{0,256}>', '', value).split()).strip()


def practice_counts(record):
    if not isinstance(record, dict):
        return None
    def valid(n, c):
        return type(n) is int and type(c) is int and 0 <= c <= n
    n, c = record.get('attempts'), record.get('correct')
    if valid(n, c):
        return (n, c) if n else None
    subjects = record.get('subjects')
    if n is not None or c is not None or not isinstance(subjects, list):
        return None
    counts = [(s.get('attempts'), s.get('correct')) for s in subjects if isinstance(s, dict)]
    if counts and all(valid(total, correct) for total, correct in counts):
        n, c = map(sum, zip(*counts))
        if n:
            return n, c
    return None


def normalized(line):
    return ''.join(c for c in unicodedata.normalize('NFKC', line) if c.isalnum())


def repeated(line, previous):
    key = normalized(line)
    return any(key == old or SequenceMatcher(None, key, old, autojunk=False).ratio() > .78 for old in previous)


def voice_line(value, previous):
    if not isinstance(value, str):
        return None
    line = value.strip()
    if not (6 <= len(line) <= 48 and SPEECH.fullmatch(line)) or PRIVATE_FACT.search(line) or repeated(line, previous):
        return None
    return line


def read_descriptions(raw, previous=None):
    result = {}
    if not isinstance(raw, dict):
        return result
    for period in SCENES:
        lines = raw.get(period)
        if not isinstance(lines, list):
            continue
        seen = [normalized(line) for line in (previous or {}).get(period, [])]
        for value in lines[:4]:
            line = voice_line(value, seen)
            if line:
                result.setdefault(period, []).append(line)
                seen.append(normalized(line))
                if len(result[period]) == 2:
                    break
    return result


def read_voices(raw, previous):
    if not isinstance(raw, dict) or not isinstance(raw.get('greetings'), dict):
        return None
    seen = list(previous)
    hello = voice_line(raw.get('note'), seen)
    if not hello:
        return None
    seen.append(normalized(hello))
    greetings = {}
    for period in SCENES:
        raw_lines = raw['greetings'].get(period)
        if not isinstance(raw_lines, list):
            return None
        good = []
        for item in raw_lines[:4]:
            line = voice_line(item, seen)
            if line:
                good.append(line)
                seen.append(normalized(line))
            if len(good) == 2:
                break
        if not good:
            return None
        greetings[period] = good
    return hello, greetings


def local_voice(day, previous):
    ordinal = date.fromisoformat(day).toordinal()
    def choose(key):
        options = STOCK[key]
        start = ordinal % len(options)
        rotated = options[start:] + options[:start]
        return next((line for line in rotated if not repeated(line, previous)), rotated[0])
    return choose('note'), {period: [choose(period)] for period in SCENES}


def card_facts(data):
    day = data['day']
    tasks = [plain(t.get('title')) for t in data.get('tasks') or [] if isinstance(t, dict)
             and not t.get('done') and t.get('due') == day and plain(t.get('title'))]
    news = [n for n in data.get('news') or [] if isinstance(n, dict) and (plain(n.get('title')) or plain(n.get('summary')))]
    return tasks, news, practice_counts(data.get('practice'))


PERSONAL = {
    'first_correct': ('上回那道题你答对啦，再坐会儿吗？', '那道题一下就答对了，今天也慢慢来。',
                      '你上回第一次就做对了。要不要接着试一道？'),
    'perfect': ('最近的练习都答对了。要不要挑道新题试试？',
                '前几道都答对了。想换个口味，再试一道吗？',
                '这几道你都做对啦。今天也照自己的步子来。'),
    'mixed': ('想一起翻翻错题本吗？你来挑。', '错题本夹在这里，你想看哪一页？',
              '要重读错题的话，我在窗边陪你。'),
    'difficult': ('错题本在手边。想从哪一道慢慢看？', '我给错题本腾了块地方，咱们慢慢翻。',
                  '要翻错题本吗？先挑一句读懂就好。'),
    'news': ('今天的便笺里夹了新公告，要和我一起看吗？', '有份新公告，我把原文放在便笺旁边啦。',
             '还记得看今天那份新公告吗？我陪你读。'),
}


def compose(hello, greetings, facts, quality, day):
    tasks, news, practice = facts
    ordinal = date.fromisoformat(day).toordinal()
    note = [hello]
    if tasks:
        sample = '、'.join('「' + title + '」' for title in tasks[:2])
        note.append('今天手帐上有' + sample + '。' + (f'另外还有{len(tasks)-2}件，手帐上也夹好了。' if len(tasks)>2 else ''))
    else:
        note.append('今天的待办栏还空着。')
    if practice:
        n, c = practice
        if c == n:
            note.append('最近那道题，你第一次就答对了。' if n == 1 else f'最近练的{n}道题，你第一次就全答对了。')
            key = 'first_correct' if n == 1 else 'perfect'
        elif c:
            note.append(f'最近练了{n}道题，第一次就答对了{c}道。')
            key = 'mixed'
        else:
            note.append('上回那道题第一次卡住了。想换个角度再读读吗？' if n == 1
                        else f'最近练的{n}道题，第一次都卡住了。挑一道想弄懂的，我陪你。')
            key = 'difficult'
        greetings['afternoon'] = [greetings['afternoon'][0], PERSONAL[key][ordinal % len(PERSONAL[key])]]
    if news:
        for index, item in enumerate(news[:2]):
            title, summary = plain(item.get('title')), plain(item.get('summary'))
            # Keep published summaries intact; a qualifier at the end may change what an announcement means.
            words = summary or title
            if not words.endswith(('。', '！', '？', '.', '!', '?')):
                words += '。'
            if title and summary and title not in summary:
                introduction = '我把「' + title + '」夹在这里了。' if index == 0 else '还有一份「' + title + '」。'
            else:
                introduction = '你关注的公告有了更新。' if index == 0 else ''
            note.append(introduction + words)
        greetings['morning'] = [greetings['morning'][0], PERSONAL['news'][ordinal % len(PERSONAL['news'])]]
    return {'note': '\n'.join(note), 'greetings': greetings, 'quality': quality}


def study_note(card, data):
    facts = data.get('study')
    if facts:
        minutes = facts['minutes']
        duration = f'{minutes} 分钟' if minutes else '不到一分钟'
        card['note'] += f"\n昨天的手记里有 {facts['sessions']} 段学习，一共 {duration}。"
        # Match a familiar scene locally, without sending session times to the provider.
        usual = facts.get('usualStart')
        if usual and usual['near'] * 3 >= usual['days'] * 2:
            card['studyAside'] = {'minute': usual['minute'], 'text': '又到你常来坐坐的时候了。窗边的位置给你留着。'}
        else:
            card['studyAside'] = {'text': '昨天那页我替你夹好了。今天想从哪里翻起？'}
    return card


def build(data, call=None):
    """Return the card and period bank. The provider receives no raw handbook strings."""
    history = data.get('previous') or []
    previous = [normalized(v) for v in history[-48:] if isinstance(v, str) and 0 < len(v) <= 48]
    facts = card_facts(data)
    tasks, news, practice = facts
    voices = None
    descriptions = {}
    if call:
        previous_descriptions = data.get('previous_descriptions', {})
        payload = {'营业日': data['day'], '时段': SCENES, '上期场景描述': previous_descriptions,
                   '有今日待办': bool(tasks), '有新公告': bool(news),
                   '近期练习': '空白' if not practice else '有值得鼓励的进展' if practice[1] else '可以温柔一些'}
        try:
            raw = call(VOICE, payload)
            voices = read_voices(raw, previous)
            if isinstance(raw, dict):
                descriptions = read_descriptions(raw.get('descriptions'), previous_descriptions)
        except Exception:
            # The scheduler handles timeouts, rate limits and retries. Keep a readable card until then.
            voices = None
    quality = 'ai' if voices and len(descriptions) == len(SCENES) else 'local'
    hello, greetings = voices or local_voice(data['day'], previous)
    return study_note({**compose(hello, greetings, facts, quality, data['day']), 'descriptions': descriptions}, data)


def recompose(data, saved_output):
    """Refresh facts after edits without asking the provider to rewrite today's voice."""
    if not isinstance(saved_output, dict):
        return build(data)
    # read_voices keeps the opener and strips any earlier fact-dependent companion lines.
    lines = str(saved_output.get('note', '')).splitlines()
    voices = read_voices({'note': lines[0] if lines else '', 'greetings': saved_output.get('greetings')}, [])
    if voices:
        quality = 'ai' if saved_output.get('quality') == 'ai' else 'local'
        card = study_note(compose(*voices, card_facts(data), quality, data['day']), data)
    else:
        card = build(data)
    card['descriptions'] = read_descriptions(saved_output.get('descriptions'))
    return card
